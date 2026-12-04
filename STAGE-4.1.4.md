# Stage 4.1.4 — Transactional SQLite-to-PostgreSQL transfer

Development version: v0.4.0-alpha.3. Stable release remains v0.3.1. PostgreSQL application startup is still blocked by `app/database.py`.

## Scope

- `app/transfer_sqlite.py snapshot` makes a consistent SQLite backup using SQLite's backup API, opens the original read-only, refuses to overwrite a destination, requires a destination outside the repository, and checks integrity, foreign keys and the eleven expected application tables. The snapshot contains real credentials (password hashes), verification tokens, and workspace records. Store it in a private access-controlled folder; do not upload it or commit it. The backup file uses restrictive creation mode where supported; on Windows, access control depends on the parent folder's ACL. Stop all application writers first. A source URL override must be resolved locally before choosing the explicit source path; the utility does not infer the active database.
- `transfer` uses the dedicated local migration role and a password prompt, verifies the expected revision and selected grants, holds a transaction-scoped advisory lock and locks the application tables against competing writes. It refuses any nonempty application table. It validates source types, nullability, string widths, PostgreSQL INTEGER bounds, positive generated IDs, and the single-owner identity. Limits: 100,000 rows and approximately 128 MiB of source field data, 120-second backup progress deadline, 5-second lock and 60-second statement timeouts (not a total runtime bound).
- Inserts preserve explicit IDs, account password hashes, website data, journey graphs, lead events, monitoring evidence and domain records. `sessions` is deliberately excluded: authenticate again after cutover. Counts and full typed row equality are checked, and eight sequences are restarted transactionally at max ID + 1 (or 1). No rows or secrets are printed. PostgreSQL constraint or encoding failures roll back the transaction. The tool does not repair schema drift or widen the existing schema; oversized PostgreSQL unique index entries or out-of-range timestamps can fail and must be reviewed.
- Default transfer is a real transactional rehearsal, including inserts and sequence restart, followed by rollback. `--commit` persists an empty-target transfer only when explicitly requested. No overwrite, merge, delete, downgrade or automatic source switch is implemented. Do not use `--commit` while continuing to write to SQLite; the resulting PostgreSQL copy would become stale. Prefer dry-run now and commit a fresh verified snapshot only when freezing SQLite for cutover. If already committed, do not attempt a second transfer or truncate tables; plan reconciliation first.
- The lab evidence database is separate and not transferred. No UI change, external monitoring or SaaS deployment is included.

## Windows acceptance

Stop backend, frontend, lab and scheduler. From a clean develop apply the installer outside the repository. Keep the currently active SQLite configuration unchanged. If `GHOSTLEAD_DATABASE_URL` is set, privately identify the actual SQLite path rather than assuming the default (do not print credentials). Use the following default path only if it is the live workspace file:

```powershell
cd D:\ghostlead
python -m pip install -r requirements-migrations.txt
python -m pip check
python -m pytest tests/test_sqlite_transfer.py -q
python -m pytest -q
$backupDir = Join-Path $HOME 'GhostLead-private-backups'
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$snapshot = Join-Path $backupDir ("ghostlead-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".sqlite3")
python -m app.transfer_sqlite snapshot --source "D:\ghostlead\data\ghostlead.db" --backup "$snapshot"
python -m app.transfer_sqlite transfer --snapshot "$snapshot"
python -m app.transfer_sqlite transfer --snapshot "$snapshot"
```

Both rehearsals must report `action: dry_run_rolled_back`, `row_parity: true`, `sequences_verified: true`, and matching row counts; the second run's empty-target gate helps confirm rollback. Zero source records may be valid but investigate if you expected existing data. Enter the migration password locally. Verify `python -m app.migrate_postgres verify-app` with the runtime password. Stop at any failure; no DROP, TRUNCATE, reset, or rerun with --commit to bypass an error.

**Optional actual transfer only if you are freezing SQLite writes through cutover:** create a fresh snapshot and repeat dry-run, then execute `python -m app.transfer_sqlite transfer --snapshot "$snapshot" --commit`. The successful action is `committed`. Do not start PostgreSQL-backed GhostLead yet. Keep the original database and private snapshot, and do not resume SQLite writes if you intend to use this committed copy for cutover. Otherwise defer commit until the cutover stage.

## Tests and limitations

14 focused tests pass in an isolated SQLite fixture using the prior migration archive; they verify snapshot integrity, foreign keys, typed values, explicit ID and credential preservation, session exclusion, copy parity, nonempty target refusal, rollback and no overwrite. No local PostgreSQL server or Psycopg is available in the authoring environment. PostgreSQL transaction, sequence, lock, grants and real-record compatibility must be exercised on Windows; the full expected 204-test suite has not been rerun here. The tests skip if Alembic is absent. Install requirements before acceptance. There is no live PostgreSQL application compatibility claim yet.

## Git checkpoint

```powershell
git status
git add app/main.py app/transfer_sqlite.py tests/test_sqlite_transfer.py STAGE-4.1.4.md README.md docs/assets/v0.4-alpha.3/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(db): add transactional SQLite snapshot and PostgreSQL transfer rehearsal"
git push origin develop
git status
```

Never stage the installer, snapshots, credentials, dumps, real workspace data or unrelated changes. Keep main and v0.3.1 unchanged. Stage 4.1.5 will validate PostgreSQL application semantics on an isolated database before the cutover.
