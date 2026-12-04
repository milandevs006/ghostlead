import io
from unittest.mock import MagicMock, patch
import pytest
pytest.importorskip('alembic')
from sqlalchemy import create_engine, text
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from app import organization_schema as org
from app.migrate_postgres import migration_config
from app.tenant_inventory import TABLES, PATHS


@pytest.fixture
def conn():
    engine=create_engine('sqlite://')
    with engine.connect() as c:
        c.exec_driver_sql("ATTACH DATABASE ':memory:' AS public")
        for name in TABLES:
            fields='id INTEGER PRIMARY KEY'
            if name=='owners': fields+=', workspace TEXT'
            if name in org.ROOTS: fields+=', organization_id INTEGER DEFAULT 1'
            if name in PATHS: fields+=', monitor_id INTEGER' if name=='runs' else ', site_id INTEGER'
            c.exec_driver_sql(f'CREATE TABLE public.{name} ({fields})')
        c.exec_driver_sql('CREATE TABLE public.organizations (id INTEGER PRIMARY KEY, owner_id INTEGER, name TEXT)')
        c.exec_driver_sql("INSERT INTO public.owners VALUES (1, 'Test workspace')")
        c.exec_driver_sql("INSERT INTO public.organizations VALUES (1,1,'Test workspace')")
        c.exec_driver_sql('INSERT INTO public.sites (id) VALUES (11)')
        c.exec_driver_sql('INSERT INTO public.imports (id) VALUES (12)')
        for name in PATHS:
            c.exec_driver_sql(f'INSERT INTO public.{name} VALUES (1,{1 if name=="runs" else 11})')
        yield c
    engine.dispose()


def test_existing_workspace_matches(conn):
    result=org.organization_data(conn)
    assert result=={'organizations':1,'root_records_assigned':{'sites':1,'imports':1},'child_ownership_paths_valid':True,'tenant_isolation_enabled':False}


@pytest.mark.parametrize('sql',[
    'DELETE FROM public.organizations',
    "INSERT INTO public.organizations VALUES(2,1,'Extra')",
    "UPDATE public.organizations SET name='Wrong'",
    'UPDATE public.organizations SET owner_id=2',
    'UPDATE public.organizations SET id=2',
    'UPDATE public.sites SET organization_id=2',
    'UPDATE public.imports SET organization_id=NULL',
    'UPDATE public.monitors SET site_id=999',
    'DELETE FROM public.owners',
])
def test_invalid_ownership_refused(conn,sql):
    conn.exec_driver_sql(sql)
    with pytest.raises(org.OrganizationError): org.organization_data(conn)


def test_data_check_is_read_only(conn):
    before=conn.connection.driver_connection.total_changes
    org.organization_data(conn)
    assert conn.connection.driver_connection.total_changes==before


def revision():
    return ScriptDirectory.from_config(migration_config(None)).get_revision(org.REVISION)


def test_revision_chain():
    assert revision().down_revision=='0001_workspace'


def test_postgres_ddl_compiles():
    buf=io.StringIO()
    ctx=MigrationContext.configure(dialect_name='postgresql',opts={'as_sql':True,'output_buffer':buf})
    with Operations.context(ctx): revision().module.upgrade()
    sql=buf.getvalue()
    assert 'CREATE TABLE public.organizations' in sql
    assert 'CHECK (id = 1)' in sql and 'CHECK (owner_id = 1)' in sql
    assert 'SELECT 1, id, workspace FROM public.owners' in sql
    for name in org.ROOTS:
        assert f'ALTER TABLE public.{name} ADD COLUMN organization_id INTEGER DEFAULT 1 NOT NULL' in sql
        assert f'fk_{name}_organization' in sql and f'ck_{name}_single_organization' in sql
        assert f'ix_{name}_organization_id' in sql
    assert 'GRANT SELECT ON TABLE public.organizations TO ghostlead_app' in sql
    assert 'DROP TABLE' not in sql and 'DELETE FROM' not in sql


def test_sqlite_ddl_refused():
    ctx=MigrationContext.configure(dialect_name='sqlite',opts={'as_sql':True,'output_buffer':io.StringIO()})
    with Operations.context(ctx),pytest.raises(RuntimeError,match='requires PostgreSQL'):
        revision().module.upgrade()


def test_downgrade_refused():
    with pytest.raises(RuntimeError,match='Destructive downgrade disabled'):
        revision().module.downgrade()


def test_wrong_inventory_refused_before_upgrade():
    c=MagicMock(); c.scalar.return_value=True
    with patch.object(org,'require_identity'),patch.object(org,'inspect') as i,patch.object(org.command,'upgrade') as upgrade:
        i.return_value.get_table_names.return_value=['unknown']
        with pytest.raises(org.OrganizationError,match='Unexpected public tables'):
            org.upgrade_connection(c)
        upgrade.assert_not_called()


def test_existing_revision_not_reapplied():
    c=MagicMock(); c.scalar.return_value=True
    c.execute.return_value.scalars.return_value.all.return_value=[org.REVISION]
    with patch.object(org,'require_identity'),patch.object(org,'inspect') as i,patch.object(org,'validate_organization',return_value={'organizations':1}),patch.object(org.command,'upgrade') as upgrade:
        i.return_value.get_table_names.return_value=list(org.TARGET_TABLES)
        assert org.upgrade_connection(c)['action']=='already_current'
        upgrade.assert_not_called()


@pytest.mark.parametrize('action,rollback',[('rehearse',True),('apply',False)])
def test_run_transaction_control(action,rollback,tmp_path,monkeypatch):
    from app import launch_postgres as lp
    monkeypatch.delenv('GHOSTLEAD_DATABASE_URL',raising=False)
    monkeypatch.setattr(lp,'DATA',tmp_path)
    (tmp_path/'postgresql-active').write_text('postgresql\n')
    e=MagicMock(); c=e.connect.return_value.__enter__.return_value
    tx=c.begin.return_value.__enter__.return_value
    with patch.object(org,'postgres_engine',return_value=e),patch.object(org,'upgrade_connection',return_value={'action':'test'}) as upgrade:
        assert org.run(action,'not-a-real-password')=={'action':'test'}
        upgrade.assert_called_once_with(c,apply=not rollback)
    assert tx.rollback.called is rollback
    e.dispose.assert_called_once()
