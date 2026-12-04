# Stage 4.1.5 — Isolated PostgreSQL compatibility

Development milestone v0.4.0-alpha.4. SQLite remains active. The real `ghostlead` PostgreSQL database is not used by this runner. `ghostlead_compat` is a separate, intentionally disposable database; its generated fixtures are not demo data in the actual workspace.

## Setup and run (Windows)

Stop the application and lab. Retain the original SQLite file and private backup. Apply this patch from a temporary directory onto clean develop. Install the existing migration and dev requirements if necessary; this patch adds no dependencies.

```powershell
python -m pip install -r requirements-dev.txt -r requirements-migrations.txt
python -m pip check
python -m pytest tests/test_postgres_compat.py -q
python -m pytest -q
psql -U postgres -h 127.0.0.1 -p 5432
```

At the psql prompt, confirm `ghostlead_compat` is not already in `\l`, then execute these statements individually. Stop on errors. Never alter or drop `ghostlead`.

```sql
CREATE DATABASE ghostlead_compat OWNER ghostlead_migrator ENCODING 'UTF8';
REVOKE ALL ON DATABASE ghostlead_compat FROM PUBLIC;
GRANT CONNECT ON DATABASE ghostlead_compat TO ghostlead_app;
\c ghostlead_compat
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO ghostlead_app;
\q
```

Run `python -m app.postgres_compat --confirm-isolated-test` in PowerShell. Enter both existing role passwords privately. Expect `database: ghostlead_compat`, `permissions_verified: true`, six named checks and `passed: true`. The runner fixes the host, port, database and role names, checks live identity, verifies the target is empty before provisioning, runs the immutable Alembic revision and grants scoped table and sequence privileges. The application imports using a temporary SQLite file; API sessions are redirected in-process to the restricted test PostgreSQL engine. It exercises real FastAPI routes with TestClient, no public listener. DNS verification, intelligence and safety resolution are mocked; no external DNS or HTTP requests are intended. Fixtures include an account with a random password, sites and import history and remain only in the test database. No automatic deletion or destructive cleanup; repeat execution refuses any existing public tables. For repeat testing, inspect the test database and recreate only that explicitly named disposable database yourself. Never reset the real database to make tests pass.

Checks: setup/login/logout, unauthorized and duplicate record rejection, monitor/run/lead storage and workspace readback, CSV rollback and successful import, preview rollback, journey revision conflict, mock DNS proof/intelligence/safety storage and foreign-key cascades. Sequence usage is exercised through generated IDs. This is not full frontend analytics execution, all API coverage, a load/concurrency test or production PostgreSQL startup. Actual cutover and final migration remain Stage 4.1.6. No new runtime database configuration or application schema change is included.

## Verification

15 focused guard tests passed in the authoring environment (fixed destination, credentials, identity, existing table refusal and fresh process). The six API workflow groups also passed against an isolated SQLite fixture reconstructed from earlier application archives, not the full current branch. No live PostgreSQL server/driver was available in that environment. Expected cumulative pytest count: 219 (204 previous + 15), with Alembic and dev requirements installed; full suite and live PostgreSQL run remain local gates. The version update is metadata only.

## Git checkpoint

```powershell
git add app/main.py app/postgres_compat.py tests/test_postgres_compat.py STAGE-4.1.5.md README.md docs/assets/v0.4-alpha.4/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "test(db): exercise workspace API against isolated PostgreSQL"
git push origin develop
git status
```

Keep main at v0.3.1. Do not use transfer --commit until the final cutover procedure and fresh snapshot are ready. Do not commit credentials, database backups, fixture databases, or the patch installer.
