import React,{useEffect,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Button,LinearProgress,MenuItem,Stack,TextField,Typography,Box} from '@mui/material';
import {failure,request} from './studio/engineRequest';
import {openPackage,save} from './studio/drawingPackage';
import './PlanCompiler.css';
import './DrawingSet.css';
import './SpecialtySet.css';

const EXAMPLE='/examples/casa-dos-pisos/casa-especialidades.ifc';
const SCALES=[20,25,50,75,100,200,500],PAPERS=['A3','A2','A1','A0'];
const DETAILS=[['address','Dirección'],['owner','Propietario'],['architect','Arquitecto']],EMPTY={address:'',owner:'',architect:''};
const written=texts=>Object.fromEntries(Object.entries(texts).map(([k,v])=>[k,v.trim()]).filter(([,v])=>v));
const list=names=>names.length>1?names.slice(0,-1).join(', ')+' ni '+names[names.length-1]:names[0];

// Consecutive sheets of one specialty, in the order of the package.
const bySpecialty=sheets=>sheets.reduce((groups,sheet,index)=>{
  const last=groups[groups.length-1];
  if(last?.id===sheet.specialty)last.sheets.push({sheet,index});else groups.push({id:sheet.specialty,title:sheet.specialty_title,sheets:[{sheet,index}]});
  return groups;
},[]);

