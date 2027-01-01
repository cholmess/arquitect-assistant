import {useEffect,useState} from 'react';

export const FOLDER='/examples/recorrido/';
let asked=null;
// The fictional project, told by the real engine (scripts/generate_recorrido.py).
export function useStory(){
  const [story,setStory]=useState(null),[failed,setFailed]=useState(false);
  useEffect(()=>{
    let here=true;
    asked=asked||fetch(FOLDER+'historia.json').then(r=>{if(!r.ok)throw new Error();return r.json();});
    asked.then(s=>{if(here)setStory(s);},()=>{asked=null;if(here)setFailed(true);});
    return()=>{here=false;};
  },[]);
  return {story,failed};
}
// Every change of the project in the order it was asked, the one that waits at the end.
export const changesOf=story=>[...story.versions.filter(v=>v.plan).map(v=>({...v,id:`v${v.number}`,state:`Versión ${v.number}`})),{...story.waiting,id:'espera',state:'Por aprobar',open:true}];
