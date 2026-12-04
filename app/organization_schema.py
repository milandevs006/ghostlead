"""Guarded additive organization migration and counts-only verification."""
import argparse
import getpass
import json
import os
import sys
import warnings
from sqlalchemy import inspect, text
from alembic import command
from .database import postgres_engine
from .migrate_postgres import (TABLES, VERSION_TABLE, REVISION as BASE_REVISION,
                               migration_config, require_identity, permissions_ok)
from .tenant_inventory import inventory

REVISION = '0002_organization'
BASE_TABLES = set(TABLES) | {VERSION_TABLE}
TARGET_TABLES = BASE_TABLES | {'organizations'}
ROOTS = ('sites', 'imports')


class OrganizationError(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise OrganizationError(message)


def organization_data(conn):
    """Validate singleton identity and root backfill without returning private values."""
    require(conn.scalar(text('SELECT count(*) FROM public.organizations')) == 1,
            'Expected exactly one organization.')
    require(conn.scalar(text('''SELECT count(*) FROM public.organizations o
        JOIN public.owners u ON u.id=o.owner_id
        WHERE o.id=1 AND o.owner_id=1 AND o.name=u.workspace''')) == 1,
        'Organization does not match the existing owner workspace.')
    report = inventory(conn)
    require(report['ready_for_schema_design'], 'Existing ownership paths are invalid.')
    counts = {}
    for name in ROOTS:
        require(conn.scalar(text(f'SELECT count(*) FROM public.{name} WHERE organization_id IS NULL OR organization_id <> 1')) == 0,
                'Invalid organization assignment.')
        counts[name] = report['table_counts'][name]
    return {'organizations': 1, 'root_records_assigned': counts,
            'child_ownership_paths_valid': True, 'tenant_isolation_enabled': False}


def validate_organization(conn):
    """Check upgraded inventory, selected constraints, grants, and existing ownership."""
    inspector = inspect(conn)
    require(set(inspector.get_table_names(schema='public')) == TARGET_TABLES, 'Unexpected organization schema inventory.')
    require(permissions_ok(conn), 'Existing application privileges mismatch.')
    columns = {c['name']: c for c in inspector.get_columns('organizations', schema='public')}
    require(set(columns) == {'id','owner_id','name'} and all(not c['nullable'] for c in columns.values()), 'Organization columns mismatch.')
    require(inspector.get_pk_constraint('organizations', schema='public')['constrained_columns'] == ['id'], 'Organization primary key mismatch.')
    require({'ck_organizations_singleton','ck_organizations_legacy_owner'} <= {c['name'] for c in inspector.get_check_constraints('organizations', schema='public')}, 'Organization singleton constraints missing.')
    require(any(f['name']=='fk_organizations_owner' and f['constrained_columns']==['owner_id'] and f['referred_table']=='owners' and f['referred_columns']==['id'] for f in inspector.get_foreign_keys('organizations', schema='public')), 'Organization owner foreign key missing.')
    for name in ROOTS:
        cols = {c['name']: c for c in inspector.get_columns(name, schema='public')}
        col = cols.get('organization_id')
        require(col is not None and not col['nullable'] and str(col['default']) == '1', 'Organization root default or nullability mismatch.')
        require(any(f['name']==f'fk_{name}_organization' and f['constrained_columns']==['organization_id'] and f['referred_table']=='organizations' and f['referred_columns']==['id'] for f in inspector.get_foreign_keys(name, schema='public')), 'Organization foreign key missing.')
        require(f'ck_{name}_single_organization' in {c['name'] for c in inspector.get_check_constraints(name, schema='public')}, 'Singleton root constraint missing.')
        require(any(i['name']==f'ix_{name}_organization_id' and i['column_names']==['organization_id'] for i in inspector.get_indexes(name, schema='public')), 'Organization index missing.')
    for privilege in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'):
        granted = conn.scalar(text("SELECT has_table_privilege('ghostlead_app','public.organizations',:p)"), {'p': privilege})
        require(granted == (privilege == 'SELECT'), 'Organization table privileges mismatch.')
    return organization_data(conn)


def upgrade_connection(conn, apply=False):
    """Caller owns transaction. Lock and validate before migration; no data deletion."""
    require_identity(conn, 'ghostlead_migrator')
    conn.execute(text('SET LOCAL search_path TO public, pg_catalog'))
    conn.execute(text("SET LOCAL lock_timeout = '5s'"))
    conn.execute(text("SET LOCAL statement_timeout = '60s'"))
    require(conn.scalar(text('SELECT pg_try_advisory_xact_lock(40901301)')), 'Another migration is running.')
    existing = set(inspect(conn).get_table_names(schema='public'))
    require(existing in (BASE_TABLES, TARGET_TABLES), 'Unexpected public tables; no upgrade attempted.')
    names = ', '.join('public.'+n for n in sorted(existing))
    conn.execute(text(f'LOCK TABLE {names} IN ACCESS EXCLUSIVE MODE'))
    require(set(inspect(conn).get_table_names(schema='public')) == existing, 'Schema inventory changed during preparation.')
    revisions = conn.execute(text('SELECT version_num FROM public.alembic_version')).scalars().all()
    if existing == TARGET_TABLES:
        require(revisions == [REVISION], 'Unexpected upgraded revision.')
        return {'action': 'already_current', 'revision': REVISION, **validate_organization(conn)}
    require(revisions == [BASE_REVISION], 'Expected baseline revision 0001_workspace.')
    require(permissions_ok(conn), 'Existing application privileges mismatch.')
    before = inventory(conn)
    require(before['ready_for_schema_design'], 'Existing ownership preflight failed.')
    command.upgrade(migration_config(conn), REVISION)
    require(conn.execute(text('SELECT version_num FROM public.alembic_version')).scalars().all() == [REVISION], 'New revision not recorded.')
    result = validate_organization(conn)
    require(inventory(conn)['table_counts'] == before['table_counts'], 'Existing record counts changed.')
    return {'action': 'committed' if apply else 'dry_run_rolled_back', 'revision': REVISION,
            'existing_record_counts_preserved': True, **result}


def run(action, password):
    from .launch_postgres import DATA
    from .runtime_database import marker_active
    require('GHOSTLEAD_DATABASE_URL' not in os.environ and marker_active(DATA), 'Require the activated default PostgreSQL workspace.')
    role = 'ghostlead_app' if action == 'verify-app' else 'ghostlead_migrator'
    engine = postgres_engine(role, password)
    try:
        with engine.connect() as conn:
            with conn.begin() as tx:
                if action == 'verify-app':
                    conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
                    require_identity(conn, role)
                    return {'action':'verified', 'database':'ghostlead', 'ready':True, **validate_organization(conn)}
                result = upgrade_connection(conn, apply=action=='apply')
                if action == 'rehearse':
                    tx.rollback()
                return result
    finally:
        engine.dispose()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('rehearse','apply','verify-app'))
    p.add_argument('--confirm-backup', action='store_true', help='Confirm a private verified PostgreSQL backup and stopped writers.')
    args = p.parse_args()
    if args.action == 'apply' and not args.confirm_backup:
        p.error('Apply requires --confirm-backup. Follow STAGE-4.2.2.md first.')
    role = 'ghostlead_app' if args.action == 'verify-app' else 'ghostlead_migrator'
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass(f'Password for {role}: ')
        result = run(args.action, password)
    except OrganizationError as exc:
        print(str(exc), file=sys.stderr); return 1
    except (Exception, KeyboardInterrupt):
        print('Organization check failed. No credentials or records displayed. Keep writers stopped; inspect PostgreSQL before retrying.', file=sys.stderr); return 1
    print(json.dumps(result, indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
