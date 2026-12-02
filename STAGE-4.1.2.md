# Stage 4.1.2 — PostgreSQL connection boundary

Development milestone: v0.4.0-alpha.1. Baseline: v0.3.1, `bbe7911f7519379814b1068319d3c1b662fc0ccf`.

## Scope

- `app/database.py` extracts the existing SQLAlchemy SQLite engine configuration, preserving foreign keys, busy timeout and thread settings. `app/main.py` continues using `GHOSTLEAD_DATABASE_URL` or the existing `data/ghostlead.db` default. Existing SQLite table initialization is unchanged in this phase.
- `app/postgres_check.py` uses Psycopg 3 through SQLAlchemy to inspect the dedicated local GhostLead database. It prompts for a password without echo, uses fixed host/port/database and only the two dedicated roles, and performs its readiness query in a read-only transaction. Connection and statement timeouts are five seconds (not a total wall-clock bound). It prints a limited JSON summary, never a DSN or password.
- A PostgreSQL URL for the application itself is rejected before engine creation. This prevents the existing startup DDL from touching PostgreSQL. Alembic and actual data transfer are deferred.
- The readiness check verifies direct role flags, database ownership, public schema usage/create, UTF-8, and zero public tables. It does not certify all effective permissions, role memberships, other schemas, network security or production readiness.
- The optional `requirements-postgres.txt` adds only Psycopg 3. Existing Python requirements, frontend, UI design, SQLite schema and Lab evidence storage are unchanged. No new records or credentials are included.

## Local validation (PowerShell)

Stop the backend, frontend, lab and scheduler first. Check the actual database location if `GHOSTLEAD_DATABASE_URL` is set; do not print a URL containing credentials. Follow STAGE-3.10.md for the SQLite backup procedure. Do not delete the original.

```powershell
cd D:\ghostlead
python -m pip install -r requirements-postgres.txt
python -m pip check
python -m pytest tests/test_database_configuration.py -q
python -m app.postgres_check --role ghostlead_app
python -m app.postgres_check --role ghostlead_migrator
python -m pytest -q
```

Enter the appropriate role password at each prompt. Both checks should return `ready: true`, `read_only: on`, `public_tables: 0`. `schema_create` must be false for the app and true for the migrator. Stop on any failure. Expected test count: 184 (157 existing + 27 new); only the 27 focused tests have been executed for this patch. Full regression and live PostgreSQL acceptance are pending on Windows. The focused tests use temporary SQLite and mocks, not a real PostgreSQL server. The driver is not installed in the authoring sandbox.

Start the application normally with the existing SQLite configuration and confirm account and records. Do not set a PostgreSQL `GHOSTLEAD_DATABASE_URL` yet. The check neither creates nor migrates tables. The migrator role can create schema objects but the probe deliberately does not exercise DDL.

## Git checkpoint

```powershell
cd D:\ghostlead
git status
git add app/database.py app/postgres_check.py app/main.py requirements-postgres.txt tests/test_database_configuration.py STAGE-4.1.2.md README.md docs/assets/v0.4-alpha.1/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(db): establish PostgreSQL connection boundary and readiness probe"
git push origin develop
git status
```

Do not commit the installer, passwords, database copies, or credential files. Keep main and v0.3.1 unchanged. Stage 4.1.3 will introduce explicit Alembic schema migrations; no actual database switch until validated transfer and rollback.
