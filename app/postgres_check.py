"""Read-only local PostgreSQL readiness check. Does not import app.main."""
import argparse
import getpass
import json
import sys
import warnings
from sqlalchemy import text
from .database import postgres_engine

ROLE_QUERY = """
SELECT current_database() AS database, current_user AS role,
       current_setting('server_version') AS server_version,
       current_setting('server_encoding') AS encoding,
       current_setting('transaction_read_only') AS read_only,
       has_schema_privilege(current_user, 'public', 'USAGE') AS schema_usage,
       has_schema_privilege(current_user, 'public', 'CREATE') AS schema_create,
       r.rolsuper AS superuser, r.rolcreatedb AS createdb,
       r.rolcreaterole AS createrole, r.rolreplication AS replication,
       r.rolbypassrls AS bypassrls,
       pg_get_userbyid(d.datdba) AS database_owner,
       (SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname='public') AS public_tables
FROM pg_catalog.pg_roles r, pg_catalog.pg_database d
WHERE r.rolname=current_user AND d.datname=current_database()
"""


def ready(result, role):
    return (result['database'] == 'ghostlead' and result['role'] == role
            and result['encoding'] == 'UTF8' and result['read_only'] == 'on'
            and result['database_owner'] == 'ghostlead_migrator'
            and result['schema_usage'] is True
            and result['schema_create'] is (role == 'ghostlead_migrator')
            and not any(result[k] for k in ('superuser', 'createdb', 'createrole', 'replication', 'bypassrls'))
            and result['public_tables'] == 0)


def check(role, password):
    engine = postgres_engine(role, password)
    try:
        with engine.connect() as conn:
            with conn.begin():
                conn.execute(text('SET TRANSACTION READ ONLY'))
                result = dict(conn.execute(text(ROLE_QUERY)).mappings().one())
        return {**result, 'ready': ready(result, role), 'scope': 'stage_4.1.2_readiness_only'}
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--role', choices=('ghostlead_app', 'ghostlead_migrator'), default='ghostlead_app')
    args = parser.parse_args()
    try:
        # Refuse to fall back to visible password input on an unsuitable terminal.
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass(f'Password for {args.role}: ')
        result = check(args.role, password)
    except (Exception, KeyboardInterrupt):
        # Do not display connection exceptions, DSNs, or credentials.
        print('Readiness check failed. Verify the service, role, password and Psycopg installation; use an interactive terminal.', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result['ready'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
