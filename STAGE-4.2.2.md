# Stage 4.2.2 — Organization schema and backfill

Development milestone: v0.4.0-alpha.7. Stable main remains v0.3.1.

## Scope

The immutable PostgreSQL-only Alembic revision `0002_organization` extends `0001_workspace` with `public.organizations` (id, owner_id, name), creates the existing owner's organization using `owners.id=1` and its existing workspace name, and adds non-null `organization_id` columns with server default 1, foreign keys, indexes and singleton check constraints to `sites` and `imports`. Existing IDs and columns are not rewritten by application code; no deletes or synthetic workspace data are introduced. PostgreSQL may change physical table representation while applying DDL. Child records retain ownership through the existing site/monitor foreign keys. The application receives SELECT only on organizations. The current ORM and API remain single-owner and continue to insert root records using the server default. The launcher accepts either reviewed table inventory and validates the new structure when present. No second organization, tenant registration, tenant authentication, tenant switching, RLS or team membership is enabled. Later revisions must replace the singleton checks and default before opening tenancy. This is not a comprehensive schema drift auditor; named constraints, selected metadata/permissions and ownership counts are checked. The existing migration and transfer commands are baseline-only; do not run them on the upgraded workspace. The historical preflight remains historical, not a multi-tenant readiness certificate.

## Windows acceptance

Stop backend, frontend, lab, scheduler and any other database writers. Do not reopen any prior SQLite workspace. Keep your original SQLite backup, but **also back up the CURRENT PostgreSQL database**, including records added since cutover. Check `data/postgresql-active` exists and no custom database URL is set. Apply the ZIP outside the repository onto clean develop. Run each command separately and stop on failures:

```powershell
cd D:\ghostlead
Test-Path data/postgresql-active
Test-Path Env:GHOSTLEAD_DATABASE_URL
python -m pytest tests/test_organization_schema.py -q
python -m pytest -q
```

Expected marker True, custom URL False. Expected 19 new tests, 262 cumulative tests with prior optional dependencies installed. Authoring verification: 19 new plus 24 previous cutover and inventory tests passed (43 total) against isolated SQLite fixtures, PostgreSQL SQL compilation and mocks; no live PostgreSQL or full branch regression was executed here. SQLite baseline models and immutable revision 0001 are unchanged. No new dependencies.

### Backup the current PostgreSQL workspace

```powershell
$backupDir = Join-Path $HOME 'GhostLead-private-backups'
New-Item -ItemType Directory -Path $backupDir -Force
$pgBackup = Join-Path $backupDir ('ghostlead-pre-org-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.dump')
pg_dump -h 127.0.0.1 -p 5432 -U ghostlead_migrator -W -Fc -f "$pgBackup" ghostlead
```

Confirm exit code zero immediately (`$LASTEXITCODE`) and a nonempty file. Enter the existing migrator password privately. Verify the archive table of contents:

```powershell
pg_restore --list "$pgBackup" > "$pgBackup.toc.txt"
$LASTEXITCODE
Get-Item "$pgBackup" | Select-Object Name,Length
```

Zero exit and a nonempty archive are necessary but not equivalent to a successful restore test. Ideally rehearse restoring to a separate empty disposable database with appropriate roles before applying. Do not restore to `ghostlead` or `ghostlead_compat` or publish the dump, its contents or passwords. If pg_dump/pg_restore are missing use the installed PostgreSQL bin directory. Preserve the backup outside the repo with restricted Windows access. Keep all writers stopped throughout.

### Transactional rehearsal and upgrade

```powershell
python -m app.organization_schema rehearse
```

Enter migrator password. Expected `action: dry_run_rolled_back`, `revision: 0002_organization`, `existing_record_counts_preserved: true`, `organizations: 1`, `child_ownership_paths_valid: true`, `tenant_isolation_enabled: false`. Rehearsal holds database locks, runs the migration and checks before rolling the transaction back. If already upgraded it reports `already_current` instead. No external services or network requests. The rollback relies on PostgreSQL transactional DDL and the supplied Alembic connection; live rehearsal must verify this. Rehearse again if desired, expecting the same dry-run result. Do not apply until backup and rehearsal succeed.

```powershell
python -m app.organization_schema apply --confirm-backup
python -m app.organization_schema verify-app
```

First command uses migrator password, second app password. Expected `committed` then `verified` with `ready: true`. The apply flag is your confirmation of the backup and stopped writers, not an automated backup verifier. The migration validates identity, existing table names, baseline revision, existing ownership/privileges and record counts, using an advisory lock and ACCESS EXCLUSIVE locks within the migration transaction. It refuses unexpected states instead of repairing them. A repeated apply reports `already_current` and checks the upgraded schema. Do not delete or reset either database if any command fails. A successful backup restore is the recovery route if changes must be reversed; coordinate a restore to a separate database and reconcile any subsequent writes before replacing anything. Destructive downgrade is disabled. Do not revert to the stale SQLite snapshot.

### Restart and acceptance

```powershell
python -m app.launch_postgres serve
```

Second terminal, `cd D:\ghostlead\frontend`, then `npm run dev -- --hostname 127.0.0.1`. Open http://127.0.0.1:3000, log in with the existing account and check websites, imports, journeys and history. If unexpected setup appears, stop. The frontend is unchanged. Do not open the application to new tenants yet. New records in this transitional schema automatically belong to organization 1; no tenant IDs need to be supplied by the UI.

## Git checkpoint

```powershell
cd D:\ghostlead
git add app/main.py app/launch_postgres.py app/organization_schema.py migrations/versions/0002_organization.py tests/test_organization_schema.py STAGE-4.2.2.md README.md docs/assets/v0.4-alpha.7/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(tenancy): add guarded organization schema and legacy workspace backfill"
git push origin develop
git status
```

Only stage code and documentation after local acceptance. Never stage data, dumps, credentials, marker, or installer. Keep main unchanged. Next: tenant-aware authenticated context, then tenant-scoped queries, database isolation and cross-tenant security tests before enabling registration.
