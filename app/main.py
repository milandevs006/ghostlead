"""GhostLead: local-first lead integrity workspace. No seed data or outbound scans."""
import csv, hashlib, io, os, secrets, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import FastAPI, Request, HTTPException, Depends, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import String, Integer, Text, ForeignKey, UniqueConstraint, select, func, delete
from .runtime_database import runtime_engine
from .tenant_context import CONTEXT_KEY, owner_context, authenticated_context
from .tenant_scope import scoped_select, scoped_get, scoped_update, scoped_delete, add_record
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)
DB_URL = os.getenv('GHOSTLEAD_DATABASE_URL', f'sqlite:///{DATA / "ghostlead.db"}')
engine = runtime_engine(DB_URL, DATA)
class Base(DeclarativeBase): pass
class Owner(Base):
    __tablename__='owners'
    id: Mapped[int]=mapped_column(primary_key=True)
    email: Mapped[str]=mapped_column(String(254), unique=True)
    password_hash: Mapped[str]=mapped_column(Text)
    workspace: Mapped[str]=mapped_column(String(100))
class LoginSession(Base):
    __tablename__='sessions'
    token: Mapped[str]=mapped_column(String(64), primary_key=True)
    expires: Mapped[int]=mapped_column(Integer)
class Site(Base):
    __tablename__='sites'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120))
    url: Mapped[str]=mapped_column(String(2048), unique=True)
    created_at: Mapped[str]=mapped_column(String(32))
