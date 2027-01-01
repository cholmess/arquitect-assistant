import React,{lazy,Suspense,useEffect,useRef,useState} from 'react';
import {Alert,Button,LinearProgress} from '@mui/material';
import {ask} from './officeClient';
import {useOffice} from './SharedOffice';

const ChangePlan=lazy(()=>import('./ChangePlan'));

// The drawing of a change. The engine takes a few seconds, so it is asked for when wanted.
export default function ChangeOnPlan({path,items,title,open=false}){
  const {key}=useOffice(),[wanted,setWanted]=useState(open),[plan,setPlan]=useState(null),[error,setError]=useState(''),here=useRef(true);
  useEffect(()=>{here.current=true;return()=>{here.current=false;};},[]);
  useEffect(()=>{
    if(!wanted)return;
    setError('');ask(key,path).then(r=>{if(here.current)setPlan(r);},e=>{if(here.current){setError(e.message);setWanted(false);}});
  },[wanted,key,path]);
  if(!wanted)return <div className="office-plan-ask">{error&&<Alert severity="info">{error}</Alert>}<Button size="small" variant="outlined" onClick={()=>setWanted(true)}>{error?'Volver a intentar':'Ver en el plano'}</Button></div>;
  const wait=<div className="office-plan-wait" role="status"><LinearProgress/><p className="is-muted">Dibujando el cambio sobre la planta.</p></div>;
  return plan?<Suspense fallback={wait}><ChangePlan plan={plan} items={items} title={title}/></Suspense>:wait;
}
