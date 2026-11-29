'use client';

import {useState, type ReactNode} from 'react';
import {Activity, ArrowLeftRight, ChartNoAxesCombined, CircleAlert, FileText, Globe, LayoutGrid, Menu, Network, PanelLeftClose, PanelLeftOpen, RefreshCw, Search, Settings, ShieldCheck, Upload, Lock} from 'lucide-react';
import {ActionMenu, Breadcrumbs, Dialog, IconButton} from '../design-system/precision/components';
import Brand from './brand';

export const groups = [
  {name:'Workspace', items:[['Overview',LayoutGrid],['Websites',Globe],['Journeys',Network]]},
  {name:'Intelligence', items:[['Analytics',ChartNoAxesCombined],['Website intelligence',Search],['Lead explorer',ArrowLeftRight]]},
  {name:'Monitoring', items:[['Monitors',Activity],['Incidents',CircleAlert],['Network safety',Lock],['Domain verification',ShieldCheck]]},
  {name:'Data management', items:[['Imports',Upload],['Reports',FileText]]},
  {name:'Settings', items:[['Account',Settings]]},
] as const;
export type Page = (typeof groups)[number]['items'][number][0];
export const pages:Page[] = groups.flatMap(group=>group.items.map(([page])=>page));

type Props = {
  page:Page; workspace:string; count:number; busy:boolean; search:()=>void;
  navigate:(page:Page)=>boolean; refresh:()=>void; children:ReactNode;
};
export default function WorkspaceShell({page,workspace,count,busy,navigate,refresh,search,children}:Props) {
  const [collapsed,collapse]=useState(false);
  const [mobile,showMobile]=useState(false);
  const group=groups.find(g=>g.items.some(([p])=>p===page))!;
  function openPage(next:Page){if(navigate(next))showMobile(false)}
  const navigation=<nav className="precision-nav" aria-label="Workspace pages">{groups.map(g=>
    <section key={g.name}><h2>{g.name}</h2>{g.items.map(([name,Icon])=>
      <button key={name} type="button" title={name} aria-label={name==='Incidents'&&count?name+' '+count:name} aria-current={page===name?'page':undefined} onClick={()=>openPage(name)}>
        <Icon size={16}/><span>{name}</span>{' '}{name==='Incidents'&&count>0&&<b>{count}</b>}
      </button>)}</section>)}</nav>;
  return <div className={'gl-system precision-shell'+(collapsed?' rail':'')}>
    <a className="skip-link" href="#workspace-content">Skip to content</a>
    <aside className="precision-side">
      <div className="shell-brand"><Brand/><IconButton label={collapsed?'Expand sidebar':'Collapse sidebar'} onClick={()=>collapse(!collapsed)}>{collapsed?<PanelLeftOpen size={16}/>:<PanelLeftClose size={16}/>}</IconButton></div>
      {navigation}
      <button className="owner" onClick={()=>openPage('Account')} title={workspace}><span className="initial">{workspace.slice(0,1).toUpperCase()}</span><span><b>{workspace}</b><small>Workspace owner</small></span></button>
    </aside>
    <div className="precision-work"><header className="precision-top">
      <button className="mobile-nav gl-button gl-quiet" aria-label="Open navigation" onClick={()=>showMobile(true)}><Menu size={19}/></button>
      <Breadcrumbs items={[{label:group.name},{label:page}]}/>
      <div className="top-tools"><button aria-label="Search workspace Ctrl K" aria-keyshortcuts="Control+k Meta+k" className="workspace-search" onClick={search}><Search size={15}/><span>Search workspace</span>{' '}<kbd>Ctrl K</kbd></button>
      <IconButton label="Refresh workspace" disabled={busy} onClick={refresh}><RefreshCw size={16}/></IconButton>
      <ActionMenu label="Account menu" actions={[{label:'Workspace account',onSelect:()=>openPage('Account')}]}/></div>
    </header>{children}</div>
    {mobile&&<Dialog title="Workspace navigation" onDismiss={()=>showMobile(false)}>{navigation}</Dialog>}
  </div>
}
