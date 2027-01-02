import React,{useEffect,useRef,useState} from 'react';
import SheetExample from './studio/SheetExample';
import {Link,useLocation} from 'react-router-dom';
import {Alert,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Stack,TextField,Typography,Box} from '@mui/material';
import {failure,requestTurn as request} from './studio/engineRequest';
import {joinPackages,openPackage,save} from './studio/drawingPackage';
import {PLAN_SETS,optionsFor,sheetGroups} from './studio/planSets';
import OccupancyLoad,{EMPTY_OCCUPANCY,badOccupancy,occupancyOptions} from './OccupancyLoad';
import Installations,{PROPOSE,ProposalReview,proposeOptions} from './Installations';
import SiteForm from './SiteForm';
import {takeModel} from './shared/modelHandoff';
import './PlanCompiler.css';
import './DrawingSet.css';

const EXAMPLE='/examples/casa-dos-pisos/casa-especialidades.ifc';
const SCALES=[20,25,50,75,100,200,500],PAPERS=['A3','A2','A1','A0'];
const DETAILS=[['address','Dirección'],['owner','Propietario'],['architect','Arquitecto']],EMPTY={address:'',owner:'',architect:''};
const list=names=>names.length>1?names.slice(0,-1).join(', ')+' ni '+names[names.length-1]:names[0];
const metres=v=>v.toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2});