class Monitor(Base):
    __tablename__='monitors'
    __table_args__=(UniqueConstraint('site_id','name'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    site_id: Mapped[int]=mapped_column(ForeignKey('sites.id',ondelete='CASCADE'))
    name: Mapped[str]=mapped_column(String(120))
    kind: Mapped[str]=mapped_column(String(50))
class Run(Base):
    __tablename__='runs'
    __table_args__=(UniqueConstraint('monitor_id','observed_at'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    monitor_id: Mapped[int]=mapped_column(ForeignKey('monitors.id',ondelete='CASCADE'))
    observed_at: Mapped[str]=mapped_column(String(32))
    status: Mapped[str]=mapped_column(String(20))
    latency_ms: Mapped[int|None]=mapped_column(Integer, nullable=True)
    detail: Mapped[str]=mapped_column(Text,default='')
class LeadEvent(Base):
    __tablename__='lead_events'
    __table_args__=(UniqueConstraint('site_id','event_key','stage'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    site_id: Mapped[int]=mapped_column(ForeignKey('sites.id',ondelete='CASCADE'))
    event_key: Mapped[str]=mapped_column(String(150))
    stage: Mapped[str]=mapped_column(String(20))
    observed_at: Mapped[str]=mapped_column(String(32))
class ImportLog(Base):
    __tablename__='imports'
    id: Mapped[int]=mapped_column(primary_key=True)
    kind: Mapped[str]=mapped_column(String(40))
    filename: Mapped[str]=mapped_column(String(250))
    rows: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[str]=mapped_column(String(32))
if engine.dialect.name == 'sqlite':
    Base.metadata.create_all(engine)
app=FastAPI(title='GhostLead',version='0.4.0-alpha.9',docs_url=None,redoc_url=None,openapi_url=None)
app.mount('/static',StaticFiles(directory=ROOT/'app/static'),name='static')
ph=PasswordHasher()
COOKIE='ghostlead_session'
SECURE=os.getenv('GHOSTLEAD_SECURE_COOKIE','0')=='1'

def now(): return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
def timestamp(v):
    try:
        d=datetime.fromisoformat(str(v).replace('Z','+00:00'))
        if d.tzinfo is None: raise ValueError()
        return d.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
    except (ValueError,TypeError,OverflowError): raise ValueError('Use an ISO 8601 date/time with timezone, e.g. YYYY-MM-DDTHH:MM:SSZ.')
def clean(v,maxlen,label):
    v=str(v or '').strip()
    if not v or len(v)>maxlen: raise ValueError(f'{label} must be 1–{maxlen} characters.')
    return v
def url(v):
    v=clean(v,2048,'Website URL')
    try:
        p=urlsplit(v)
        if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.fragment or any(c.isspace() for c in v): raise ValueError()
        _=p.port
    except ValueError: raise ValueError('Enter a valid HTTP(S) URL without credentials or fragments.')
    return v.rstrip('/')
def db():
    with Session(engine) as s: yield s
def digest(t): return hashlib.sha256(t.encode()).hexdigest()
def logged(r:Request,s:Session):
    return authenticated_context(s, LoginSession, Owner, r.cookies.get(COOKIE,''), time.time()) is not None
def auth(r:Request,s:Session=Depends(db)):
    if not logged(r,s): raise HTTPException(401,'Sign in to continue.')
    return s

def login_cookie(response,s):
    if owner_context(s, s.get(Owner,1)) is None:
        raise HTTPException(401,'Sign in to continue.')
    t=secrets.token_urlsafe(32); s.execute(delete(LoginSession).where(LoginSession.expires<=int(time.time())))
    s.add(LoginSession(token=digest(t),expires=int(time.time())+86400*7)); s.commit()
    response.set_cookie(COOKIE,t,httponly=True,samesite='strict',secure=SECURE,max_age=86400*7,path='/')
@app.middleware('http')
async def guard(r:Request,call_next):
    # Custom same-origin header prevents cross-site form submissions; no CORS enabled.
    if r.method not in ('GET','HEAD','OPTIONS'):
        if r.headers.get('x-ghostlead-request')!='1' or r.headers.get('sec-fetch-site')=='cross-site': return JSONResponse({'detail':'Request origin not allowed.'},403)
        if int(r.headers.get('content-length','0') or 0)>2_100_000: return JSONResponse({'detail':'Request exceeds 2 MB.'},413)
    res=await call_next(r)
    res.headers['X-Content-Type-Options']='nosniff'; res.headers['X-Frame-Options']='DENY'; res.headers['Referrer-Policy']='no-referrer'
    res.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if r.url.path.startswith('/api') or r.url.path=='/': res.headers['Cache-Control']='no-store'
    return res
@app.exception_handler(ValueError)
async def bad_value(r,e):return JSONResponse({'detail':str(e)},400)
@app.exception_handler(IntegrityError)
async def duplicate(r,e):return JSONResponse({'detail':'Duplicate record or invalid reference. No changes saved.'},409)
@app.get('/')
def index():return FileResponse(ROOT/'app/static/index.html')
@app.get('/api/session')
def session_state(r:Request,s:Session=Depends(db)):
    ok=logged(r,s); owner=s.get(Owner,1)
    return {'configured':bool(owner),'authenticated':ok,'workspace':owner.workspace if ok else None,'email':owner.email if ok else None}
@app.get('/api/organization-context')
def organization_context(s:Session=Depends(auth)):
    context=s.info[CONTEXT_KEY]
    return {'owner_id':context.owner_id,'organization_id':context.organization_id,
            'tenant_isolation_enabled':False}

class Credentials(BaseModel):
    email:str=Field(max_length=254); password:str=Field(max_length=256); workspace:str=''
@app.post('/api/setup')
def setup(p:Credentials,response:Response,s:Session=Depends(db)):
    if s.get_bind().dialect.name != 'sqlite' or s.get(Owner,1):raise HTTPException(409,'Workspace already configured.')
    email=clean(p.email,254,'Email').lower()
    if '@' not in email or email.startswith('@') or email.endswith('@'):raise ValueError('Enter a valid email address.')
    if len(p.password)<12:raise ValueError('Use a password of at least 12 characters.')
    s.add(Owner(id=1,email=email,password_hash=ph.hash(p.password),workspace=clean(p.workspace,100,'Workspace name'))); s.commit(); login_cookie(response,s);return {'ok':True}
# Simple local-process throttle. Public production requires stronger distributed rate limiting.
ATTEMPTS={}
@app.post('/api/login')
def login(p:Credentials,r:Request,response:Response,s:Session=Depends(db)):
    ip=r.client.host if r.client else 'local'; t=time.time(); tries=[x for x in ATTEMPTS.get(ip,[]) if t-x<300]
    if len(tries)>=8:raise HTTPException(429,'Too many attempts. Try again in five minutes.')
    owner=s.get(Owner,1); ok=False
    if owner and owner.email==p.email.strip().lower():
        try:ok=ph.verify(owner.password_hash,p.password)
        except (VerificationError,InvalidHashError):pass
    if not ok:ATTEMPTS[ip]=tries+[t];raise HTTPException(401,'Invalid email or password.')
    ATTEMPTS.pop(ip,None);login_cookie(response,s);return {'ok':True}
@app.post('/api/logout')
def logout(r:Request,response:Response,s:Session=Depends(auth)):
    s.execute(delete(LoginSession).where(LoginSession.token==digest(r.cookies[COOKIE])));s.commit();response.delete_cookie(COOKIE,path='/');return {'ok':True}
KINDS=['Contact form','Booking flow','CRM delivery','Webhook','Website availability','Other']
STATUSES=['passed','failed','inconclusive']
HEADERS={'websites':['name','url'],'monitors':['website_url','name','kind'],'runs':['website_url','monitor_name','observed_at','status','latency_ms','detail'],'lead_events':['website_url','event_key','stage','observed_at']}
def get_site(s,v):
    x=s.scalar(scoped_select(s, Site).where(Site.url==url(v)))
    if not x:raise ValueError('Website does not exist. Add or import it first.')
    return x
def get_monitor(s,row):
    site=get_site(s,row.get('website_url'));x=s.scalar(scoped_select(s, Monitor).where(Monitor.site_id==site.id,Monitor.name==clean(row.get('monitor_name'),120,'Monitor name')))
    if not x:raise ValueError('Monitor does not exist. Add or import it first.')
    return x
def insert(s,kind,row):
    if kind=='websites':obj=Site(name=clean(row.get('name'),120,'Name'),url=url(row.get('url')),created_at=now())
    elif kind=='monitors':
        k=row.get('kind');
        if k not in KINDS:raise ValueError('Invalid monitor kind.')
        obj=Monitor(site_id=get_site(s,row.get('website_url')).id,name=clean(row.get('name'),120,'Monitor name'),kind=k)
    elif kind=='runs':
        status=row.get('status');
        if status not in STATUSES:raise ValueError('Status must be passed, failed or inconclusive.')
        latency=row.get('latency_ms');latency=int(latency) if latency not in (None,'') else None
        if latency is not None and not 0<=latency<=86400000:raise ValueError('Invalid latency in milliseconds.')
        detail=str(row.get('detail') or '')
        if len(detail)>2000:raise ValueError('Detail exceeds 2000 characters.')
        obj=Run(monitor_id=get_monitor(s,row).id,observed_at=timestamp(row.get('observed_at')),status=status,latency_ms=latency,detail=detail)
    elif kind=='lead_events':
        stage=row.get('stage');
        if stage not in ('source','destination'):raise ValueError('Stage must be source or destination.')
        obj=LeadEvent(site_id=get_site(s,row.get('website_url')).id,event_key=clean(row.get('event_key'),150,'Event key'),stage=stage,observed_at=timestamp(row.get('observed_at')))
    else:raise ValueError('Unknown record type.')
    return add_record(s,obj,site_model=Site,monitor_model=Monitor)
@app.post('/api/records/{kind}')
def create_record(kind:str,row:dict,s:Session=Depends(auth)):
    obj=insert(s,kind,row);id=obj.id;s.commit();return {'id':id}
class CSVImport(BaseModel):
    filename:str=Field(max_length=250); content:str=Field(max_length=2_000_000)
@app.post('/api/import/{kind}')
def import_csv(kind:str,p:CSVImport,s:Session=Depends(auth)):
    if kind not in HEADERS:raise HTTPException(404,'Unknown import type.')
    reader=csv.DictReader(io.StringIO(p.content.lstrip('\ufeff')),strict=True)
    if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)) or set(reader.fieldnames)!=set(HEADERS[kind]):raise ValueError('CSV headers must match: '+', '.join(HEADERS[kind]))
    count=0
    try:
        for row in reader:
            if None in row or any(v is None for v in row.values()):raise ValueError('Wrong number of fields.')
            if not any(v.strip() for v in row.values()):continue
            count+=1
            if count>10000:raise ValueError('Maximum 10,000 rows per import.')
            insert(s,kind,row)
        if not count:raise ValueError('File has no data rows.')
    except (ValueError,IntegrityError,csv.Error) as e:
        s.rollback();raise ValueError(f'CSV line {reader.line_num}: '+('Duplicate record or invalid reference.' if isinstance(e,IntegrityError) else str(e))+' Entire import rolled back.')
    add_record(s,ImportLog(kind=kind,filename=p.filename,rows=count,created_at=now()),site_model=Site,monitor_model=Monitor);s.commit();return {'rows':count}

def serialize(x):return {c.name:getattr(x,c.name) for c in x.__table__.columns}
@app.get('/api/workspace')
def workspace(s:Session=Depends(auth)):
    sites=[serialize(x) for x in s.scalars(scoped_select(s, Site).order_by(Site.id))]; monitors=[serialize(x) for x in s.scalars(scoped_select(s, Monitor).order_by(Monitor.id))]
    runs=[serialize(x) for x in s.scalars(scoped_select(s, Run).order_by(Run.observed_at.desc(),Run.id.desc()))]; events=[serialize(x) for x in s.scalars(scoped_select(s, LeadEvent).order_by(LeadEvent.observed_at.desc()))]
    imports=[serialize(x) for x in s.scalars(scoped_select(s, ImportLog).order_by(ImportLog.id.desc()))]
    return {'websites':sites,'monitors':monitors,'runs':runs,'lead_events':events,'imports':imports,'kinds':KINDS,'headers':HEADERS}
@app.delete('/api/records/{kind}/{id}')
def remove(kind:str,id:int,s:Session=Depends(auth)):
    model={'websites':Site,'monitors':Monitor,'runs':Run,'lead_events':LeadEvent}.get(kind)
    if not model:raise HTTPException(404,'Unknown record type.')
    obj=scoped_get(s, model, id)
    if not obj:raise HTTPException(404,'Record not found.')
    s.execute(scoped_delete(s, model).where(model.id==id));s.commit();return {'ok':True}

# Stage 2.3: user-authored workflow layouts, separate from observed events.
# Additive schema only; existing workspace tables are not changed or seeded.
from sqlalchemy import update
from pydantic import ConfigDict
from typing import Literal
import json

class JourneyLayout(Base):
    __tablename__ = 'journey_layouts'
    site_id: Mapped[int] = mapped_column(ForeignKey('sites.id', ondelete='CASCADE'), primary_key=True)
    graph_json: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[str] = mapped_column(String(32))

if engine.dialect.name == 'sqlite':
    JourneyLayout.__table__.create(engine, checkfirst=True)

class JourneyNode(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str = Field(min_length=1, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    kind: Literal['website','form','booking','webhook','crm','notification','other']
    label: str = Field(min_length=1, max_length=120)
    x: float = Field(ge=-100000, le=100000, allow_inf_nan=False)
    y: float = Field(ge=-100000, le=100000, allow_inf_nan=False)

class JourneyEdge(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str = Field(min_length=1, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    source: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=80)

class JourneyInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=0, le=2147483646)
    nodes: list[JourneyNode] = Field(max_length=100)
    edges: list[JourneyEdge] = Field(max_length=300)

def journey_site(s, site_id):
    if not scoped_get(s, Site, site_id):
        raise HTTPException(404, 'Website not found.')

def journey_response(site_id, row):
    return {'site_id': site_id, 'revision': row.revision if row else 0,
            'updated_at': row.updated_at if row else None,
            **(json.loads(row.graph_json) if row else {'nodes': [], 'edges': []})}

@app.get('/api/journeys/{site_id}')
def get_journey(site_id: int, s: Session=Depends(auth)):
    journey_site(s, site_id)
    return journey_response(site_id, scoped_get(s, JourneyLayout, site_id))

@app.put('/api/journeys/{site_id}')
def save_journey(site_id: int, payload: JourneyInput, s: Session=Depends(auth)):
    journey_site(s, site_id)
    ids = {n.id for n in payload.nodes}
    if len(ids) != len(payload.nodes): raise ValueError('Duplicate node identifiers.')
    for node in payload.nodes:
        node.label = clean(node.label, 120, 'Node label')
    edge_ids, connections = set(), set()
    for edge in payload.edges:
        pair = (edge.source, edge.target)
        if edge.source not in ids or edge.target not in ids or edge.source == edge.target:
            raise ValueError('Each connection must link two different existing nodes.')
        if edge.id in edge_ids or pair in connections: raise ValueError('Duplicate connection.')
        edge_ids.add(edge.id); connections.add(pair)
    graph = json.dumps(payload.model_dump(include={'nodes','edges'}), ensure_ascii=False)
    stamp = now()
    values = dict(graph_json=graph, revision=payload.revision+1, updated_at=stamp)
    if payload.revision == 0:
        if scoped_get(s, JourneyLayout, site_id): raise HTTPException(409, 'Journey changed. Reload before saving.')
        try:
            add_record(s,JourneyLayout(site_id=site_id, **values),site_model=Site,monitor_model=Monitor)
            s.commit()
        except IntegrityError:
            s.rollback(); raise HTTPException(409, 'Journey changed or website removed. Reload before saving.')
    else:
        result = s.execute(scoped_update(s, JourneyLayout).where(JourneyLayout.site_id==site_id, JourneyLayout.revision==payload.revision).values(**values))
        if result.rowcount != 1:
            s.rollback(); raise HTTPException(409, 'Journey changed. Reload before saving.')
        s.commit()
    return {'site_id':site_id, 'revision':payload.revision+1, 'updated_at':stamp, **json.loads(graph)}

# Stage 2.5 — preview and transactional multi-format import; no schema changes.
from .import_formats import parse_upload
class FileImport(BaseModel):
    filename: str = Field(min_length=1,max_length=250)
    encoded: str = Field(max_length=1_334_000)

@app.post('/api/file-import/{kind}/{action}')
def file_import(kind:str, action:Literal['preview','commit'], p:FileImport, s:Session=Depends(auth)):
    if kind not in HEADERS:raise HTTPException(404,'Unknown import type.')
    rows=parse_upload(p.filename,p.encoded,HEADERS[kind])
    line=0
    try:
        for line,row in rows:insert(s,kind,row)
        if action=='preview':
            s.rollback()
            return {'rows':len(rows),'headers':HEADERS[kind],'preview':[row for _,row in rows[:10]],'saved':False}
        add_record(s,ImportLog(kind=kind,filename=p.filename,rows=len(rows),created_at=now()),site_model=Site,monitor_model=Monitor)
        s.commit()
        return {'rows':len(rows),'saved':True}
    except (ValueError,IntegrityError) as exc:
        s.rollback()
        msg='Duplicate record or invalid reference.' if isinstance(exc,IntegrityError) else str(exc)
        raise ValueError(f'Row {line}: {msg} No records saved.') from None

# Stage 3.1 — exact-host DNS verification. No website requests or monitoring jobs.
from . import domain_verification as dv

class DomainProof(Base):
    __tablename__ = 'domain_proofs'
    site_id: Mapped[int] = mapped_column(ForeignKey('sites.id', ondelete='CASCADE'), primary_key=True)
    hostname: Mapped[str] = mapped_column(String(253))
    token: Mapped[str] = mapped_column(String(100))
    issued_at: Mapped[int] = mapped_column(Integer)
    permission_at: Mapped[int] = mapped_column(Integer)
    checked_at: Mapped[int] = mapped_column(Integer, default=0)
    verified_until: Mapped[int] = mapped_column(Integer, default=0)
    last_result: Mapped[str] = mapped_column(String(20), default='pending')

if engine.dialect.name == 'sqlite':
    DomainProof.__table__.create(engine, checkfirst=True)

class VerificationConsent(BaseModel):
    authorized: bool = Field(strict=True)


def verification_site(s, site_id):
    site = scoped_get(s, Site, site_id)
    if not site: raise HTTPException(404, 'Website not found.')
    return site


def verification_state(site, proof):
    try: host = dv.hostname_for(site.url)
    except ValueError as exc:
        return {'site_id':site.id, 'hostname':None, 'status':'unsupported', 'message':str(exc)}
    t = int(time.time())
    if not proof or proof.hostname != host:
        return {'site_id':site.id, 'hostname':host, 'status':'unverified'}
    status = ('verified' if proof.verified_until > t else 'expired' if proof.verified_until or proof.issued_at + dv.CHALLENGE_SECONDS <= t else 'pending')
    return {'site_id':site.id, 'hostname':host, 'status':status, 'record_name':dv.PREFIX+host,
            'record_value':proof.token, 'challenge_expires_at':proof.issued_at+dv.CHALLENGE_SECONDS,
            'permission_at':proof.permission_at, 'checked_at':proof.checked_at or None,
            'verified_until':proof.verified_until or None, 'last_result':proof.last_result,
            'retry_at':proof.checked_at+dv.RETRY_SECONDS if proof.checked_at else None}

@app.get('/api/verification-summary')
def verification_summary(s: Session = Depends(auth)):
    """Local inventory labels without challenge values or network requests."""
    rows = s.execute(scoped_select(s, Site, Site, DomainProof).outerjoin(DomainProof, DomainProof.site_id == Site.id))
    summary = {}
    for site, proof in rows:
        state = verification_state(site, proof)
        expiry = {'verified': 'verified_until', 'pending': 'challenge_expires_at'}.get(state['status'])
        summary[site.id] = {'status': state['status'], 'expires_at': state.get(expiry) if expiry else None}
    return summary


@app.get('/api/verification/{site_id}')
def domain_status(site_id:int, s:Session=Depends(auth)):
    site = verification_site(s, site_id)
    return verification_state(site, scoped_get(s, DomainProof, site_id))

@app.post('/api/verification/{site_id}/challenge')
def domain_challenge(site_id:int, p:VerificationConsent, s:Session=Depends(auth)):
    site = verification_site(s, site_id)
    if not p.authorized: raise ValueError('Confirm explicit permission before requesting verification.')
    host = dv.hostname_for(site.url)
    t = int(time.time())
    proof = scoped_get(s, DomainProof, site_id)
    values = dict(hostname=host, token='ghostlead-verification='+secrets.token_urlsafe(32),
                  issued_at=t, permission_at=t, checked_at=0, verified_until=0, last_result='pending')
    if proof:
        if s.execute(scoped_update(s, DomainProof).where(DomainProof.site_id==site_id).values(**values)).rowcount != 1:
            s.rollback(); raise HTTPException(409, 'Challenge changed. Reload verification.')
    else:
        proof = DomainProof(site_id=site_id, **values)
        add_record(s,proof,site_model=Site,monitor_model=Monitor)
    s.commit()
    return verification_state(site, proof)

@app.post('/api/verification/{site_id}/check')
def domain_check(site_id:int, s:Session=Depends(auth)):
    site = verification_site(s, site_id)
    proof = scoped_get(s, DomainProof, site_id)
    state = verification_state(site, proof)
    if state['status'] != 'pending':
        raise HTTPException(409, 'Generate a new challenge before checking DNS.')
    t = int(time.time())
    if proof.checked_at and t < proof.checked_at+dv.RETRY_SECONDS:
        raise HTTPException(429, 'Wait ten seconds between DNS checks.')
    host, token, issued, previous = proof.hostname, proof.token, proof.issued_at, proof.checked_at
    # Claim one attempt before DNS; release the database transaction during the lookup.
    q = scoped_update(s, DomainProof).where(DomainProof.site_id==site_id, DomainProof.token==token, DomainProof.checked_at==previous).values(checked_at=t,last_result='checking')
    if s.execute(q).rowcount != 1:
        s.rollback(); raise HTTPException(409, 'Challenge changed. Reload verification.')
    s.commit()
    result = dv.lookup_txt(host, token)
    finish = int(time.time())
    valid = result == 'matched' and finish < issued+dv.CHALLENGE_SECONDS
    q = scoped_update(s, DomainProof).where(DomainProof.site_id==site_id, DomainProof.token==token, DomainProof.checked_at==t).values(last_result=result if finish < issued+dv.CHALLENGE_SECONDS else 'expired',verified_until=finish+dv.PROOF_SECONDS if valid else 0)
    if s.execute(q).rowcount != 1:
        s.rollback(); raise HTTPException(409, 'Challenge changed. Reload verification.')
    s.commit()
    return verification_state(verification_site(s, site_id), scoped_get(s, DomainProof, site_id))

@app.delete('/api/verification/{site_id}')
def domain_revoke(site_id:int, s:Session=Depends(auth)):
    site = verification_site(s, site_id)
    s.execute(scoped_delete(s, DomainProof).where(DomainProof.site_id==site_id))
    s.commit()
    return verification_state(site, None)

# Stage 3.2 — authenticated, explicitly requested public DNS snapshots only.
import json
from threading import Lock
from . import dns_intelligence as di

class DnsSnapshot(Base):
    __tablename__ = 'dns_snapshots'
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey('sites.id', ondelete='CASCADE'), index=True)
    observed_at: Mapped[str] = mapped_column(String(32))
    payload: Mapped[str] = mapped_column(Text)

if engine.dialect.name == 'sqlite':
    DnsSnapshot.__table__.create(engine, checkfirst=True)
_dns_lock = Lock()
_dns_next = 0.0
DNS_HISTORY_LIMIT = 20


def snapshot_data(row):
    return {'id': row.id, 'observed_at': row.observed_at, **json.loads(row.payload)}

@app.get('/api/intelligence/{site_id}')
def dns_history(site_id:int, s:Session=Depends(auth)):
    site = verification_site(s, site_id)
    proof = verification_state(site, scoped_get(s, DomainProof, site_id))
    rows = s.scalars(scoped_select(s, DnsSnapshot).where(DnsSnapshot.site_id==site_id).order_by(DnsSnapshot.id.desc()).limit(DNS_HISTORY_LIMIT)).all()
    return {'hostname':proof['hostname'], 'verification_status':proof['status'], 'history':[snapshot_data(r) for r in rows]}

@app.post('/api/intelligence/{site_id}/lookup')
def dns_lookup(site_id:int, s:Session=Depends(auth)):
    global _dns_next
    site = verification_site(s, site_id)
    host = dv.hostname_for(site.url)
    s.rollback()  # No database transaction during network I/O.
    if not _dns_lock.acquire(blocking=False):
        raise HTTPException(429, 'A DNS lookup is running. Try again shortly.')
    try:
        if time.monotonic() < _dns_next:
            raise HTTPException(429, 'Wait 15 seconds between DNS lookups.')
        _dns_next = time.monotonic() + 15
        result = di.collect(host)
        site = verification_site(s, site_id)
        if dv.hostname_for(site.url) != host:
            raise HTTPException(409, 'Website changed during lookup. Try again.')
        row = DnsSnapshot(site_id=site_id, observed_at=now(), payload=json.dumps(result, ensure_ascii=True))
        add_record(s,row,site_model=Site,monitor_model=Monitor)
        stale = s.scalars(scoped_select(s, DnsSnapshot, DnsSnapshot.id).where(DnsSnapshot.site_id==site_id).order_by(DnsSnapshot.id.desc()).offset(DNS_HISTORY_LIMIT)).all()
        if stale:
            s.execute(scoped_delete(s, DnsSnapshot).where(DnsSnapshot.id.in_(stale)))
        s.commit()
        return snapshot_data(row)
    finally:
        _dns_lock.release()

# Stage 3.3 — authenticated safety preflight only. No HTTP worker or crawl route.
from . import network_safety as ns

class SafetyAudit(Base):
    __tablename__ = 'safety_audits'
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey('sites.id', ondelete='CASCADE'), index=True)
    observed_at: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    address_count: Mapped[int] = mapped_column(Integer, default=0)

if engine.dialect.name == 'sqlite':
    SafetyAudit.__table__.create(engine, checkfirst=True)
_safety_lock = Lock()
_safety_next = 0.0


def safety_history(s, site_id):
    return [serialize(r) for r in s.scalars(scoped_select(s, SafetyAudit).where(SafetyAudit.site_id==site_id).order_by(SafetyAudit.id.desc()).limit(30))]


def safety_state(s, site):
    state = verification_state(site, scoped_get(s, DomainProof, site.id))
    try:
        target = ns.validate_url(site.url)
        valid, reason = True, 'URL policy passed.'
    except ns.SafetyError as exc:
        valid, reason = False, str(exc)
    return {'site_id': site.id, 'verification_status': state['status'], 'url_allowed': valid,
            'url_reason': reason, 'can_preflight': valid and state['status']=='verified',
            'http_enabled': False, 'history': safety_history(s, site.id)}

@app.get('/api/safety/{site_id}')
def safety_status(site_id:int, s:Session=Depends(auth)):
    return safety_state(s, verification_site(s, site_id))

@app.post('/api/safety/{site_id}/preflight')
def safety_preflight(site_id:int, s:Session=Depends(auth)):
    global _safety_next
    site = verification_site(s, site_id)
    if not _safety_lock.acquire(blocking=False):
        raise HTTPException(429, 'A safety preflight is already running.')
    try:
        if time.monotonic() < _safety_next:
            raise HTTPException(429, 'Wait 15 seconds between preflights.')
        _safety_next = time.monotonic() + 15
        outcome, reason, count = 'blocked', '', 0
        proof = scoped_get(s, DomainProof, site_id)
        state = verification_state(site, proof)
        try:
            target = ns.validate_url(site.url)
            if state['status'] != 'verified' or not proof or not proof.permission_at:
                raise ns.SafetyError('Active domain verification and permission are required. No DNS destination lookup made.')
            original_url, token = site.url, proof.token
            s.rollback()
            addresses = ns.resolve_addresses(target)
            # Fresh database read after DNS: revoked/replaced/expired proof fails closed.
            site = verification_site(s, site_id)
            proof = scoped_get(s, DomainProof, site_id)
            if (site.url != original_url or not proof or proof.token != token or not proof.permission_at or
                    verification_state(site, proof)['status'] != 'verified'):
                raise ns.SafetyError('Verification changed during preflight. Destination blocked.')
            outcome, reason, count = 'passed', 'Public-address DNS preflight passed. No HTTP request made; not permission for a future request.', len(addresses)
        except ns.SafetyError as exc:
            reason = str(exc)
        row = SafetyAudit(site_id=site_id, observed_at=now(), outcome=outcome, reason=reason, address_count=count)
        add_record(s,row,site_model=Site,monitor_model=Monitor)
        stale = list(s.scalars(scoped_select(s, SafetyAudit, SafetyAudit.id).where(SafetyAudit.site_id==site_id).order_by(SafetyAudit.id.desc()).offset(30)))
        if stale: s.execute(scoped_delete(s, SafetyAudit).where(SafetyAudit.id.in_(stale)))
        s.commit()
        return safety_state(s, verification_site(s, site_id))
    finally:
        _safety_lock.release()
