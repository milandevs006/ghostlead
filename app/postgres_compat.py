"""Explicit isolated PostgreSQL API compatibility check; never targets ghostlead."""
import argparse
import base64
import getpass
import importlib
import json
import os
import secrets
import sys
import tempfile
import warnings
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import URL
from fastapi.testclient import TestClient
from .migrate_postgres import (TABLES, SEQUENCE_TABLES, VERSION_TABLE, REVISION,
                               migration_config, permissions_ok)
from alembic import command

DB = 'ghostlead_compat'
ROLES = ('ghostlead_migrator', 'ghostlead_app')

class CheckError(RuntimeError):
    pass


def require(condition, label):
    if not condition:
        raise CheckError(label)


def compat_url(role, password):
    require(role in ROLES and bool(password), 'Invalid compatibility credentials.')
    return URL.create('postgresql+psycopg', username=role, password=password,
                      host='127.0.0.1', port=5432, database=DB)


def compat_engine(role, password):
    return create_engine(compat_url(role, password), hide_parameters=True,
                         pool_pre_ping=True, connect_args={'connect_timeout': 5,
                         'options': '-c statement_timeout=15000 -c lock_timeout=5000 -c search_path=public,pg_catalog'})


def identity(conn, role):
    row = conn.execute(text('''SELECT current_database() AS db, current_user AS role,
        pg_get_userbyid(d.datdba) AS owner,
        r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls AS privileged,
        has_schema_privilege(current_user,'public','USAGE') AS usage,
        has_schema_privilege(current_user,'public','CREATE') AS can_create
        FROM pg_database d, pg_roles r WHERE d.datname=current_database() AND r.rolname=current_user''')).mappings().one()
    require(row['db']==DB and row['role']==role and row['owner']==ROLES[0]
            and not row['privileged'] and row['usage'] and row['can_create']==(role==ROLES[0]),
            'Compatibility database identity or privileges mismatch.')


def provision_test(engine):
    with engine.begin() as conn:
        identity(conn, ROLES[0])
        require(conn.scalar(text('SELECT pg_try_advisory_xact_lock(40901501)')), 'Compatibility provisioning locked.')
        existing = set(inspect(conn).get_table_names(schema='public'))
        require(not existing, 'Test database already has tables. Use a newly created empty ghostlead_compat database.')
        command.upgrade(migration_config(conn), REVISION)
        for name in TABLES:
            conn.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{name} TO ghostlead_app'))
        for name in SEQUENCE_TABLES:
            conn.execute(text(f'GRANT USAGE, SELECT ON SEQUENCE public.{name}_id_seq TO ghostlead_app'))
        require(set(inspect(conn).get_table_names(schema='public')) == set(TABLES)|{VERSION_TABLE}, 'Schema inventory mismatch.')
        require(conn.scalar(text('SELECT version_num FROM public.alembic_version')) == REVISION, 'Revision mismatch.')
        require(permissions_ok(conn), 'Application permissions mismatch.')


