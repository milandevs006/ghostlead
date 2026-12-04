"""Read-only ownership inventory for the existing single-owner PostgreSQL workspace."""
import getpass
import json
import os
import sys
import warnings
from sqlalchemy import text

# Fixed SQL, never constructed from user input. Proposed ownership roots only;
# there are no actual tenant identifiers or access controls at this milestone.
ROOTS = ('sites', 'imports')
PATHS = {
    'monitors': 'LEFT JOIN public.sites s ON s.id = t.site_id',
    'runs': 'LEFT JOIN public.monitors m ON m.id = t.monitor_id LEFT JOIN public.sites s ON s.id = m.site_id',
    'lead_events': 'LEFT JOIN public.sites s ON s.id = t.site_id',
    'journey_layouts': 'LEFT JOIN public.sites s ON s.id = t.site_id',
    'domain_proofs': 'LEFT JOIN public.sites s ON s.id = t.site_id',
    'dns_snapshots': 'LEFT JOIN public.sites s ON s.id = t.site_id',
    'safety_audits': 'LEFT JOIN public.sites s ON s.id = t.site_id',
}
TABLES = ('owners', 'sessions', *ROOTS, *PATHS)


def inventory(conn):
    """Return counts only. Caller supplies a consistent read-only transaction."""
    counts = {name: conn.scalar(text(f'SELECT count(*) FROM public.{name}')) for name in TABLES}
    valid_owner = conn.scalar(text('SELECT count(*) FROM public.owners WHERE id = 1')) == 1 and counts['owners'] == 1
    orphans = {name: conn.scalar(text(f'SELECT count(*) FROM public.{name} t {join} WHERE s.id IS NULL'))
               for name, join in PATHS.items()}
    return {'database': 'ghostlead', 'scope': 'single_owner_preflight',
            'existing_owner_valid': valid_owner, 'table_counts': counts,
            'unresolved_ownership_paths': orphans,
            'ready_for_schema_design': valid_owner and not any(orphans.values()),
            'tenant_isolation_enabled': False}


def run(password):
    # Reuse the exact runtime identity and permission checks from cutover.
    from .launch_postgres import DATA, runtime_pg, validate_connection
    from .runtime_database import marker_active
    from .migrate_postgres import TABLES as baseline_tables
    if set(TABLES) != set(baseline_tables):
        raise RuntimeError('Ownership inventory differs from the reviewed schema.')
    if 'GHOSTLEAD_DATABASE_URL' in os.environ or not marker_active(DATA):
        raise RuntimeError('Require the activated default PostgreSQL workspace.')
    engine = runtime_pg(password)
    try:
        with engine.connect() as conn:
            with conn.begin():
                conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
                validate_connection(conn)
                return inventory(conn)
    finally:
        engine.dispose()


def main():
    try:
        if len(sys.argv) != 1:
            raise ValueError('No arguments accepted.')
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass('Password for ghostlead_app: ')
        result = run(password)
    except (Exception, KeyboardInterrupt):
        print('Tenant inventory failed. Verify activated workspace, PostgreSQL identity and permissions. No credentials or records displayed.', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result['ready_for_schema_design'] else 2

if __name__ == '__main__':
    raise SystemExit(main())
