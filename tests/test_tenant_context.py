from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from sqlalchemy import create_engine, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from app.tenant_context import CONTEXT_KEY, TenantContext, owner_context, authenticated_context
from hashlib import sha256

class Base(DeclarativeBase): pass
class Owner(Base):
    __tablename__='owners'
    id: Mapped[int]=mapped_column(primary_key=True)
    workspace: Mapped[str]=mapped_column(String(100))
class Token(Base):
    __tablename__='sessions'
    token: Mapped[str]=mapped_column(String(64),primary_key=True)
    expires: Mapped[int]=mapped_column(Integer)

COOKIE='isolated-test-token'
NOW=100
@pytest.fixture
def db():
    e=create_engine('sqlite://')
    Base.metadata.create_all(e)
    with Session(e) as s:
        s.add_all([Owner(id=1,workspace='Isolated test'),Token(token=sha256(COOKIE.encode()).hexdigest(),expires=101)])
        s.commit()
        yield s
    e.dispose()


def context(db,cookie=COOKIE,now=NOW):
    return authenticated_context(db,Token,Owner,cookie,now)


def test_authenticated_context(db):
    assert context(db)==TenantContext(1,1)
    assert db.info[CONTEXT_KEY]==TenantContext(1,1)

@pytest.mark.parametrize('cookie',['',None,'unknown','x'*129,123])
def test_invalid_cookie_clears_context(db,cookie):
    context(db)
    assert context(db,cookie) is None
    assert CONTEXT_KEY not in db.info

@pytest.mark.parametrize('now',[101,102])
def test_expired_session(db,now):
    assert context(db,now=now) is None


def test_deleted_owner(db):
    db.delete(db.get(Owner,1));db.commit()
    assert context(db) is None


def test_revoked_session(db):
    db.delete(db.get(Token,sha256(COOKIE.encode()).hexdigest()));db.commit()
    assert context(db) is None


def test_immutable_context(db):
    with pytest.raises(FrozenInstanceError): context(db).organization_id=2


def fake_pg(rows):
    s=MagicMock();s.get_bind.return_value.dialect.name='postgresql';s.execute.return_value.all.return_value=rows
    return s


def test_pg_context_server_mapping():
    s=fake_pg([(1,1)])
    assert owner_context(s,SimpleNamespace(id=1,workspace='Isolated'))==TenantContext(1,1)
    query,params=s.execute.call_args.args
    assert 'public.organizations' in str(query)
    assert params=={'owner_id':1,'workspace':'Isolated'}

@pytest.mark.parametrize('rows',[[],[(2,1)],[(1,2)],[(1,1),(1,1)]])
def test_pg_missing_or_invalid_mapping(rows):
    assert owner_context(fake_pg(rows),SimpleNamespace(id=1,workspace='Isolated')) is None


def test_wrong_owner_never_queries_database():
    s=fake_pg([(1,1)])
    assert owner_context(s,SimpleNamespace(id=2,workspace='Isolated')) is None
    s.execute.assert_not_called()


def test_unknown_database_refused():
    s=fake_pg([(1,1)]);s.get_bind.return_value.dialect.name='mysql'
    assert owner_context(s,SimpleNamespace(id=1,workspace='Isolated')) is None


def test_api_context_and_untrusted_selectors(monkeypatch,tmp_path):
    import importlib
    from fastapi.testclient import TestClient
    from app.database import application_engine
    url='sqlite:///'+(tmp_path/'api.sqlite3').as_posix()
    monkeypatch.setenv('GHOSTLEAD_DATABASE_URL',url)
    main=importlib.import_module('app.main')
    e=application_engine(url)
    main.Base.metadata.create_all(e)
    monkeypatch.setattr(main,'engine',e)
    monkeypatch.setattr(main,'SECURE',False)
    try:
        with TestClient(main.app,headers={'x-ghostlead-request':'1','x-organization-id':'2','x-owner-id':'99'}) as c:
            route='/api/organization-context?organization_id=2&owner_id=99'
            assert c.get(route).status_code==401
            creds={'email':'tenant-test@example.invalid','password':'isolated-context-password','workspace':'Test only'}
            assert c.post('/api/setup',json=creds).status_code==200
            assert c.get(route).json()=={'owner_id':1,'organization_id':1,'tenant_isolation_enabled':False}
            assert c.get('/api/session').json()=={'configured':True,'authenticated':True,'workspace':'Test only','email':creds['email']}
            assert c.get('/api/workspace').status_code==200
            assert c.post('/api/logout').status_code==200
            assert c.get(route).status_code==401
            assert c.post('/api/login',json=creds).status_code==200
            assert c.get(route).json()['organization_id']==1
            assert c.post('/api/setup',json=creds).status_code==409
    finally:
        e.dispose()


def test_launcher_requires_organization_before_selecting_engine(monkeypatch,tmp_path):
    from unittest.mock import patch
    from app import launch_postgres as lp
    import sys
    monkeypatch.delitem(sys.modules,'app.main',raising=False)
    monkeypatch.setattr(lp,'DATA',tmp_path)
    (tmp_path/'postgresql-active').write_text('postgresql\n')
    e=MagicMock()
    with patch.object(lp,'read_only_check',side_effect=lp.CutoverError('schema not ready')) as check,patch.object(lp,'select_postgres') as select:
        with pytest.raises(lp.CutoverError,match='schema not ready'): lp.serve(e)
        check.assert_called_once_with(e,require_organization=True)
        select.assert_not_called()
