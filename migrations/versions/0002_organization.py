"""PostgreSQL-only additive single-organization foundation."""
from alembic import op
import sqlalchemy as sa

revision = '0002_organization'
down_revision = '0001_workspace'
branch_labels = None
depends_on = None


def upgrade():
    if op.get_context().dialect.name != 'postgresql':
        raise RuntimeError('Organization migration requires PostgreSQL.')
    op.create_table(
        'organizations',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.CheckConstraint('id = 1', name='ck_organizations_singleton'),
        sa.CheckConstraint('owner_id = 1', name='ck_organizations_legacy_owner'),
        sa.UniqueConstraint('owner_id', name='uq_organizations_owner'),
        sa.ForeignKeyConstraint(['owner_id'], ['public.owners.id'], name='fk_organizations_owner', ondelete='RESTRICT'),
        schema='public',
    )
    op.execute('INSERT INTO public.organizations (id, owner_id, name) SELECT 1, id, workspace FROM public.owners WHERE id = 1')
    for name in ('sites', 'imports'):
        op.add_column(name, sa.Column('organization_id', sa.Integer(), nullable=False, server_default=sa.text('1')), schema='public')
        op.create_foreign_key(f'fk_{name}_organization', name, 'organizations', ['organization_id'], ['id'], source_schema='public', referent_schema='public', ondelete='RESTRICT')
        op.create_check_constraint(f'ck_{name}_single_organization', name, 'organization_id = 1', schema='public')
        op.create_index(f'ix_{name}_organization_id', name, ['organization_id'], schema='public')
    op.execute('REVOKE ALL ON TABLE public.organizations FROM PUBLIC, ghostlead_app')
    op.execute('GRANT SELECT ON TABLE public.organizations TO ghostlead_app')


def downgrade():
    raise RuntimeError('Destructive downgrade disabled; use verified PostgreSQL recovery procedures.')
