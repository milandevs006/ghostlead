import sqlite3
from contextlib import closing
import pytest
pytest.importorskip('alembic')
import sqlalchemy as sa
from alembic import command
from app.migrate_postgres import TABLES, REVISION, migration_config
from app.transfer_sqlite import (create_snapshot, ro_connect, read_snapshot, copy_and_compare,
                                 checked_value, TransferError)


@pytest.fixture
def fixture(tmp_path):
    source = tmp_path / 'source.db'
    eng = sa.create_engine(f'sqlite:///{source}')
    with eng.begin() as c:
        command.upgrade(migration_config(c), REVISION)
        c.execute(sa.text('DROP TABLE alembic_version'))
        c.execute(sa.text("INSERT INTO owners VALUES (1,'test@example.invalid','isolated hash','isolated')"))
        c.execute(sa.text("INSERT INTO sessions VALUES ('isolated-token',123)"))
        c.execute(sa.text("INSERT INTO sites VALUES (17,'Test','https://example.invalid','test')"))
        c.execute(sa.text("INSERT INTO monitors VALUES (22,17,'Test','Other')"))
        c.execute(sa.text("INSERT INTO runs VALUES (39,22,'test','passed',NULL,'test')"))
    eng.dispose()
    backup = tmp_path / 'snapshot.db'
    create_snapshot(source, backup)
    target = sa.create_engine(f'sqlite:///{tmp_path / "target.db"}')
    with target.begin() as c:
        c.exec_driver_sql('PRAGMA foreign_keys=ON')
        command.upgrade(migration_config(c), REVISION)
    with target.connect() as c:
        metadata = sa.MetaData()
        tables = {name: sa.Table(name, metadata, autoload_with=c) for name in TABLES}
    yield source, backup, target, tables
    target.dispose()


def read(backup, tables):
    with closing(ro_connect(backup)) as src:
        return read_snapshot(src, tables)


def test_snapshot_and_full_row_parity(fixture):
    source, backup, target, tables = fixture
    original = source.read_bytes()
    data = read(backup, tables)
    with target.begin() as c:
        counts = copy_and_compare(c, tables, data)
        assert counts['owners'] == counts['sites'] == counts['runs'] == 1
        assert counts['sessions'] == 0
        assert c.execute(sa.select(tables['owners'].c.password_hash)).scalar_one() == 'isolated hash'
        assert c.execute(sa.select(tables['runs'].c.id)).scalar_one() == 39
        assert c.execute(sa.select(tables['monitors'].c.site_id)).scalar_one() == 17
    assert source.read_bytes() == original
    assert len(data['sessions']) == 1


def test_dry_transaction_rollback(fixture):
    _, backup, target, tables = fixture
    with target.connect() as c:
        tx = c.begin()
        copy_and_compare(c, tables, read(backup, tables))
        tx.rollback()
    with target.connect() as c:
        assert all(c.scalar(sa.select(sa.func.count()).select_from(t)) == 0 for t in tables.values())


def test_nonempty_destination_refused(fixture):
    _, backup, target, tables = fixture
    data = read(backup, tables)
    with target.begin() as c:
        copy_and_compare(c, tables, data)
    with target.begin() as c:
        with pytest.raises(TransferError, match='not empty'):
            copy_and_compare(c, tables, data)
        assert c.scalar(sa.select(sa.func.count()).select_from(tables['sites'])) == 1


def test_backup_never_overwrites(fixture):
    source, backup, _, _ = fixture
    content = backup.read_bytes()
    with pytest.raises(FileExistsError):
        create_snapshot(source, backup)
    assert backup.read_bytes() == content


def test_read_only_source(fixture):
    source, _, _, _ = fixture
    with closing(ro_connect(source)) as c:
        with pytest.raises(sqlite3.OperationalError):
            c.execute('DELETE FROM owners')


def test_reject_extra_table(fixture):
    _, backup, _, tables = fixture
    with closing(sqlite3.connect(backup)) as c:
        c.execute('CREATE TABLE unexpected (id INTEGER)')
    with pytest.raises(TransferError, match='inventory'):
        read(backup, tables)


def test_reject_orphan(fixture):
    _, backup, _, tables = fixture
    with closing(sqlite3.connect(backup)) as c:
        c.execute('UPDATE monitors SET site_id=999')
        c.commit()
    with pytest.raises(TransferError, match='foreign key'):
        read(backup, tables)


@pytest.mark.parametrize('value,column', [(2**31,sa.Column('x',sa.Integer())),('x',sa.Column('x',sa.Integer())),('abc',sa.Column('x',sa.String(2))),('a\x00b',sa.Column('x',sa.Text())),(None,sa.Column('x',sa.Text(),nullable=False))])
def test_invalid_value(value,column):
    with pytest.raises(TransferError):
        checked_value(value,column)


def test_reject_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_snapshot(tmp_path/'no.db',tmp_path/'backup.db')
    assert not (tmp_path/'backup.db').exists()


def test_failed_insert_rolls_back_all_prior_rows(fixture):
    _, backup, target, tables = fixture
    data = read(backup, tables)
    data['runs'].append(dict(data['runs'][0]))
    with pytest.raises(sa.exc.IntegrityError):
        with target.begin() as c:
            copy_and_compare(c, tables, data)
    with target.connect() as c:
        assert all(c.scalar(sa.select(sa.func.count()).select_from(t)) == 0 for t in tables.values())
