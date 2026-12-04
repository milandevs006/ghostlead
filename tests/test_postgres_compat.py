from unittest.mock import MagicMock, patch
import pytest
pytest.importorskip('alembic')
from app.postgres_compat import (compat_url, compat_engine, identity, provision_test,
                                 run, CheckError, DB, ROLES)

@pytest.mark.parametrize('role',ROLES)
def test_fixed_test_destination(role):
    u=compat_url(role,'a@:/% secret')
    assert (u.host,u.port,u.database,u.username)==('127.0.0.1',5432,DB,role)
    assert u.password=='a@:/% secret' and u.password not in str(u)

@pytest.mark.parametrize('role,password',[('postgres','test'),('ghostlead_app','')])
def test_reject_credentials(role,password):
    with pytest.raises(CheckError): compat_url(role,password)

@pytest.mark.parametrize('key,value',[('db','ghostlead'),('role','postgres'),('owner','postgres'),('privileged',True),('usage',False),('can_create',True)])
def test_identity_fail_closed(key,value):
    row=dict(db=DB,role=ROLES[1],owner=ROLES[0],privileged=False,usage=True,can_create=False)
    row[key]=value
    c=MagicMock(); c.execute.return_value.mappings.return_value.one.return_value=row
    with pytest.raises(CheckError): identity(c,ROLES[1])

@pytest.mark.parametrize('role',ROLES)
def test_identity_accepts_test_roles(role):
    c=MagicMock(); c.execute.return_value.mappings.return_value.one.return_value=dict(db=DB,role=role,owner=ROLES[0],privileged=False,usage=True,can_create=role==ROLES[0])
    identity(c,role)

def test_provision_refuses_existing_tables():
    e=MagicMock()
    with patch('app.postgres_compat.identity'),patch('app.postgres_compat.inspect') as i,patch('app.postgres_compat.command.upgrade') as up:
        i.return_value.get_table_names.return_value=['owners']
        with pytest.raises(CheckError,match='already has tables'): provision_test(e)
        up.assert_not_called()

def test_runtime_engine_is_fixed():
    with patch('app.postgres_compat.create_engine') as c:
        compat_engine(ROLES[1],'test')
        args,kwargs=c.call_args
        assert args[0].database==DB and kwargs['hide_parameters']

def test_reject_loaded_app_before_connection():
    with patch.dict('sys.modules',{'app.main':MagicMock()}),patch('app.postgres_compat.compat_engine') as e:
        with pytest.raises(CheckError,match='fresh Python'): run('test','test')
        e.assert_not_called()
