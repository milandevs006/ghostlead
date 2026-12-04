"""Only the guarded migration runner supplies a database connection."""
from alembic import context

connection = context.config.attributes.get('connection')
if connection is None or context.is_offline_mode():
    raise RuntimeError('Use python -m app.migrate_postgres; no implicit database connection.')
context.configure(connection=connection, version_table='alembic_version',
                  version_table_schema='public' if connection.dialect.name == 'postgresql' else None,
                  transactional_ddl=connection.dialect.name == 'postgresql')
with context.begin_transaction():
    context.run_migrations()
