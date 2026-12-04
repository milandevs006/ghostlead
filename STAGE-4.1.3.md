# Stage 4.1.3 — Explicit Alembic migrations

Development version: v0.4.0-alpha.2. Stable baseline remains v0.3.1.

## Scope and safeguards

The initial immutable revision `0001_workspace` reproduces the eleven existing workspace table declarations, primary keys, unique constraints, foreign keys and two indexes. Python-side defaults remain in the application models. The local runner prompts without echo, connects only to the dedicated `ghostlead` database at 127.0.0.1, checks identity/role flags and uses a PostgreSQL transaction plus an advisory lock. Unexpected public tables or revision cause refusal. The migration role owns the objects; the runtime role receives explicit SELECT/INSERT/UPDATE/DELETE privileges on the eleven application tables and USAGE/SELECT on eight ID sequences, not access to the version table. The runner checks selected effective privileges; it is not a comprehensive privilege or schema-drift auditor. Repeat runs check expected table names, revision and grants; they do not repair arbitrary drift. The version table is not readable by the app account. Destructive downgrade is disabled. No connection URL or password is printed or written by these tools.

Existing SQLite startup and database configuration remain unchanged. PostgreSQL application startup remains blocked; the lab database remains independent. No SQLite rows are copied. Existing integer timestamp fields and string URL uniqueness are intentionally preserved at this stage; PostgreSQL-specific range/index compatibility and application concurrency are future acceptance checks. Do not migrate real records or start the application against PostgreSQL yet.

## Windows acceptance

Stop running GhostLead services and confirm your SQLite backup. Keep the existing database URL unchanged. From a clean `develop`, apply the ZIP from a temporary directory, then:

```powershell
python -m pip install -r requirements-migrations.txt
python -m pip check
python -m pytest tests/test_schema_migrations.py -q
python -m pytest -q
python -m app.migrate_postgres upgrade
python -m app.migrate_postgres verify-app
python -m app.migrate_postgres upgrade
```

Stop on failures. Enter the migrator password for upgrade and app password for verify-app. First upgrade expects `revision: 0001_workspace`, `application_tables: 11`, `action: created`, `permissions_verified: true`. Verify-app expects `ready: true`; second upgrade expects `action: already_current`. The app check is read-only, so actual insert/update/delete and sequence behaviour will be tested later using an isolated test database. The old Stage 4.1.2 readiness command deliberately expects zero public tables and is no longer the acceptance command after provisioning.

Six focused tests passed in an isolated authoring fixture using the existing workspace model declarations from the earlier release archive and matching the currently reviewed model definitions. They test SQLite migration/model comparison, cascade/unique behaviour, repeatability, PostgreSQL DDL compilation, and blocked downgrade. Live PostgreSQL, grants, actual Windows repository test parity and full 190-test expected regression are not executed in the sandbox. The six migration tests skip if Alembic is not installed; install the migration requirements before acceptance.

## Git checkpoint

```powershell
git add app/main.py app/migrate_postgres.py migrations/env.py migrations/versions/0001_workspace.py requirements-migrations.txt tests/test_schema_migrations.py STAGE-4.1.3.md README.md docs/assets/v0.4-alpha.2/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(db): introduce guarded Alembic workspace schema migrations"
git push origin develop
git status
```

Never commit credentials, installers, SQLite files, dumps or production records. Keep `main` and v0.3.1 unchanged. No rollback using DROP or downgrade; preserve SQLite and inspect any failed transaction before recovery.
