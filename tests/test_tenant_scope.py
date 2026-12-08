"""Synthetic ownership fixtures only; never connect to the live workspace."""
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, Integer, String, text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.dialects import postgresql
from app.tenant_context import CONTEXT_KEY, TenantContext
from app.tenant_scope import (MODELS, SITE_CHILDREN, ROOTS, context, scope, ownership_clause,
                              scoped_select, scoped_get, scoped_update, scoped_delete, add_record)

class Base(DeclarativeBase): pass
class Site(Base):
    __tablename__='sites'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String)
class ImportLog(Base):
    __tablename__='imports'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String)
class Monitor(Base):
    __tablename__='monitors'
    id: Mapped[int]=mapped_column(primary_key=True)
    site_id: Mapped[int]=mapped_column(Integer)
class Run(Base):
    __tablename__='runs'
    id: Mapped[int]=mapped_column(primary_key=True)
    monitor_id: Mapped[int]=mapped_column(Integer)

models={'sites':Site,'imports':ImportLog,'monitors':Monitor,'runs':Run}
for name in sorted(SITE_CHILDREN-{'monitors'}):
    models[name]=type('Fixture_'+name,(Base,),{'__tablename__':name,'__module__':__name__,
                     '__annotations__':{'id':Mapped[int],'site_id':Mapped[int]},
                     'id':mapped_column(primary_key=True),'site_id':mapped_column(Integer)})

class PgScopeFixture:
    """Execute PostgreSQL-shaped scope predicates on a disposable SQLite schema.
    The real PostgreSQL dialect, grants, and concurrency are not exercised here.
    """
    def __init__(self,s): self.s=s;self.info=s.info
    def get_bind(self): return SimpleNamespace(dialect=SimpleNamespace(name='postgresql'))
    def __getattr__(self,key): return getattr(self.s,key)

@pytest.fixture
def db():
    e=create_engine('sqlite://')
    Base.metadata.create_all(e)
    with e.begin() as c:
        for n in ROOTS:
            c.execute(text(f'ALTER TABLE {n} ADD COLUMN organization_id INTEGER NOT NULL DEFAULT 1'))
            c.execute(text(f"INSERT INTO {n}(id,name,organization_id) VALUES(1,'one',1),(2,'two',2)"))
        for n in SITE_CHILDREN:
            c.execute(text(f'INSERT INTO {n}(id,site_id) VALUES(1,1),(2,2),(3,999)'))
        c.execute(text('INSERT INTO runs(id,monitor_id) VALUES(1,1),(2,2),(3,3)'))
    with Session(e) as s:
        s.info[CONTEXT_KEY]=TenantContext(1,1)
        yield PgScopeFixture(s)
    e.dispose()

@pytest.mark.parametrize('name',sorted(MODELS))
def test_all_workspace_models_filter_foreign_records(db,name):
    model=models[name]
    assert [r.id for r in db.scalars(scoped_select(db,model))]==[1]
    assert scoped_get(db,model,1).id==1
    assert scoped_get(db,model,2) is None
    if name not in ROOTS: assert scoped_get(db,model,3) is None
    stmt=scoped_select(db,model)
    assert 'organization_id' in str(stmt.compile(dialect=postgresql.dialect()))

@pytest.mark.parametrize('name',sorted(MODELS))
def test_scoped_delete_cannot_delete_foreign_record(db,name):
    model=models[name]
    assert db.execute(scoped_delete(db,model).where(model.id==2)).rowcount==0
    assert db.s.get(model,2) is not None

@pytest.mark.parametrize('name',sorted(ROOTS))
def test_root_insert_sets_server_organization(db,name):
    model=models[name]
    obj=add_record(db,model(name='new'),site_model=Site,monitor_model=Monitor)
    assert db.scalar(text(f'SELECT organization_id FROM {name} WHERE id=:id'),{'id':obj.id})==1

@pytest.mark.parametrize('name',sorted(SITE_CHILDREN))
def test_child_insert_refuses_foreign_site(db,name):
    with pytest.raises(HTTPException) as exc:
        add_record(db,models[name](site_id=2),site_model=Site,monitor_model=Monitor)
    assert exc.value.status_code==404

def test_run_insert_refuses_foreign_monitor(db):
    with pytest.raises(HTTPException) as exc:
        add_record(db,Run(monitor_id=2),site_model=Site,monitor_model=Monitor)
    assert exc.value.status_code==404

def test_scoped_update_cannot_update_foreign_record(db):
    assert db.execute(scoped_update(db,Site).where(Site.id==2).values(name='changed')).rowcount==0
    assert db.s.get(Site,2).name=='two'

def test_scope_fails_closed_without_context(db):
    db.info.clear()
    with pytest.raises(HTTPException) as exc: scoped_select(db,Site)
    assert exc.value.status_code==401

@pytest.mark.parametrize('ctx',[TenantContext(2,1),TenantContext(1,2),{'owner_id':1,'organization_id':1}])
def test_invalid_context_refused(db,ctx):
    db.info[CONTEXT_KEY]=ctx
    with pytest.raises(HTTPException): scoped_select(db,Site)

def test_unknown_model_refused(db):
    with pytest.raises(ValueError): scoped_select(db,SimpleNamespace(__tablename__='owners'))

def test_sqlite_legacy_context_required(db):
    assert str(scope(db.s,Site))=='true'
    db.s.info.clear()
    with pytest.raises(HTTPException):scope(db.s,Site)