// model: an IFC made here from a 2D plan, as {file, from, warnings}; onBack returns to that plan.
// From a proposal on a lot it also brings {site, many, units, back}: the site options, whether it has several dwellings and the useful area of each.
export default function DrawingSet({model=null,onBack}){
  const wantsExample=new URLSearchParams(useLocation().search).get('ejemplo')==='casa-dos-pisos';
  const [file,setFile]=useState(model?.file||null),[example,setExample]=useState(false);
  const [project,setProject]=useState(''),[office,setOffice]=useState(''),[scale,setScale]=useState('auto'),[paper,setPaper]=useState('auto');
  const [dimensions,setDimensions]=useState(true),[details,setDetails]=useState(EMPTY);
  const [occupancy,setOccupancy]=useState({...EMPTY_OCCUPANCY,units:model?.units||''}),[propose,setPropose]=useState(model?.many?{...PROPOSE,on:false}:PROPOSE);
  const [cuts,setCuts]=useState({A:'',B:''}),[lot,setLot]=useState({site:model?.site||null,error:''}),[models,setModels]=useState(0);
  const [busy,setBusy]=useState(''),[error,setError]=useState(''),[shown,setShown]=useState('');
  // One entry per set: the options it was drawn with, and its sheets or the reason there are none.
  const [sets,setSets]=useState({});
  const mounted=useRef(true),view=useRef(null),current=useRef({}),working=useRef(false);
  const written=fields=>Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.trim()]).filter(([,v])=>v));
  // A model traced from a floor plan has walls and openings only: its installations are always a proposal.
  const wanted=model&&!propose.on?PLAN_SETS.filter(p=>p.id==='arquitectura'):PLAN_SETS;
  const options=()=>({scale,paper,dimensions,...occupancyOptions(occupancy),...proposeOptions(propose),...written({project,office,...details}),
    sections:Object.fromEntries(Object.entries(cuts).filter(([,v])=>v.trim()!=='').map(([k,v])=>[k,Number(v.replace(',','.'))])),...(lot.site?{site:lot.site}:{})});
  const badCut=Object.entries(cuts).find(([k,v])=>{
    if(v.trim()==='')return false;
    const n=Number(v.replace(',','.')),range=sets.arquitectura?.pack?.manifest.sections[k].range_m;
    return !Number.isFinite(n)||n<=0||(range&&n>=range);
  });
  const pending=wanted.filter(p=>sets[p.id]?.made!==optionsFor(p,options()));
  const stale=pending.some(p=>sets[p.id]),drawn=wanted.filter(p=>sets[p.id]?.pack),complete=!!drawn.length&&!pending.length;
  const free=entry=>entry?.pack?.urls.forEach(u=>URL.revokeObjectURL(u));
  const keep=next=>{current.current=next;setSets(next);};
  const release=()=>{Object.values(current.current).forEach(free);current.current={};};
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;release();};},[]);
  function choose(next,isExample=false){release();setSets({});setError('');setCuts({A:'',B:''});setOccupancy(EMPTY_OCCUPANCY);setPropose(p=>({...p,rooms:{}}));setLot({site:null,error:''});setModels(n=>n+1);setProject('');setDetails(d=>({...EMPTY,architect:d.architect}));setFile(next);setExample(isExample);setShown('');}

  // The engine draws one model at a time, so the sets are asked for in turn and
  // each one is shown as soon as it arrives.
  async function draw(source=file,chosen=options(),again=''){
    if(working.current)return;
    working.current=true;setError('');
    let seen=false;
    try{
      for(const set of wanted){
        const made=optionsFor(set,chosen);
        if(set.id!==again&&current.current[set.id]?.made===made)continue;
        setBusy(set.working);
        const f=new FormData();f.append('file',source);f.append('options',made);
        const r=await request(set.url,{method:'POST',body:f});
        if(!mounted.current)return;
        let entry;
        if(r.ok){
          const blob=await r.blob();
          try{entry={made,pack:await openPackage(blob,set.pdf,set.table,set.model)};}catch{throw new Error('Este navegador no pudo abrir las láminas. Actualízalo y vuelve a intentar.');}
          if(!mounted.current){free(entry);return;}
        }else{
          const reason=await failure(r,set.fallback);
          if(r.status!==422)throw reason;
          entry={made,reason:reason.message};
        }
        free(current.current[set.id]);
        keep({...current.current,[set.id]:entry});
        if(entry.pack&&!seen){seen=true;reveal();}
      }
      const refused=Object.values(current.current);
      if(refused.every(e=>!e.pack)){keep({});throw new Error(refused[0].reason);}
    }catch(e){if(mounted.current)setError(e.message);}finally{working.current=false;if(mounted.current)setBusy('');}
  }
  // Bring the sheet into view when it is above or mostly below the window, as on a phone.
  const reveal=()=>requestAnimationFrame(()=>{const box=view.current?.getBoundingClientRect?.();if(box&&(box.top<0||box.top>window.innerHeight*.6))view.current.scrollIntoView?.({block:'start'});});
  function saveAll(){
    const url=URL.createObjectURL(joinPackages(drawn.map(p=>({folder:p.id,data:sets[p.id].pack.data}))));
    save(url,'planos.zip');setTimeout(()=>URL.revokeObjectURL(url),60000);
  }
  async function drawExample(){
    if(working.current)return;
    setBusy('Abriendo la casa de ejemplo.');setError('');
    try{
      const r=await fetch(EXAMPLE),data=r.ok?await r.arrayBuffer():new ArrayBuffer(0);
      if(new TextDecoder().decode(data.slice(0,12))!=='ISO-10303-21')throw new Error('No se pudo cargar la casa de ejemplo.');
      if(!mounted.current)return;
      const model=new File([data],'casa-especialidades.ifc');
      choose(model,true);setScale('auto');setPaper('auto');
      await draw(model,{scale:'auto',paper:'auto',dimensions,...proposeOptions({...propose,rooms:{}}),...written({office,architect:details.architect}),sections:{}});
    }catch(e){if(mounted.current)setError(e.message);}finally{if(mounted.current)setBusy('');}
  }
  const started=useRef(false);
  useEffect(()=>{if(wantsExample&&!started.current){started.current=true;drawExample();}},[wantsExample]);
  useEffect(()=>{if(model&&!started.current){started.current=true;draw(model.file);}},[model]);
  // A version of a shared project, sent here to be drawn.
  useEffect(()=>{const sent=model?null:takeModel();if(sent){started.current=true;choose(sent);draw(sent);}},[]);

  const visible=Object.fromEntries(wanted.map(p=>[p.id,sets[p.id]]));
  const manifest=visible.arquitectura?.pack?.manifest,specialties=visible.especialidades?.pack?.manifest,proposal=specialties?.proposal;
  const groups=sheetGroups(visible),sheets=groups.flatMap(g=>g.sheets),at=Math.max(0,sheets.findIndex(s=>s.key===shown)),sheet=sheets[at];
  const old=!!sheet&&pending.some(p=>p.id===sheet.set);
  const step=n=>setShown(sheets[at+n].key);
  const missing=manifest?[...manifest.skipped_levels.filter(l=>!model||l.level!=='Cubierta').map(l=>`una planta del nivel «${l.level}» (${l.reason})`),
    ...(manifest.omitted_elements.length?[`${manifest.omitted_elements.length} elementos sin geometría utilizable`]:[]),
    ...(manifest.omitted_labels.length?[`${manifest.omitted_labels.length} etiquetas o cotas que no cabían o no tenían nombre`]:[]),
    ...(manifest.omitted_services?[`${manifest.omitted_services} tramos de instalaciones, que no van en las láminas de arquitectura`]:[])]:[];
  const missingSpecialties=specialties?[...(specialties.omitted_elements.length?[`${specialties.omitted_elements.length} elementos sin geometría utilizable`]:[]),
    ...(specialties.omitted_labels.length?[`${specialties.omitted_labels.length} textos que no cabían o no tenían nombre`]:[])]:[];
  const refused=wanted.filter(p=>sets[p.id]?.reason);
  const assumed=(manifest?.origin?.statements||[]).filter(s=>!s.confirmed);
  const unknown=manifest?manifest.areas.floors.filter(f=>f.gross_m2===null).map(f=>`en ${f.level}, ${f.notes.join(' y ')}`).join('; ')+'.':'';
  const action=<div className="set-action">
      <div className="compiler-go">
        {!complete&&<Button variant="contained" size="large" disabled={!file||!!busy||!!badCut||badOccupancy(occupancy)||!!lot.error} onClick={()=>draw()}>{stale?'Actualizar láminas':drawn.length?'Completar las láminas':'Dibujar los planos'}</Button>}
        {busy?<Typography variant="body2" color="text.secondary" role="status">{busy}</Typography>
          :stale?<Typography variant="body2" color="text.secondary">Las láminas en pantalla no incluyen tus últimos cambios.</Typography>:null}
        {complete&&!busy&&<>
          <Button variant="contained" size="large" onClick={saveAll}>Descargar todo</Button>
          <Typography variant="body2" color="text.secondary">{sheets.length} láminas en PDF y DXF, con sus cuadros, en un ZIP.</Typography>
          <div className="set-pdfs">{drawn.map(p=><a key={p.id} href={sets[p.id].pack.whole} download={p.pdf}>Sólo el PDF de {p.name}</a>)}</div>
        </>}
      </div>
      {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
      {!!drawn.length&&!busy&&refused.map(p=><Alert key={p.id} severity="info">Sin láminas de {p.name}. {sets[p.id].reason}{/ocupado|tarda demasiado/.test(sets[p.id].reason)&&<Button size="small" onClick={()=>draw(file,options(),p.id)}>Reintentar</Button>}</Alert>)}
    </div>;
  return <Stack spacing={4}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Planos</Typography>{!sheet&&<Typography color="text.secondary">{model?'Plantas, cortes, elevaciones, cubierta, superficies y carga de ocupación, '+(model.site?'emplazamiento y rasantes, desde la propuesta que elegiste. Lo que se supuso va escrito en las láminas.':'desde el plano que revisaste, y una propuesta de instalaciones. Lo que no confirmaste va escrito como supuesto. Si declaras el terreno, también el emplazamiento y las rasantes.'):'Carga el modelo una vez. Recibes plantas, cortes, elevaciones, cubierta, superficies y carga de ocupación, y además la estructura y las instalaciones que ya traiga. En una vivienda, las instalaciones que falten se proponen. Si declaras el terreno, también el emplazamiento y las rasantes.'}</Typography>}</Box>
    <div className={`compiler set-layout${sheet?' is-drawn':''}`}>
      <div className="compiler-view" ref={view}>
        {sheet?<>
          <a className="set-sheet" href={sheet.pdfUrl} target="_blank" rel="noreferrer" aria-label={`Abrir ${sheet.code} en PDF`}><img src={sheet.image} alt={`Lámina ${sheet.code}: ${sheet.drawings.join('; ')}`} width={sheet.manifest.paper_mm[0]} height={sheet.manifest.paper_mm[1]}/></a>
          <div className="set-caption">
            <span><strong>{sheet.code}</strong> {sheet.title}</span><span>{['areas','site','rasantes'].includes(sheet.kind)?'Escala indicada':`1:${sheet.manifest.scale}`} en {sheet.manifest.paper}</span>
            {!old&&<span className="set-links"><a href={sheet.pdfUrl} target="_blank" rel="noreferrer">Abrir PDF</a><a href={sheet.dxfUrl} download={sheet.dxf.split('/').pop()}>DXF</a></span>}
          </div>
          <div className="set-step"><Button size="small" disabled={!at} onClick={()=>step(-1)}>Anterior</Button><span>Lámina {at+1} de {sheets.length}</span><Button size="small" disabled={at===sheets.length-1} onClick={()=>step(1)}>Siguiente</Button></div>
          {action}
        </>:<><SheetExample/></>}
      </div>
      {sheet&&<nav className="set-rail" aria-labelledby="set-rail"><h2 id="set-rail">Láminas</h2><div className="set-groups">{groups.map(g=><div key={g.title} role="group" aria-label={g.title}><h3>{g.title}</h3>
        <div>{g.sheets.map(s=><button type="button" key={s.key} aria-pressed={s===sheet} onClick={()=>{setShown(s.key);reveal();}}><b>{s.code}</b> <span>{s.title}</span></button>)}</div></div>)}</div></nav>}
      <div className="compiler-form">
        {model?<section><h2>Modelo</h2><Stack spacing={2}>
          <Typography variant="body2" className="set-file">Construido desde {model.from}.</Typography>
          {model.warnings.map(w=><Typography key={w} variant="body2">{w}</Typography>)}
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}><Button variant="outlined" onClick={onBack}>{model.back||'Volver al plano'}</Button><Button onClick={()=>{const url=URL.createObjectURL(model.file);save(url,model.file.name);setTimeout(()=>URL.revokeObjectURL(url),1000);}}>Descargar el IFC</Button></Stack>
        </Stack></section>:<section><h2>Modelo</h2><Stack spacing={2}>
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
            <Button component="label" variant={file?'outlined':'contained'} disabled={!!busy}>{file?'Cambiar IFC':'Cargar IFC'}<input aria-label="Modelo IFC" type="file" hidden accept=".ifc" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)choose(next);}}/></Button>
            {!file&&<Button disabled={!!busy} onClick={drawExample}>Usar la casa de ejemplo</Button>}
          </Stack>
          <Typography variant="body2" color="text.secondary" className="set-file">{file?example?'Casa de dos pisos con estructura e instalaciones, un modelo ficticio.':file.name:'Un solo archivo IFC, de hasta 16 MB, con sus pisos definidos. Puede traer estructura e instalaciones.'}</Typography>
          {!file&&<Typography variant="body2">¿Sin modelo? Parte <Link to="/desde-plano">desde un DWG o un croquis</Link>.</Typography>}
        </Stack></section>}

        <section><h2>Lámina</h2><Stack spacing={2}>
          <TextField size="small" label="Proyecto" value={project} placeholder={(manifest||specialties)?.project||'Se lee del modelo'} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={!!busy} onChange={e=>setProject(e.target.value)}/>
          <TextField size="small" label="Oficina (opcional)" value={office} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={!!busy} onChange={e=>setOffice(e.target.value)}/>
          <div className="compiler-pair">
            <TextField select size="small" label="Escala" value={scale} disabled={!!busy} onChange={e=>setScale(e.target.value)}><MenuItem value="auto">Automática</MenuItem>{SCALES.map(n=><MenuItem key={n} value={n}>1:{n}</MenuItem>)}</TextField>
            <TextField select size="small" label="Formato" value={paper} disabled={!!busy} onChange={e=>setPaper(e.target.value)}><MenuItem value="auto">Automático</MenuItem>{PAPERS.map(n=><MenuItem key={n} value={n}>{n}</MenuItem>)}</TextField>
          </div>
          <FormControlLabel className="set-dimensions" control={<Checkbox size="small" checked={dimensions} disabled={!!busy} onChange={e=>setDimensions(e.target.checked)}/>} label="Con cotas"/>
          <details className="set-details"><summary>Más datos para la viñeta</summary><Stack spacing={2}>
            {DETAILS.map(([key,label])=><TextField key={key} size="small" label={label} value={details[key]} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={!!busy} onChange={e=>setDetails(d=>({...d,[key]:e.target.value}))}/>)}
          </Stack></details>
        </Stack></section>

        {manifest&&<section><h2>Cortes</h2><Stack spacing={2}>
          <Typography variant="body2" color="text.secondary">Se ubicaron solos, buscando la escalera y los vanos. Para moverlos, escribe la distancia en metros desde el borde inferior (A) o izquierdo (B) de la planta.</Typography>
          <div className="compiler-pair">{['A','B'].map(k=><TextField key={k} size="small" label={`Corte ${k}-${k}'`} value={cuts[k]} placeholder={metres(manifest.sections[k].offset_m)} InputLabelProps={{shrink:true}} inputProps={{inputMode:'decimal'}} disabled={!!busy}
            error={badCut?.[0]===k} helperText={`Entre 0 y ${metres(manifest.sections[k].range_m)} m`} onChange={e=>setCuts(c=>({...c,[k]:e.target.value}))}/>)}</div>
        </Stack></section>}

        {manifest&&<OccupancyLoad load={manifest.occupancy} areas={manifest.areas} value={occupancy} onChange={setOccupancy} disabled={!!busy} stale={pending.some(p=>p.id==='arquitectura')}/>}

        {file&&<Installations value={propose} onChange={setPropose} floors={manifest?.areas.floors} proposal={proposal} refused={propose.on&&!!visible.especialidades?.reason} disabled={!!busy}/>}

        {model?.site?<section><h2>Emplazamiento</h2><Typography variant="body2" color="text.secondary">El terreno, los estacionamientos y los otros edificios vienen de la propuesta. Para cambiarlos, vuelve a ella.</Typography></section>:manifest?.site_context&&<SiteForm key={models} context={manifest.site_context} example={example} busy={!!busy} onChange={setLot}/>}

        {!sheet&&action}
      </div>

      {sheet&&<div className="set-review">
        {!stale&&<ProposalReview proposal={proposal} model={sets.especialidades?.pack?.model}/>}
        <section><h2>Cantidades y omisiones</h2><Stack spacing={1.5}>
          {manifest&&<Typography className="set-areas">{manifest.areas.gross_m2===null?<span>La superficie edificada no se pudo calcular: {unknown}</span>:<span>Superficie edificada: <strong>{metres(manifest.areas.gross_m2)} m²</strong></span>}{!stale&&<a href={sets.arquitectura.pack.table} download="superficies.csv">Descargar cuadro en CSV</a>}</Typography>}
          {specialties&&!stale&&<Typography className="set-areas"><span>Largos, unidades y volúmenes de las especialidades</span><a href={sets.especialidades.pack.table} download="cubicacion.csv">Descargar cantidades en CSV</a></Typography>}
          {!!specialties?.unclassified_elements&&<Alert severity="warning">{specialties.unclassified_elements===1?'Un elemento no dice':`${specialties.unclassified_elements} elementos no dicen`} a qué sistema pertenece{specialties.unclassified_elements===1?'':'n'}. Están en «Otras instalaciones», sin clasificar. Asígnales un sistema en tu programa y vuelve a exportar.</Alert>}
          {!!proposal?.reason&&!/ya trae todas/.test(proposal.reason)&&<Typography variant="body2">No se propusieron instalaciones. {proposal.reason}</Typography>}
          {!!specialties?.absent_specialties.length&&<Typography variant="body2" color="text.secondary">El modelo no trae {list(specialties.absent_specialties.map(s=>s.toLowerCase()))}.</Typography>}
          {!!assumed.length&&<Box><Typography variant="body2"><strong>Supuestos sin confirmar, escritos en las láminas:</strong></Typography><ul className="set-assumed">{assumed.map(s=><li key={s.text}>{s.text}</li>)}</ul></Box>}
          {!!missing.length&&<Typography variant="body2" color="text.secondary">Quedó fuera de arquitectura: {missing.join('; ')}.</Typography>}
          {!!missingSpecialties.length&&<Typography variant="body2" color="text.secondary">Quedó fuera de especialidades: {missingSpecialties.join('; ')}.</Typography>}
        </Stack></section>
      </div>}
    </div>

    <section className="compiler-scope"><Typography component="h2" variant="h6">Qué revisar antes de usar estos planos</Typography>
      <Typography color="text.secondary">Es un borrador para revisión profesional. Dibuja y mide lo que está en el modelo. El emplazamiento usa los deslindes, niveles y exigencias que tú declaras y la tabla del artículo 2.6.3 de la OGUC para edificación aislada: revísalos con el certificado de informaciones previas, porque el plan regulador puede exigir más. La superficie edificada llega a la cara exterior de los muros y descuenta los vacíos; lo cubierto y abierto se informa aparte, sin sumarlo. Las elevaciones llevan el nombre de su orientación sólo si el modelo declara el norte.</Typography>
      <Typography color="text.secondary" sx={{mt:1.5}}>La estructura se dibuja sólo si alguien ya la modeló: no la propone ni la calcula. Las láminas que dicen «propuesta» son un primer trazado hecho con los mínimos que las normas chilenas fijan en números, como enchufes por perímetro, circuitos, gastos y pendientes. No incluyen memorias, demanda, presión ni potencia de gas, y no sirven para declarar ni construir. Cada especialidad la proyecta y la firma un profesional o instalador autorizado.</Typography></section>
  </Stack>;
}
