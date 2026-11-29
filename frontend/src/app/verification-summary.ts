'use client';
import {useEffect,useState} from 'react';
type Proof={status:string;expires_at:number|null};
type Summary=Record<string,Proof>;

// Read only local proof metadata. Visiting an inventory never starts a DNS lookup.
export function useVerificationSummary(active:boolean, revision:unknown){
  const [state,setState]=useState<{revision:unknown;values:Summary}|null>(null);
  useEffect(()=>{
    if(!active)return;
    const controller=new AbortController();
    fetch('/api/verification-summary',{cache:'no-store',credentials:'same-origin',signal:controller.signal})
      .then(async r=>{if(!r.ok)throw Error();return await r.json() as Summary})
      .then(values=>{if(!controller.signal.aborted)setState({revision,values})})
      .catch(()=>{if(!controller.signal.aborted)setState(null)});
    return ()=>controller.abort();
  },[active,revision]);
  return active&&state?.revision===revision?state?.values:null;
}
export function proofLabel(proof:Proof|undefined, now:number){
  if(!proof)return 'Unavailable';
  if(proof.expires_at!==null&&proof.expires_at*1000<=now)return 'Expired';
  return proof.status.charAt(0).toUpperCase()+proof.status.slice(1);
}
