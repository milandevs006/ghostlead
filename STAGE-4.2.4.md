# Stage 4.2.4 — Tenant-scoped workspace queries

Development version: v0.4.0-alpha.9. Stable main remains v0.3.1. This patch does not modify the database schema. The single-organization constraint from revision 0002_organization remains in place.

## Scope

The authenticated server-derived TenantContext must exist and currently must identify owner 1 and organization 1. PostgreSQL workspace reads and explicit update/delete predicates filter root records (`sites`, `imports`) by `organization_id`; monitors, lead events, journeys, proofs, DNS snapshots and safety audits are scoped through a site subquery, and runs through monitors then sites. Root inserts explicitly set organization_id using a bound value, not client input, while child inserts verify their parent with scoped lookups. Workspace models and API response shapes remain unchanged. Historical isolated SQLite has no organization columns and remains single-owner; context is still required. No tenant registration, switching, row-level security, new account/session schema, concurrency certification or production readiness. Database constraints and scoped parent checks are transitional; application query helpers are not a substitute for database-level isolation. The old Stage 4.1.5 standalone compatibility runner targets revision 0001 and is historical, not the acceptance runner for this upgrade.

## Installation and acceptance (PowerShell)

Stop the frontend and backend (Ctrl+C in their own terminals). Retain your private PostgreSQL backup. Save ZIP to D:\ and extract to a temporary folder, not the repository. From clean develop, run the guarded installer. It validates reviewed Git blobs for main.py, README, tenant_context and organization_schema. It does not connect to a database.

```powershell
cd D:\ghostlead
git switch develop
git status
$patch = Join-Path $env:TEMP ('GhostLead-alpha9-' + [guid]::NewGuid())
Expand-Archive -LiteralPath 'D:\GhostLead-v0.4-alpha.9-tenant-scope.zip' -DestinationPath $patch -ErrorAction Stop
python "$patch\apply_stage.py" 'D:\ghostlead'
python -m pytest tests/test_tenant_scope.py -q
python -m pytest -q
python -m app.organization_schema verify-app
```

Expected 34 new tests, 316 cumulative if the earlier 282 tests passed and all optional test dependencies are installed. Stop on failures. The targeted suite passed 95 tests (34 new and 61 earlier API/auth tests) in a reconstructed application fixture derived from earlier archives; the exact current GitHub tree and live PostgreSQL were not executed. The new tests use a synthetic two-organization SQLite fixture to exercise SQL predicates and root insert/parent check logic, with PostgreSQL dialect compilation; they do not assert true PostgreSQL cross-tenant isolation. The full regression suite and live runtime acceptance remain local gates. No new dependencies.

Start backend `python -m app.launch_postgres serve`; in a separate terminal start frontend `cd D:\ghostlead\frontend` then `npm run dev -- --hostname 127.0.0.1`. Sign in to http://127.0.0.1:3000. From that frontend browser console, run:

```javascript
fetch('/api/organization-context?organization_id=2', {headers:{'X-Organization-ID':'2'}}).then(async r=>console.log(r.status,await r.json()))
fetch('/api/workspace', {headers:{'X-Organization-ID':'2'}}).then(async r=>{const w=await r.json(); console.log(r.status,Object.fromEntries(['websites','monitors','runs','lead_events','imports'].map(k=>[k,w[k]?.length])))})
fetch('/api/verification-summary').then(r=>console.log(r.status))
```

Expect 200, context owner 1/org 1/isolation false, original counts, and 200 summary. Verify existing website, import, monitoring, lead, journey and history views. For a controlled write check, use the preview action on a uniquely named private test CSV with a reserved `.invalid` URL; confirm preview is not saved and counts do not change. If you want to test real writes, do so only with records you explicitly intend to keep (no demo data in the real workspace). Log out and confirm the workspace request returns 401. Stop on unexpected output; do not change database constraints or remove the activation marker. This release still has one supported organization; a spoofed selector test is not proof of cross-tenant isolation.

## Git checkpoint

```powershell
cd D:\ghostlead
git add app/main.py app/tenant_scope.py tests/test_tenant_scope.py STAGE-4.2.4.md README.md docs/assets/v0.4-alpha.9/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(tenancy): scope workspace reads and writes to authenticated organization"
git push origin develop
git status
```

Do not commit installer, data, backups or credentials. No frontend rebuild required. If rollback is needed, stop writers and revert this code commit; no schema migration is introduced here. Do not revert to older SQLite runtime or reset data. Stage 4.2.5 will introduce database-level protections, and Stage 4.2.6 must test real cross-tenant isolation before enabling multiple tenants.
