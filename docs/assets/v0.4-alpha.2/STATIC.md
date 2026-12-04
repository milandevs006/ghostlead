# v0.4.0-alpha.2 — Schema migration (static)

![Migration diagram](schema-migration.png)

1. The restricted migration account opens a dedicated local PostgreSQL transaction.
2. Alembic applies revision `0001_workspace` to create 11 application tables and its version table.
3. The runtime account receives table DML and sequence privileges, not schema DDL or version-table access.
4. Existing SQLite data stays active; transfer and cutover are separate stages.

[Stage 4.1.3](../../../STAGE-4.1.3.md) documents the local acceptance gates. This is an illustration, not live test status.
