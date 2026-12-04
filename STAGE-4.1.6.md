# Stage 4.1.6 — Guarded PostgreSQL cutover

Development milestone: v0.4.0-alpha.5. Stable main/tag remain v0.3.1. This procedure supports only the default `data/ghostlead.db` workspace, not arbitrary custom URLs. Keep the current account and records. Never upload backups, the marker, passwords, or test database files. No virtual environment, Docker or new dependency is required.

## Preconditions and code acceptance

Stop backend, frontend, lab and scheduler, and any other process writing to SQLite or the real PostgreSQL database. Keep them stopped through activation. Confirm the prior compatibility runner reported `passed: true` against `ghostlead_compat`, and prior transfer rehearsals succeeded. Do not repeat the isolated compatibility runner against a populated test database. Apply the upgrade from a temporary folder to clean develop. Run:

```powershell
cd D:\ghostlead
Test-Path Env:GHOSTLEAD_DATABASE_URL
python -m pip check
python -m pytest tests/test_postgres_cutover.py -q
python -m pytest -q
python -m app.migrate_postgres upgrade
python -m app.migrate_postgres verify-app
```

The environment check must be False (if True stop and privately resolve the configured source). Migration upgrade should report `already_current`; verify-app must report `ready: true`. Expect 12 focused tests and 231 total with prior optional requirements installed; stop on failures. Focused tests passed in an isolated authoring fixture with actual SQLite and mocked PostgreSQL engine/activation checks, not a live PostgreSQL server. Full current-repo regression and live cutover are local acceptance gates.

## Fresh snapshot and transfer (do not reuse the old rehearsal snapshot)

```powershell
$backupDir = Join-Path $HOME 'GhostLead-private-backups'
New-Item -ItemType Directory -Path $backupDir -Force
$snapshot = Join-Path $backupDir ('ghostlead-final-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.sqlite3')
python -m app.transfer_sqlite snapshot --source 'D:\ghostlead\data\ghostlead.db' --backup "$snapshot"
```

Inspect output and keep the backup in your private user folder. Then run each command separately, stopping on nonzero exit code or unexpected output:

```powershell
python -m app.transfer_sqlite transfer --snapshot "$snapshot"
```

Require `dry_run_rolled_back`, `row_parity: true`, `sequences_verified: true`, and one existing owner in `copied_rows`. If there is no existing owner, do not proceed with this existing-workspace procedure. If expected, explicitly persist the migration while all writers are stopped:

```powershell
python -m app.transfer_sqlite transfer --snapshot "$snapshot" --commit
```

Require `committed`, `row_parity: true`, `sequences_verified: true`. This is a permanent write to the dedicated real PostgreSQL database, not the test database. It refuses a nonempty destination and never overwrites existing rows. Do not run the transfer again after success.

## Activate and launch

```powershell
python -m app.launch_postgres activate --snapshot "$snapshot"
```

Enter only the application role password (no echo). The launcher verifies identity, permissions, expected inventory and the existing single-owner account, reads the source and snapshot without modification, and compares all source/snapshot rows and all destination rows except sessions (which must be empty). Require `activated: true` and `row_parity: true`. This creates only `data/postgresql-active`, an ignored local marker. It does not prove that other writers are stopped: the operator must ensure this. It is not a global write lock or an audit of arbitrary schema drift. Do not remove the marker automatically on failure. A failed activation after a successful transfer leaves the committed destination intact; investigate rather than rerun transfer.

For all future backend launches:

```powershell
python -m app.launch_postgres serve
```

The launcher prompts for `ghostlead_app` every time, verifies live identity/table inventory/permissions and the existing owner in a read-only transaction, selects the PostgreSQL engine in-process, and starts Uvicorn on loopback port 8000. PostgreSQL startup executes none of the five SQLite startup DDL calls. Direct PostgreSQL database URLs remain rejected; the old default SQLite launcher refuses startup when the marker exists. Explicit different SQLite files remain usable for isolated tests. Older code versions, external tools and other processes do not honour the marker. Do not use them to write the old source. The marker is not a security boundary. No credential is written to disk by this launcher.

In a second terminal:

```powershell
cd D:\ghostlead\frontend
npm run start -- --hostname 127.0.0.1
```

Use the previously built frontend, or `npm run dev -- --hostname 127.0.0.1` if no build is available. Open http://127.0.0.1:3000, sign in with the original account (sessions excluded), verify websites, monitoring history, lead events, imports, journey layouts, domain and DNS history, and analytics. Do not create a new owner if the setup page appears. Check existing data before making new business writes. Live frontend acceptance is required.

## Recovery

Retain the original SQLite and snapshot; do not delete either database or use destructive downgrade. If PostgreSQL fails before activation, keep all writers stopped and inspect the destination; SQLite remains the configured default. If activation succeeded but PostgreSQL fails, keep both services stopped. Fix PostgreSQL and retry `serve` without retransfer. Only if you have verified that no new business data was written in PostgreSQL since the transfer, may you deliberately revert to the frozen original SQLite file by moving the local marker outside the repo (retain it for evidence). If any writes happened or you're unsure, do not reopen SQLite for writes: back up PostgreSQL and plan reconciliation first. There is no automatic reverse migration, and removing the marker is not rollback of PostgreSQL transactions. Older tags do not enforce the marker. No multi-tenant or production readiness claim is made.

## Git checkpoint (only after acceptance)

```powershell
cd D:\ghostlead
git add app/main.py app/runtime_database.py app/launch_postgres.py tests/test_postgres_cutover.py STAGE-4.1.6.md README.md docs/assets/v0.4-alpha.5/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(db): enable guarded PostgreSQL workspace cutover"
git push origin develop
git status
```

Do not include data, credential files, marker or installer. Keep main and stable tag unchanged. Later Stage 4.2 introduces tenant boundaries; this release remains single-owner/local.
