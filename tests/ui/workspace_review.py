"""Run manually against disposable local servers, using only test data. See docs/monolith/Windows.md."""
from pathlib import Path
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from subprocess import Popen, DEVNULL
from urllib.request import build_opener, ProxyHandler
from time import monotonic, sleep
import os, json, secrets, re, html, base64, sys
from playwright.sync_api import sync_playwright
from datetime import datetime, timedelta
from socket import socket
from argparse import ArgumentParser

app=Path(__file__).resolve().parents[2]
parser=ArgumentParser()
parser.add_argument('--out', type=Path, required=True, help='New directory for review screenshots and test logs')
parser.add_argument('--axe', type=Path, required=True, help='Path to axe.min.js')
parser.add_argument('--chromium', type=Path, help='Optional custom Chromium executable')
args=parser.parse_args()
out=args.out.resolve()
out.mkdir(parents=True,exist_ok=False)
shots=out/'screenshots'; shots.mkdir()
origin='http://127.0.0.1:3000'
results={}
fixture=json.loads(Path(__file__).with_name('loopback-replay.json').read_text())
for port in (3000,8000):
    with socket() as probe:
        probe.bind(('127.0.0.1',port))
def wait_url(addr):
    end=monotonic()+35; opener=build_opener(ProxyHandler({}))
    while monotonic()<end:
        try:
            with opener.open(addr,timeout=2) as r:
                if r.status==200:return
        except OSError: sleep(0.2)
    raise RuntimeError('Server did not start '+addr)
def capture(p,name):
    p.screenshot(path=str(shots/(name+'.png')),animations='disabled',timeout=10000)
def put_result(key,val):
    results[key]=val
    (out/'browser-results.json').write_text(json.dumps(results,indent=2))
def axe_check(p,label):
    p.add_script_tag(path=str(args.axe.resolve()))
    audit=p.evaluate("""async()=>{const a=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22a','wcag22aa']}});return {version:axe.version,violations:a.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.length,targets:v.nodes.slice(0,3).map(n=>({selector:n.target,reason:n.failureSummary}))})),passes:a.passes.length,incomplete:a.incomplete.map(x=>x.id)};}""")
    put_result('axe_'+label,audit)
def render_wait(p):
    p.evaluate("document.fonts.ready");p.wait_for_timeout(320)
