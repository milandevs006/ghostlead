# Stage 4.2.3 — Server-derived tenant authentication context

Development milestone: v0.4.0-alpha.8. Stable main remains v0.3.1. No new dependencies, migration, UI redesign, or live data fixtures.

## Security contract

- Validate the existing hashed cookie session and its expiration, then resolve the current owner and organization from the database. The immutable `TenantContext` is stored in the per-request SQLAlchemy Session.info under `ghostlead.tenant_context`; invalid tokens clear the context. Client-provided headers, query arguments and IDs do not select the context.
- PostgreSQL requires the existing singleton mapping `organizations.id=1`, `owner_id=1` and matching workspace name. A missing or mismatching mapping rejects authentication. The launcher requires the organization schema before serving. Existing SQLite test/development schema still uses its singleton owner as an implicit organization; no new SQLite columns are required.
- Existing login/setup/session response contracts are unchanged; a new authenticated GET `/api/organization-context` reports the two IDs and `tenant_isolation_enabled: false`. PostgreSQL setup is blocked, even if an owner is missing; isolated SQLite setup still works. Existing valid sessions remain valid if the owner mapping is valid.
- This is context derivation, not authorization of every individual record query. It does not persist a tenant ID in the sessions table and cannot safely support additional owners or tenants. Keep database singleton constraints and registration disabled. Query scoping, tenant-specific session persistence, membership, role management and database-level isolation are future work. No RLS changes. No security guarantees for a compromised DB role or arbitrary database modifications.

## Installation and acceptance

Stop GhostLead servers; keep the current PostgreSQL backup and all original SQLite backups. Confirm Stage 4.2.2 migration was applied. Apply the ZIP from a temporary directory, not directly in the repository. No SQL migration needs to be repeated.

```powershell
cd D:\ghostlead
git switch develop
git status
$patch = Join-Path $env:TEMP ('GhostLead-alpha8-' + [guid]::NewGuid())
Expand-Archive -LiteralPath 'D:\GhostLead-v0.4-alpha.8-tenant-context.zip' -DestinationPath $patch -ErrorAction Stop
python "$patch\apply_stage.py" 'D:\ghostlead'
python -m pytest tests/test_tenant_context.py -q
python -m pytest -q
python -m app.organization_schema verify-app
```

Stop on a nonzero exit code or unexpected output. Expected 20 focused tests and 282 cumulative tests if the previous 262 all passed. The 20 new tests and 43 prior cutover, inventory and organization tests passed in a reconstructed isolated application fixture (63 total), using SQLite and mocked PostgreSQL calls; the full current-repository suite and actual PostgreSQL runtime were not executed in the authoring environment. The historical Stage 4.1.5 compatibility runner provisions revision 0001 only and no longer exercises the current authentication path; do not rerun it for this stage. Never reset the real database to make an earlier test tool pass.

Start the backend with `python -m app.launch_postgres serve` and the frontend with `npm run dev -- --hostname 127.0.0.1` in a second terminal from `frontend`. Sign in at http://127.0.0.1:3000 with your existing account. In the same browser, open http://127.0.0.1:8000/api/organization-context and confirm `owner_id: 1`, `organization_id: 1`, `tenant_isolation_enabled: false`. Cookies are host-specific: consistently use 127.0.0.1. If cookie configuration prevents direct browser authentication, use the app's same-origin API proxy (if configured). Verify that adding `?organization_id=2&owner_id=99` to the URL does not change the returned IDs. Log out and confirm the context endpoint returns HTTP 401. Sign back in and verify existing records. Do not create a new owner. Stop on any mismatch. No real record mutation is required for acceptance other than ordinary login/logout sessions.

## Git checkpoint

```powershell
cd D:\ghostlead
git add app/main.py app/launch_postgres.py app/tenant_context.py tests/test_tenant_context.py STAGE-4.2.3.md README.md docs/assets/v0.4-alpha.8/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(tenancy): derive authenticated organization context server-side"
git push origin develop
git status
```

Do not commit the installer, passwords, session tokens, marker, database snapshots or dumps. Keep main unchanged. If this code-only patch fails, stop services and review the code diff; do not restore an old database or remove the activation marker to resolve a code issue. Stage 4.2.4 will scope record queries using the authenticated context.
