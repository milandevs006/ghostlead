import ast
import io
from pathlib import Path
import pytest
pytest.importorskip("alembic")
import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from app.migrate_postgres import migration_config, TABLES, REVISION


@pytest.fixture
def migrated(tmp_path):
    engine=sa.create_engine(f'sqlite:///{tmp_path / "migration-test.db"}')
    with engine.begin() as conn:
        conn.exec_driver_sql('PRAGMA foreign_keys=ON')
        command.upgrade(migration_config(conn), REVISION)
        yield conn
    engine.dispose()


def test_exact_tables_and_revision(migrated):
    assert set(sa.inspect(migrated).get_table_names()) == set(TABLES) | {'alembic_version'}
    assert migrated.scalar(sa.text('SELECT version_num FROM alembic_version')) == REVISION


def test_schema_matches_current_models(migrated):
    # Inspect model declarations without importing app.main or opening its real database.
    source=Path(__file__).resolve().parents[1]/'app/main.py'
    tree=ast.parse(source.read_text(encoding='utf-8'))
    classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and any(isinstance(b,ast.Name) and b.id in ('DeclarativeBase','Base') for b in n.bases)]
    namespace=dict(DeclarativeBase=DeclarativeBase,Mapped=Mapped,mapped_column=mapped_column,
                   String=sa.String,Integer=sa.Integer,Text=sa.Text,ForeignKey=sa.ForeignKey,UniqueConstraint=sa.UniqueConstraint)
    exec(compile(ast.Module(body=classes,type_ignores=[]),str(source),'exec'),namespace)
    assert set(namespace['Base'].metadata.tables) == set(TABLES)
    assert compare_metadata(MigrationContext.configure(migrated),namespace['Base'].metadata) == []


def test_upgrade_is_repeatable(migrated):
    command.upgrade(migration_config(migrated),REVISION)
    assert migrated.scalar(sa.text('SELECT count(*) FROM alembic_version'))==1


def test_cascade_and_constraints(migrated):
    migrated.execute(sa.text("INSERT INTO sites(id,name,url,created_at) VALUES(1,'isolated test','https://example.invalid','test')"))
    migrated.execute(sa.text("INSERT INTO monitors(id,site_id,name,kind) VALUES(1,1,'isolated','test')"))
    with pytest.raises(sa.exc.IntegrityError):
        migrated.execute(sa.text("INSERT INTO monitors(id,site_id,name,kind) VALUES(2,1,'isolated','test')"))
    migrated.execute(sa.text('DELETE FROM sites WHERE id=1'))
    assert migrated.scalar(sa.text('SELECT count(*) FROM monitors'))==0


def test_postgresql_ddl_compiles():
    buf=io.StringIO()
    ctx=MigrationContext.configure(dialect_name='postgresql',opts={'as_sql':True,'output_buffer':buf})
    cfg=migration_config(None)
    revision=ScriptDirectory.from_config(cfg).get_revision(REVISION)
    with Operations.context(ctx): revision.module.upgrade()
    sql=buf.getvalue()
    for name in TABLES: assert f'CREATE TABLE {name} (' in sql
    assert 'SERIAL' in sql and 'ON DELETE CASCADE' in sql
    assert 'CREATE INDEX ix_dns_snapshots_site_id' in sql
    assert 'CREATE INDEX ix_safety_audits_site_id' in sql


def test_downgrade_is_blocked():
    revision=ScriptDirectory.from_config(migration_config(None)).get_revision(REVISION)
    with pytest.raises(RuntimeError,match='Destructive downgrade disabled'):
        revision.module.downgrade()
