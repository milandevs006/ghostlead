# Tenant ownership preflight — static walkthrough

1. Existing single-owner PostgreSQL workspace: 11 application tables.
2. Inventory: verify the one legacy owner and count the existing records without exposing their contents.
3. Resolve the ownership paths: monitors and site-linked records through sites; runs through monitors and sites; sites and imports are future direct ownership roots.
4. Confirm zero unresolved paths in a read-only transaction. No data changes or tenant isolation enabled.
5. Next: organization schema and guarded backfill, then authorized tenant context and isolation.

See [Stage 4.2.1](../../../STAGE-4.2.1.md) for the actual checks and limitations.
