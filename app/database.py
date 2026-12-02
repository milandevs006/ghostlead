"""Stage 4.1.2 database boundary. PostgreSQL application startup is not enabled."""
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def application_engine(url: str):
    """Preserve SQLite defaults; fail closed before any PostgreSQL schema writes."""
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError):
        raise ValueError('Invalid GhostLead database configuration.') from None
    if parsed.drivername not in ('sqlite', 'sqlite+pysqlite'):
        raise RuntimeError('Stage 4.1.2: application startup is SQLite-only until migrations and cutover are accepted.')
    engine = create_engine(parsed, connect_args={'check_same_thread': False})

    @event.listens_for(engine, 'connect')
    def sqlite_fk(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=5000')

    return engine


def postgres_url(role: str, password: str) -> URL:
    """Construct a local-only URL without interpolating credentials into strings."""
    if role not in ('ghostlead_app', 'ghostlead_migrator'):
        raise ValueError('Only dedicated GhostLead roles are supported.')
    if not password:
        raise ValueError('A password is required.')
    return URL.create('postgresql+psycopg', username=role, password=password,
                      host='127.0.0.1', port=5432, database='ghostlead')


def postgres_engine(role: str, password: str):
    """A separate readiness engine; callers must dispose it after use."""
    return create_engine(postgres_url(role, password), pool_pre_ping=True,
                         connect_args={'connect_timeout': 5, 'options': '-c statement_timeout=5000'},
                         hide_parameters=True, echo=False)
