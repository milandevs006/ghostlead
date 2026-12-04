"""Explicit PostgreSQL runtime selection; never auto-switch databases."""
from pathlib import Path
from sqlalchemy.engine import make_url
from .database import application_engine

MARKER_NAME = 'postgresql-active'
MARKER_CONTENT = 'postgresql\n'
_selected = None


def marker_active(data_dir):
    marker = Path(data_dir) / MARKER_NAME
    if not marker.exists():
        return False
    if not marker.is_file() or marker.read_text(encoding='utf-8') != MARKER_CONTENT:
        raise RuntimeError('Invalid GhostLead cutover marker. Inspect local recovery instructions.')
    return True


def activate_marker(data_dir):
    marker = Path(data_dir) / MARKER_NAME
    # Exclusive creation: never overwrite an existing marker.
    with marker.open('x', encoding='utf-8', newline='\n') as f:
        f.write(MARKER_CONTENT)


def select_postgres(engine, data_dir):
    global _selected
    if not marker_active(data_dir) or engine.dialect.name != 'postgresql' or _selected is not None:
        raise RuntimeError('PostgreSQL runtime selection refused.')
    u = engine.url
    if (u.drivername, u.username, u.host, u.port, u.database) != ('postgresql+psycopg', 'ghostlead_app', '127.0.0.1', 5432, 'ghostlead') or u.query:
        raise RuntimeError('Unexpected PostgreSQL runtime destination.')
    _selected = engine


def runtime_engine(url, data_dir):
    if _selected is not None:
        if not marker_active(data_dir):
            raise RuntimeError('PostgreSQL cutover marker missing.')
        return _selected
    if marker_active(data_dir):
        # Explicit isolated SQLite files remain usable for tests; the old live
        # default file and implicit/in-memory targets are refused after activation.
        u = make_url(url)
        if u.get_backend_name() == 'sqlite':
            if (not u.database or u.database == ':memory:' or u.query or
                    Path(u.database).resolve() == (Path(data_dir) / 'ghostlead.db').resolve()):
                raise RuntimeError('PostgreSQL is active. Use python -m app.launch_postgres serve.')
    return application_engine(url)
