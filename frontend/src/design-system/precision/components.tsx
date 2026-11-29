'use client';

import React, { useEffect, useId, useRef, useState } from 'react';
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react';
import * as Menu from '@radix-ui/react-dropdown-menu';
import * as Tab from '@radix-ui/react-tabs';
import * as Tip from '@radix-ui/react-tooltip';

type Action = { id?:string; label: string; onSelect: () => void; disabled?: boolean };
export type Outcome = 'Passed' | 'Failed' | 'Warning' | 'Inconclusive' | 'No result' | 'Pending' | 'Verified' | 'Unavailable';
const styles: Record<Outcome, string> = {
  Passed: 'positive', Verified: 'positive', Failed: 'negative', Warning: 'warning',
  Pending: 'warning', Inconclusive: 'neutral', 'No result': 'neutral', Unavailable: 'neutral',
};

export function Button({ variant = 'secondary', className = '', type = 'button', ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'danger' | 'quiet' }) {
  return <button type={type} className={`gl-button gl-${variant} ${className}`} {...props}/>;
}
export function IconButton({ label, children, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return <Button variant="quiet" {...props} className="gl-icon-button" aria-label={label}>{children}</Button>;
}
export function Status({ value }: { value: Outcome }) {
  return <span className={'gl-status gl-'+styles[value]}><i aria-hidden="true"/>{value}</span>;
}
export function Field({ label, hint, error, children }: {
  label: string; hint?: string; error?: string;
  children: (props: { id: string; 'aria-describedby'?: string; 'aria-invalid'?: true }) => ReactNode;
}) {
  const id=useId(), noteId=id+'-note';
  return <div className="gl-field"><label htmlFor={id}>{label}</label>
    {children({ id, 'aria-describedby': error || hint ? noteId : undefined, 'aria-invalid': error ? true : undefined })}
    {(error || hint) && <span id={noteId} className={error?'gl-error':'gl-hint'}>{error || hint}</span>}</div>;
}
export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={'gl-input '+(props.className||'')}/>;
}
export function Select({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (v:string)=>void }) {
  return <select className="gl-input" aria-label={label} value={value} onChange={e=>onChange(e.target.value)}>
    {options.map(v=><option key={v}>{v}</option>)}</select>;
}
export function SearchInput({ label, value, onChange }: { label: string; value: string; onChange:(v:string)=>void }) {
  return <div className="gl-search"><span aria-hidden="true">⌕</span><input aria-label={label} placeholder={label+'…'} value={value} onChange={e=>onChange(e.target.value)}/>
    {value && <IconButton label={'Clear '+label.toLowerCase()} onClick={()=>onChange('')}>×</IconButton>}</div>;
}
export function FilterBar({ children }: {children:ReactNode}) { return <div className="gl-filters" role="group" aria-label="Result filters">{children}</div>; }
export function ActionMenu({ label, actions }: { label:string; actions:Action[] }) {
  return <Menu.Root><Menu.Trigger asChild><button className="gl-button gl-secondary">{label} <span aria-hidden="true">⌄</span></button></Menu.Trigger>
    <Menu.Portal><Menu.Content className="gl-system gl-menu" sideOffset={5}>{actions.map(a=>
      <Menu.Item key={a.label} disabled={a.disabled} onSelect={a.onSelect}>{a.label}</Menu.Item>)}</Menu.Content></Menu.Portal></Menu.Root>;
}
export function Tooltip({ text, children }: {text:string;children:React.ReactElement}) {
  return <Tip.Provider delayDuration={250}><Tip.Root><Tip.Trigger asChild>{children}</Tip.Trigger>
    <Tip.Portal><Tip.Content sideOffset={6} className="gl-system gl-tooltip">{text}</Tip.Content></Tip.Portal></Tip.Root></Tip.Provider>;
}
export function Breadcrumbs({ items }: {items:{label:string;href?:string}[]}) {
  return <nav aria-label="Breadcrumb" className="gl-crumb"><ol>{items.map((item,i)=><li key={item.label}>
    {i>0&&<span aria-hidden="true">›</span>}{item.href && i<items.length-1?<a href={item.href}>{item.label}</a>:
    <span aria-current={i===items.length-1?'page':undefined}>{item.label}</span>}</li>)}</ol></nav>;
}
export function Tabs({ label, items }: {label:string;items:{id:string;label:string;content:ReactNode}[]}) {
  if(!items.length)return null;
  return <Tab.Root defaultValue={items[0].id}><Tab.List className="gl-tabs" aria-label={label}>
    {items.map(t=><Tab.Trigger key={t.id} value={t.id}>{t.label}</Tab.Trigger>)}</Tab.List>
    {items.map(t=><Tab.Content className="gl-tab-body" key={t.id} value={t.id}>{t.content}</Tab.Content>)}</Tab.Root>;
}
export function Dialog({ title, children, onDismiss, drawer=false }: {title:string;children:ReactNode;onDismiss:()=>void;drawer?:boolean}) {
  const ref=useRef<HTMLDialogElement>(null), titleId=useId();
  useEffect(()=>{const el=ref.current!; const opener=document.activeElement instanceof HTMLElement?document.activeElement:null;
    el.showModal();(el.querySelector<HTMLElement>('[data-initial-focus]')||el.querySelector<HTMLElement>('button'))?.focus();
    return ()=>{el.close();if(opener?.isConnected)opener.focus({preventScroll:true})};
  },[]);
  return <dialog ref={ref} aria-labelledby={titleId} className={'gl-system gl-dialog '+(drawer?'gl-drawer':'')}
    onCancel={e=>{e.preventDefault();onDismiss()}} onKeyDown={e=>{
      if(e.key!=='Tab')return;
      const targets=Array.from(e.currentTarget.querySelectorAll<HTMLElement>('button,input,select,textarea,a[href],summary,[tabindex]'))
        .filter(el=>el.tabIndex>=0&&!el.matches(':disabled')&&el.getClientRects().length>0);
      const first=targets[0],last=targets[targets.length-1];
      if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus()}
      else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus()}
    }}><header><h2 id={titleId}>{title}</h2><IconButton label="Close dialog" onClick={onDismiss}>×</IconButton></header>
    <div className="gl-dialog-body">{children}</div></dialog>;
}
export function Drawer(props: Omit<React.ComponentProps<typeof Dialog>,'drawer'>) {return <Dialog {...props} drawer/>;}
export function Confirmation({ title, description, action, onConfirm, onDismiss, busy=false,error }: {title:string;description:string;action:string;busy?:boolean;error?:string;onConfirm:()=>void;onDismiss:()=>void}) {
  return <Dialog title={title} onDismiss={onDismiss}><p>{description}</p>{error&&<p role="alert" className="gl-error">{error}</p>}<div className="gl-actions">
    <Button data-initial-focus disabled={busy} onClick={onDismiss}>Cancel</Button><Button variant="danger" disabled={busy} onClick={onConfirm}>{action}</Button></div></Dialog>;
}
export function CommandPalette({ commands,onDismiss }: {commands:Action[];onDismiss:()=>void}) {
  const [query,setQuery]=useState(''),[active,setActive]=useState(0);const list=useId();
  const matches=commands.filter(c=>!c.disabled&&c.label.toLowerCase().includes(query.trim().toLowerCase())).slice(0,30);
  const index=Math.max(0,Math.min(active,matches.length-1));
  useEffect(()=>{if(matches.length)document.getElementById(list+'-'+index)?.scrollIntoView({block:'nearest'})},[index,query,matches.length,list]);
  function run(c:Action){onDismiss();c.onSelect()}
  return <Dialog title="Search workspace" onDismiss={onDismiss}><Input data-initial-focus aria-label="Command search" role="combobox"
    aria-autocomplete="list" aria-expanded={true} aria-controls={list} aria-activedescendant={matches.length?list+'-'+index:undefined}
    value={query} placeholder="Find a page or record…" onChange={e=>{setQuery(e.target.value);setActive(0)}}
    onKeyDown={e=>{if(!matches.length)return;
      if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();setActive((index+(e.key==='ArrowDown'?1:-1)+matches.length)%matches.length)}
      if(e.key==='Enter'){e.preventDefault();run(matches[index])}}}/>
    <div role="listbox" aria-label="Matching commands" id={list} className="gl-options">{matches.map((c,i)=><button type="button" role="option"
      id={list+'-'+i} key={c.id??c.label} tabIndex={-1} aria-selected={i===index} onMouseMove={()=>setActive(i)} onClick={()=>run(c)}>{c.label}</button>)}</div>
    {!matches.length&&<p role="status">No matching commands. Try a page or record name.</p>}</Dialog>;
}
export function MetricStrip({ items }: {items:{label:string;value:string|number|null;note:string}[]}) {
  return <dl className="gl-metrics">{items.map(m=><div key={m.label}><dt>{m.label}</dt><dd>{m.value??'—'}<small>{m.note}</small></dd></div>)}</dl>;
}
export type Column<R>={key:string;heading:string;render:(row:R)=>ReactNode};
export function DataTable<R>({caption,columns,rows,rowKey,empty}: {caption:string;columns:Column<R>[];rows:R[];rowKey:(r:R)=>string;empty:ReactNode}) {
  if(!rows.length)return <>{empty}</>;
  return <div className="gl-table-wrap" role="region" aria-label={caption} tabIndex={0}><table className="gl-table"><caption className="gl-sr">{caption}</caption>
    <thead><tr>{columns.map(c=><th key={c.key} scope="col">{c.heading}</th>)}</tr></thead>
    <tbody>{rows.map(r=><tr key={rowKey(r)}>{columns.map(c=><td key={c.key}>{c.render(r)}</td>)}</tr>)}</tbody></table></div>;
}
export function Pagination({page,total,onChange}:{page:number;total:number;onChange:(page:number)=>void}) {
  if(total<2)return null;
  return <nav className="gl-pages" aria-label="Pagination"><Button disabled={page<=1} onClick={()=>onChange(page-1)}>Previous</Button>
    <span aria-live="polite">Page {page} of {total}</span><Button disabled={page>=total} onClick={()=>onChange(page+1)}>Next</Button></nav>;
}
export function EmptyState({title,children,action}:{title:string;children:ReactNode;action?:ReactNode}) {
  return <div className="gl-empty"><h3>{title}</h3><p>{children}</p>{action}</div>;
}
export function Skeleton({label}:{label:string}) {
  return <div className="gl-skeleton" role="status"><span>{label}</span><i/><i/><i/></div>;
}
export function Toast({message,urgent=false}:{message:string;urgent?:boolean}) {
  return <div role={urgent?'alert':'status'} aria-atomic="true" className={message?'gl-toast':'gl-sr'}>{message}</div>;
}
export function Timeline({items}:{items:{id:string;label:string;utc:string;note:string}[]}) {
  return <ol className="gl-timeline">{items.map(item=><li key={item.id}><strong>{item.label}</strong><time dateTime={item.utc}>{item.utc}</time><p>{item.note}</p></li>)}</ol>;
}
export function BarChart({label,unit,items}:{label:string;unit:string;items:{label:string;value:number|null}[]}) {
  const values=items.flatMap(i=>i.value!==null&&Number.isFinite(i.value)&&i.value>=0?[i.value]:[]);
  const max=Math.max(1,...values);
  return <figure className="gl-chart"><figcaption>{label} <small>{unit}</small></figcaption>
    {!values.length?<EmptyState title="No measurements">A numeric observation is needed to draw this chart.</EmptyState>:
    <ul>{items.map(i=>{const valid=i.value!==null&&Number.isFinite(i.value)&&i.value>=0;
      return <li key={i.label}><span>{i.label}</span><span aria-hidden="true" className="gl-track">{valid&&i.value!>0&&<i style={{width:(100*i.value!/max)+'%'}}/>}</span>
        <b>{valid?i.value!.toLocaleString('en-US')+' '+unit:'Unavailable'}</b></li>})}</ul>}</figure>;
}
