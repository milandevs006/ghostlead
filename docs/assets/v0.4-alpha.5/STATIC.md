# PostgreSQL cutover — static walkthrough

Illustrated workflow (not live test results):

1. Freeze SQLite and PostgreSQL writers; verify isolated compatibility.
2. Create a new private SQLite snapshot and validate integrity.
3. Rehearse transfer in a transaction; roll back.
4. Explicitly commit the verified transfer to the empty PostgreSQL destination.
5. Compare source, snapshot and PostgreSQL; activate the local marker.
6. Launch the restricted local PostgreSQL runtime, sign in and verify the workspace. Keep SQLite for recovery.

No automatic fallback or reverse migration. See [Stage 4.1.6](../../../STAGE-4.1.6.md) for the precise procedure.
