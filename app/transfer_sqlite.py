"""Stage 4.1.4: local snapshot and transactional PostgreSQL data transfer."""
import argparse
import getpass
import json
import os
import sqlite3
import sys
import time
import warnings
from contextlib import closing
from pathlib import Path

from sqlalchemy import MetaData, Table, Integer, String, inspect, select, text
from .database import postgres_engine
from .migrate_postgres import TABLES, SEQUENCE_TABLES, VERSION_TABLE, require_identity, schema_is_current, permissions_ok

ROOT = Path(__file__).resolve().parents[1]
MAX_ROWS = 100_000
MAX_BYTES = 128 * 1024 * 1024
MAX_INT = 2**31 - 1


class TransferError(ValueError):
    """Safe operational messages only; never include row contents or paths."""


def ro_connect(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise TransferError('Source must be an existing SQLite file.')
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)


def integrity(conn):
    if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise TransferError('SQLite integrity check failed.')
    if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise TransferError('SQLite foreign key check failed.')


def source_tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND substr(name,1,7) != 'sqlite_'")}


def create_snapshot(source, destination):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if destination == source or destination.is_relative_to(ROOT):
        raise TransferError('Choose a new backup file outside the repository.')
    if not destination.parent.is_dir():
        raise TransferError('Backup directory must already exist.')
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    try:
        deadline = time.monotonic() + 120
        def progress(*_):
            if time.monotonic() > deadline:
                raise TransferError('SQLite backup exceeded time limit; stop writers and retry.')
        with closing(ro_connect(source)) as src, closing(sqlite3.connect(destination)) as dst:
            src.backup(dst, pages=256, progress=progress, sleep=.05)
            integrity(dst)
            if source_tables(dst) != set(TABLES):
                raise TransferError('Snapshot does not contain the expected workspace tables.')
        return {'snapshot_created': True, 'application_tables': len(TABLES)}
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def checked_value(value, col):
    if value is None:
        if not col.nullable:
            raise TransferError('Unexpected NULL in source data.')
    elif isinstance(col.type, Integer):
        if type(value) is not int or not -2**31 <= value <= MAX_INT:
            raise TransferError('Source integer exceeds PostgreSQL INTEGER range or has wrong type.')
    elif isinstance(col.type, String):
        if not isinstance(value, str) or '\x00' in value:
            raise TransferError('Source contains an invalid PostgreSQL text value.')
        if col.type.length is not None and len(value) > col.type.length:
            raise TransferError('Source text exceeds target column length.')
    else:
        raise TransferError('Unexpected target column type.')
    return value


def read_snapshot(src, target_tables):
    """Bounded, typed snapshot read. All source values remain in memory only."""
    integrity(src)
    if source_tables(src) != set(TABLES):
        raise TransferError('Unexpected SQLite table inventory.')
    records = {}
    n = size = 0
    for name in TABLES:
        target = target_tables[name]
        cols = [c.name for c in target.columns]
        actual = src.execute(f'PRAGMA table_info("{name}")').fetchall()
        if {x[1] for x in actual} != set(cols):
            raise TransferError('Source and target column inventory differs.')
        quoted = ', '.join('"' + c.replace('"', '""') + '"' for c in cols)
        rows = []
        for values in src.execute(f'SELECT {quoted} FROM "{name}"'):
            n += 1
            size += sum(len(v.encode('utf-8')) if isinstance(v, str) else 8 for v in values)
            if n > MAX_ROWS or size > MAX_BYTES:
                raise TransferError('Snapshot exceeds this local migration tool\'s safety limits.')
            row = {c.name: checked_value(v, c) for c, v in zip(target.columns, values)}
            if name in SEQUENCE_TABLES and not 1 <= row['id'] < MAX_INT:
                raise TransferError('Source ID is outside supported positive sequence range.')
            rows.append(row)
        records[name] = rows
    if any(r['id'] != 1 for r in records['owners']) or len(records['owners']) > 1:
        raise TransferError('Unexpected single-owner identity.')
    return records


