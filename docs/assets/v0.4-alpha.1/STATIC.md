# v0.4.0-alpha.1 — static release walkthrough

![Database boundary, SQLite active and PostgreSQL readiness only](database-boundary.png)

Stage 4.1.2 keeps the SQLite workspace active. A separate, read-only probe uses SQLAlchemy and Psycopg 3 to inspect the dedicated PostgreSQL database. PostgreSQL application startup remains blocked until migration and cutover acceptance. The workflow graphic is an illustration, not a live status report. See [Stage 4.1.2](../../../STAGE-4.1.2.md) for test results, limitations and commands.
