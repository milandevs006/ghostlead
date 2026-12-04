# Organization foundation — static walkthrough

1. Stop writers and make a private PostgreSQL backup.
2. Rehearse revision 0002 in a transaction and roll back.
3. Create organization 1 from the existing owner's workspace. Existing site and import roots acquire organization_id 1, with foreign keys and transitional singleton constraints.
4. Verify existing row counts, ownership paths and restricted application privileges. Apply only with the explicit backup confirmation.
5. Launch the same single-owner UI. Tenant registration and multi-tenant isolation remain disabled.

[Stage acceptance instructions](../../../STAGE-4.2.2.md) · [README](../../../README.md)
