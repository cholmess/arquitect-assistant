import React, {useEffect, useRef, useState} from 'react';
import brand from '../brand.json';

const PATH='/examples/oam-historical-preview/plaza-preview.jpg';
const BYTES=204701;
const SHA='d6a8c50490440017439c795d296ee3a64e7e4d5f80930a06b9f5559c9907c66e';

async function verifiedImage(signal){
  const response=await fetch(PATH,{signal,redirect:'error',mode:'same-origin',credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer'});
  if(!response.ok||response.headers.get('content-type')?.split(';')[0].trim().toLowerCase()!=='image/jpeg')
    throw new Error('Invalid image response');
  const length=response.headers.get('content-length');
  if(length!==null&&length!==String(BYTES))throw new Error('Invalid image size');
  const reader=response.body?.getReader();
  if(!reader)throw new Error('Bounded streaming required');
  const raw=new Uint8Array(BYTES);
  let offset=0;
  try{
    while(true){
      const {value,done}=await reader.read();
      if(done)break;
      if(!(value instanceof Uint8Array)||offset+value.length>BYTES)throw new Error('Invalid image size');
      raw.set(value,offset);offset+=value.length;
    }
  }finally{
    // Release/cancel even on invalid length or aborted navigation.
    try{await reader.cancel();}catch(_){}
    reader.releaseLock();
  }
  if(offset!==BYTES||!globalThis.crypto?.subtle)throw new Error('Image integrity unavailable');
  const digest=await globalThis.crypto.subtle.digest('SHA-256',raw);
  const hex=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
  if(hex!==SHA||signal.aborted)throw new Error('Image mismatch');
  return new Blob([raw],{type:'image/jpeg'});
}

/** Standalone historical illustration; never observes, selects or links a site. */
export default function PlusHistoricalAerial(){
  const [state,setState]=useState({status:'idle',url:null});
  const active=useRef(null);
  const urlRef=useRef(null);
  function clear(){
    active.current?.abort();active.current=null;
    if(urlRef.current){URL.revokeObjectURL(urlRef.current);urlRef.current=null;}
  }
  useEffect(()=>()=>clear(),[]);
  async function show(){
    clear();
    const controller=new AbortController();active.current=controller;
    setState({status:'loading',url:null});
    try{
      const blob=await verifiedImage(controller.signal);
      if(active.current!==controller||controller.signal.aborted)return;
      const url=URL.createObjectURL(blob);urlRef.current=url;
      setState({status:'ready',url});
    }catch(_){
      if(active.current===controller&&!controller.signal.aborted)
        setState({status:'error',url:null});
    }finally{
      if(active.current===controller)active.current=null;
    }
  }
  function hide(){clear();setState({status:'idle',url:null});}
  function decodeError(expected){
    if(urlRef.current!==expected)return;
    clear();setState({status:'error',url:null});
  }
  return <section aria-label="Imagen aérea histórica de referencia">
    <h3>Referencia aérea histórica · Santiago</h3>
    <p>Plaza de Bolsillo, Santo Domingo con Teatinos. Captura del 22 de octubre de 2023.</p>
    <p><strong>No corresponde a un sitio candidato.</strong> Ilustración pública histórica y sin georreferencia;
      no acredita condiciones actuales, límites prediales, disponibilidad, escala, permiso ni diseño.</p>
    {state.status==='loading' ?
      <><p role="status">Verificando bytes de la imagen local…</p><button type="button" onClick={hide}>Cancelar carga</button></> :
      state.status==='ready' ?
      <><button type="button" onClick={hide}>Ocultar referencia histórica</button>
        <figure style={{margin:'1rem 0'}}>
          <img src={state.url} onError={()=>decodeError(state.url)} alt="Vista aérea histórica de la plaza pública y su entorno urbano, Santiago, 22 de octubre de 2023."
            width="960" height="871" style={{display:'block',width:'100%',maxWidth:'960px',height:'auto'}}/>
          <figcaption>Imagen histórica de 2023, reducida a JPEG, sin escala ni alineación verificadas.</figcaption>
        </figure></> :
      <button type="button" onClick={show}>Ver referencia histórica local</button>}
    {state.status==='error'&&<p role="alert">No se pudo verificar o mostrar la imagen local. No se mostrará una sustitución.</p>}
    <p>Atribución: Ariel López / Open Imagery Network contributors, vía OpenAerialMap.
      Adaptación {brand.name}: reducción a JPEG.{' '}
      <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>
      {' · '}<a href="https://api.openaerialmap.org/meta/65c05f8eacb04c0001db20a1" target="_blank" rel="noopener noreferrer">Ficha de origen (enlace externo)</a>.
    </p>
  </section>;
}