def exercise_api(main, engine):
    """Real API calls, no HTTP listener; all database calls use the supplied engine."""
    checks=[]
    headers={'x-ghostlead-request':'1'}
    password=secrets.token_urlsafe(24)
    credentials={'email':'compat@example.invalid','password':password,'workspace':'Isolated compatibility test'}
    site_url='https://example.com'
    stamp='2026-01-01T00:00:00Z'
    with patch.object(main,'engine',engine), patch.object(main,'SECURE',False), \
         patch.object(main.dv,'lookup_txt',return_value='matched'), \
         patch.object(main.di,'collect',return_value={'hostname':'example.com','fixture':True}), \
         patch.object(main.ns,'resolve_addresses',return_value=('93.184.216.34',)), \
         TestClient(main.app,headers=headers) as client:
        def req(method,path,code=200,**kwargs):
            r=client.request(method,path,**kwargs)
            require(r.status_code==code, f'{method} {path} expected HTTP {code}, received {r.status_code}.')
            return r.json()
        def workspace(): return req('GET','/api/workspace')
        def record(kind, row, code=200): return req('POST','/api/records/'+kind,code,json=row)
        req('GET','/api/workspace',401)
        require(not req('GET','/api/session')['configured'],'Unexpected existing account.')
        req('POST','/api/setup',json=credentials)
        require(req('GET','/api/session')['authenticated'],'Setup session failed.')
        req('POST','/api/logout'); req('GET','/api/workspace',401)
        req('POST','/api/login',401,json={**credentials,'password':'invalid-password'})
        req('POST','/api/login',json=credentials)
        checks.append('authentication_and_sessions')
        site=record('websites',{'name':'Compatibility fixture','url':site_url})['id']
        record('websites',{'name':'Duplicate','url':site_url},409)
        mon=record('monitors',{'website_url':site_url,'name':'Contact','kind':'Contact form'})['id']
        record('runs',{'website_url':site_url,'monitor_name':'Contact','observed_at':stamp,'status':'passed','latency_ms':42})
        record('lead_events',{'website_url':site_url,'event_key':'compat-1','stage':'source','observed_at':stamp})
        record('lead_events',{'website_url':site_url,'event_key':'compat-1','stage':'destination','observed_at':stamp})
        w=workspace()
        require(w['websites'][0]['id']==site and w['monitors'][0]['id']==mon and len(w['runs'])==1 and len(w['lead_events'])==2,'Workspace readback mismatch.')
        checks.append('record_creation_and_analytics_inputs')
        req('POST','/api/import/websites',400,json={'filename':'rollback.csv','content':'name,url\nTransient,https://rollback.example.com\nDuplicate,https://example.com\n'})
        require(len(workspace()['websites'])==1,'CSV rollback left partial records.')
        req('POST','/api/import/websites',json={'filename':'valid.csv','content':'name,url\nImported,https://imported.example.com\n'})
        require(len(workspace()['websites'])==2 and len(workspace()['imports'])==1,'CSV commit mismatch.')
        payload={'filename':'preview.csv','encoded':base64.b64encode(b'name,url\nPreview,https://preview.example.com\n').decode()}
        require(req('POST','/api/file-import/websites/preview',json=payload)['saved'] is False,'Preview unexpectedly saved.')
        require(len(workspace()['websites'])==2,'Preview changed workspace.')
        checks.append('imports_and_transaction_rollback')
        path=f'/api/journeys/{site}'
        graph={'revision':0,'nodes':[{'id':'n1','kind':'website','label':'Site','x':0,'y':0}], 'edges':[]}
        require(req('PUT',path,json=graph)['revision']==1,'Journey insert failed.')
        require(req('PUT',path,json={**graph,'revision':1})['revision']==2,'Journey update failed.')
        req('PUT',path,409,json=graph)
        require(req('GET',path)['revision']==2,'Journey readback failed.')
        checks.append('journey_update_and_revision_conflict')
        req('POST',f'/api/verification/{site}/challenge',json={'authorized':True})
        require(req('POST',f'/api/verification/{site}/check')['status']=='verified','Mock proof check failed.')
        req('POST',f'/api/intelligence/{site}/lookup')
        require(len(req('GET',f'/api/intelligence/{site}')['history'])==1,'DNS history readback failed.')
        safety=req('POST',f'/api/safety/{site}/preflight')
        require(safety['http_enabled'] is False and safety['history'][0]['outcome']=='passed','Mock preflight mismatch.')
        checks.append('domain_dns_safety_storage_mocked_network')
        req('DELETE',f'/api/records/websites/{site}')
        with engine.connect() as conn:
            for name in ('monitors','runs','lead_events','journey_layouts','domain_proofs','dns_snapshots','safety_audits'):
                require(conn.scalar(text(f'SELECT count(*) FROM {name}'))==0,f'Cascade failure: {name}.')
        checks.append('foreign_key_cascades')
        req('POST','/api/logout'); req('GET','/api/workspace',401)
    return checks


def run(migrator_password, app_password):
    # Refuse before importing the app if a live module was already loaded.
    require('app.main' not in sys.modules, 'Run in a fresh Python process.')
    migrator=compat_engine(ROLES[0],migrator_password)
    runtime=compat_engine(ROLES[1],app_password)
    try:
        # Validate runtime credentials before the migration writes any objects.
        with runtime.connect() as conn: identity(conn,ROLES[1])
        provision_test(migrator)
        with runtime.connect() as conn:
            identity(conn,ROLES[1]); require(permissions_ok(conn),'Runtime permissions mismatch.')
            for name in TABLES:
                require(conn.scalar(text(f'SELECT count(*) FROM public.{name}'))==0,'Test schema unexpectedly populated.')
        # Import-time DDL is deliberately confined to a temporary SQLite file.
        # API database sessions then use the restricted PostgreSQL engine.
        with tempfile.TemporaryDirectory(prefix='ghostlead-compat-') as tmp:
            url='sqlite:///'+(Path(tmp)/'bootstrap.sqlite3').as_posix()
            with patch.dict(os.environ,{'GHOSTLEAD_DATABASE_URL':url}):
                main=importlib.import_module('app.main')
                bootstrap=main.engine
                try: checks=exercise_api(main,runtime)
                finally: bootstrap.dispose()
        return {'database':DB,'revision':REVISION,'permissions_verified':True,
                'checks':checks,'passed':True,'fixture_records_retained_in_test_database':True}
    finally:
        runtime.dispose(); migrator.dispose()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-isolated-test',action='store_true',required=True,
                   help='Acknowledges that test fixture rows will be written only to ghostlead_compat.')
    p.parse_args()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            migrator=getpass.getpass('Password for ghostlead_migrator: ')
            runtime=getpass.getpass('Password for ghostlead_app: ')
        result=run(migrator,runtime)
    except CheckError as exc:
        print(str(exc),file=sys.stderr); return 1
    except (Exception,KeyboardInterrupt):
        print('Compatibility run failed. No database credentials or response bodies displayed. Inspect only ghostlead_compat; do not reset ghostlead.',file=sys.stderr); return 1
    print(json.dumps(result,indent=2)); return 0

if __name__=='__main__': raise SystemExit(main())
