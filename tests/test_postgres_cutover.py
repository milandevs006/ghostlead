from unittest.mock import MagicMock, patch
from pathlib import Path
import pytest
pytest.importorskip('alembic')
from sqlalchemy.engine import URL
from app import runtime_database as rd
from app import launch_postgres as lp

@pytest.fixture(autouse=True)
def reset(monkeypatch):
    monkeypatch.setattr(rd, '_selected', None)

def engine_mock(**kwargs):
    e = MagicMock(); e.dialect.name = 'postgresql'
    e.url = URL.create('postgresql+psycopg', username='ghostlead_app', password='test', host='127.0.0.1', port=5432, database='ghostlead', **kwargs)
    return e

def test_default_sqlite_before_activation(tmp_path):
    e = rd.runtime_engine('sqlite:///'+str(tmp_path/'ghostlead.db'), tmp_path)
    assert e.dialect.name == 'sqlite'; e.dispose()

def test_marker_exclusive(tmp_path):
    assert not rd.marker_active(tmp_path)
    rd.activate_marker(tmp_path); assert rd.marker_active(tmp_path)
    with pytest.raises(FileExistsError): rd.activate_marker(tmp_path)

def test_bad_marker(tmp_path):
    (tmp_path/rd.MARKER_NAME).write_text('unknown')
    with pytest.raises(RuntimeError): rd.marker_active(tmp_path)

def test_legacy_default_refused(tmp_path):
    rd.activate_marker(tmp_path)
    with pytest.raises(RuntimeError, match='PostgreSQL is active'):
        rd.runtime_engine('sqlite:///'+str(tmp_path/'ghostlead.db'),tmp_path)
    assert not (tmp_path/'ghostlead.db').exists()

def test_isolated_sqlite_allowed(tmp_path):
    rd.activate_marker(tmp_path)
    e=rd.runtime_engine('sqlite:///'+str(tmp_path/'test.db'),tmp_path)
    assert e.dialect.name=='sqlite'; e.dispose()

def test_selection_requires_marker(tmp_path):
    with pytest.raises(RuntimeError): rd.select_postgres(engine_mock(),tmp_path)

def test_selection_is_explicit(tmp_path):
    rd.activate_marker(tmp_path); e=engine_mock()
    rd.select_postgres(e,tmp_path)
    assert rd.runtime_engine('sqlite:///'+str(tmp_path/'ghostlead.db'),tmp_path) is e
    with pytest.raises(RuntimeError): rd.select_postgres(e,tmp_path)

def test_wrong_destination_refused(tmp_path):
    rd.activate_marker(tmp_path); e=engine_mock(); e.url=e.url.set(database='ghostlead_compat')
    with pytest.raises(RuntimeError): rd.select_postgres(e,tmp_path)

def test_credentials_not_in_command():
    with patch('app.launch_postgres.create_engine') as c:
        lp.runtime_pg('a@:/% test')
        args,kw=c.call_args; u=args[0]
        assert (u.username,u.host,u.database)==('ghostlead_app','127.0.0.1','ghostlead')
        assert u.password not in str(u) and kw['hide_parameters']

def test_activation_validates_first(tmp_path,monkeypatch):
    data=tmp_path/'data';data.mkdir();source=data/'ghostlead.db';source.touch();snap=tmp_path/'copy.sqlite3';snap.touch()
    monkeypatch.setattr(lp,'DATA',data);monkeypatch.setattr(lp,'SOURCE',source)
    monkeypatch.setattr(lp,'ROOT',tmp_path/'repo')
    with patch('app.launch_postgres.read_only_check',side_effect=lp.CutoverError('mismatch')):
        with pytest.raises(lp.CutoverError):lp.activate(MagicMock(),snap)
    assert not rd.marker_active(data)
    with patch('app.launch_postgres.read_only_check',return_value={'owners':1}) as check:
        assert lp.activate(MagicMock(),snap)['row_parity']
        check.assert_called_once()
    assert rd.marker_active(data)

def test_row_compare_order_and_content():
    from sqlalchemy import MetaData, Table, Column, Integer, String
    t=Table('test',MetaData(),Column('id',Integer,primary_key=True),Column('name',String))
    a=[{'id':2,'name':'B'},{'id':1,'name':'A'}]
    assert lp.compare_rows(a,list(reversed(a)),t)
    assert not lp.compare_rows(a,[{'id':2,'name':'B'},{'id':1,'name':'changed'}],t)

def test_serve_without_marker(tmp_path,monkeypatch):
    monkeypatch.setattr(lp,'DATA',tmp_path)
    with patch('app.launch_postgres.read_only_check') as check:
        with pytest.raises(lp.CutoverError):lp.serve(MagicMock())
        check.assert_not_called()
