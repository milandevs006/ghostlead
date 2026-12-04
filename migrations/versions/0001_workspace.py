"""Initial workspace schema frozen from v0.4.0-alpha.1 models."""
from alembic import op
import sqlalchemy as sa

revision = '0001_workspace'
down_revision = None
branch_labels = None
depends_on = None


def col(name, typ, **kw):
    return sa.Column(name, typ, nullable=kw.pop('nullable', False), **kw)


def ident():
    return col('id', sa.Integer(), primary_key=True)


def site(primary=False):
    return sa.Column('site_id', sa.Integer(), sa.ForeignKey('sites.id', ondelete='CASCADE'), nullable=False, primary_key=primary)


def s(name, size, **kw):
    return col(name, sa.String(size), **kw)


def upgrade():
    op.create_table('owners', ident(), s('email',254,unique=True), col('password_hash',sa.Text()), s('workspace',100))
    op.create_table('sessions', s('token',64,primary_key=True), col('expires',sa.Integer()))
    op.create_table('sites',ident(),s('name',120),s('url',2048,unique=True),s('created_at',32))
    op.create_table('monitors',ident(),site(),s('name',120),s('kind',50),sa.UniqueConstraint('site_id','name'))
    op.create_table('runs',ident(),sa.Column('monitor_id',sa.Integer(),sa.ForeignKey('monitors.id',ondelete='CASCADE'),nullable=False),s('observed_at',32),s('status',20),col('latency_ms',sa.Integer(),nullable=True),col('detail',sa.Text()),sa.UniqueConstraint('monitor_id','observed_at'))
    op.create_table('lead_events',ident(),site(),s('event_key',150),s('stage',20),s('observed_at',32),sa.UniqueConstraint('site_id','event_key','stage'))
    op.create_table('imports',ident(),s('kind',40),s('filename',250),col('rows',sa.Integer()),s('created_at',32))
    op.create_table('journey_layouts',site(primary=True),col('graph_json',sa.Text()),col('revision',sa.Integer()),s('updated_at',32))
    op.create_table('domain_proofs',site(primary=True),s('hostname',253),s('token',100),col('issued_at',sa.Integer()),col('permission_at',sa.Integer()),col('checked_at',sa.Integer()),col('verified_until',sa.Integer()),s('last_result',20))
    op.create_table('dns_snapshots',ident(),site(),s('observed_at',32),col('payload',sa.Text()))
    op.create_index('ix_dns_snapshots_site_id','dns_snapshots',['site_id'])
    op.create_table('safety_audits',ident(),site(),s('observed_at',32),s('outcome',20),col('reason',sa.Text()),col('address_count',sa.Integer()))
    op.create_index('ix_safety_audits_site_id','safety_audits',['site_id'])


def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Keep SQLite and use a verified backup for recovery.')
