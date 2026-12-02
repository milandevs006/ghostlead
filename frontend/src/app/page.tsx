'use client';
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import dynamic from 'next/dynamic';
import { motion, useReducedMotion } from 'motion/react';
import {Activity, ArrowLeftRight, Check, ChevronRight, Globe, LogOut, Upload} from 'lucide-react';
import WorkspaceShell, {pages, type Page} from './workspace-shell';
import Authentication from './authentication';
import {CommandPalette, Confirmation, Dialog, Drawer, EmptyState, MetricStrip, Pagination, SearchInput, Select, Timeline, Toast} from '../design-system/precision/components';
import {useVerificationSummary, proofLabel} from './verification-summary';
import {percentile} from './analytics-model';
import ImportCentre from './import-centre';
import DomainVerification from './domain-verification';
import DnsIntelligence from './dns-intelligence';
import NetworkSafety from './network-safety';
import Brand from './brand';
const AnalyticsCentre = dynamic(() => import('./analytics-centre'), {ssr:false});
const JourneyBuilder = dynamic(() => import('./journey-builder'), {ssr:false});
const Chart = dynamic(() => import('echarts-for-react'), { ssr: false });
type Site={id:number;name:string;url:string;created_at:string};
type Monitor={id:number;site_id:number;name:string;kind:string};
type Run={id:number;monitor_id:number;observed_at:string;status:string;latency_ms:number|null;detail:string};
type Lead={id:number;site_id:number;event_key:string;stage:'source'|'destination';observed_at:string};
type ImportLog={id:number;kind:string;filename:string;rows:number;created_at:string};
type Kind='websites'|'monitors'|'runs'|'lead_events';
type Data={websites:Site[];monitors:Monitor[];runs:Run[];lead_events:Lead[];imports:ImportLog[];headers:Record<Kind,string[]>;kinds:string[]};
type Session={configured:boolean;authenticated:boolean;workspace:string|null;email:string|null};
type Pair={site_id:number;key:string;source?:Lead;destination?:Lead};
const kindName:Record<Kind,string>={websites:'Websites',monitors:'Monitors',runs:'Monitor results',lead_events:'Lead events'};
const fmt=(v?:string)=>v?new Date(v).toLocaleString(): '—';
const rate=(n:number,d:number)=>d?(100*n/d).toFixed(1)+'%':'—';
const localNow=()=>{const d=new Date();return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)};
async function api<T>(path:string, method='GET', body?:unknown):Promise<T>{const r=await fetch('/api'+path,{method,cache:'no-store',credentials:'same-origin',headers:{'Content-Type':'application/json','X-GhostLead-Request':'1'},...(body===undefined?{}:{body:JSON.stringify(body)})});const j=await r.json().catch(()=>null);if(!r.ok)throw new Error(typeof j?.detail==='string'?j.detail:Array.isArray(j?.detail)?j.detail.map((x:{msg:string})=>x.msg).join('; '):`Request failed (${r.status})`);if(j===null)throw new Error('Backend returned an invalid response.');return j as T;}
function Panel({title,sub,action,children}:{title:string;sub?:string;action?:ReactNode;children:ReactNode}){return <section className="panel"><header className="panel-head"><div><h2>{title}</h2>{sub&&<p>{sub}</p>}</div>{action}</header>{children}</section>}
function Empty({title,children}:{title:string;children:ReactNode}){return <div className="empty"><span className="empty-icon"><Activity size={20}/></span><strong>{title}</strong><div className="empty-copy">{children}</div></div>}
function Status({value}:{value:string}){return <span className={'status '+(['passed','matched'].includes(value)?'good':value==='failed'?'bad':value==='inconclusive'||value==='source only'?'warn':'neutral')}><i/>{value}</span>}
function Table({head,rows}:{head:string[];rows:ReactNode[][]}) {
 const [page,setPage]=useState(1);
 const size=20,total=Math.ceil(rows.length/size),current=Math.min(page,Math.max(1,total));
 if(!rows.length)return <EmptyState title="No matching records">Change or clear the active filters.</EmptyState>;
 return <><div className="table-scroll" role="region" aria-label={head.join(', ')} tabIndex={0}><table>
 <thead><tr>{head.map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>
 {rows.slice((current-1)*size,current*size).map((r,i)=><tr key={i}>{r.map((c,j)=><td key={j}>{c}</td>)}</tr>)}
 </tbody></table></div><Pagination page={current} total={total} onChange={setPage}/></>
}
function download(name:string,rows:unknown[][]){const csv=rows.map(r=>r.map(v=>{let s=String(v??'');if(/^[\s]*[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'}).join(',')).join('\r\n')+'\r\n';const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
export default function Home(){
 const [session,setSession]=useState<Session|null>(null),[data,setData]=useState<Data|null>(null),[page,setPage]=useState<Page>('Overview'),[err,setErr]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[search,setSearch]=useState(''),[days,setDays]=useState(7),[modal,setModal]=useState<Kind|null>(null),[detail,setDetail]=useState<Run|null>(null),[siteId,setSiteId]=useState('');
 const [palette,setPalette]=useState(false);
 const [siteDetail,setSiteDetail]=useState<Site|null>(null),[leadDetail,setLeadDetail]=useState<Pair|null>(null);
 const [pendingDelete,setPendingDelete]=useState<{kind:Kind;id:number;label:string}|null>(null);
 const [outcome,setOutcome]=useState('All statuses');
 const [monitorOrder,setMonitorOrder]=useState('Failed first');
 const proofSummary=useVerificationSummary(!!data&&(page==='Overview'||page==='Websites'),data);
 const [journeyDirty,setJourneyDirty]=useState(false);
 const [now,setNow]=useState(()=>Date.now());
 const [observedAt,setObservedAt]=useState('');
 useEffect(()=>{const timer=window.setInterval(()=>setNow(Date.now()),30000);return()=>window.clearInterval(timer)},[]);
 const reducedMotion=useReducedMotion();
 useEffect(()=>{
  function key(e:KeyboardEvent){if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&session?.authenticated&&(!document.querySelector('dialog[open]')||palette)){e.preventDefault();setPalette(v=>!v)}}
  window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)
 },[session?.authenticated,palette]);
 async function load(){const s=await api<Session>('/session');setSession(s);setData(s.authenticated?await api<Data>('/workspace'):null)}
 useEffect(()=>{
  let active=true;
  api<Session>('/session').then(async s=>{
   if(!active)return;
   setSession(s);
   const restored=sessionStorage.getItem('ghostlead-page') as Page|null;
   if(s.authenticated&&restored&&pages.includes(restored))setPage(restored);
   const next=s.authenticated?await api<Data>('/workspace'):null;
   if(active){setData(next);setNow(Date.now())}
  }).catch(e=>{if(active)setErr(e instanceof Error?e.message:String(e))});
  return()=>{active=false};
 },[]);
 async function act(f:()=>Promise<void>,success?:string){setBusy(true);setErr('');setNotice('');try{await f();if(success)setNotice(success)}catch(e){setErr(e instanceof Error?e.message:String(e))}finally{setBusy(false)}}
 function go(p:Page){if(p!==page&&journeyDirty&&!window.confirm('Leave the journey builder with unsaved changes?'))return false;setPage(p);sessionStorage.setItem('ghostlead-page',p);setOutcome('All statuses');setSiteDetail(null);setLeadDetail(null);setSearch('');setPalette(false);setErr('');setNotice('');window.scrollTo({top:0,behavior:'auto'});return true}
 const pairs=useMemo(()=>{const m=new Map<string,Pair>();for(const e of data?.lead_events??[]){const k=JSON.stringify([e.site_id,e.event_key]);const p=m.get(k)??{site_id:e.site_id,key:e.event_key};p[e.stage]=e;m.set(k,p)}return [...m.values()]},[data]);
 // The workspace API orders observations newest first, with the ID breaking timestamp ties.
 const lookup = useMemo(()=>{
  const latestRun=new Map<number,Run>();
  for(const run of data?.runs??[]) if(!latestRun.has(run.monitor_id))latestRun.set(run.monitor_id,run);
  return {sites:new Map(data?.websites.map(w=>[w.id,w])), monitors:new Map(data?.monitors.map(m=>[m.id,m])), latestRun};
 },[data]);
 const site=(id:number)=>lookup.sites.get(id);
 const mon=(id:number)=>lookup.monitors.get(id);
 const latest=(id:number)=>lookup.latestRun.get(id);
 const incidents=(data?.monitors??[]).flatMap(m=>{const r=latest(m.id);return r?.status==='failed'?[r]:[]});
 const filtered=(s:string)=>s.toLowerCase().includes(search.toLowerCase());
 const recent=(v:string)=>{const d=Date.parse(v);return d>=now-days*86400000&&d<=now};
 const runs=(data?.runs??[]).filter(r=>recent(r.observed_at));const periodPairs=pairs.filter(p=>p.source&&recent(p.source.observed_at));const matched=periodPairs.filter(p=>p.destination).length;
 const chart=(()=>{const by=new Map<string,number[]>();for(const r of runs){const key=r.observed_at.slice(0,10);const v=by.get(key)??[0,0,0];v[r.status==='passed'?0:r.status==='failed'?1:2]++;by.set(key,v)}const keys=[...by.keys()].sort();return {animationDuration:reducedMotion?0:450,tooltip:{trigger:'axis',backgroundColor:'#ffffff',borderColor:'#dce4ed',textStyle:{color:'#1b3049'}},legend:{bottom:0,textStyle:{color:'#64748b'},icon:'roundRect'},grid:{left:45,right:22,top:20,bottom:55},xAxis:{type:'category',data:keys,axisLabel:{color:'#65758b'}},yAxis:{type:'value',minInterval:1,splitLine:{lineStyle:{color:'#e8edf4'}}},series:['Passed','Failed','Inconclusive'].map((name,i)=>({name,type:'bar',stack:'total',data:keys.map(k=>by.get(k)![i]),itemStyle:{color:['#4779b5','#bd5656','#c29b58'][i]}}))}})();
 function open(k:Kind){if(k!=='websites'&&!data?.websites.length){setErr('Register a website first.');return}if(k==='runs'&&!data?.monitors.length){setErr('Create a monitor first.');return}setErr('');setObservedAt(localNow());setModal(k)}
 async function authSubmit(e:FormEvent<HTMLFormElement>){e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget));await act(async()=>{await api(session?.configured?'/login':'/setup','POST',f);await load()})}
 async function save(e:FormEvent<HTMLFormElement>){e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget));if(!modal)return;await act(async()=>{if(modal==='runs'){const m=mon(Number(f.monitor_ref));if(!m)throw Error('Select a monitor.');f.website_url=site(m.site_id)!.url;f.monitor_name=m.name;delete f.monitor_ref}if(f.observed_at)f.observed_at=new Date(String(f.observed_at)).toISOString();await api('/records/'+modal,'POST',f);await load();setModal(null)},'Record saved.')}
 function remove(kind:Kind,id:number,label:string){setPendingDelete({kind,id,label})}
 async function confirmDelete(){
  if(!pendingDelete)return;
  const {kind,id}=pendingDelete;
  await act(async()=>{await api(`/records/${kind}/${id}`,'DELETE');setPendingDelete(null);setDetail(null);setSiteDetail(null);setLeadDetail(null);await load()},'Record deleted.');
 }
 function exportKind(k:Kind,template=false){if(!data)return;const headers=data.headers[k];const rows=template?[]:data[k].map(item=>{const x=item as unknown as Record<string,unknown>;const m=mon(Number(x.monitor_id));return headers.map(h=>h==='website_url'?site(Number(x.site_id??m?.site_id))?.url:h==='monitor_name'?m?.name:x[h])});download(`ghostlead-${k}${template?'-template':''}.csv`,[headers,...rows])}
 const btn=(label:string,f:()=>void,primary=false)=><button className={primary?'primary':'button'} onClick={f} disabled={busy}>{label}</button>;
 const del=(k:Kind,id:number,label:string)=><button className="danger" disabled={busy} onClick={()=>remove(k,id,label)}>Delete</button>;
 const searchBox=<SearchInput label="Search records" value={search} onChange={setSearch}/>;
 if(!session)return <main className="loading"><Brand large loading/><p>{err||'Connecting to workspace…'}</p>{err&&btn('Retry',()=>act(load))}</main>;
 if(!session.authenticated)return <Authentication configured={session.configured} busy={busy} error={err} onSubmit={authSubmit}/>;
 if(!data)return <main className="loading"><Brand large loading/><p>{err||'Loading records…'}</p>{btn('Retry',()=>act(load))}</main>;
 const selectedSite=site(Number(siteId))??data.websites[0];const sp=pairs.filter(p=>p.site_id===selectedSite?.id);const ss=sp.filter(p=>p.source).length, sd=sp.filter(p=>p.destination).length, sm=sp.filter(p=>p.source&&p.destination).length;
 const steps=[{t:'Register a website',ok:!!data.websites.length,p:'Websites' as Page},{t:'Configure a monitor',ok:!!data.monitors.length,p:'Monitors' as Page},{t:'Upload observations',ok:!!(data.runs.length||data.lead_events.length),p:'Imports' as Page}];
 const completed=steps.filter(x=>x.ok).length;
 const commands=[...pages.map(label=>({label,onSelect:()=>go(label)})),
  ...data.websites.map(w=>({label:w.name+' · '+w.url,id:'site-'+w.id,onSelect:()=>{if(go('Websites'))setSiteDetail(w)}})),
  ...data.monitors.map(m=>({label:m.name+' · '+(site(m.site_id)?.name??'Monitor'),id:'monitor-'+m.id,onSelect:()=>{if(go('Monitors'))setSearch(m.name)}}))];
 const proof=(w:Site)=>proofLabel(proofSummary?.[w.id],now);
 const hasProofs=data.websites.every(w=>proofSummary?.[w.id]);
 const timings=runs.flatMap(r=>r.latency_ms===null?[]:[r.latency_ms]);
 const activity=[
  ...data.runs.slice(0,6).map(r=>({id:'run-'+r.id,label:mon(r.monitor_id)?.name??'Monitor',utc:r.observed_at,note:'Recorded observation · '+r.status})),
  ...data.imports.slice(0,6).map(i=>({id:'import-'+i.id,label:i.filename,utc:i.created_at,note:i.rows+' imported rows'})),
  ...data.websites.slice(-6).map(w=>({id:'web-'+w.id,label:w.name,utc:w.created_at,note:'Website registered'})),
  ...data.lead_events.slice(0,6).map(e=>({id:'lead-'+e.id,label:e.event_key,utc:e.observed_at,note:e.stage+' event'}))
 ].sort((a,b)=>Date.parse(b.utc)-Date.parse(a.utc)).slice(0,6);
 const leadStatus=(p:Pair)=>p.source&&p.destination?'matched':p.source?'source only':'destination only';
 const monitorStatus=(m:Monitor)=>latest(m.id)?.status??'no result';
 const visibleMonitors=page==='Monitors'?data.monitors.filter(m=>filtered(m.name+' '+m.kind+' '+site(m.site_id)?.name)&&(outcome==='All statuses'||monitorStatus(m)===outcome)).sort((a,b)=>{
  if(monitorOrder==='Failed first'){
   const failedFirst=Number(monitorStatus(b)==='failed')-Number(monitorStatus(a)==='failed');
   if(failedFirst)return failedFirst;
  }else if(monitorOrder==='Slowest first'){
   const duration=(latest(b.id)?.latency_ms??-1)-(latest(a.id)?.latency_ms??-1);
   if(duration)return duration;
  }
  return a.name.localeCompare(b.name)||a.id-b.id;
 }):[];
 const desc:Record<Page,string>={'Overview':'Recorded lead delivery, monitoring outcomes and workspace readiness.','Websites':'Manage registered websites and review their ownership proof.','Domain verification':'Verify DNS control and record explicit permission before monitoring.','Website intelligence':'Inspect public DNS records without running website checks.','Network safety':'Review destination policy and authorised DNS preflight decisions.','Monitors':'Configure workflows and record actual observations.','Journeys':'Design your acquisition workflow and review recorded events.','Lead explorer':'Reconcile shared event identifiers.','Incidents':'Investigate the latest recorded failures.','Analytics':'Explore recorded reliability, matching and latency across your websites.','Imports':'Import your own records into the existing database.','Reports':'Export verified workspace records and reconciliation results.','Account':'Manage your local workspace session.'};
 return <WorkspaceShell page={page} workspace={session.workspace??'Workspace'} count={incidents.length} busy={busy} navigate={go} search={()=>setPalette(true)} refresh={()=>act(load,'Workspace refreshed.')}><motion.main key={page} id="workspace-content" tabIndex={-1} className="content" initial={reducedMotion?false:{opacity:0,y:7}} animate={{opacity:1,y:0}} transition={{duration:reducedMotion?0:0.2,ease:"easeOut"}}><div className="heading"><div><h1>{page==='Overview'?'Workspace overview':page}</h1><p>{desc[page]}</p></div>{page==='Overview'&&<button className="primary" onClick={()=>go('Imports')}><Upload size={17}/> Import data</button>}{page==='Websites'&&btn('Add website',()=>open('websites'),true)}{page==='Monitors'&&<div className="actions">{btn('Record result',()=>open('runs'))}{btn('New monitor',()=>open('monitors'),true)}</div>}{page==='Lead explorer'&&btn('Add event',()=>open('lead_events'),true)}</div>{!modal&&err&&<p className="error" role="alert">{err}</p>}<Toast message={notice}/>
 {page==='Overview'&&<><div className="workspace-strip"><div><span className="source-dot"/><b>User-supplied records</b><span className="strip-sub">Manually entered or imported</span></div><label>Reporting period<select value={days} onChange={e=>setDays(+e.target.value)}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select></label></div><MetricStrip items={[
 {label:'Registered websites',value:data.websites.length,note:hasProofs?data.websites.filter(w=>proof(w)==='Verified').length+' verified domains':'Verification count unavailable'},
 {label:'Check pass rate',value:rate(runs.filter(r=>r.status==='passed').length,runs.length),note:runs.length+' observations · '+runs.filter(r=>r.status==='failed').length+' failed'},
 {label:'Lead match rate',value:rate(matched,periodPairs.length),note:periodPairs.length?matched+' of '+periodPairs.length+' source identifiers':'No source identifiers in period'},
 {label:'Active incidents',value:incidents.length,note:'Latest failed result per monitor'}]}/><div className="overview-grid"><Panel title="Monitoring performance" sub="Daily counts from uploaded observations" action={btn('Record result',()=>open('runs'))}>{runs.length?<Chart option={chart} style={{height:270}}/>:<div className="chart-empty"><Empty title="No observations in this period">Record an actual result or upload your observations.<button className="button empty-action" onClick={()=>go('Imports')}><Upload size={14}/> Import observations</button></Empty></div>}</Panel><Panel title="Workspace readiness" sub={`${completed} of ${steps.length} setup steps complete`}><div className="readiness"><div className="readiness-track" role="progressbar" aria-label="Workspace setup" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={completed}><span style={{width:`${completed/steps.length*100}%`}}/></div><div className="checklist">{steps.map((x,i)=><button key={x.t} onClick={()=>go(x.p)}><span className={'step '+(x.ok?'complete':'')}>{x.ok?<Check size={15}/>:i+1}</span><b>{x.t}</b><ChevronRight size={15}/></button>)}</div></div><div className="readiness-summary"><span>Median recorded latency <b>{timings.length?percentile(timings,.5)+' ms':'Unavailable'}</b></span><span>Configured monitors <b>{data.monitors.length}</b></span><span>Recorded lead events <b>{data.lead_events.length}</b></span></div></Panel></div><Panel title="Customer journey" sub="Recorded source and destination events · all dates" action={<div className="actions">{data.websites.length>0&&<select aria-label="Journey website" value={selectedSite?.id??''} onChange={e=>setSiteId(e.target.value)}>{data.websites.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select>}{btn('Explore journey →',()=>go('Journeys'))}</div>}>{selectedSite?<div className="journey" role="region" aria-label="Recorded journey stages" tabIndex={0}><div className="node"><span className="node-icon"><Globe/></span><b>{selectedSite.name}</b><small>Registered website</small></div><div className="connector"/><div className="node"><span className="node-icon"><ArrowLeftRight/></span><b>{ss} source identifiers</b><small>Recorded by you</small></div><div className="connector"/><div className="node"><span className="node-icon"><Check/></span><b>{sd} destination identifiers</b><small>{sm} matched identifiers</small></div></div>:<Empty title="No websites registered">Register a website to begin mapping your customer journey.</Empty>}</Panel><Panel title="Recent activity" sub="Latest recorded workspace changes">{activity.length?<Timeline items={activity}/>:<Empty title="No recorded activity">Register a website to start your workspace history.</Empty>}</Panel><Panel title="Latest incidents" sub="Latest failed observation for each monitor" action={btn('View incidents',()=>go('Incidents'))}>{incidents.length?<Table head={['Monitor','Observed at','Status']} rows={incidents.map(r=>[mon(r.monitor_id)?.name,fmt(r.observed_at),<Status key={r.id} value={r.status}/>])}/>:<Empty title="No recorded incidents">No latest monitoring result is marked failed.</Empty>}</Panel></>}
 {page==='Domain verification'&&<DomainVerification sites={data.websites}/>}
 {page==='Website intelligence'&&<DnsIntelligence sites={data.websites}/>}
 {page==='Network safety'&&<NetworkSafety sites={data.websites}/>}
 {page==='Websites'&&<Panel title="Website inventory" sub={`${data.websites.length} registered website(s)`} action={searchBox}>{data.websites.length?<Table head={['Website','Verification','Monitors','Lead events','Added','Actions']} rows={data.websites.filter(s=>filtered(s.name+' '+s.url)).map(s=>[<div key={s.id}><button className="record-link" onClick={()=>setSiteDetail(s)}>{s.name}</button><small className="cell-sub">{s.url}</small></div>,proof(s),data.monitors.filter(m=>m.site_id===s.id).length,data.lead_events.filter(e=>e.site_id===s.id).length,fmt(s.created_at),del('websites',s.id,s.name)])}/>:<Empty title="No websites registered">Add a website or import your own CSV.</Empty>}</Panel>}
 {page==='Monitors'&&<><MetricStrip items={[
 {label:'Configured monitors',value:data.monitors.length,note:data.websites.length+(data.websites.length===1?' registered website':' registered websites')},
 {label:'Latest failed',value:incidents.length,note:'Needs investigation'},
 {label:'Latest passed',value:data.monitors.filter(m=>monitorStatus(m)==='passed').length,note:'Recorded outcomes'},
 {label:'Without a result',value:data.monitors.filter(m=>!latest(m.id)).length,note:data.monitors.some(m=>!latest(m.id))?'Awaiting an observation':'No missing results'}]}/>
 <Panel title="Monitor inventory" action={<div className="actions">{searchBox}<Select label="Filter monitor status" value={outcome} options={['All statuses','passed','failed','inconclusive','no result']} onChange={setOutcome}/><Select label="Sort monitors" value={monitorOrder} options={['Failed first','Slowest first','Name A–Z']} onChange={setMonitorOrder}/></div>}>{data.monitors.length?<Table head={['Monitor','Website','Type','Latest result','Response time','Actions']} rows={visibleMonitors.map(m=>[latest(m.id)?<button key={m.id} className="record-link mono" onClick={()=>setDetail(latest(m.id)??null)}>{m.name}</button>:m.name,site(m.site_id)?.name,m.kind,<Status key={m.id} value={monitorStatus(m)}/>,latest(m.id)?.latency_ms!=null?latest(m.id)!.latency_ms+' ms':'—',del('monitors',m.id,m.name)])}/>:<Empty title="No monitors configured">Create a monitor for a registered website.</Empty>}</Panel><Panel title="Observation history">{data.runs.length?<Table head={['Monitor','Observed','Status','Latency','Actions']} rows={data.runs.map(r=>[mon(r.monitor_id)?.name,fmt(r.observed_at),<Status key={r.id} value={r.status}/>,r.latency_ms===null?'—':`${r.latency_ms} ms`,btn('Inspect',()=>setDetail(r))])}/>:<Empty title="No results recorded">Record an actual observation or import results.</Empty>}</Panel></>}
 {page==='Journeys'&&<><Panel title="Visual journey builder" sub="Create and save your own workflow. A configured stage does not imply a verified delivery." action={<select aria-label="Workflow website" value={selectedSite?.id??''} onChange={e=>{if(!journeyDirty||window.confirm('Switch websites and discard unsaved journey changes?'))setSiteId(e.target.value)}}>{data.websites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select>}>{selectedSite?<JourneyBuilder key={selectedSite.id} siteId={selectedSite.id} onDirty={setJourneyDirty}/>:<Empty title="No website registered">Register your own website first.</Empty>}</Panel><Panel title="Source → destination" sub="Counts represent recorded events, not confirmed customer journeys.">{selectedSite?<><div className="journey large" role="region" aria-label="Recorded journey stages" tabIndex={0}><div className="node"><Globe/><b>{selectedSite.name}</b><small>Registered</small></div><div className="connector"/><div className="node"><Activity/><b>{ss} source events</b><small>Recorded</small></div><div className="connector"/><div className="node"><Check/><b>{sd} destination events</b><small>{sm} matched</small></div></div><p className="note">Unmatched records may be delayed or incomplete. This view does not test external systems.</p></>:<Empty title="No website selected">Register a website first.</Empty>}</Panel></>}
 {page==='Lead explorer'&&<Panel title="Lead reconciliation" sub="Matching uses the exact shared identifier and website." action={<div className="actions">{searchBox}<Select label="Delivery state" value={outcome} options={['All statuses','matched','source only','destination only']} onChange={setOutcome}/></div>}>{pairs.length?<Table head={['Event identifier','Website','Source','Destination','State','Actions']} rows={pairs.filter(p=>filtered(p.key+' '+site(p.site_id)?.name)&&(outcome==='All statuses'||leadStatus(p)===outcome)).map(p=>[<button className="record-link mono" key={p.key} onClick={()=>setLeadDetail(p)}>{p.key}</button>,site(p.site_id)?.name,fmt(p.source?.observed_at),fmt(p.destination?.observed_at),<Status key={p.key} value={p.source&&p.destination?'matched':p.source?'source only':'destination only'}/>,<div key={p.key} className="actions">{p.source&&del('lead_events',p.source.id,'source event '+p.key)}{p.destination&&<button className="danger" onClick={()=>remove('lead_events',p.destination!.id,'destination event '+p.key)}>Delete destination</button>}</div>])}/>:<Empty title="No lead events">Add or import real source and destination events.</Empty>}</Panel>}
 {page==='Incidents'&&<Panel title="Open incidents" sub="Derived from the latest uploaded observation per monitor.">{incidents.length?<Table head={['Monitor','Website','Observed at','Evidence']} rows={incidents.map(r=>[mon(r.monitor_id)?.name,site(mon(r.monitor_id)?.site_id??0)?.name,fmt(r.observed_at),btn('Investigate',()=>setDetail(r))])}/>:<Empty title="No recorded incidents">This does not imply that your websites are healthy. No live checks are connected.</Empty>}</Panel>}
 {page==='Analytics'&&<AnalyticsCentre data={data}/>}
 {page==='Imports'&&<><Panel title="Import centre" sub="Validate your own files before saving records."><ImportCentre headers={data.headers} onImported={load} onTemplate={k=>exportKind(k,true)}/></Panel><Panel title="Import history">{data.imports.length?<Table head={['File','Type','Rows','Imported']} rows={data.imports.map(i=>[i.filename,i.kind,i.rows,fmt(i.created_at)])}/>:<Empty title="No import history">Imported records will appear here.</Empty>}</Panel></>}
 {page==='Reports'&&<Panel title="Export workspace records" sub="CSV exports contain your existing data only."><div className="export-list">{(Object.keys(kindName) as Kind[]).map(k=><div key={k}><span><b>{kindName[k]}</b><small>{data[k].length} records</small></span>{btn('Export CSV',()=>exportKind(k))}</div>)}<div><span><b>Reconciliation</b><small>{pairs.length} identifiers</small></span>{btn('Export CSV',()=>download('ghostlead-reconciliation.csv',[['website_url','event_key','source_observed_at','destination_observed_at','state'],...pairs.map(p=>[site(p.site_id)?.url,p.key,p.source?.observed_at,p.destination?.observed_at,p.source&&p.destination?'matched':p.source?'source only':'destination only'])]))}</div></div></Panel>}
 {page==='Account'&&<Panel title="Workspace identity"><div className="settings"><label>Workspace<strong>{session.workspace}</strong></label><label>Email<strong>{session.email}</strong></label><p className="note">Your owner session controls this local GhostLead workspace.</p><button className="button" disabled={busy} onClick={()=>act(async()=>{await api('/logout','POST');sessionStorage.removeItem('ghostlead-page');await load();setPage('Overview')})}><LogOut size={16}/> Sign out</button></div></Panel>}
 <footer className="foot">GhostLead · User-supplied data · No live monitoring connected</footer></motion.main>
 {palette&&<CommandPalette commands={commands} onDismiss={()=>setPalette(false)}/>}
 {siteDetail&&<Drawer title={siteDetail.name} onDismiss={()=>setSiteDetail(null)}><dl className="record-facts">
 <dt>Registered URL</dt><dd>{siteDetail.url}</dd><dt>Domain verification</dt><dd>{proof(siteDetail)}</dd>
 <dt>Added</dt><dd>{fmt(siteDetail.created_at)}</dd><dt>Configured monitors</dt><dd>{data.monitors.filter(m=>m.site_id===siteDetail.id).length}</dd></dl>
 {del('websites',siteDetail.id,siteDetail.name)}</Drawer>}
 {leadDetail&&<Drawer title="Reconciliation evidence" onDismiss={()=>setLeadDetail(null)}><dl className="record-facts"><dt>Shared event identifier</dt><dd>{leadDetail.key}</dd><dt>Website</dt><dd>{site(leadDetail.site_id)?.name}</dd><dt>Source event</dt><dd>{fmt(leadDetail.source?.observed_at)}</dd><dt>Destination event</dt><dd>{fmt(leadDetail.destination?.observed_at)}</dd><dt>Delivery state</dt><dd>{leadStatus(leadDetail)}</dd></dl></Drawer>}
 {pendingDelete&&<Confirmation title={'Delete '+pendingDelete.label+'?'} description={pendingDelete.kind==='websites'?'Deleting this website also removes its associated records, including monitors, lead events and saved journey.':pendingDelete.kind==='monitors'?'Deleting this monitor also removes its recorded observations.':'This recorded event will be permanently removed.'} action="Delete record" onConfirm={confirmDelete} busy={busy} error={err} onDismiss={()=>{if(!busy)setPendingDelete(null)}}/>}
 {modal&&<Dialog title={'Add '+kindName[modal].toLowerCase()} onDismiss={()=>{if(!busy)setModal(null)}}><form onSubmit={save} key={modal}>{modal==='websites'?<><label>Name<input name="name" required maxLength={120}/></label><label>Website URL<input name="url" type="url" required placeholder="https://"/></label></>:modal==='runs'?<label>Monitor<select name="monitor_ref" required>{data.monitors.map(m=><option key={m.id} value={m.id}>{site(m.site_id)?.name} — {m.name}</option>)}</select></label>:<label>Website<select name="website_url" required>{data.websites.map(s=><option key={s.id} value={s.url}>{s.name}</option>)}</select></label>}{modal==='monitors'&&<><label>Name<input name="name" required maxLength={120}/></label><label>Type<select name="kind">{data.kinds.map(k=><option key={k}>{k}</option>)}</select></label></>}{modal==='lead_events'&&<><label>Shared event identifier<input name="event_key" required maxLength={150}/></label><label>Stage<select name="stage"><option>source</option><option>destination</option></select></label></>}{(modal==='lead_events'||modal==='runs')&&<label>Observed at (local time)<input type="datetime-local" name="observed_at" defaultValue={observedAt} required/></label>}{modal==='runs'&&<><label>Status<select name="status"><option>passed</option><option>failed</option><option>inconclusive</option></select></label><label>Latency (ms, optional)<input name="latency_ms" type="number" min={0} max={86400000}/></label><label>Evidence<textarea name="detail" maxLength={2000}/></label></>}{err&&<p className="error" role="alert">{err}</p>}<button type="submit" className="primary" disabled={busy}>Save record</button></form></Dialog>}{detail&&<Drawer title="Observation detail" onDismiss={()=>setDetail(null)}><div className="detail"><p><b>{mon(detail.monitor_id)?.name}</b></p><Status value={detail.status}/><p>{fmt(detail.observed_at)}</p><p>{detail.latency_ms===null?'Latency not supplied':`${detail.latency_ms} ms`}</p><pre>{detail.detail||'No additional evidence supplied.'}</pre><p className="note">User-supplied observation.</p>{del('runs',detail.id,'observation '+detail.id)}</div></Drawer>}</WorkspaceShell>
}
