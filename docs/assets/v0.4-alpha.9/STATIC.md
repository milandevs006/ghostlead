# Tenant-scoped workspace queries — static walkthrough

1. Authenticate existing session and resolve server-side owner and organization.
2. Reject missing or invalid context; ignore browser-supplied tenant IDs.
3. Filter PostgreSQL root reads by organization_id; scope child records through site and monitor ownership.
4. Assign root inserts to the authenticated organization; validate child parent ownership; scope explicit update/delete predicates.
5. Retain single-organization constraints. Database row-level isolation and cross-tenant runtime testing are future gates.

This is an illustrated architecture sequence, not live monitoring or test evidence. See [Stage 4.2.4](../../../STAGE-4.2.4.md) for installation and validation.