export default function SpecialtySet(){
  const [file,setFile]=useState(null),[example,setExample]=useState(false);
  const [project,setProject]=useState(''),[office,setOffice]=useState(''),[scale,setScale]=useState('auto'),[paper,setPaper]=useState('auto');
  const [details,setDetails]=useState(EMPTY);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState(null),[made,setMade]=useState(''),[shown,setShown]=useState(0);
  const mounted=useRef(true),view=useRef(null),current=useRef(null),working=useRef(false);
  const options=()=>({scale,paper,...written({project,office,...details})});
  const stale=!!result&&made!==JSON.stringify(options());
  const release=()=>{current.current?.urls.forEach(u=>URL.revokeObjectURL(u));current.current=null;};
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;release();};},[]);
  function choose(next,isExample=false){release();setResult(null);setError('');setProject('');setDetails(d=>({...EMPTY,architect:d.architect}));setFile(next);setExample(isExample);setShown(0);}

  async function draw(model=file,chosen=options()){
    if(working.current)return;
    working.current=true;setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',model);f.append('options',JSON.stringify(chosen));
      const r=await request('/api/v1/specialty-set/generate',{method:'POST',body:f});
      if(!r.ok)throw await failure(r,'No se pudieron dibujar las especialidades.');
      const blob=await r.blob();
      let next;
      try{next=await openPackage(blob,'especialidades.pdf','cubicacion.csv');}catch{throw new Error('Este navegador no pudo abrir las láminas. Actualízalo y vuelve a intentar.');}
      if(!mounted.current){next.urls.forEach(u=>URL.revokeObjectURL(u));return;}
      release();current.current=next;
      setResult(next);setMade(JSON.stringify(chosen));setShown(n=>Math.min(n,next.sheets.length-1));
      requestAnimationFrame(()=>{const box=view.current?.getBoundingClientRect?.();if(box&&(box.top<0||box.top>window.innerHeight*.6))view.current.scrollIntoView?.({block:'start'});});
    }catch(e){if(mounted.current)setError(e.message);}finally{working.current=false;if(mounted.current)setBusy(false);}
  }
  async function drawExample(){
    if(working.current)return;
    setBusy(true);setError('');
    try{
      const r=await fetch(EXAMPLE),data=r.ok?await r.arrayBuffer():new ArrayBuffer(0);
      if(new TextDecoder().decode(data.slice(0,12))!=='ISO-10303-21')throw new Error('No se pudo cargar la casa de ejemplo.');
      if(!mounted.current)return;
      const model=new File([data],'casa-especialidades.ifc');
      choose(model,true);setScale('auto');setPaper('auto');
      await draw(model,{scale:'auto',paper:'auto',...written({office,architect:details.architect})});
    }catch(e){if(mounted.current)setError(e.message);}finally{if(mounted.current)setBusy(false);}
  }

  const manifest=result?.manifest,sheet=result?.sheets[shown]||null;
  const missing=manifest?[...(manifest.omitted_elements.length?[`${manifest.omitted_elements.length} elementos sin geometría utilizable`]:[]),
    ...(manifest.omitted_labels.length?[`${manifest.omitted_labels.length} textos que no cabían o no tenían nombre`]:[])]:[];
  return <Stack spacing={4}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Planos de especialidades</Typography><Typography color="text.secondary">Carga un IFC que ya traiga estructura o instalaciones. Cada especialidad sale en sus propias láminas, sobre la planta en gris, con simbología y cantidades.</Typography></Box>
    <div className="compiler">
      <div className="compiler-form">
        <section><h2>Modelo</h2><Stack spacing={2}>
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
            <Button component="label" variant={file?'outlined':'contained'} disabled={busy}>{file?'Cambiar IFC':'Cargar IFC'}<input aria-label="Modelo IFC con especialidades" type="file" hidden accept=".ifc" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)choose(next);}}/></Button>
            {!file&&<Button disabled={busy} onClick={drawExample}>Usar la casa de ejemplo</Button>}
          </Stack>
          <Typography variant="body2" color="text.secondary" className="set-file">{file?example?'Casa de dos pisos con estructura e instalaciones ficticias.':file.name:'Un solo archivo IFC, de hasta 16 MB, con arquitectura y especialidades juntas.'}</Typography>
        </Stack></section>

        <section><h2>Lámina</h2><Stack spacing={2}>
          <TextField size="small" label="Proyecto" value={project} placeholder={manifest?.project||'Se lee del modelo'} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={busy} onChange={e=>setProject(e.target.value)}/>
          <TextField size="small" label="Oficina (opcional)" value={office} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={busy} onChange={e=>setOffice(e.target.value)}/>
          <details className="set-details"><summary>Más datos para la viñeta</summary><Stack spacing={2}>
            {DETAILS.map(([key,label])=><TextField key={key} size="small" label={label} value={details[key]} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={busy} onChange={e=>setDetails(d=>({...d,[key]:e.target.value}))}/>)}
          </Stack></details>
          <div className="compiler-pair">
            <TextField select size="small" label="Escala" value={scale} disabled={busy} onChange={e=>setScale(e.target.value)}><MenuItem value="auto">Automática</MenuItem>{SCALES.map(n=><MenuItem key={n} value={n}>1:{n}</MenuItem>)}</TextField>
            <TextField select size="small" label="Formato" value={paper} disabled={busy} onChange={e=>setPaper(e.target.value)}><MenuItem value="auto">Automático</MenuItem>{PAPERS.map(n=><MenuItem key={n} value={n}>{n}</MenuItem>)}</TextField>
          </div>
        </Stack></section>

        <div className="compiler-go">
          {(!result||stale)&&<Button variant="contained" size="large" disabled={!file||busy} onClick={()=>draw()}>{result?'Actualizar láminas':'Dibujar especialidades'}</Button>}
          {busy?<Typography variant="body2" color="text.secondary" role="status">Leyendo el modelo y dibujando.</Typography>
            :stale?<Typography variant="body2" color="text.secondary">Las láminas en pantalla no incluyen tus últimos cambios.</Typography>:null}
          {result&&!stale&&!busy&&<>
            <Button variant="contained" size="large" onClick={()=>save(result.whole,'especialidades.pdf')}>Descargar PDF completo</Button>
            <Button variant="outlined" onClick={()=>save(result.zip,'planos-de-especialidades.zip')}>Descargar todo, con DXF y cantidades</Button>
          </>}
        </div>
        {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
      </div>

      <div className="compiler-view" ref={view}>
        {sheet?<>
          <a className="set-sheet" href={sheet.pdfUrl} target="_blank" rel="noreferrer" aria-label={`Abrir ${sheet.code} en PDF`}><img src={sheet.image} alt={`Lámina ${sheet.code}: ${sheet.drawings.join('; ')}`} width={manifest.paper_mm[0]} height={manifest.paper_mm[1]}/></a>
          <div className="set-caption">
            <span><strong>{sheet.code}</strong> {sheet.title}</span><span>1:{manifest.scale} en {manifest.paper}</span>
            {!stale&&<span className="set-links"><a href={sheet.pdfUrl} target="_blank" rel="noreferrer">Abrir PDF</a><a href={sheet.dxfUrl} download={sheet.dxf.split('/').pop()}>DXF</a></span>}
          </div>
          <div className="specialty-index">{bySpecialty(result.sheets).map(g=><div key={g.id} role="group" aria-label={g.title}><h2>{g.title}</h2>
            <div className="set-index">{g.sheets.map(({sheet:s,index})=><button type="button" key={s.code} aria-pressed={index===shown} onClick={()=>setShown(index)}><img src={s.image} alt="" width={manifest.paper_mm[0]} height={manifest.paper_mm[1]}/><span><b>{s.code}</b> {s.title}</span></button>)}</div></div>)}</div>
          {!stale&&<Typography className="set-areas"><span>Largos, unidades y volúmenes por nivel</span><a href={result.table} download="cubicacion.csv">Descargar cantidades en CSV</a></Typography>}
          {!!manifest.unclassified_elements&&<Alert severity="warning">{manifest.unclassified_elements===1?'Un elemento no dice':`${manifest.unclassified_elements} elementos no dicen`} a qué sistema pertenece{manifest.unclassified_elements===1?'':'n'}. Están en «Otras instalaciones», sin clasificar. Asígnales un sistema en tu programa y vuelve a exportar.</Alert>}
          {!!manifest.absent_specialties.length&&<Typography variant="body2" color="text.secondary">El modelo no trae {list(manifest.absent_specialties.map(s=>s.toLowerCase()))}.</Typography>}
          {!!missing.length&&<Typography variant="body2" color="text.secondary">Quedó fuera: {missing.join('; ')}.</Typography>}
        </>:<><div className="set-blank" aria-hidden="true"/><Typography variant="body2" color="text.secondary">Aquí verás cada lámina antes de descargarla.</Typography></>}
      </div>
    </div>

    <section className="compiler-scope"><Typography component="h2" variant="h6">Qué hace y qué no</Typography>
      <Typography color="text.secondary">Dibuja y mide lo que alguien ya modeló. No calcula la estructura, no diseña circuitos ni redes, y no agrega nada que falte. Tampoco hace memorias, cuadros de cargas ni diagramas unilineales. Es un borrador: cada especialidad la proyecta y la firma un profesional o instalador autorizado. Para las plantas, cortes y elevaciones, usa <Link to="/juego">Juego de planos</Link>.</Typography></section>
  </Stack>;
}
