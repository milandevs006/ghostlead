'use client';
import {useState,type FormEventHandler} from 'react';
import {Eye, EyeOff} from 'lucide-react';
import Brand from './brand';
import {Button, Field, Input, IconButton} from '../design-system/precision/components';

export default function Authentication({configured,busy,error,onSubmit}:{configured:boolean;busy:boolean;error:string;onSubmit:FormEventHandler<HTMLFormElement>}) {
  const [visible,setVisible]=useState(false);
  return <main className="gl-system precision-auth"><div className="auth-column">
    <Brand large/><h1>{configured?'Sign in to GhostLead':'Create your workspace'}</h1>
    <p>{configured?'Use your workspace owner account.':'Set up the owner account for this GhostLead workspace.'}</p>
    <form onSubmit={onSubmit}>
      {!configured&&<Field label="Workspace">{p=><Input {...p} name="workspace" autoComplete="organization" required maxLength={100}/>}</Field>}
      <Field label="Email">{p=><Input {...p} name="email" type="email" autoComplete="username" required/>}</Field>
      <Field label="Password" hint={configured?undefined:'Use at least 12 characters.'}>{p=><div className="password-field"><Input {...p} name="password" type={visible?'text':'password'} required minLength={configured?undefined:12} autoComplete={configured?'current-password':'new-password'}/><IconButton label={visible?'Hide password':'Show password'} aria-pressed={visible} onClick={()=>setVisible(!visible)}>{visible?<EyeOff size={17}/>:<Eye size={17}/>}</IconButton></div>}</Field>
      {error&&<p role="alert" className="error">{error}</p>}
      <Button variant="primary" type="submit" disabled={busy}>{busy?'Please wait…':configured?'Sign in':'Create workspace'}</Button>
    </form></div></main>
}
