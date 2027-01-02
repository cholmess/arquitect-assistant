import React,{useEffect,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {failure,requestTurn as request} from './studio/engineRequest';
import {KINDS,REGIONS,side,written} from './studio/siteOptions';
import LotPlan from './sitedesign/LotPlan';
import Ground from './sitedesign/Ground';
import {EMPTY,EXAMPLE,VINA,FIELDS,applied,forChat,level,levelled,number,placed,ready,remember,restore,valueOf,withValue} from './sitedesign/siteDesignState';
import {bare,newWork,planIn,seeded} from './sitedesign/officeStyle';
import TypicalPlan from './sitedesign/TypicalPlan';
import {ask,isClient,savedKey} from './shared/officeClient';
import DrawingSet from './DrawingSet';
import brand from '../brand.json';
import './sitedesign/SiteDesign.css';

const API='/api/v1/site-design/';
const FIELD={size:'small',InputLabelProps:{shrink:true}};
const metres=v=>v.toLocaleString('es-CL',{maximumFractionDigits:1});

// Typed text is kept while it is being written; the brief changes when the field is left.
function Field({label,value,unit,onCommit,disabled,parse=number,...rest}){
  const [text,setText]=useState(value);
  useEffect(()=>setText(value),[value]);
  const commit=()=>{if(text!==value&&!onCommit(text))setText(value);};
  return <TextField {...FIELD} {...rest} label={unit?`${label} (${unit})`:label} value={text} disabled={disabled} error={Number.isNaN(parse(text))} inputProps={{inputMode:'decimal',maxLength:12}} onChange={e=>setText(e.target.value)} onBlur={commit} onKeyDown={e=>{if(e.key==='Enter')commit();}}/>;
}

function Message({role,text,found,notes}){
  return <li className={role==='user'?'talk-mine':undefined}>
    <p>{text}</p>
    {notes?.map(n=><p key={n} className="talk-note">{n}</p>)}
    {!!found?.length&&<details className="talk-found"><summary>De dónde salió cada dato</summary><dl>{found.map(f=><React.Fragment key={f.key}><dt>{f.label}</dt><dd>{f.shown}{f.quote&&<q>{f.quote}</q>}</dd></React.Fragment>)}</dl></details>}
  </li>;
}

function Requirements({option}){
  return <table className="design-table"><thead><tr><th scope="col">Medida</th><th scope="col">Pedido</th><th scope="col">Propuesta</th></tr></thead>
    <tbody>{option.rows.map(r=><tr key={r.key}><th scope="row">{r.label}{r.note&&<small>{r.note}</small>}</th><td>{r.asked||'-'}</td><td className={r.ok===false?'is-short':undefined}>{r.got}{r.ok===false&&<small>No alcanza</small>}</td></tr>)}</tbody></table>;
}

export default function SiteDesign(){
  const [state,setState]=useState(restore),[text,setText]=useState(''),[busy,setBusy]=useState(''),[error,setError]=useState(''),[ai,setAi]=useState(false);
  const [key]=useState(()=>isClient()?'':savedKey()),[catalog,setCatalog]=useState(null),[memory,setMemory]=useState(null),[asked,setAsked]=useState([]);
  const [document,setDocument]=useState(null),[lots,setLots]=useState(null),[picked,setPicked]=useState([]),[building,setBuilding]=useState(null),[which,setWhich]=useState(0),[made,setMade]=useState(null),[soil,setSoil]=useState(null);
  const mounted=useRef(true),working=useRef(false),list=useRef(null),latest=useRef(state);
  latest.current=state;
  useEffect(()=>{mounted.current=true;request(API+'assistant').then(r=>r.ok?r.json():{}).then(r=>{if(mounted.current){setAi(!!r.ai);setCatalog(r.style||null);}}).catch(()=>{});return()=>{mounted.current=false;};},[]);
  useEffect(()=>{
    let live=true;
    const use=found=>{if(live){setMemory(found);setState(s=>seeded(s,found));}};
    // Without an office, or when its server does not answer, the page works with its starting plans.
    if(key)ask(key,'/memory').then(use,e=>{if([401,403,404].includes(e.status))use(null);});else use(null);
    return()=>{live=false;};
  },[key]);
  useEffect(()=>{remember(state);},[state]);
  useEffect(()=>{const box=list.current;if(box)box.scrollTop=box.scrollHeight;},[state.messages.length,busy]);
  const {brief,options,chosen,shapes}=state,shown=Math.min(state.shown,Math.max(0,options.length-1)),option=options[shown]||null;

  const ground=levelled(brief)?JSON.stringify([brief.lot,brief.relief]):'';
  useEffect(()=>{
    setSoil(null);
    if(!ground)return undefined;
    let live=true;
    const {programme,...site}=latest.current.brief;
    post('relief',{brief:site},'').then(got=>{if(live&&got.contours)setSoil(got);}).catch(()=>{});  // the plan works without its lines
    return()=>{live=false;};
  },[ground]);

  async function run(label,work){
    if(working.current)return;
    working.current=true;setBusy(label);setError('');
    try{await work();}catch(e){if(mounted.current)setError(e.message);}finally{working.current=false;if(mounted.current)setBusy('');}
  }
  async function post(path,body,fallback){
    const r=await request(API+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!r.ok)throw await failure(r,fallback);
    return r.json();
  }
  // A change of the lot or the programme leaves the proposals behind.
  const change=next=>{setBuilding(null);setState(s=>({...s,brief:next,options:[],chosen:null,info:null}));};

  const send=(words,file=document,start=null)=>run('Leyendo y calculando.',async()=>{
    const said=words.trim()||(file?`Lee este documento: ${file.name}.`:'');
    if(!said)return;
    const before=latest.current,brief=start?{...start,...(before.brief.style?{style:before.brief.style}:{})}:before.brief,next={...before,brief,messages:[...before.messages,{role:'user',text:said}]};
    setState(next);setText('');setPicked([]);
    try{
      const answer=await post('chat',{messages:next.messages.slice(-40).map(({role,text:t})=>({role,text:t})),brief,options:forChat(before.options),chosen:before.chosen,...(file?{document:{name:file.name,text:file.text}}:{})},'El asistente no pudo responder.');
      if(!mounted.current)return;
      const after=applied(next,answer);
      setState(after);setDocument(null);setLots(null);
      if(answer.action==='draw')await build(after);
    }catch(e){if(mounted.current){setState(before);setText(words);}throw e;}
  });
  const attach=file=>run('Leyendo el archivo.',async()=>{
    const f=new FormData();f.append('file',file);
    const r=await request(API+'read',{method:'POST',body:f});
    if(!r.ok)throw await failure(r,'No se pudo leer el archivo.');
    const got=await r.json();
    if(!mounted.current)return;
    if(got.kind==='lot'){setLots(got);take(got,0);}else setDocument(got);
  });
  function take(got,i){
    const lot=got.lots[i],street=brief.edges?.find(e=>e.kind==='calle');
    setPicked([]);setLots({...got,at:i});setState(s=>({...s,away:lot.away||null,place:lot.place||null}));
    const {relief,relief_kind,...rest}=latest.current.brief;
    change({...rest,...(lot.points[0].length>2?{relief_kind:got.earth?'mapa':'topografia',...(lot.relief?.length?{relief:lot.relief}:{})}:{}),lot:lot.points,ground:lot.points[0].length>2?'vertices':0,area_m2:lot.area_m2,edges:lot.points.map(()=>({kind:'vecino',width_m:null,setback_m:null})),
      street_m:latest.current.brief.street_m??street?.width_m??null,front_m:latest.current.brief.front_m??street?.setback_m??null});
  }
  const setLevels=told=>run('Leyendo el suelo.',async()=>{
    const got=await post('elevation',{brief:latest.current.brief,...told},'No se pudo obtener el suelo.');
    if(!mounted.current)return;
    const {relief,...rest}=latest.current.brief;
    change({...rest,lot:got.lot,ground:'vertices',relief_kind:got.relief_kind,...(got.relief.length?{relief:got.relief}:{})});
  });
  const flatten=()=>{const {relief,relief_kind,...rest}=brief;change({...rest,lot:brief.lot.map(p=>p.slice(0,2)),ground:0});};
  const calculate=()=>run('Buscando qué cabe en el terreno. Toma unos segundos.',async()=>{
    const got=await post('options',{brief:latest.current.brief},'No se pudo calcular qué cabe.');
    if(mounted.current){setBuilding(null);setPicked([]);setState(s=>({...s,options:got.options,chosen:null,shown:0,info:{type:got.type,lot:got.lot,notes:got.notes}}));}
  });
  const adjust=(i,{dx=0,dy=0,turn=0,floors,own})=>{
    const list=placed(option.buildings),b=list[i];
    list[i]={...b,x:b.x+dx,y:b.y+dy,angle_deg:((b.angle_deg+turn)%180+180)%180,floors:floors||b.floors,...(own===undefined?{}:{own_level_m:own})};
    run('Midiendo de nuevo.',async()=>{
      const got=await post('evaluate',{brief,buildings:list},'No se pudo medir la propuesta.');
      if(mounted.current)setState(s=>({...s,options:s.options.map((o,n)=>n===shown?{...o,...got,edited:true}:o)}));
    });
  };
  const keepInOffice=rows=>run('Guardando en la memoria de la oficina.',async()=>{
    for(const json of rows)await ask(key,'/memory',{method:'POST',json});
    const found=await ask(key,'/memory');
    if(!mounted.current)return;
    setMemory(found);setAsked(l=>l.filter(s=>found.suggestions.some(x=>x.key===s.key&&JSON.stringify(x.value)===JSON.stringify(s.value))));
    const named=rows.find(r=>r.kind==='planta');  // the same plan, now with its name: the proposals stay
    if(named)setState(s=>({...s,brief:{...s.brief,style:{...s.brief.style,plans:s.brief.style.plans.map(p=>p===planIn(s.brief)?bare(named.plan):p)}}}));
  });
  const dontKeep=s=>run('Un momento.',async()=>{await ask(key,'/memory/decline',{method:'POST',json:{key:s.key,value:s.value}});if(mounted.current)setAsked(l=>l.filter(x=>x!==s));});
  // What was corrected to reach these drawings. Nothing is remembered: if it repeats, the office is asked.
  function tell(from){
    if(!memory?.can||!from.brief.style)return;
    const work=from.work||newWork(),plan=planIn(from.brief);
    if(!from.work)setState(s=>({...s,work}));
    ask(key,'/memory/seen',{method:'POST',json:{work,style:{details:from.brief.style.details||{},plans:plan?[plan]:[]}}}).then(r=>{if(mounted.current)setAsked(r.suggestions);},()=>{});
  }
  async function build(from=latest.current){
    const own=from.options[from.chosen],index=Math.min(which,own.buildings.length-1);
    setBusy('Armando el modelo.');
    const got=await post('model',{brief:from.brief,buildings:placed(own.buildings),chosen:index,project:'Proyecto sobre el terreno'},'No se pudo armar el modelo.');
    if(!mounted.current)return;
    const name=own.buildings[index].name,one=own.buildings[index].units===1;
    setMade({key:(made?.key||0)+1,file:new File([got.ifc],`edificio-${name}.ifc`),from:`la propuesta «${own.name}», ${from.brief.programme.kind==='casas'?'fila':'edificio'} ${name}`,back:'Volver a la propuesta',site:got.site,many:!one,
      units:one||!from.info?.type?.area_m2?'':Array(own.buildings[index].units).fill(written(from.info.type.area_m2)).join('; '),
      warnings:[...got.warnings,...(one?[]:['Las instalaciones se proponen sólo para modelos de una vivienda: aquí no van incluidas.'])]});
    tell(from);
    window.scrollTo?.(0,0);
  }
  const pick=i=>{setBuilding(null);setPicked(l=>l.includes(i)?l.filter(n=>n!==i):[...l,i]);};
  const edge=picked.length?brief.edges[picked[0]]:null;
  const setEdges=value=>change({...brief,edges:brief.edges.map((e,i)=>{
    if(!picked.includes(i))return e;
    const next={...e,...value};
    return next.kind==='calle'?{...next,width_m:next.width_m??brief.street_m??null,setback_m:next.setback_m??brief.front_m??null}:{...next,width_m:null};
  })});
  const setProgramme=value=>change({...brief,programme:{...brief.programme,...value}});
  const on=option&&building!==null?option.buildings[building]:null,limit=brief.programme?.floors_max||8;

  return <>
    {made&&<DrawingSet key={made.key} model={made} onBack={()=>setMade(null)}/>}
    <Stack spacing={4} sx={made?{display:'none'}:undefined}>
      <Box className="tool-head"><Typography component="h1" variant="h4">Desde el terreno</Typography><Typography color="text.secondary">Tú diseñas. El asistente lee los antecedentes, mide qué cabe y dibuja lo que elijas.</Typography></Box>
      <div className="design">
        <section className="talk" aria-label="Conversación">
          <ul className="talk-list" ref={list} aria-live="polite">{state.messages.map((m,i)=><Message key={i} {...m}/>)}</ul>
          {busy&&<Box><LinearProgress/><Typography variant="body2" role="status" sx={{mt:1}}>{busy}</Typography></Box>}
          {error&&<Alert severity="error">{error}</Alert>}
          <form className="talk-form" onSubmit={e=>{e.preventDefault();send(text);}}>
            <TextField multiline minRows={3} maxRows={10} label="Tu mensaje" {...FIELD} value={text} disabled={!!busy} placeholder="Ej.: Norte 24,50 m con lote 8; sur 22,10 m con calle Los Aromos…" onChange={e=>setText(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();send(text);}}}/>
            {document&&<Typography variant="body2">{document.name} <Button size="small" onClick={()=>setDocument(null)}>Quitar</Button></Typography>}
            <div className="talk-actions">
              <Button type="submit" variant="contained" disabled={!!busy||(!text.trim()&&!document)}>Enviar</Button>
              <Button component="label" variant="outlined" disabled={!!busy}>Cargar plano o bases<input type="file" hidden aria-label="Plano del terreno o bases" accept=".dwg,.dxf,.kml,.kmz,.pdf,.txt,.csv" onChange={e=>{const f=e.target.files[0];e.target.value='';if(f)attach(f);}}/></Button>
              {state.messages.length===1&&!brief.lot?<><Button disabled={!!busy} onClick={()=>send(EXAMPLE)}>Ejemplo de 32 viviendas</Button><Button disabled={!!busy} onClick={()=>send(VINA.text,null,VINA.brief)}>Concurso real en Viña del Mar</Button></>:<Button disabled={!!busy} onClick={()=>{setState(seeded(EMPTY,memory));setAsked([]);setDocument(null);setLots(null);setPicked([]);setBuilding(null);setError('');}}>Empezar de nuevo</Button>}
            </div>
            <Typography variant="caption" color="text.secondary">{ai?'El asistente usa Claude, de Anthropic: tus mensajes, los datos del encargo, con las medidas de tus plantas tipo y detalles, y el texto de los documentos se envían a ese servicio. Los planos DWG, DXF y KML se leen aquí.':`Los mensajes y los archivos se leen en el motor de ${brand.name}, sin servicios de terceros.`}</Typography>
          </form>
        </section>

        <section className="design-view" aria-label="Terreno y propuestas">
          {shapes&&<div><h2>¿Cuál es la forma de tu terreno?</h2><div className="design-shapes">{shapes.map((s,i)=><button type="button" key={i} disabled={!!busy} aria-pressed={JSON.stringify(s)===JSON.stringify(brief.lot)} onClick={()=>change({...brief,lot:s})}><LotPlan lot={s} edges={brief.edges}/>Forma {i+1}</button>)}</div>
            <Button variant="contained" sx={{mt:2}} disabled={!!busy} onClick={()=>{setState(s=>({...s,shapes:null}));}}>Usar la forma marcada</Button></div>}
          {lots&&lots.lots.length>1&&<TextField {...FIELD} select label="Polilínea del terreno" value={lots.at} disabled={!!busy} onChange={e=>take(lots,Number(e.target.value))}>{lots.lots.map((l,i)=><MenuItem key={i} value={i}>{l.layer}, {metres(l.area_m2)} m²</MenuItem>)}</TextField>}
          {lots&&<Typography variant="body2" color="text.secondary">{lots.earth&&!lots.levels?'Google Earth guarda la forma y el lugar, pero no las alturas. Puedes estimarlas abajo, en «Suelo», o subir la topografía en DWG o DXF.':lots.levels?`Los niveles de los vértices salen de ${lots.levels.toLocaleString('es-CL')} puntos con cota del ${lots.earth?'archivo':'plano'}.`:'El plano no trae cotas: el terreno se supone plano, salvo que indiques su pendiente abajo.'}{lots.unit_assumed&&' El archivo no dice su unidad; se leyó en metros.'}</Typography>}

          {!shapes&&(brief.lot?.length?<>
            {options.length>0&&<div className="design-tabs" role="group" aria-label="Propuestas">{options.map((o,i)=><button type="button" key={o.id} aria-pressed={i===shown} onClick={()=>{setBuilding(null);setState(s=>({...s,shown:i}));}}><strong>{i+1}. {o.name}{i===chosen?' (elegida)':''}</strong><span>{o.units} viviendas, {o.parking.total} autos</span></button>)}</div>}
            <LotPlan lot={brief.lot} edges={brief.edges} option={option} contours={soil?.contours} picked={picked} onPick={pick} building={building} onBuilding={i=>{setPicked([]);setBuilding(i);}} onMove={adjust} busy={!!busy}/>
            {edge&&<div className="design-controls"><strong>{picked.length===1?`Lado ${side(picked[0],brief.lot.length)}`:`${picked.length} lados`}</strong>
              <TextField {...FIELD} select label="Limita con" value={edge.kind} disabled={!!busy} onChange={e=>setEdges({kind:e.target.value})}>{KINDS.map(([id,name])=><MenuItem key={id} value={id}>{name}</MenuItem>)}</TextField>
              {edge.kind==='calle'&&<Field label="Ancho de la calle" unit="m" value={edge.width_m?written(edge.width_m):''} disabled={!!busy} onCommit={t=>{const v=number(t);if(Number.isNaN(v)||v!==null&&v<.5)return false;setEdges({width_m:v});return true;}}/>}
              <Field label={edge.kind.startsWith('calle')?'Antejardín':'Retiro'} unit="m" value={edge.setback_m||edge.setback_m===0?written(edge.setback_m):''} disabled={!!busy} onCommit={t=>{const v=number(t);if(Number.isNaN(v))return false;setEdges({setback_m:v});return true;}}/></div>}
            {on&&<div className="design-controls"><strong>{brief.programme.kind==='casas'?'Fila':'Edificio'} {on.name}</strong><span>{on.units} viviendas, fachadas al {on.faces}</span>
              <Button variant="outlined" size="small" disabled={!!busy} onClick={()=>adjust(building,{turn:5})}>Girar a la izquierda</Button><Button variant="outlined" size="small" disabled={!!busy} onClick={()=>adjust(building,{turn:-5})}>Girar a la derecha</Button>
              {brief.programme.kind!=='casas'&&<><Button variant="outlined" size="small" disabled={!!busy||on.floors<=1} onClick={()=>adjust(building,{floors:on.floors-1})}>Quitar un piso</Button><Button variant="outlined" size="small" disabled={!!busy||on.floors>=limit} onClick={()=>adjust(building,{floors:on.floors+1})}>Agregar un piso</Button></>}
              {levelled(brief)&&<Field className="is-wide" label="Nivel del primer piso" unit="m" parse={level} value={written(on.level_m)} disabled={!!busy} onCommit={t=>{const v=level(t);if(Number.isNaN(v))return false;adjust(building,{own:v});return true;}}/>}</div>}
            {!edge&&!on&&<Typography variant="body2" color="text.secondary">{option?'Arrastra un edificio para moverlo, o tócalo para girarlo y cambiar sus pisos. Las medidas se actualizan solas.':'Toca un lado para indicar si da a la calle, su ancho y su antejardín. Puedes marcar varios.'}</Typography>}
            {!!option?.problems.length&&<Alert severity="error">{option.problems.join(' ')}</Alert>}

            <Ground brief={brief} soil={soil} away={state.away} place={state.place} busy={!!busy} onLevels={setLevels} onFlat={flatten}/>

            {option?<>
              <div className="design-go">
                {chosen===shown?<>
                  {option.buildings.length>1&&<TextField {...FIELD} select label="Dibujar" sx={{minWidth:200}} value={Math.min(which,option.buildings.length-1)} disabled={!!busy} onChange={e=>setWhich(Number(e.target.value))}>{option.buildings.map((b,i)=><MenuItem key={b.name} value={i}>{brief.programme.kind==='casas'?'Fila':'Edificio'} {b.name}, {b.floors} {b.floors===1?'piso':'pisos'}</MenuItem>)}</TextField>}
                  <Button variant="contained" size="large" disabled={!!busy} onClick={()=>run('Armando el modelo.',()=>build())}>Hacer los planos</Button>
                  <Typography variant="body2" color="text.secondary">Las láminas de un edificio de ocho pisos tardan cerca de tres minutos.</Typography></>
                  :<><Button variant="contained" size="large" disabled={!!busy} onClick={()=>setState(s=>({...s,chosen:shown}))}>Elegir esta propuesta</Button><Typography variant="body2" color="text.secondary">Después puedes seguir moviendo los edificios.</Typography></>}
              </div>
              <Requirements option={option}/>
              {!!state.info?.notes?.length&&<Box><h2>Lo que se supuso o falta</h2>{state.info.notes.map(n=><Typography key={n} variant="body2">{n}</Typography>)}</Box>}
            </>:<div className="design-go"><Button variant="contained" size="large" disabled={!!busy||!ready(brief)} onClick={calculate}>Ver qué cabe</Button>{!ready(brief)&&<Typography variant="body2" color="text.secondary">{!brief.edges?.some(e=>e.kind.startsWith('calle'))?'Falta indicar qué lado da a la calle.':'Falta decir si son departamentos o casas.'}</Typography>}</div>}
          </>:<p className="design-empty">Aquí aparece el terreno cuando lo describas o cargues su plano o su archivo de Google Earth. Después, las propuestas dibujadas encima.</p>)}

          <TypicalPlan brief={brief} info={state.info} catalog={memory?.catalog||catalog} memory={memory} asked={asked} busy={!!busy} Field={Field} onChange={change} onSave={keepInOffice} onDecline={dontKeep}/>

          <details className="design-data"><summary>Datos del encargo</summary>
            <div className="design-fields">
              <TextField {...FIELD} select label="Programa" value={brief.programme?.kind||''} disabled={!!busy} onChange={e=>setProgramme({kind:e.target.value})}><MenuItem value="departamentos">Departamentos</MenuItem><MenuItem value="casas">Casas pareadas en fila</MenuItem></TextField>
              <TextField {...FIELD} select label="Región" value={brief.region||''} disabled={!!busy} onChange={e=>change({...brief,region:e.target.value})}>{REGIONS.map(([name,angle])=><MenuItem key={name} value={name}>{name}, {angle}°</MenuItem>)}</TextField>
              {FIELDS.map(([key,label,place,unit])=><Field key={key} label={label} unit={unit} value={valueOf(brief,key,place)} disabled={!!busy} onCommit={t=>{const next=withValue(brief,key,place,t);if(next)change(next);return !!next;}}/>)}
              <FormControlLabel control={<Checkbox size="small" checked={!!brief.programme?.lift} disabled={!!busy} onChange={e=>setProgramme({lift:e.target.checked})}/>} label="Con ascensor"/>
              <FormControlLabel control={<Checkbox size="small" checked={brief.programme?.terrace!==false} disabled={!!busy} onChange={e=>setProgramme({terrace:e.target.checked})}/>} label="Con terrazas"/>
            </div></details>
        </section>
      </div>
      <section className="compiler-scope"><Typography component="h2" variant="h6">Qué conviene saber</Typography>
        <Typography color="text.secondary">Las propuestas repiten una planta tipo, la de partida o la de tu oficina, en edificios rectos y estacionamientos en superficie. Miden distancias y rasantes de la OGUC 2.6.3 con las normas que tú declaras; no revisan sombras, vías de evacuación, mecánica de suelos ni el plan regulador completo. La pendiente se mide y evita los sectores más fuertes, pero los cortes, rellenos, muros y rasantes de calles los defines tú. Es un punto de partida para tu proyecto y requiere revisión profesional. ¿Ya tienes las plantas? Parte <Link to="/desde-plano">desde un DWG o un croquis</Link>.</Typography></section>
    </Stack>
  </>;
}
