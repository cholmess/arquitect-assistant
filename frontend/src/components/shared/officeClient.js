import {request} from '../studio/engineRequest';

const BASE='/api/v1/shared-office',KEY='edivetra:oficina';

export async function sharedEnabled(){
  try{const r=await fetch(BASE);const value=r.ok?await r.json():{};return {enabled:value.enabled===true,setup:value.setup===true};}
  catch{return {enabled:false,setup:false};}
}
// The personal key of whoever uses this browser.
export const savedKey=()=>{try{return localStorage.getItem(KEY)||'';}catch{return '';}};
export const keepKey=key=>{try{if(key)localStorage.setItem(KEY,key);else localStorage.removeItem(KEY);}catch{/* the session lasts until the page closes */}};

// A client has no use for the tools of an office, so the menu asks who is here.
const CLIENT=KEY+':mandante';
export const isClient=()=>{try{return !!savedKey()&&localStorage.getItem(CLIENT)==='1';}catch{return false;}};
export const keepClient=value=>{try{if(value)localStorage.setItem(CLIENT,'1');else localStorage.removeItem(CLIENT);}catch{/* the menu stays whole */}window.dispatchEvent(new Event(CLIENT));};
export const watchClient=told=>{window.addEventListener(CLIENT,told);return()=>window.removeEventListener(CLIENT,told);};

export class OfficeError extends Error{constructor(message,status,extra={}){super(message);this.status=status;Object.assign(this,extra);}}

const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
export async function ask(key,path,{method='GET',json,form}={}){
  // Another upload may hold the engine for a few seconds.
  for(let attempt=0;;attempt++){
    const r=await request(BASE+path,{method,cache:'no-store',headers:{...(key?{Authorization:`Bearer ${key}`}:{}),...(json?{'Content-Type':'application/json'}:{})},body:json?JSON.stringify(json):form});
    if(r.status===204)return null;
    if(r.ok)return (r.headers.get('content-type')||'').includes('json')?r.json():r.blob();
    if(r.status===429&&attempt<8){await pause(4000);continue;}
    let body={};try{body=await r.json();}catch{/* a proxy answered */}
    const {detail,...extra}=body;
    throw new OfficeError(typeof detail==='string'?detail:'El servidor de la oficina no respondió. Vuelve a intentar.',r.status,extra);
  }
}
export async function saveFile(key,path,name){
  const url=URL.createObjectURL(await ask(key,path)),a=document.createElement('a');
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
