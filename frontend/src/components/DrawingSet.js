import React,{useEffect,useRef,useState} from 'react';
import {Link,useLocation} from 'react-router-dom';
import {Alert,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Stack,TextField,Typography,Box} from '@mui/material';
import {failure,request} from './studio/engineRequest';
import {openPackage,save} from './studio/drawingPackage';
import './PlanCompiler.css';
import './DrawingSet.css';

const EXAMPLE='/examples/casa-dos-pisos/casa-dos-pisos.ifc';
const SCALES=[20,25,50,75,100,200,500],PAPERS=['A3','A2','A1','A0'];
const DETAILS=[['address','Dirección'],['owner','Propietario'],['architect','Arquitecto']],EMPTY={address:'',owner:'',architect:''};
const metres=v=>v.toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2});

// model: an IFC made here from a 2D plan, as {file, from, warnings}; onBack returns to that plan.
export default function DrawingSet({model=null,onBack}){
  const wantsExample=new URLSearchParams(useLocation().search).get('ejemplo')==='casa-dos-pisos';
  const [file,setFile]=useState(model?.file||null),[example,setExample]=useState(false);
  const [project,setProject]=useState(''),[office,setOffice]=useState(''),[scale,setScale]=useState('auto'),[paper,setPaper]=useState('auto');
  const [dimensions,setDimensions]=useState(true),[details,setDetails]=useState(EMPTY);
  const [cuts,setCuts]=useState({A:'',B:''});
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState(null),[made,setMade]=useState(''),[shown,setShown]=useState(0);
  const mounted=useRef(true),view=useRef(null),current=useRef(null),working=useRef(false);
  const written=fields=>Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.trim()]).filter(([,v])=>v));
  const options=()=>({scale,paper,dimensions,...written({project,office,...details}),
    sections:Object.fromEntries(Object.entries(cuts).filter(([,v])=>v.trim()!=='').map(([k,v])=>[k,Number(v.replace(',','.'))]))});
  const badCut=Object.entries(cuts).find(([k,v])=>{
    if(v.trim()==='')return false;
    const n=Number(v.replace(',','.')),range=result?.manifest.sections[k].range_m;
    return !Number.isFinite(n)||n<=0||(range&&n>=range);
  });
  const stale=!!result&&made!==JSON.stringify(options());
  const release=()=>{current.current?.urls.forEach(u=>URL.revokeObjectURL(u));current.current=null;};
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;release();};},[]);
  function choose(next,isExample=false){release();setResult(null);setError('');setCuts({A:'',B:''});setProject('');setDetails(d=>({...EMPTY,architect:d.architect}));setFile(next);setExample(isExample);setShown(0);}

  async function draw(model=file,chosen=options()){
    if(working.current)return;
    working.current=true;setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',model);f.append('options',JSON.stringify(chosen));
      const r=await request('/api/v1/drawing-set/generate',{method:'POST',body:f});
      if(!r.ok)throw await failure(r,'No se pudo dibujar el juego de planos.');
      const blob=await r.blob();
      let next;
      try{next=await openPackage(blob,'juego-completo.pdf','superficies.csv');}catch{throw new Error('Este navegador no pudo abrir las láminas. Actualízalo y vuelve a intentar.');}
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
      const model=new File([data],'casa-dos-pisos.ifc');
      choose(model,true);setScale('auto');setPaper('auto');
      await draw(model,{scale:'auto',paper:'auto',dimensions,...written({office,architect:details.architect}),sections:{}});
    }catch(e){if(mounted.current)setError(e.message);}finally{if(mounted.current)setBusy(false);}
  }
  const started=useRef(false);
  useEffect(()=>{if(wantsExample&&!started.current){started.current=true;drawExample();}},[wantsExample]);

  useEffect(()=>{if(model&&!started.current){started.current=true;draw(model.file);}},[model]);

  const manifest=result?.manifest,sheet=result?.sheets[shown]||null;
  const missing=manifest?[...manifest.skipped_levels.filter(l=>!model||l.level!=='Cubierta').map(l=>`una planta del nivel «${l.level}» (${l.reason})`),
    ...(manifest.omitted_elements.length?[`${manifest.omitted_elements.length} elementos sin geometría utilizable`]:[]),
    ...(manifest.omitted_labels.length?[`${manifest.omitted_labels.length} etiquetas o cotas que no cabían o no tenían nombre`]:[]),
    ...(manifest.omitted_services?[`${manifest.omitted_services} tramos de instalaciones`]:[])]:[];
  const assumed=(manifest?.origin?.statements||[]).filter(s=>!s.confirmed);
  const unknown=manifest?manifest.areas.floors.filter(f=>f.gross_m2===null).map(f=>`en ${f.level}, ${f.notes.join(' y ')}`).join('; ')+'.':'';
  return <Stack spacing={4}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Juego de planos</Typography><Typography color="text.secondary">{model?'Todas las plantas, dos cortes, cuatro elevaciones, la cubierta y el cuadro de superficies, desde el plano que revisaste. Lo que no confirmaste va escrito como supuesto.':<>Carga el modelo de arquitectura y recibe todas las plantas, dos cortes, cuatro elevaciones, la cubierta y el cuadro de superficies, acotados y montados en láminas. Los niveles se leen del modelo.</>}</Typography></Box>
    <div className="compiler">
      <div className="compiler-form">
        {model?<section><h2>Modelo</h2><Stack spacing={2}>
          <Typography variant="body2" className="set-file">Construido desde {model.from}.</Typography>
          {model.warnings.map(w=><Typography key={w} variant="body2">{w}</Typography>)}
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}><Button variant="outlined" onClick={onBack}>Volver al plano</Button><Button onClick={()=>{const url=URL.createObjectURL(model.file);save(url,model.file.name);setTimeout(()=>URL.revokeObjectURL(url),1000);}}>Descargar el IFC</Button></Stack>
        </Stack></section>:<section><h2>Modelo</h2><Stack spacing={2}>
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
            <Button component="label" variant={file?'outlined':'contained'} disabled={busy}>{file?'Cambiar IFC':'Cargar IFC'}<input aria-label="Modelo IFC de arquitectura" type="file" hidden accept=".ifc" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)choose(next);}}/></Button>
            {!file&&<Button disabled={busy} onClick={drawExample}>Usar la casa de ejemplo</Button>}
          </Stack>
          <Typography variant="body2" color="text.secondary" className="set-file">{file?example?'Casa de dos pisos, un modelo ficticio.':file.name:'Un solo archivo IFC, de hasta 16 MB, con sus pisos definidos.'}</Typography>
          {!file&&<Typography variant="body2">¿Sin modelo? Parte <Link to="/desde-plano">desde un DWG o un croquis</Link>.</Typography>}
        </Stack></section>}

        <section><h2>Lámina</h2><Stack spacing={2}>
          <TextField size="small" label="Proyecto" value={project} placeholder={manifest?.project||'Se lee del modelo'} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={busy} onChange={e=>setProject(e.target.value)}/>
          <TextField size="small" label="Oficina (opcional)" value={office} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={busy} onChange={e=>setOffice(e.target.value)}/>
          <div className="compiler-pair">
            <TextField select size="small" label="Escala" value={scale} disabled={busy} onChange={e=>setScale(e.target.value)}><MenuItem value="auto">Automática</MenuItem>{SCALES.map(n=><MenuItem key={n} value={n}>1:{n}</MenuItem>)}</TextField>
            <TextField select size="small" label="Formato" value={paper} disabled={busy} onChange={e=>setPaper(e.target.value)}><MenuItem value="auto">Automático</MenuItem>{PAPERS.map(n=><MenuItem key={n} value={n}>{n}</MenuItem>)}</TextField>
          </div>
          <FormControlLabel className="set-dimensions" control={<Checkbox size="small" checked={dimensions} disabled={busy} onChange={e=>setDimensions(e.target.checked)}/>} label="Con cotas"/>
          <details className="set-details"><summary>Más datos para la viñeta</summary><Stack spacing={2}>
            {DETAILS.map(([key,label])=><TextField key={key} size="small" label={label} value={details[key]} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={busy} onChange={e=>setDetails(d=>({...d,[key]:e.target.value}))}/>)}
          </Stack></details>
        </Stack></section>

        {manifest&&<section><h2>Cortes</h2><Stack spacing={2}>
          <Typography variant="body2" color="text.secondary">Se ubicaron solos, buscando la escalera y los vanos. Para moverlos, escribe la distancia en metros desde el borde inferior (A) o izquierdo (B) de la planta.</Typography>
          <div className="compiler-pair">{['A','B'].map(k=><TextField key={k} size="small" label={`Corte ${k}-${k}'`} value={cuts[k]} placeholder={metres(manifest.sections[k].offset_m)} InputLabelProps={{shrink:true}} inputProps={{inputMode:'decimal'}} disabled={busy}
            error={badCut?.[0]===k} helperText={`Entre 0 y ${metres(manifest.sections[k].range_m)} m`} onChange={e=>setCuts(c=>({...c,[k]:e.target.value}))}/>)}</div>
        </Stack></section>}

        <div className="compiler-go">
          {(!result||stale)&&<Button variant="contained" size="large" disabled={!file||busy||!!badCut} onClick={()=>draw()}>{result?'Actualizar láminas':'Dibujar juego de planos'}</Button>}
          {busy?<Typography variant="body2" color="text.secondary" role="status">Dibujando. Una casa tarda segundos; un edificio, un par de minutos.</Typography>
            :stale?<Typography variant="body2" color="text.secondary">Las láminas en pantalla no incluyen tus últimos cambios.</Typography>:null}
          {result&&!stale&&!busy&&<>
            <Button variant="contained" size="large" onClick={()=>save(result.whole,'juego-completo.pdf')}>Descargar PDF completo</Button>
            <Button variant="outlined" onClick={()=>save(result.zip,'juego-de-planos.zip')}>Descargar todo, con DXF</Button>
          </>}
        </div>
        {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
      </div>

      <div className="compiler-view" ref={view}>
        {sheet?<>
          <a className="set-sheet" href={sheet.pdfUrl} target="_blank" rel="noreferrer" aria-label={`Abrir ${sheet.code} en PDF`}><img src={sheet.image} alt={`Lámina ${sheet.code}: ${sheet.drawings.join(', ')}`} width={manifest.paper_mm[0]} height={manifest.paper_mm[1]}/></a>
          <div className="set-caption">
            <span><strong>{sheet.code}</strong> {sheet.title}</span><span>{sheet.kind==='areas'?'Escala indicada':`1:${manifest.scale}`} en {manifest.paper}</span>
            {!stale&&<span className="set-links"><a href={sheet.pdfUrl} target="_blank" rel="noreferrer">Abrir PDF</a><a href={sheet.dxfUrl} download={sheet.dxf.split('/').pop()}>DXF</a></span>}
          </div>
          <div className="set-index" role="group" aria-label="Láminas del juego">{result.sheets.map((s,i)=><button type="button" key={s.code} aria-pressed={i===shown} onClick={()=>setShown(i)}><img src={s.image} alt="" width={manifest.paper_mm[0]} height={manifest.paper_mm[1]}/><span><b>{s.code}</b> {s.title}</span></button>)}</div>
          <Typography className="set-areas">{manifest.areas.gross_m2===null?<span>La superficie edificada no se pudo calcular: {unknown}</span>:<span>Superficie edificada: <strong>{metres(manifest.areas.gross_m2)} m²</strong></span>}{!stale&&<a href={result.table} download="superficies.csv">Descargar cuadro en CSV</a>}</Typography>
          {!!assumed.length&&<Box><Typography variant="body2"><strong>Supuestos sin confirmar, escritos en las láminas:</strong></Typography><ul className="set-assumed">{assumed.map(s=><li key={s.text}>{s.text}</li>)}</ul></Box>}
          {!!missing.length&&<Typography variant="body2" color="text.secondary">Quedó fuera: {missing.join('; ')}.</Typography>}
        </>:<><div className="set-blank" aria-hidden="true"/><Typography variant="body2" color="text.secondary">Aquí verás cada lámina antes de descargarla.</Typography></>}
      </div>
    </div>

    <section className="compiler-scope"><Typography component="h2" variant="h6">Qué revisar antes de usar estos planos</Typography>
      <Typography color="text.secondary">Es un borrador para revisión profesional. Dibuja y mide lo que está en el modelo: todavía no incluye terreno, emplazamiento, rasantes ni carga de ocupación. La superficie edificada llega a la cara exterior de los muros y descuenta los vacíos; lo cubierto y abierto se informa aparte, sin sumarlo. Las elevaciones llevan el nombre de su orientación sólo si el modelo declara el norte. Si el modelo trae estructura o instalaciones, dibújalas en <Link to="/especialidades">Especialidades</Link>.</Typography></section>
  </Stack>;
}
