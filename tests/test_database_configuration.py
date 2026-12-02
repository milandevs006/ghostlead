from unittest.mock import patch, MagicMock
import pytest
from sqlalchemy import text
from app.database import application_engine, postgres_url, postgres_engine
from app.postgres_check import ready, check


def test_sqlite_file_and_pragmas(tmp_path):
    engine = application_engine(f'sqlite:///{tmp_path / "isolated.db"}')
    try:
        with engine.begin() as conn:
            assert conn.execute(text('PRAGMA foreign_keys')).scalar() == 1
            assert conn.execute(text('PRAGMA busy_timeout')).scalar() == 5000
            conn.execute(text('CREATE TABLE test (id INTEGER PRIMARY KEY)'))
            conn.execute(text('INSERT INTO test VALUES (1)'))
        with engine.connect() as conn:
            assert conn.execute(text('SELECT count(*) FROM test')).scalar() == 1
    finally:
        engine.dispose()


@pytest.mark.parametrize('url', ['postgresql+psycopg://x:secret@localhost/ghostlead', 'postgresql://x@localhost/db', 'mysql://x@localhost/db'])
def test_application_blocks_non_sqlite_before_engine_creation(url):
    with patch('app.database.create_engine') as create:
        with pytest.raises(RuntimeError, match='SQLite-only') as exc:
            application_engine(url)
        assert 'secret' not in str(exc.value)
        create.assert_not_called()


def test_invalid_url():
    with pytest.raises(ValueError, match='Invalid GhostLead'):
        application_engine('invalid')


@pytest.mark.parametrize('role', ['ghostlead_app', 'ghostlead_migrator'])
def test_postgres_url_fixed_destination(role):
    password = 'a@:/?#% special password'
    url = postgres_url(role, password)
    assert (url.drivername, url.host, url.port, url.database, url.username) == ('postgresql+psycopg', '127.0.0.1', 5432, 'ghostlead', role)
    assert url.password == password
    assert password not in str(url)


@pytest.mark.parametrize('role,password', [('postgres','secret'), ('ghostlead_app','')])
def test_reject_unsafe_credentials(role,password):
    with pytest.raises(ValueError):
        postgres_url(role,password)


def test_probe_engine_configuration():
    with patch('app.database.create_engine') as create:
        postgres_engine('ghostlead_app', 'test-only')
        args, kwargs = create.call_args
        assert args[0].database == 'ghostlead'
        assert kwargs['connect_args']['connect_timeout'] == 5
        assert kwargs['hide_parameters'] and kwargs['pool_pre_ping']


def record(role='ghostlead_app'):
    return dict(database='ghostlead', role=role, encoding='UTF8', read_only='on', database_owner='ghostlead_migrator', schema_usage=True, schema_create=role=='ghostlead_migrator', superuser=False, createdb=False, createrole=False, replication=False, bypassrls=False, public_tables=0)


@pytest.mark.parametrize('role', ['ghostlead_app','ghostlead_migrator'])
def test_ready_roles(role):
    assert ready(record(role), role)


@pytest.mark.parametrize('key,value', [('database','other'),('role','postgres'),('schema_create',True),('schema_usage',False),('superuser',True),('createdb',True),('createrole',True),('replication',True),('bypassrls',True),('public_tables',1),('read_only','off'),('database_owner','postgres'),('encoding','SQL_ASCII')])
def test_reject_incorrect_readiness(key,value):
    assert not ready({**record(), key:value},'ghostlead_app')


def test_check_uses_read_only_transaction_and_disposes():
    engine=MagicMock(); conn=engine.connect.return_value.__enter__.return_value
    conn.execute.return_value.mappings.return_value.one.return_value=record()
    with patch('app.postgres_check.postgres_engine',return_value=engine):
        assert check('ghostlead_app','test-only')['ready']
    assert str(conn.execute.call_args_list[0].args[0]) == 'SET TRANSACTION READ ONLY'
    assert 'SELECT current_database()' in str(conn.execute.call_args_list[1].args[0])
    engine.dispose.assert_called_once()


def test_dispose_on_failure():
    engine=MagicMock(); engine.connect.side_effect=RuntimeError('connection failed')
    with patch('app.postgres_check.postgres_engine',return_value=engine):
        with pytest.raises(RuntimeError): check('ghostlead_app','test-only')
    engine.dispose.assert_called_once()
