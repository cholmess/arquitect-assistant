import {createContext,useCallback,useContext,useEffect,useRef,useState} from 'react';

export const OfficeContext=createContext(null);
export const useOffice=()=>useContext(OfficeContext);

// One action at a time: says it is working, shows its error, then reads the office again.
export function useAction(){
  const {refresh}=useOffice(),[busy,setBusy]=useState(false),[error,setError]=useState(''),here=useRef(true);
  useEffect(()=>{here.current=true;return()=>{here.current=false;};},[]);
  const run=useCallback(async work=>{
    setBusy(true);setError('');
    try{const value=await work();await refresh();return value===undefined?true:value;}
    catch(e){if(here.current)setError(e.message);return null;}
    finally{if(here.current)setBusy(false);}
  },[refresh]);
  return {busy,error,setError,run};
}
