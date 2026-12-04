# PostgreSQL compatibility — static walkthrough

1. Preserve the active SQLite workspace and empty real PostgreSQL destination.
2. Create a dedicated disposable `ghostlead_compat` database.
3. Provision the versioned schema as the migrator; validate restricted application permissions.
4. Exercise actual workspace API requests against the test database with mocked external DNS.
5. Verify transaction rollback, record readback and cascading deletes. Retain fixture rows only in the disposable database.
6. Accept live PostgreSQL results before Stage 4.1.6 cutover.

The animation is an illustrated plan, not live test telemetry. See [Stage 4.1.5](../../../STAGE-4.1.5.md) for installation, test limitations and exact Git commands.
