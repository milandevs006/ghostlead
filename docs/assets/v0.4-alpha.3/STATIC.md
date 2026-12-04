# v0.4.0-alpha.3 — Static data transfer walkthrough

1. **SQLite active:** stop writers, create a consistent private snapshot; the original remains untouched.
2. **Validate:** integrity, foreign keys, table inventory, column types and bounds.
3. **Rehearse:** use migrator, empty PostgreSQL target, one transaction, preserve IDs and rows, exclude sessions.
4. **Compare:** full row equality, row counts and transactional sequence restart.
5. **Rollback by default:** verify repeatability. A separate explicit commit requires frozen SQLite writes; defer the application switch.

[Stage documentation](../../../STAGE-4.1.4.md)