with ExitStack() as st:
    tmp=Path(st.enter_context(TemporaryDirectory())); password=secrets.token_urlsafe(24)
    usr={'workspace':'Isolated design review','email':'review@example.invalid','password':password}
    env={**os.environ,'GHOSTLEAD_DATABASE_URL':'sqlite:///'+str(tmp/'review.db'),'NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost','NEXT_TELEMETRY_DISABLED':'1'}
    processes=[]
    for name,command,cwd in [('api',[sys.executable,'-m','uvicorn','app.main:app','--port','8000','--host','127.0.0.1'],app),('ui',['node','node_modules/next/dist/bin/next','start','-H','127.0.0.1','-p','3000'],app/'frontend')]:
        logfile=st.enter_context((out/(name+'-server.log')).open('w'))
        proc=Popen(command,cwd=cwd,env=env,stdout=logfile,stderr=logfile)
        processes.append(proc)
        st.callback(lambda p=proc: p.wait(timeout=10) if p.poll() is None and not p.terminate() else None)
    wait_url('http://127.0.0.1:8000/api/session');wait_url(origin+'/api/session')
    assert all(proc.poll() is None for proc in processes), 'A test server failed to acquire its port'
    with build_opener(ProxyHandler({})).open(origin+'/api/session') as response:
        assert json.load(response)['configured'] is False, 'Expected a fresh database'
    pw=st.enter_context(sync_playwright());browser=pw.chromium.launch(executable_path=str(args.chromium.resolve()) if args.chromium else None,args=['--no-sandbox','--disable-dev-shm-usage'])
    st.callback(browser.close)
    ctx=browser.new_context(viewport={'width':1440,'height':970},timezone_id='UTC',locale='en-GB',device_scale_factor=1)
    put_result('browser_version',browser.version);p=ctx.new_page();p.set_default_timeout(5500);errors=[];p.on('pageerror',lambda exc: errors.append(str(exc)))
    p.clock.set_fixed_time(datetime.fromisoformat(fixture['observed_at'])+timedelta(hours=2))
    p.goto(origin);p.get_by_role('heading',name='Create your workspace').wait_for();render_wait(p);capture(p,'01-setup');axe_check(p,'setup')
    for label,val in [('Workspace',usr['workspace']),('Email',usr['email']),('Password',password)]:p.get_by_label(label,exact=True).fill(val)
    p.get_by_role('button',name='Create workspace').click();p.get_by_text('No observations in this period').wait_for();render_wait(p);capture(p,'02-empty-overview');put_result('owner_setup',True)
    # A recorded report replay in a disposable database. Preserve its observed timestamp and measured values.
    ts,url=fixture['observed_at'],fixture['url']
    req=ctx.request;headers={'X-GhostLead-Request':'1'}
    def write(kind,row):
        resp=req.post(origin+'/api/records/'+kind,data=row,headers=headers);assert resp.ok, (kind,resp.status)
    write('websites',{'name':'GhostLead Lab','url':url})
    rows=[]
    for record in fixture['observations']:
        path,code,lat,cls=record['path'],record['status_code'],record['latency_ms'],record['classification']
        write('monitors',{'website_url':url,'name':path,'kind':'Website availability'})
        rows.append({'website_url':url,'monitor_name':path,'observed_at':ts,'status':'failed' if int(code)>=400 else 'passed','latency_ms':lat,'detail':f'Archived lab report · HTTP {code} · {cls.replace("_"," ")} · {path}'})
    payload={'filename':'lab-observations.json','encoded':base64.b64encode(json.dumps(rows).encode()).decode()}
    for action in ('preview','commit'):
        resp=req.post(origin+'/api/file-import/runs/'+action,data=payload,headers=headers);assert resp.ok,(action,resp.status,resp.text()[:300])
    data=req.get(origin+'/api/workspace').json();assert len(data['runs'])==7
    put_result('isolated_replay',{'sites':len(data['websites']),'runs':len(data['runs']),'failed':sum(r['status']=='failed' for r in data['runs']),'lead_events':len(data['lead_events']),'utc':ts})
    def btn(text): return p.get_by_role('button',name=text,exact=True)
    btn('Refresh workspace').click();p.get_by_text('71.4%',exact=False).first.wait_for();render_wait(p);capture(p,'03-overview')
    def nav(n,mobile=False):
        if mobile:
            btn('Open navigation').click();p.get_by_role('dialog').get_by_title(n,exact=True).click()
        else: p.locator('.precision-side').get_by_title(n,exact=True).click()
        p.get_by_role('heading',name='Workspace overview' if n=='Overview' else n,exact=True).first.wait_for()
        render_wait(p)
    routes=['Overview','Websites','Domain verification','Website intelligence','Network safety','Monitors','Journeys','Lead explorer','Incidents','Analytics','Imports','Reports','Account']
    for mobile in [False,True]:
        size='mobile' if mobile else 'desktop'
        if mobile:
            p.set_viewport_size({'width':390,'height':844});p.emulate_media(reduced_motion='reduce')
        for name in routes:
            nav(name,mobile)
            if name=='Journeys':p.get_by_text('Workflow canvas',exact=True).wait_for()
            if name=='Analytics':p.get_by_text('Website comparison',exact=True).wait_for()
            dims=p.evaluate('({w:innerWidth, doc:document.documentElement.scrollWidth})')
            put_result(size+'_'+name,dims)
            capture(p,size+'-'+name.lower().replace(' ','-'))
            axe_check(p,size+'_'+name)
            if name=='Websites':
                p.get_by_label('Search records',exact=True).fill('nonexistent.invalid');p.get_by_role('heading',name='No matching records').wait_for()
                p.get_by_label('Search records',exact=True).fill('');btn('GhostLead Lab').click()
                p.get_by_role('dialog').wait_for();p.keyboard.press('Escape')
                assert btn('GhostLead Lab').evaluate('el=>el===document.activeElement')
            if name=='Monitors':
                p.get_by_label('Sort monitors').select_option('Slowest first')
                inventory=p.get_by_role('region',name='Monitor, Website, Type, Latest result, Response time, Actions')
                assert inventory.locator('tbody tr').first.get_by_role('button',name='/slow',exact=True).is_visible()
                inventory.get_by_role('button',name='/slow',exact=True).click()
                assert '2003 ms' in p.get_by_role('dialog').inner_text()
                p.keyboard.press('Escape')
                p.get_by_label('Sort monitors').select_option('Failed first')
                p.get_by_label('Filter monitor status').select_option('failed')
                assert p.get_by_role('region',name='Monitor, Website, Type, Latest result, Response time, Actions').locator('tbody tr').count()==2
                p.get_by_label('Filter monitor status').select_option('All statuses')
            if name=='Incidents':
                btn('Investigate').first.click()
                p.get_by_role('dialog').wait_for()
                assert 'Archived lab' in p.get_by_role('dialog').inner_text()
                capture(p,size+'-observation');p.keyboard.press('Escape')
    p.set_viewport_size({'width':1440,'height':970});nav('Journeys')
    p.get_by_label('Stage name',exact=True).first.fill('Review stage');btn('Add stage').click()
    p.get_by_text('Unsaved changes',exact=True).wait_for();btn('Save journey').click();p.get_by_text('Saved revision 1',exact=True).wait_for()
    p.reload();p.get_by_text('Saved revision 1',exact=True).wait_for()
    node=p.locator('.react-flow__node').first;node.wait_for()
    graph=req.get(origin+'/api/journeys/'+str(data['websites'][0]['id'])).json()
    box=node.bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
    p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+45,y+25,steps=8);p.mouse.up();btn('Save journey').click()
    p.get_by_text('Saved revision 2',exact=True).wait_for();p.reload();p.get_by_text('Saved revision 2',exact=True).wait_for()
    updated=req.get(origin+'/api/journeys/'+str(data['websites'][0]['id'])).json()
    assert graph['nodes'][0]['id']==updated['nodes'][0]['id'] and graph['nodes'][0]['x']!=updated['nodes'][0]['x'] and updated['revision']==2
    put_result('saved_journey_reload_drag',True)
    btn('Search workspace Ctrl K').click();search=p.get_by_role('combobox',name='Command search');search.fill('nothing here')
    for _ in range(4):
        p.keyboard.press('Tab');assert p.evaluate("!!document.activeElement.closest('dialog')")
    p.keyboard.press('Escape');assert btn('Search workspace Ctrl K').evaluate('e=>e===document.activeElement')
    p.keyboard.press('Control+k');search.fill('Reports');p.keyboard.press('Enter');p.get_by_role('heading',name='Reports',exact=True).wait_for()
    with p.expect_download() as d:btn('Export CSV').first.click()
    assert d.value.suggested_filename.endswith('.csv')
    put_result('palette_keyboard_export',True)
    nav('Websites');btn('Add website').click();p.get_by_label('Name',exact=True).fill('Disposable UI review');p.get_by_label('Website URL',exact=True).fill('https://ui-review.invalid');btn('Save record').click()
    row=p.get_by_role('row').filter(has_text='Disposable UI review')
    row.get_by_role('button',name='Delete').click();assert btn('Cancel').evaluate('e=>e===document.activeElement');btn('Cancel').click();row.wait_for()
    row.get_by_role('button',name='Delete').click();btn('Delete record').click();row.wait_for(state='detached')
    put_result('website_forms_and_delete_confirmation',True)
    nav('Account');btn('Sign out').click();p.get_by_role('heading',name='Sign in to GhostLead').wait_for()
    btn('Show password').click();assert p.get_by_label('Password',exact=True).get_attribute('type')=='text';btn('Hide password').click()
    p.get_by_label('Email').fill(usr['email']);p.get_by_label('Password',exact=True).fill(password);btn('Sign in').click();p.get_by_role('heading',name='Workspace overview').wait_for()
    nav('Monitors')
    inventory=p.get_by_role('region',name='Monitor, Website, Type, Latest result, Response time, Actions')
    p.mouse.move(0,0)
    image_before=inventory.screenshot(animations='disabled')
    nav('Reports');nav('Monitors')
    p.mouse.move(0,0)
    assert image_before==inventory.screenshot(animations='disabled'), 'Inventory rendering changed for identical records'
    put_result('same_data_inventory_visual_regression',True)
    nav('Imports')
    p.get_by_role('combobox',name=re.compile('Record type')).select_option('lead_events')
    events=[{'website_url':url,'event_key':'isolated-ui-pair','stage':stage,'observed_at':ts} for stage in ['source','destination']]
    p.get_by_label('Choose import file').set_input_files({'name':'isolated-events.json','mimeType':'application/json','buffer':json.dumps(events).encode()})
    btn('Validate & preview').click();p.get_by_text('2 rows validated').wait_for()
    assert not req.get(origin+'/api/workspace').json()['lead_events']
    btn('Confirm import').click();p.get_by_text('2 records imported.').first.wait_for()
    nav('Lead explorer');p.get_by_label('Delivery state').select_option('matched');btn('isolated-ui-pair').click()
    p.get_by_role('dialog').get_by_text('matched',exact=True).wait_for();p.keyboard.press('Escape')
    put_result('import_preview_commit_and_reconciliation',True)
    put_result('logout_login',True);put_result('page_errors',errors)
    assert not errors,errors
    for key,val in results.items():
        if key.startswith('axe_'):assert not val['violations'],(key,val['violations'])
        if isinstance(val,dict) and 'doc' in val:assert val['doc']<=val['w'],(key,val)
print('Completed 26 responsive module checks and workspace interaction checks.')