def copy_and_compare(conn, target_tables, records):
    """No deletes or upserts. Caller controls commit/rollback."""
    for name in TABLES:
        if conn.execute(select(target_tables[name]).limit(1)).first() is not None:
            raise TransferError('Target is not empty; no overwrite or duplicate import allowed.')
    counts = {}
    for name in TABLES:
        table = target_tables[name]
        # Active sessions deliberately expire at cutover; password hashes are preserved.
        rows = [] if name == 'sessions' else records[name]
        for i in range(0, len(rows), 500):
            conn.execute(table.insert(), rows[i:i+500])
    # Compare after every insert, so later inserts cannot silently alter earlier rows.
    for name in TABLES:
        table = target_tables[name]
        rows = [] if name == 'sessions' else records[name]
        pk = [c.name for c in table.primary_key.columns]
        if not pk:
            raise TransferError('Target primary key missing.')
        key = lambda row: tuple(row[k] for k in pk)
        actual = [dict(r) for r in conn.execute(select(table)).mappings()]
        if sorted(actual, key=key) != sorted(rows, key=key):
            raise TransferError('Full row comparison failed; transaction rolled back.')
        counts[name] = len(rows)
    return counts


def transfer(snapshot, password, commit=False):
    snapshot = Path(snapshot).resolve(strict=True)
    if snapshot.is_relative_to(ROOT):
        raise TransferError('Use a verified snapshot outside the repository, not the live SQLite file.')
    engine = postgres_engine('ghostlead_migrator', password)
    try:
        with closing(ro_connect(snapshot)) as src, engine.connect() as conn:
            src.execute('BEGIN')
            with conn.begin() as tx:
                require_identity(conn, 'ghostlead_migrator')
                conn.execute(text('SET LOCAL search_path TO public, pg_catalog'))
                conn.execute(text("SET LOCAL lock_timeout = '5s'"))
                conn.execute(text("SET LOCAL statement_timeout = '60s'"))
                if not conn.scalar(text('SELECT pg_try_advisory_xact_lock(40901301)')):
                    raise TransferError('Another migration is running.')
                if not schema_is_current(conn) or not permissions_ok(conn):
                    raise TransferError('PostgreSQL schema revision or privileges are unexpected.')
                # Prevent competing writers during verification and copy. All names fixed by revision.
                names = ', '.join('public.' + n for n in (*TABLES, VERSION_TABLE))
                conn.execute(text(f'LOCK TABLE {names} IN SHARE ROW EXCLUSIVE MODE'))
                if not schema_is_current(conn):
                    raise TransferError('Target schema changed during preparation.')
                metadata = MetaData()
                target = {name: Table(name, metadata, schema='public', autoload_with=conn) for name in TABLES}
                records = read_snapshot(src, target)
                counts = copy_and_compare(conn, target, records)
                for name in SEQUENCE_TABLES:
                    expected = 'public.' + name + '_id_seq'
                    actual = conn.scalar(text("SELECT pg_get_serial_sequence(:t,'id')"), {'t':'public.'+name})
                    if actual != expected:
                        raise TransferError('Unexpected target sequence.')
                    next_id = max((r['id'] for r in records[name]), default=0) + 1
                    # RESTART is transactional in PostgreSQL, unlike setval().
                    conn.execute(text(f'ALTER SEQUENCE {expected} RESTART WITH {next_id}'))
                    seq = conn.execute(text(f'SELECT last_value, is_called FROM {expected}')).one()
                    if tuple(seq) != (next_id, False):
                        raise TransferError('Sequence verification failed.')
                result = {'action': 'committed' if commit else 'dry_run_rolled_back',
                          'row_parity': True, 'sequences_verified': True,
                          'copied_rows': counts, 'sessions_excluded': len(records['sessions']),
                          'total_copied': sum(counts.values())}
                if not commit:
                    tx.rollback()
            return result
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    snap = subs.add_parser('snapshot')
    snap.add_argument('--source', required=True, type=Path)
    snap.add_argument('--backup', required=True, type=Path)
    move = subs.add_parser('transfer')
    move.add_argument('--snapshot', required=True, type=Path)
    move.add_argument('--commit', action='store_true', help='Persist data; requires empty target and a frozen source.')
    args = parser.parse_args()
    try:
        if args.action == 'snapshot':
            result = create_snapshot(args.source, args.backup)
        else:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('Password for ghostlead_migrator: ')
            result = transfer(args.snapshot, password, args.commit)
    except TransferError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt):
        print('Snapshot or transfer failed. No row contents or credentials displayed. Inspect local configuration; do not delete either database.', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
