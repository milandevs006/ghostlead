"""Server-derived singleton tenant context. Not yet multi-tenant authorization."""
from dataclasses import dataclass
from hashlib import sha256
from sqlalchemy import text

CONTEXT_KEY = 'ghostlead.tenant_context'


@dataclass(frozen=True)
class TenantContext:
    owner_id: int
    organization_id: int


def owner_context(session, owner):
    """Resolve the existing owner against the current database, never client input."""
    if owner is None or owner.id != 1:
        return None
    dialect = session.get_bind().dialect.name
    if dialect == 'sqlite':
        # Legacy isolated SQLite tests/dev have no organizations table.
        return TenantContext(owner_id=1, organization_id=1)
    if dialect != 'postgresql':
        return None
    rows = session.execute(text('''SELECT id, owner_id FROM public.organizations
        WHERE id = 1 AND owner_id = :owner_id AND name = :workspace'''),
        {'owner_id': owner.id, 'workspace': owner.workspace}).all()
    if len(rows) != 1 or tuple(rows[0]) != (1, 1):
        return None
    return TenantContext(owner_id=owner.id, organization_id=rows[0][0])


def authenticated_context(session, session_model, owner_model, cookie, now):
    """Validate the server-stored token digest and current owner mapping on each request."""
    session.info.pop(CONTEXT_KEY, None)
    if not cookie or not isinstance(cookie, str) or len(cookie) > 128:
        return None
    token = session.get(session_model, sha256(cookie.encode()).hexdigest())
    if token is None or token.expires <= now:
        return None
    context = owner_context(session, session.get(owner_model, 1))
    if context is not None:
        session.info[CONTEXT_KEY] = context
    return context
