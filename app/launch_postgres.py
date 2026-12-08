"""Explicit local PostgreSQL activation and launcher. No passwords on command lines."""
import argparse
from contextlib import closing
import getpass
import importlib
import json
import os
from pathlib import Path
import sys
import warnings
from sqlalchemy import MetaData, Table, create_engine, inspect, select, text
from .database import postgres_url
from .migrate_postgres import TABLES, VERSION_TABLE, require_identity, permissions_ok
from .transfer_sqlite import read_snapshot, ro_connect
from .runtime_database import marker_active, activate_marker, select_postgres

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
SOURCE = DATA / 'ghostlead.db'


class CutoverError(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise CutoverError(message)


def runtime_pg(password):
    return create_engine(postgres_url('ghostlead_app', password), hide_parameters=True,
                         pool_pre_ping=True, echo=False,
                         connect_args={'connect_timeout': 5, 'options': '-c statement_timeout=60000 -c lock_timeout=5000 -c search_path=public,pg_catalog'})


def validate_connection(conn, require_organization=False):
    require_identity(conn, 'ghostlead_app')
    from .organization_schema import BASE_TABLES, TARGET_TABLES, validate_organization
    existing = set(inspect(conn).get_table_names(schema='public'))
    require(existing in (BASE_TABLES, TARGET_TABLES), 'Unexpected PostgreSQL table inventory.')
    require(not require_organization or existing == TARGET_TABLES, 'Apply and verify organization schema before serving.')
    if existing == TARGET_TABLES:
        validate_organization(conn)
    else:
        require(permissions_ok(conn), 'PostgreSQL permissions mismatch.')
    require(conn.scalar(text('SELECT count(*) FROM public.owners WHERE id=1')) == 1,
            'Existing owner missing. Refusing to start an empty workspace.')
    require(conn.scalar(text('SELECT count(*) FROM public.owners')) == 1, 'Unexpected owner inventory.')


def compare_rows(left, right, table):
    keys = [c.name for c in table.primary_key.columns]
    require(bool(keys), 'Missing primary key.')
    def order(row): return tuple(row[k] for k in keys)
    return sorted(left, key=order) == sorted(right, key=order)


def verify_transfer(conn, snapshot, source):
    """Compare fresh original and snapshot, then PostgreSQL (excluding sessions)."""
    metadata = MetaData()
    target = {n: Table(n, metadata, schema='public', autoload_with=conn) for n in TABLES}
    with closing(ro_connect(source)) as original, closing(ro_connect(snapshot)) as copy:
        original.execute('BEGIN'); copy.execute('BEGIN')
        live_rows = read_snapshot(original, target)
        snapshot_rows = read_snapshot(copy, target)
        counts = {}
        for name in TABLES:
            table = target[name]
            require(compare_rows(live_rows[name], snapshot_rows[name], table), 'SQLite changed after snapshot. Do not activate; reconcile the frozen source first.')
            expected = [] if name == 'sessions' else snapshot_rows[name]
            actual = [dict(row) for row in conn.execute(select(table)).mappings()]
            require(compare_rows(expected, actual, table), 'PostgreSQL does not match the frozen snapshot. No activation performed.')
            counts[name] = len(expected)
    return counts


def read_only_check(engine, snapshot=None, require_organization=False):
    with engine.connect() as conn:
        with conn.begin():
            conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
            validate_connection(conn, require_organization=require_organization)
            if snapshot is not None:
                return verify_transfer(conn, snapshot, SOURCE)
    return None


def activate(engine, snapshot):
    require(not marker_active(DATA), 'Already activated. Use serve, not activate.')
    snapshot = Path(snapshot).resolve(strict=True)
    require(not snapshot.is_relative_to(ROOT), 'Use a private snapshot outside the repository.')
    require(SOURCE.is_file(), 'Default SQLite source missing.')
    counts = read_only_check(engine, snapshot)
    activate_marker(DATA)
    return {'activated': True, 'database': 'ghostlead', 'row_parity': True,
            'copied_rows': counts, 'sqlite_preserved': True}


def serve(engine):
    require('app.main' not in sys.modules, 'Start in a fresh Python process.')
    require(marker_active(DATA), 'Run activate after the successful final transfer.')
    read_only_check(engine, require_organization=True)
    select_postgres(engine, DATA)
    main = importlib.import_module('app.main')
    require(main.engine is engine, 'Runtime engine mismatch.')
    import uvicorn
    uvicorn.run(main.app, host='127.0.0.1', port=8000, log_level='info')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    a = sub.add_parser('activate'); a.add_argument('--snapshot', required=True, type=Path)
    sub.add_parser('serve')
    args = p.parse_args()
    engine = None
    try:
        require('GHOSTLEAD_DATABASE_URL' not in os.environ, 'Custom database URL is set. Resolve it privately before using this default-source cutover.')
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass('Password for ghostlead_app: ')
        engine = runtime_pg(password)
        del password
        if args.action == 'activate':
            print(json.dumps(activate(engine, args.snapshot), indent=2))
        else:
            serve(engine)
    except CutoverError as exc:
        print(str(exc), file=sys.stderr); return 1
    except (Exception, KeyboardInterrupt):
        print('Cutover or startup failed. Credentials and data not displayed. Do not reset databases or remove the activation marker automatically.', file=sys.stderr); return 1
    finally:
        if engine is not None: engine.dispose()
    return 0

if __name__ == '__main__': raise SystemExit(main())
