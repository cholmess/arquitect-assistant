import React,{useEffect,useMemo,useRef,useState} from 'react';
import SheetExample from './studio/SheetExample';
import {Link,useLocation} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {failure,requestTurn as request} from './studio/engineRequest';
import PlanEditor from './plansource/PlanEditor';
import {HEIGHTS,KINDS,axis,calibrate,changeOpening,distance,draftOf,emptyFloor,extent,fillGap,floorsFrom,metres,noteText,number,removeItem} from './plansource/planDraft';
import SavePlan from './plansource/SavePlan';
import DrawingSet from './DrawingSet';
import PermitFile from './PermitFile';
import brand from '../brand.json';
import './PlanCompiler.css';
import './plansource/PlanSource.css';

const EXAMPLE='/examples/casa-en-dwg/casa-en-dwg.dwg';
const UNITS=[['mm','Milímetros'],['cm','Centímetros'],['m','Metros'],['in','Pulgadas'],['ft','Pies']];
const ROLES=[['muros','Muros'],['puertas','Puertas'],['ventanas','Ventanas'],['escaleras','Escaleras'],['textos','Nombres'],['fondo','Sólo de fondo'],['ignorar','No usar']];
const ORDINALS=['Primer piso','Segundo piso','Tercer piso','Cuarto piso','Quinto piso','Sexto piso','Séptimo piso','Octavo piso'];
const FIELD={InputLabelProps:{shrink:true},size:'small'};

const Measure=({label,value,onChange,unit='m',...rest})=><TextField {...FIELD} label={`${label} (${unit})`} value={value} inputProps={{inputMode:'decimal'}} error={!(number(value)>=0)} onChange={e=>onChange(e.target.value)} {...rest}/>;
function Confirm({topic,confirmed,onChange,label}){
  return <FormControlLabel control={<Checkbox size="small" checked={!!confirmed[topic]} onChange={e=>onChange({...confirmed,[topic]:e.target.checked})}/>} label={label}/>;
}
// Typed text is kept while it is being written; the plan changes only with a valid measure.
function Dimension({value,onCommit,...rest}){
  const [text,setText]=useState(metres(value));
  useEffect(()=>setText(metres(value)),[value]);
  return <Measure {...rest} value={text} onChange={next=>{setText(next);const v=number(next);if(v>0&&!onCommit(v))setText(next);}} onBlur={()=>setText(metres(value))}/>;
}

