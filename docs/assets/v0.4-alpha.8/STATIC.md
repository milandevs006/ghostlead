# Tenant authentication context — static walkthrough

1. Browser sends an existing session cookie; client-supplied owner/organization selectors are ignored.
2. Server hashes the token and checks its database record and expiry.
3. Server resolves the existing owner and singleton organization mapping.
4. Valid requests carry immutable owner and organization IDs in their SQLAlchemy session context.
5. Missing or invalid session/mapping fails closed. Tenant-specific record authorization and database-level isolation remain future stages.

No additional tenants, new data, database schema changes or production readiness claims are included. See [stage documentation](../../../STAGE-4.2.3.md).
