"""Explicit local schema provisioning. Never imports app.main or writes SQLite."""
import argparse
import getpass
import json
import sys
import warnings
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from .database import postgres_engine

REVISION = '0001_workspace'
TABLES = ('owners','sessions','sites','monitors','runs','lead_events','imports','journey_layouts','domain_proofs','dns_snapshots','safety_audits')
SEQUENCE_TABLES = ('owners','sites','monitors','runs','lead_events','imports','dns_snapshots','safety_audits')
VERSION_TABLE = 'alembic_version'


def migration_config(conn):
    cfg = Config()
    cfg.set_main_option('script_location', str(Path(__file__).resolve().parent.parent / 'migrations').replace('%','%%'))
    cfg.attributes['connection'] = conn
    return cfg


def require_identity(conn, role):
    row = conn.execute(text('''SELECT current_database() AS db, current_user AS role,
        pg_get_userbyid(d.datdba) AS owner, r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls AS privileged,
        has_schema_privilege(current_user,'public','USAGE') AS usage,
        has_schema_privilege(current_user,'public','CREATE') AS can_create
        FROM pg_database d, pg_roles r WHERE d.datname=current_database() AND r.rolname=current_user''')).mappings().one()
    if (row['db'] != 'ghostlead' or row['role'] != role or row['owner'] != 'ghostlead_migrator'
        or row['privileged'] or not row['usage'] or row['can_create'] != (role == 'ghostlead_migrator')):
        raise ValueError('Unexpected database identity or role privileges.')


def tables(conn):
    return set(inspect(conn).get_table_names(schema='public'))


def schema_is_current(conn):
    if tables(conn) != set(TABLES) | {VERSION_TABLE}:
        return False
    # The runtime account intentionally cannot read the version table.
    return conn.execute(text('SELECT version_num FROM public.alembic_version')).scalars().all() == [REVISION]


def permissions_ok(conn):
    for name in TABLES:
        for privilege in ('SELECT','INSERT','UPDATE','DELETE'):
            if not conn.scalar(text('SELECT has_table_privilege(:role,:table,:privilege)'),dict(role='ghostlead_app',table='public.'+name,privilege=privilege)):
                return False
        for privilege in ('TRUNCATE','REFERENCES','TRIGGER'):
            if conn.scalar(text('SELECT has_table_privilege(:role,:table,:privilege)'),dict(role='ghostlead_app',table='public.'+name,privilege=privilege)):
                return False
    for privilege in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'):
        if conn.scalar(text("SELECT has_table_privilege('ghostlead_app','public.alembic_version',:p)"),dict(p=privilege)):
            return False
    for name in SEQUENCE_TABLES:
        seq = conn.scalar(text("SELECT pg_get_serial_sequence(:table,'id')"),dict(table='public.'+name))
        if not seq or not conn.scalar(text("SELECT has_sequence_privilege('ghostlead_app',:seq,'USAGE')"),dict(seq=seq)):
            return False
        if conn.scalar(text("SELECT has_sequence_privilege('ghostlead_app',:seq,'UPDATE')"),dict(seq=seq)):
            return False
    return True


def provision(password):
    engine = postgres_engine('ghostlead_migrator', password)
    try:
        with engine.begin() as conn:
            require_identity(conn,'ghostlead_migrator')
            conn.execute(text('SET LOCAL search_path TO public, pg_catalog'))
            # Fail rather than wait if another migration holds the lock.
            if not conn.scalar(text('SELECT pg_try_advisory_xact_lock(40901301)')):
                raise ValueError('Another migration is running.')
            existing = tables(conn)
            if not existing:
                command.upgrade(migration_config(conn), REVISION)
                for name in TABLES:
                    conn.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{name} TO ghostlead_app'))
                for name in SEQUENCE_TABLES:
                    # PostgreSQL SERIAL sequence names are fixed by the migration.
                    conn.execute(text(f'GRANT USAGE, SELECT ON SEQUENCE public.{name}_id_seq TO ghostlead_app'))
                action='created'
            elif schema_is_current(conn):
                action='already_current'
            else:
                raise ValueError('Unexpected existing schema. No migration attempted.')
            if not schema_is_current(conn) or not permissions_ok(conn):
                raise ValueError('Schema or privileges do not match expected state; transaction rolled back.')
            result=dict(revision=REVISION,application_tables=len(TABLES),action=action,permissions_verified=True)
        return result
    finally:
        engine.dispose()


def verify_app(password):
    engine = postgres_engine('ghostlead_app',password)
    try:
        with engine.connect() as conn:
            with conn.begin():
                conn.execute(text('SET TRANSACTION READ ONLY'))
                require_identity(conn,'ghostlead_app')
                if tables(conn) != set(TABLES) | {VERSION_TABLE} or not permissions_ok(conn):
                    raise ValueError('Schema or permission mismatch.')
                # Actual read operations against each application table, never expose records.
                for name in TABLES:
                    conn.execute(text(f'SELECT 1 FROM public.{name} LIMIT 0'))
                return dict(application_tables=len(TABLES),read_only=True,permissions_verified=True,ready=True)
    finally:
        engine.dispose()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('upgrade','verify-app'))
    args=parser.parse_args()
    role='ghostlead_migrator' if args.action=='upgrade' else 'ghostlead_app'
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            password=getpass.getpass(f'Password for {role}: ')
        result=provision(password) if args.action=='upgrade' else verify_app(password)
    except (Exception,KeyboardInterrupt):
        print('Migration check failed. No credentials displayed. Verify role, database state and dependencies; do not reset or drop tables.',file=sys.stderr)
        return 1
    print(json.dumps(result,indent=2))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