export default function PlanSource(){
  // The same plan can end in a set of sheets or in the permit file that asked for it.
  const permit=new URLSearchParams(useLocation().search).has('expediente');
  const [kind,setKind]=useState(''),[file,setFile]=useState(null),[reading,setReading]=useState(null),[roles,setRoles]=useState({});
  const [floors,setFloors]=useState([]),[active,setActive]=useState(0),[selected,setSelected]=useState(null),[tool,setTool]=useState('select');
  const [scaleChecked,setScaleChecked]=useState(false),[pair,setPair]=useState(null),[known,setKnown]=useState('');
  const [project,setProject]=useState(''),[heights,setHeights]=useState(HEIGHTS),[roof,setRoof]=useState({kind:'flat',axis:'long',slope:'40',eave:'0,40'}),[north,setNorth]=useState(''),[confirmed,setConfirmed]=useState({}),[wallThickness,setWallThickness]=useState('0,15');
  const [busy,setBusy]=useState(''),[error,setError]=useState(''),[hint,setHint]=useState(''),[made,setMade]=useState(null);
  const past=useRef([]),mounted=useRef(true),urls=useRef([]),working=useRef(false),counter=useRef(0);
  useEffect(()=>{mounted.current=true;const list=urls.current;return()=>{mounted.current=false;list.forEach(u=>URL.revokeObjectURL(u));};},[]);
  const floor=floors[active]||null,sketch=kind==='croquis';
  const used=floors.filter(f=>f.use),position=used.indexOf(floor),below=position>0?used[position-1]:null;

  const remember=()=>{past.current=[...past.current.slice(-49),floors];};
  const setFloor=next=>{remember();setHint('');setFloors(list=>list.map((f,i)=>i===active?next:f));};
  const undo=()=>{const last=past.current.pop();if(last){setFloors(last);setActive(i=>Math.min(i,last.length-1));setSelected(null);}};
  function reset(nextKind){setKind(nextKind);setReading(null);setFloors([]);setActive(0);setSelected(null);setTool('select');setScaleChecked(false);setPair(null);setKnown('');setConfirmed({});setError('');setHint('');setRoles({});past.current=[];}

  async function read(target,{unit=null,layers={}}={}){
    if(working.current)return;
    working.current=true;setBusy('Leyendo el plano.');setError('');
    try{
      const f=new FormData();f.append('file',target);f.append('options',JSON.stringify({...(unit?{unit}:{}),...(Object.keys(layers).length?{layers}:{})}));
      const r=await request('/api/v1/plan-source/read',{method:'POST',body:f});
      if(!r.ok)throw await failure(r,'No se pudo leer el plano.');
      const next=await r.json();
      if(!mounted.current)return;
      setReading(next);setKind(next.kind);setFloors(floorsFrom(next));setActive(0);setSelected(null);setScaleChecked(false);setConfirmed(({alignment,stairs,...rest})=>rest);past.current=[];
    }catch(e){if(mounted.current)setError(e.message);}finally{working.current=false;if(mounted.current)setBusy('');}
  }
  function choose(next){reset('dwg');setFile(next);setProject('');read(next);}
  async function example(){
    setError('');
    try{const r=await fetch(EXAMPLE),data=r.ok?await r.arrayBuffer():new ArrayBuffer(0);
      if(String.fromCharCode(...new Uint8Array(data.slice(0,2)))!=='AC')throw new Error('No se pudo cargar el plano de ejemplo.');
      choose(new File([data],'casa-en-dwg.dwg'));setProject('Casa en DWG (ficticia)');
    }catch(e){if(mounted.current)setError(e.message);}
  }
  function addSketch(image,fresh){
    const url=URL.createObjectURL(image),probe=new Image();urls.current.push(url);
    probe.onerror=()=>mounted.current&&setError('No se pudo abrir la imagen. Usa JPG, PNG o WebP; si es un PDF o una foto HEIC, guárdala como JPG.');
    probe.onload=()=>{
      if(!mounted.current)return;
      const w=probe.naturalWidth,h=probe.naturalHeight,id='c'+counter.current++;
      const picture={url,w,h,scale:12/Math.max(w,h),x:0,y:0,known:null};
      if(fresh){reset('croquis');setFile(image);setProject('');}else remember();
      setFloors(list=>{const base=fresh?[]:list;setActive(base.length);return [...base,emptyFloor(id,ORDINALS[base.length]||`Piso ${base.length+1}`,picture)];});
      setSelected(null);setPair(null);setTool('calibrate');
    };
    probe.src=url;
  }
  function finishScale(){
    const v=number(known);
    if(!(v>0)||!pair)return;
    setFloor(calibrate(floor,...pair,v));setPair(null);setKnown('');setTool('wall');
  }
  function select(next){
    if(next?.remove){setFloor(removeItem(floor,next));setSelected(null);return;}
    setSelected(next);
  }

  const scaleReady=sketch?used.length>0&&used.every(f=>f.image?.known):scaleChecked;
  const duplicate=new Set(used.map(f=>f.name.trim().toLocaleLowerCase())).size<used.length;
  const badHeights=Object.values(heights).some(v=>!(number(v)>=0))||(roof.kind==='gable'&&!(number(roof.slope)>0&&number(roof.eave)>=0))||(north.trim()!==''&&!Number.isFinite(number(north)));
  const blocker=!floors.length?'':!used.length?'Elige al menos un piso.':!scaleReady?sketch?'Falta marcar una medida conocida en cada piso.':'Falta confirmar la escala.':used.some(f=>f.walls.length<3)?'Cada piso necesita sus muros.':duplicate?'Dos pisos tienen el mismo nombre.':badHeights?'Revisa las alturas.':'';
  const topics={openings:used.some(f=>f.openings.length),stairs:used.slice(0,-1).some(f=>f.stairs.length),alignment:used.length>1,thickness:sketch};
  const pending=['heights','roof',...Object.keys(topics).filter(k=>topics[k])].filter(k=>!confirmed[k]).length;

  async function build(){
    if(working.current||blocker)return;
    working.current=true;setBusy('Construyendo el modelo.');setError('');
    try{
      const draft=draftOf({floors,kind,file:reading?.file||file?.name||'',sha256:reading?.sha256,unit:reading?.unit,project:project.trim()||'Proyecto',heights,roof,confirmed,scaleConfirmed:scaleReady,north:number(north)});
      const f=new FormData();f.append('draft',new Blob([JSON.stringify(draft)],{type:'application/json'}),'plano.json');
      const r=await request('/api/v1/plan-source/model',{method:'POST',body:f});
      if(!r.ok)throw await failure(r,'No se pudo construir el modelo.');
      const answer=await r.json();
      if(!mounted.current)return;
      const base=(file?.name||'plano').replace(/\.[^.]+$/,'')||'plano';
      setMade({file:new File([answer.ifc],`${base}.ifc`),from:file?.name||'tu plano',warnings:answer.warnings,key:(made?.key||0)+1});
      window.scrollTo?.(0,0);
    }catch(e){if(mounted.current)setError(e.message);}finally{working.current=false;if(mounted.current)setBusy('');}
  }

  const size=useMemo(()=>floor?extent(floor):null,[floor]);
  const at=selected&&floor?{wall:floor.walls,opening:floor.openings,gap:floor.gaps,stair:floor.stairs,label:floor.labels}[selected.type]?.[selected.index]:null;
  const replace=(key,change)=>{setFloor({...floor,[key]:floor[key].map((x,i)=>i===selected.index?{...x,...change}:x)});return true;};
  const reshape=change=>{const next=changeOpening(floor,selected.index,change);if(next){setFloor(next);return true;}setHint('Con esa medida el vano no cabe en su muro.');return false;};
  const remove=<Button size="small" color="error" onClick={()=>select({...selected,remove:true})}>Quitar</Button>;
  const evidence=reading?.unit_evidence;

  return <>
    {made&&(permit?<PermitFile model={made} onBack={()=>setMade(null)}/>:<DrawingSet key={made.key} model={made} onBack={()=>setMade(null)}/>)}
    <Stack spacing={4} sx={made?{display:'none'}:undefined}>
      <Box className="tool-head"><Typography component="h1" variant="h4">Desde un plano 2D</Typography><Typography color="text.secondary">Parte de un DWG, un DXF o la foto de un croquis. Revisas lo que se reconoció, completas las alturas y recibes el mismo juego de planos que con un modelo.</Typography></Box>
      <div className="compiler">
        <div className="compiler-form">
          <section><h2>Plano</h2><Stack spacing={2}>
            <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
              <Button component="label" variant={floors.length?'outlined':'contained'} disabled={!!busy}>{floors.length&&!sketch?'Cambiar plano':'Cargar DWG o DXF'}<input aria-label="Plano DWG o DXF" type="file" hidden accept=".dwg,.dxf" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)choose(next);}}/></Button>
              <Button component="label" variant="outlined" disabled={!!busy}>{sketch?'Empezar con otro croquis':'Calcar un croquis'}<input aria-label="Imagen del croquis" type="file" hidden accept="image/jpeg,image/png,image/webp" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)addSketch(next,true);}}/></Button>
              {!floors.length&&<Button disabled={!!busy} onClick={example}>Usar el plano de ejemplo</Button>}
            </Stack>
            <Typography variant="body2" color="text.secondary" sx={{overflowWrap:'anywhere'}}>{file?file.name:'Un archivo de hasta 16 MB con las plantas en el espacio modelo. El croquis no sale de este navegador.'}</Typography>
            {reading?.notes.map((n,i)=><Typography key={i} variant="body2">{noteText(n)}</Typography>)}
          </Stack></section>

          {!!floors.length&&<section><h2>Escala</h2><Stack spacing={2}>
            {sketch?<>
              <Typography variant="body2" color="text.secondary">{floor.image.known?`${floor.name}: escala fijada con una medida de ${metres(floor.image.known)} m.`:`${floor.name}: marca en el croquis los dos extremos de una medida que conozcas, mientras más larga mejor.`}</Typography>
              {pair?<Stack direction="row" spacing={1.5} alignItems="center"><Measure label="Esa distancia mide" value={known} onChange={setKnown} error={known!==''&&!(number(known)>0)} autoFocus/><Button variant="contained" disabled={!(number(known)>0)} onClick={finishScale}>Fijar escala</Button></Stack>
                :<Button variant={floor.image.known?'text':'outlined'} sx={{alignSelf:'flex-start'}} onClick={()=>setTool('calibrate')}>{floor.image.known?'Volver a medir':'Marcar una medida'}</Button>}
              <Dimension label="Espesor de los muros nuevos" value={number(wallThickness)||.15} onCommit={v=>{if(v<.03||v>1.5)return false;setWallThickness(metres(v));return true;}}/>
              <Confirm topic="thickness" confirmed={confirmed} onChange={setConfirmed} label="Confirmo los espesores de muro"/>
            </>:<>
              <TextField {...FIELD} select label="Unidad del dibujo" value={reading.unit} disabled={!!busy} onChange={e=>read(file,{unit:e.target.value,layers:roles})}>{UNITS.map(([id,name])=><MenuItem key={id} value={id}>{name}</MenuItem>)}</TextField>
              <Typography variant="body2">{size&&<>En {UNITS.find(u=>u[0]===reading.unit)[1].toLowerCase()}, {floor.name} mide <strong>{metres(size[0])} × {metres(size[1])} m</strong> por fuera. </>}{evidence.dimensions[0]&&`La cota más larga dice ${evidence.dimensions[0].shown.toLocaleString('es-CL')} y mide ${metres(evidence.dimensions[0].measures_m)} m.`}</Typography>
              {!evidence.agrees&&<Typography variant="body2">El archivo declara otra unidad ({UNITS.find(u=>u[0]===evidence.declared)?.[1].toLowerCase()}), que no calza con muros y puertas de tamaño normal.</Typography>}
              <FormControlLabel className="set-dimensions" control={<Checkbox size="small" checked={scaleChecked} onChange={e=>setScaleChecked(e.target.checked)}/>} label="Comparé una medida que conozco y es correcta"/>
            </>}
          </Stack></section>}

          {!!floors.length&&<section><h2>Pisos, de abajo hacia arriba</h2>
            <ul className="source-floors">{floors.map((f,i)=><li key={f.id}>
              <TextField {...FIELD} label={`Nombre del piso ${i+1}`} value={f.name} inputProps={{maxLength:40}} disabled={!f.use} onChange={e=>setFloors(l=>l.map((x,j)=>j===i?{...x,name:e.target.value}:x))}/>
              <Button size="small" disabled={i===0} aria-label={`Bajar ${f.name}`} onClick={()=>{remember();setFloors(l=>{const n=[...l];[n[i-1],n[i]]=[n[i],n[i-1]];return n;});setActive(i-1);setConfirmed(c=>({...c,alignment:false,stairs:false}));}}>Bajar</Button>
              <FormControlLabel control={<Checkbox size="small" checked={f.use} onChange={e=>{remember();setFloors(l=>l.map((x,j)=>j===i?{...x,use:e.target.checked}:x));}}/>} label="Usar"/>
            </li>)}</ul>
            {sketch&&floors.length<8&&<Button component="label" sx={{mt:1.5}}>Agregar otro piso<input aria-label="Imagen de otro piso" type="file" hidden accept="image/jpeg,image/png,image/webp" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)addSketch(next,false);}}/></Button>}
            {topics.alignment&&<Box><Typography variant="body2" color="text.secondary" sx={{mt:1.5}}>Cada piso se dibuja sobre el anterior, que se ve en gris. Si no calza, usa Mover piso.</Typography><Confirm topic="alignment" confirmed={confirmed} onChange={setConfirmed} label="Los pisos calzan uno sobre otro"/></Box>}
          </section>}

          {!!floors.length&&<section><h2>Lo que un plano no dice</h2>
            <Typography variant="body2" color="text.secondary" sx={{mb:2}}>Estos valores son de partida. Los que no confirmes saldrán escritos en rojo, como supuestos, en las láminas que dependen de ellos.</Typography>
            <div className="source-topic"><div className="source-heights">
              <Measure label="Piso a cielo" value={heights.clear} onChange={v=>setHeights(h=>({...h,clear:v}))}/><Measure label="Losa y radier" value={heights.slab} onChange={v=>setHeights(h=>({...h,slab:v}))}/></div>
              <Confirm topic="heights" confirmed={confirmed} onChange={setConfirmed} label="Confirmo estas alturas"/></div>
            {topics.openings&&<div className="source-topic"><div className="source-heights">
              <Measure label="Antepecho" value={heights.sill} onChange={v=>setHeights(h=>({...h,sill:v}))}/><Measure label="Dintel de ventanas" value={heights.window_head} onChange={v=>setHeights(h=>({...h,window_head:v}))}/><Measure label="Dintel de puertas" value={heights.door_head} onChange={v=>setHeights(h=>({...h,door_head:v}))}/></div>
              <Confirm topic="openings" confirmed={confirmed} onChange={setConfirmed} label="Confirmo antepechos y dinteles"/></div>}
            {topics.stairs&&<div className="source-topic"><Confirm topic="stairs" confirmed={confirmed} onChange={setConfirmed} label="Confirmo el sentido y los peldaños de la escalera"/></div>}
            <div className="source-topic"><div className="source-heights">
              <TextField {...FIELD} select label="Cubierta" value={roof.kind} onChange={e=>setRoof(r=>({...r,kind:e.target.value}))}><MenuItem value="flat">Plana</MenuItem><MenuItem value="gable">A dos aguas</MenuItem></TextField>
              {roof.kind==='gable'&&<><Measure label="Pendiente" unit="%" value={roof.slope} onChange={v=>setRoof(r=>({...r,slope:v}))}/><Measure label="Alero" value={roof.eave} onChange={v=>setRoof(r=>({...r,eave:v}))}/>
                <TextField {...FIELD} select label="Cumbrera" value={roof.axis} onChange={e=>setRoof(r=>({...r,axis:e.target.value}))}><MenuItem value="long">A lo largo</MenuItem><MenuItem value="short">A lo ancho</MenuItem></TextField></>}</div>
              <Confirm topic="roof" confirmed={confirmed} onChange={setConfirmed} label="Confirmo la cubierta"/></div>
            <div className="source-topic"><div className="source-heights"><TextField {...FIELD} label="Proyecto" value={project} inputProps={{maxLength:80}} onChange={e=>setProject(e.target.value)}/>
              <TextField {...FIELD} label="Norte, en grados" value={north} placeholder="Sin definir" inputProps={{inputMode:'decimal'}} helperText="0 es hacia arriba; 90, a la derecha" onChange={e=>setNorth(e.target.value)}/></div></div>
          </section>}

          {reading&&<details className="compiler-more" open={!floors.length||undefined}><summary>Capas</summary>
            <div className="source-layers">{reading.layers.map(l=><div key={l.name}><span>{l.name}<small>{l.count.toLocaleString('es-CL')} elementos{(roles[l.name]||l.role)==='fondo'&&l.by==='sin reconocer'?', sin reconocer':l.by==='geometría'?', por su dibujo':''}</small></span>
              <TextField {...FIELD} select value={roles[l.name]||l.role} inputProps={{'aria-label':`Uso de la capa ${l.name}`}} onChange={e=>setRoles(r=>({...r,[l.name]:e.target.value}))}>{ROLES.map(([id,name])=><MenuItem key={id} value={id}>{name}</MenuItem>)}</TextField></div>)}</div>
            <Button variant="outlined" sx={{mt:2}} disabled={!!busy||!Object.keys(roles).length} onClick={()=>read(file,{unit:reading.unit,layers:roles})}>Volver a leer con estas capas</Button>
            <Typography variant="body2" color="text.secondary" sx={{mt:1}}>Al volver a leer se pierden las correcciones hechas a mano.</Typography>
          </details>}

          {!!floors.length&&<div className="compiler-go">
            <Button variant="contained" size="large" disabled={!!busy||!!blocker} onClick={build}>Dibujar juego de planos</Button>
            <Typography variant="body2" color="text.secondary">{blocker||(pending?`${pending===1?'Queda 1 dato':`Quedan ${pending} datos`} sin confirmar: saldrá${pending===1?'':'n'} como supuesto${pending===1?'':'s'}.`:'Todo confirmado.')}</Typography>
          </div>}
          {!!floor&&<SavePlan key={floor.id} floor={floor} ready={sketch?!!floor.image?.known:scaleChecked} disabled={!!busy}/>}
          {busy&&<><LinearProgress/><Typography variant="body2" role="status">{busy}</Typography></>}{error&&<Alert severity="error">{error}</Alert>}
        </div>

        <div className="compiler-view">
          {floor?<>
            {floors.length>1&&<div className="compiler-tabs" role="group" aria-label="Pisos">{floors.map((f,i)=><button type="button" key={f.id} aria-pressed={i===active} onClick={()=>{setActive(i);setSelected(null);setPair(null);setTool(f.image&&!f.image.known?'calibrate':'select');}}>{f.name||`Piso ${i+1}`}{!f.use&&' (fuera)'}</button>)}</div>}
            <PlanEditor floor={{...floor,thickness:number(wallThickness)}} below={below} onChange={({thickness,...next})=>setFloor(next)} selected={selected} onSelect={select} tool={tool} onTool={t=>{setTool(t);setPair(null);if(t!=='select')setSelected(null);}} onCalibrate={(p,q)=>setPair([p,q])} onMessage={setHint} onUndo={undo}/>
            {hint&&<Typography variant="body2" role="status">{hint}</Typography>}
            {at&&<div className="source-item">
              {selected.type==='wall'&&<><strong>Muro de {metres(axis(at).size)} m</strong><Dimension label="Espesor" value={at.t} onCommit={v=>v>=.03&&v<=1.5&&replace('walls',{t:v})}/>{remove}</>}
              {selected.type==='opening'&&<><strong>{KINDS[at.kind]}</strong>
                <TextField {...FIELD} select className="source-wide" label="Tipo" value={at.kind} onChange={e=>reshape({kind:e.target.value})}>{Object.entries(KINDS).map(([id,name])=><MenuItem key={id} value={id}>{name}</MenuItem>)}</TextField>
                <Dimension label="Ancho" value={at.width} onCommit={v=>reshape({width:v})}/>
                {at.kind==='window'&&<Dimension label="Antepecho" value={at.sill??(number(heights.sill)||0)} onCommit={v=>v<=6&&reshape({sill:v})}/>}
                <Dimension label="Dintel" value={at.head??(number(at.kind==='window'?heights.window_head:heights.door_head)||0)} onCommit={v=>v<=8&&reshape({head:v})}/>
                {at.kind==='door'&&<><TextField {...FIELD} select label="Hoja" value={at.swing||'none'} onChange={e=>reshape({swing:e.target.value==='none'?null:e.target.value,hinge:at.hinge||'a',side:at.side||1})}><MenuItem value="single">Abatible</MenuItem><MenuItem value="double">Doble</MenuItem><MenuItem value="none">Corredera</MenuItem></TextField>
                  {at.swing==='single'&&<Button size="small" onClick={()=>reshape({hinge:at.hinge==='b'?'a':'b'})}>Cambiar bisagra</Button>}{at.swing&&<Button size="small" onClick={()=>reshape({side:-(at.side||1)})}>Abrir al otro lado</Button>}</>}
                {remove}</>}
              {selected.type==='gap'&&<><strong>Muro interrumpido, {metres(distance(at.a,at.b))} m. ¿Qué hay aquí?</strong>
                {[['door','Puerta'],['window','Ventana'],['void','Paso con dintel'],['wall','Muro continuo']].map(([id,name])=><Button key={id} variant="outlined" size="small" onClick={()=>{setFloor(fillGap(floor,selected.index,id));setSelected(id==='wall'?null:{type:'opening',index:floor.openings.length});}}>{name}</Button>)}
                <Button size="small" onClick={()=>select({...selected,remove:true})}>Abierto de piso a cielo</Button></>}
              {selected.type==='stair'&&<><strong>Escalera de {metres(distance(at.a,at.b))} m</strong><Dimension label="Ancho" value={at.width} onCommit={v=>v>=.4&&v<=6&&replace('stairs',{width:v})}/>
                <TextField {...FIELD} type="number" label="Contrahuellas" value={at.risers} inputProps={{min:2,max:40}} onChange={e=>{const v=Number(e.target.value);if(Number.isInteger(v)&&v>=2&&v<=40)replace('stairs',{risers:v});}}/>
                <Button size="small" onClick={()=>setFloor({...floor,stairsKnown:true,stairs:floor.stairs.map(s=>({...s,a:s.b,b:s.a})).reverse()})}>Invertir sentido</Button>{remove}</>}
              {selected.type==='label'&&<><strong>Nombre del recinto</strong><TextField {...FIELD} className="source-wide" label="Nombre" value={at.name} autoFocus inputProps={{maxLength:60}} onChange={e=>replace('labels',{name:e.target.value})}/>{remove}</>}
            </div>}
            {!!floor.gaps.length&&!at&&<Typography variant="body2">{floor.gaps.length===1?'Hay un muro interrumpido':`Hay ${floor.gaps.length} muros interrumpidos`} sin puerta ni ventana reconocida, en amarillo. Tócalo{floor.gaps.length===1?'':'s'} para indicar qué hay.</Typography>}
          </>:<><SheetExample/></>}
        </div>
      </div>
      <section className="compiler-scope"><Typography component="h2" variant="h6">Qué conviene saber</Typography>
        <Typography color="text.secondary">Se reconocen muros rectos dibujados con doble línea, puertas, ventanas, tramos rectos de escalera y nombres de recinto. No se leen muros curvos, referencias externas ni cortes o elevaciones ya dibujados. El archivo DWG se procesa en el motor de {brand.name}, sin servicios de terceros. El resultado es un borrador para revisión profesional. Si ya tienes un modelo, úsalo en <Link to="/juego">Planos</Link>.</Typography></section>
    </Stack>
  </>;
}
