# Stage 4.2.1 — Tenant ownership preflight

Development milestone: v0.4.0-alpha.6. Stable main remains v0.3.1. This is a non-destructive preparation stage: no tenant table, membership, tenant column, RLS policy, account change or new registration is enabled. Keep PostgreSQL active and retain the frozen SQLite backup.

## Ownership contract for later migration

| Existing table | Proposed ownership path |
|---|---|
| owners | Legacy account; migrate to user identity and initial membership later |
| sessions | Legacy single-owner authentication; invalidate/reissue during auth transition |
| sites | Direct organization ownership |
| imports | Direct organization ownership |
| monitors | Through site |
| runs | Through monitor and site |
| lead_events | Through site |
| journey_layouts | Through site |
| domain_proofs | Through site |
| dns_snapshots | Through site |
| safety_audits | Through site |

Design decisions: immutable organization IDs; legacy records backfilled to one initial organization; organization-scoped unique website URL; explicit tenant identity on tenant-owned rows; composite keys/foreign keys or equivalent validated constraints to prevent cross-tenant references; authenticated membership derived server-side; no client-selected tenant without authorization; default-deny database policies and per-transaction tenant context before enabling a second tenant. Lab evidence is separate, not automatically migrated. A later migration must preserve existing IDs and record content and include a current PostgreSQL backup. No claim that tenant isolation exists today.

## Acceptance

Apply patch from a temporary directory to clean develop. Stop writers for a controlled maintenance check; the audit itself uses a repeatable-read, read-only transaction. From repository root:

```powershell
python -m pytest tests/test_tenant_inventory.py -q
python -m pytest -q
python -m app.tenant_inventory
```

Require 12 focused tests, expected cumulative 243 with optional requirements installed (231 previous + 12), and a zero exit status for the inventory. Enter the existing ghostlead_app password privately. The command requires the activation marker and no custom database URL, uses the existing guarded launcher connection and validates the live database identity, existing owner and selected effective privileges. It reports table counts, unresolved parent-link counts, and readiness for schema design. All seven unresolved counts should be zero. It never prints row values, URLs, emails, tokens or password hashes. It does not import app.main or modify database rows. It is not a full schema drift auditor or isolation test; `tenant_isolation_enabled` is deliberately false. The 12 focused tests were executed on SQLite in-memory fixtures, not live PostgreSQL; full suite and local live check remain acceptance gates. If a check fails, do not delete records or reset databases.

Resume normally with `python -m app.launch_postgres serve`; frontend remains unchanged.

## Git checkpoint

```powershell
git add app/main.py app/tenant_inventory.py tests/test_tenant_inventory.py STAGE-4.2.1.md README.md docs/assets/v0.4-alpha.6/
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
git commit -m "feat(tenancy): establish read-only tenant ownership preflight"
git push origin develop
git status
```

Never commit credentials, activation marker, backups, database files or the installer. Keep main unchanged. Next: additive organization schema design and guarded backfill, after checking the live ownership inventory.
