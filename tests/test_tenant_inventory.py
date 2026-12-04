import pytest
from sqlalchemy import create_engine, text
from app.tenant_inventory import inventory, TABLES, PATHS


@pytest.fixture
def conn():
    engine = create_engine('sqlite://')
    with engine.connect() as c:
        c.exec_driver_sql("ATTACH DATABASE ':memory:' AS public")
        for name in TABLES:
            fields = 'id INTEGER PRIMARY KEY'
            if name in PATHS:
                fields += ', monitor_id INTEGER' if name == 'runs' else ', site_id INTEGER'
            c.exec_driver_sql(f'CREATE TABLE public.{name} ({fields})')
        c.exec_driver_sql('INSERT INTO public.owners VALUES (1)')
        c.exec_driver_sql('INSERT INTO public.sites VALUES (11)')
        c.exec_driver_sql('INSERT INTO public.imports VALUES (1)')
        for name in PATHS:
            c.exec_driver_sql(f'INSERT INTO public.{name} VALUES (1, {1 if name == "runs" else 11})')
        yield c
    engine.dispose()


def test_complete_inventory(conn):
    result = inventory(conn)
    assert len(result['table_counts']) == 11
    assert result['ready_for_schema_design']
    assert not result['tenant_isolation_enabled']
    assert all(v == 0 for v in result['unresolved_ownership_paths'].values())
    assert result['table_counts']['imports'] == 1


@pytest.mark.parametrize('table', list(PATHS))
def test_orphans_refused(conn, table):
    conn.exec_driver_sql(f'INSERT INTO public.{table} VALUES (2, 999)')
    result = inventory(conn)
    assert result['unresolved_ownership_paths'][table] == 1
    assert not result['ready_for_schema_design']


def test_run_with_orphaned_parent(conn):
    conn.exec_driver_sql('UPDATE public.monitors SET site_id=999')
    result = inventory(conn)
    assert result['unresolved_ownership_paths']['runs'] == 1
    assert result['unresolved_ownership_paths']['monitors'] == 1


def test_wrong_owner(conn):
    conn.exec_driver_sql('UPDATE public.owners SET id=2')
    assert not inventory(conn)['ready_for_schema_design']


def test_multiple_owners(conn):
    conn.exec_driver_sql('INSERT INTO public.owners VALUES (2)')
    assert not inventory(conn)['ready_for_schema_design']


def test_inventory_read_only(conn):
    before = conn.connection.driver_connection.total_changes
    inventory(conn)
    assert conn.connection.driver_connection.total_changes == before
