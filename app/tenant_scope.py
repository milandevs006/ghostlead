"""Explicit workspace query scope; transitional singleton PostgreSQL deployment."""
from fastapi import HTTPException
from sqlalchemy import Integer, column, table, literal_column, select, update, delete, insert, true, inspect
from .tenant_context import CONTEXT_KEY, TenantContext

ROOTS = frozenset(('sites', 'imports'))
SITE_CHILDREN = frozenset(('monitors','lead_events','journey_layouts','domain_proofs','dns_snapshots','safety_audits'))
MODELS = ROOTS | SITE_CHILDREN | {'runs'}


def context(session):
    ctx = session.info.get(CONTEXT_KEY)
    if not isinstance(ctx, TenantContext) or ctx.owner_id != 1 or ctx.organization_id != 1:
        raise HTTPException(401, 'Sign in to continue.')
    if session.get_bind().dialect.name not in ('sqlite', 'postgresql'):
        raise RuntimeError('Unsupported workspace database.')
    return ctx


def ownership_clause(model, organization_id):
    """Pure predicate builder; uses physical PostgreSQL root columns (not legacy ORM metadata)."""
    name = model.__tablename__
    if name not in MODELS:
        raise ValueError('Unrecognized workspace model.')
    if name in ROOTS:
        return literal_column(name + '.organization_id', Integer) == organization_id
    sites = table('sites', column('id', Integer), column('organization_id', Integer)).alias('tenant_sites')
    owned_sites = select(sites.c.id).where(sites.c.organization_id == organization_id)
    if name in SITE_CHILDREN:
        return model.site_id.in_(owned_sites)
    monitors = table('monitors', column('id', Integer), column('site_id', Integer)).alias('tenant_monitors')
    return model.monitor_id.in_(select(monitors.c.id).where(monitors.c.site_id.in_(owned_sites)))


def scope(session, model):
    ctx = context(session)
    if model.__tablename__ not in MODELS:
        raise ValueError('Unrecognized workspace model.')
    # SQLite is the historical, isolated single-owner schema. It has no tenant columns.
    if session.get_bind().dialect.name == 'sqlite':
        return true()
    return ownership_clause(model, ctx.organization_id)


def scoped_select(session, model, *entities):
    predicate = scope(session, model)
    return select(*(entities or (model,))).select_from(model).where(predicate)


def scoped_get(session, model, ident):
    pk = inspect(model).primary_key
    if len(pk) != 1:
        raise ValueError('Unexpected workspace primary key.')
    return session.scalar(scoped_select(session, model).where(pk[0] == ident))


def scoped_update(session, model):
    predicate = scope(session, model)
    return update(model).where(predicate)


def scoped_delete(session, model):
    predicate = scope(session, model)
    return delete(model).where(predicate)


def add_record(session, obj, *, site_model, monitor_model):
    """Explicit root assignment on PostgreSQL; validate child parents before flush."""
    ctx = context(session)
    model = type(obj)
    name = model.__tablename__
    if name not in MODELS:
        raise ValueError('Unrecognized workspace model.')
    if name in ROOTS and session.get_bind().dialect.name == 'postgresql':
        physical = table(name, *(column(c.name,c.type) for c in model.__table__.columns),
                         column('organization_id', Integer))
        values = {c.name:getattr(obj,c.name) for c in model.__table__.columns if c.name != 'id'}
        ident = session.scalar(insert(physical).values(**values, organization_id=ctx.organization_id).returning(physical.c.id))
        created = scoped_get(session, model, ident)
        if created is None:
            raise RuntimeError('Inserted root is not visible in its organization.')
        return created
    if name in SITE_CHILDREN and scoped_get(session, site_model, obj.site_id) is None:
        raise HTTPException(404, 'Website not found.')
    if name == 'runs' and scoped_get(session, monitor_model, obj.monitor_id) is None:
        raise HTTPException(404, 'Monitor not found.')
    session.add(obj)
    session.flush()
    return obj
