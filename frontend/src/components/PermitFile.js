import React,{useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Stack,TextField,Typography} from '@mui/material';
import {failure,request} from './studio/engineRequest';
import {joinPackages,openPackage,save} from './studio/drawingPackage';
import {PLAN_SETS,optionsFor,sheetGroups} from './studio/planSets';
import {BLANK,newSide,siteOptions,written} from './studio/siteOptions';
import {PAPERS,applyOwn,collect,dropDraft,loadDraft,placeFrom,readReview,remember,saveDraft,versionChanges,versionOf} from './studio/permitFile';
import OccupancyLoad,{EMPTY_OCCUPANCY,badOccupancy,occupancyOptions} from './OccupancyLoad';
import SiteForm from './SiteForm';
import PermitReview from './PermitReview';
import PermitActa,{ActaInput,firstAction} from './PermitActa';
import PermitChanges from './PermitChanges';
import './PlanCompiler.css';
import './DrawingSet.css';
import './PermitFile.css';

const API='/api/v1/permit-file/',FOLDER='/examples/expediente/';
// The same sheets as «Planos», with their review and documents. Other sets join as they are.
const SETS=PLAN_SETS.map(s=>s.id==='arquitectura'?{...s,url:API+'build',working:'Dibujando las láminas y revisando el proyecto.',fallback:'No se pudo armar el expediente.'}:s);
const LISTING='documentos/listado-de-documentos-y-planos.docx';
const sheetList=sets=>SETS.flatMap(s=>sets[s.id]?.pack?.manifest.sheets||[]).map(({code,title,drawings})=>({code,title,drawings}));
const unlisted=sets=>{const made=sets.arquitectura?.pack,sheets=sheetList(sets);return !!made&&(made.listing?made.listing.key!==JSON.stringify(sheets):sheets.length!==made.sheets.length);};
const STAGES=[['proyecto','Proyecto'],['laminas','Láminas y documentos'],['revision','Revisión'],['acta','Acta de observaciones']];
const DETAILS=[['project','Proyecto'],['address','Dirección, con comuna'],['owner','Propietario'],['architect','Arquitecto']],NO_DETAILS={project:'',address:'',owner:'',architect:''};
const EXAMPLE={details:{...NO_DETAILS,address:'Calle Inventada 123'},place:{form:{...BLANK,width:'19',depth:'19',left:'2,6',below:'4,5',ground:'-0,15',region:'Metropolitana',single:true},sides:[newSide('calle'),newSide('vecino'),newSide('vecino'),newSide('vecino')]}};
const filled=o=>Object.fromEntries(Object.entries(o).map(([k,v])=>[k,v.trim()]).filter(([,v])=>v));
const blobUrl=(blob,name)=>{const url=URL.createObjectURL(blob);save(url,name);setTimeout(()=>URL.revokeObjectURL(url),60000);};

async function post(path,body,fallback){
  const r=await request(API+path,body instanceof FormData?{method:'POST',body}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok)throw await failure(r,fallback);
  return r.json();
}
async function example(name){
  const r=await fetch(FOLDER+name),data=r.ok?await r.arrayBuffer():new ArrayBuffer(0),head=new TextDecoder().decode(data.slice(0,12));
  if(!head.startsWith(name.endsWith('.ifc')?'ISO-10303-21':'%PDF'))throw new Error('No se pudo cargar el ejemplo.');
  return new File([data],name);
}
const brief=pack=>({review:pack.review,sheets:pack.review.sheets});
const slim=manifest=>({site:manifest.site,true_north:manifest.true_north,sheets:manifest.sheets.map(({code})=>({code}))});

// model: an IFC made here from a 2D plan, as {file, from, warnings}; onBack returns to that plan.
export default function PermitFile({model=null,onBack}){
  const [stage,setStage]=useState('proyecto'),[file,setFile]=useState(null),[details,setDetails]=useState(NO_DETAILS),[norms,setNorms]=useState(null);
  const [place,setPlace]=useState(null),[placeKey,setPlaceKey]=useState(0),[occupancy,setOccupancy]=useState(EMPTY_OCCUPANCY),[dimensions,setDimensions]=useState(true),[papers,setPapers]=useState([]);
  const [sets,setSets]=useState({}),[shown,setShown]=useState(''),[busy,setBusy]=useState(''),[error,setError]=useState(''),[kept,setKept]=useState(null),[unsaved,setUnsaved]=useState(false);
  const [picked,setPicked]=useState({}),[values,setValues]=useState({}),[log,setLog]=useState([]);
  const [acta,setActa]=useState(null),[items,setItems]=useState([]),[before,setBefore]=useState(null),[answer,setAnswer]=useState(null);
  const [previous,setPrevious]=useState(null),[issued,setIssued]=useState(null);
  const current=useRef({}),working=useRef(false),mounted=useRef(true),contextRef=useRef(null);
  const pack=sets.arquitectura?.pack,manifest=pack?.manifest,review=pack?.review,context=manifest?.site_context||contextRef.current;
  const lot=useMemo(()=>place&&context?siteOptions(place.form,place.sides,context):{site:null,error:''},[place,context]);

  const optionsOf=(s,ctx)=>({...filled(s.details),dimensions:s.dimensions,...occupancyOptions(s.occupancy),...(s.place&&ctx?(({site})=>site?{site}:{})(siteOptions(s.place.form,s.place.sides,ctx)):{}),
    // Only asked for when the specialties engine knows how to propose what the model lacks.
    ...(PLAN_SETS.some(p=>p.model)?{propose:{energy:'gas'}}:{})});
  const madeOf=(set,s,ctx)=>[s.file.name,s.file.size,s.file.lastModified,optionsFor(set,optionsOf(s,ctx))].join('|');
  const now={file,details,place,occupancy,dimensions};
  const stale=!!pack&&(unlisted(sets)||SETS.some(s=>sets[s.id]&&sets[s.id].made!==madeOf(s,now,context)));
  const ready=!!file&&!badOccupancy(occupancy)&&!lot.error;

  const free=e=>e?.pack?.urls.forEach(u=>URL.revokeObjectURL(u));
  const keep=next=>{current.current=next;setSets(next);};
  const release=()=>{Object.values(current.current).forEach(free);keep({});contextRef.current=null;};
  useEffect(()=>{mounted.current=true;loadDraft().then(d=>{if(mounted.current&&d?.file)setKept(d);});return()=>{mounted.current=false;Object.values(current.current).forEach(free);current.current={};};},[]);
  // What was done stays in this browser, so that the acta can be answered weeks later.
  useEffect(()=>{
    if(!file||!pack)return undefined;
    const t=setTimeout(()=>saveDraft({file,details,norms,place,occupancy,dimensions,papers,log,acta,items,before,previous,issued,at:new Date().toISOString()}).then(ok=>mounted.current&&setUnsaved(!ok)),600);
    return()=>clearTimeout(t);
  },[file,pack,details,norms,place,occupancy,dimensions,papers,log,acta,items,before,previous,issued]);

  async function run(work){
    if(working.current)return;
    working.current=true;setError('');
    try{await work();}catch(e){if(mounted.current)setError(e.message);}finally{working.current=false;if(mounted.current)setBusy('');}
  }
  // Draws what changed and returns the architecture package. The lot needs the building's
  // place, which the first drawing tells, so that one is made again with it.
  async function draw(s){
    let ctx=manifest?.site_context||contextRef.current;
    const was=versionOf(current.current),mades=()=>SETS.map(x=>current.current[x.id]?.made).join(),made0=mades();
    if(current.current.arquitectura&&current.current.arquitectura.file!==s.file)ctx=null;
    for(const set of SETS){
      for(let turn=0;turn<2;turn++){
        const made=madeOf(set,s,ctx);
        if(current.current[set.id]?.made===made)break;
        setBusy(set.working);
        const f=new FormData();f.append('file',s.file);f.append('options',optionsFor(set,optionsOf(s,ctx)));
        const r=await request(set.url,{method:'POST',body:f});
        let entry;
        if(r.ok){
          const opened=await openPackage(await r.blob(),set.pdf,set.table,set.model);
          if(set.id==='arquitectura'){Object.assign(opened,await readReview(opened.data));opened.documents.forEach(d=>{d.url=URL.createObjectURL(d.blob);opened.urls.push(d.url);});}
          entry={made,file:s.file,pack:opened};
        }else{
          const reason=await failure(r,set.fallback);
          if(r.status!==422||set.id==='arquitectura')throw reason;
          entry={made,file:s.file,reason:reason.message};
        }
        if(!mounted.current){free(entry);return null;}
        free(current.current[set.id]);keep({...current.current,[set.id]:entry});
        if(set.id!=='arquitectura')break;
        ctx=contextRef.current=entry.pack.manifest.site_context;
      }
    }
    if(was&&mades()!==made0)setPrevious(was);
    return relist(s);
  }
  // The listing names the sheets of every set, which are only known when the last one is drawn.
  async function relist(s){
    const entry=current.current.arquitectura,{pack:made}=entry,sheets=sheetList(current.current),key=JSON.stringify(sheets);
    if(!unlisted(current.current))return made;
    setBusy('Preparando el listado de planos.');
    const r=await request(API+'listing',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sheets,details:{...filled(s.details),project:s.details.project.trim()||made.manifest.project}})});
    if(!r.ok)throw await failure(r,'No se pudo preparar el listado de planos.');
    const blob=await r.blob(),bytes=new Uint8Array(await blob.arrayBuffer());
    if(!mounted.current)return null;
    const url=URL.createObjectURL(blob),next={...made,listing:{key,bytes},urls:[...made.urls,url],documents:made.documents.map(d=>LISTING.endsWith('/'+d.file)?{...d,blob,url}:d)};
    keep({...current.current,arquitectura:{...entry,pack:next}});
    return next;
  }
  const build=(s=now,to='revision')=>run(async()=>{if(await draw(s))go(to);});
  const onPlace=useCallback(({form,sides})=>setPlace(form?{form,sides}:null),[]);
  const go=to=>{setStage(to);window.scrollTo?.(0,0);};

  // A corrected model keeps the lot, the data and the acta of the file.
  function replaceModel(next){setFile(next);setPicked({});setLog(l=>file?[...l,`Se reemplazó el modelo por «${next.name}»`]:l);}
  const answerable=list=>list.map(i=>({id:i.id,number:i.number,text:i.text,checks:i.checks,needed:i.needed,action:i.action,reply:i.action==='corregir'?'':i.reply||''}));
  async function respond(list,made,data=details,head=acta){
    setBusy('Comprobando las láminas nuevas y redactando la respuesta.');
    const out=await post('response',{acta:head,items:answerable(list),before,after:brief(made),details:{...data,project:data.project||made.manifest.project}},'No se pudo redactar la respuesta.');
    if(!mounted.current)return;
    setAnswer({...out,key:answerKey(list,made,head,data)});
    // What still fails may need another correction, seen on the new sheets.
    const open=new Set(out.rows.filter(r=>r.state==='pendiente').map(r=>r.id)),again=list.filter(i=>i.action==='corregir'&&open.has(i.id));
    if(again.length&&made.review!==before.review){
      const {items:fresh}=await post('plan',{observations:again.map(({id,number,text})=>({id,number,text})),manifest:slim(made.manifest),review:made.review},'No se pudo relacionar el acta con el proyecto.');
      if(mounted.current)setItems(list.map(i=>{const f=fresh.find(x=>x.id===i.id);return f?.proposals.length?{...i,proposals:f.proposals,summary:f.summary}:i;}));
    }
  }
  const answerKey=(list,made,head,data)=>JSON.stringify([list.map(i=>[i.id,i.action,i.action==='corregir'?'':i.reply]),made.review.sheets,head,data]);
  const answered=!!answer&&!!pack&&!stale&&answer.key===answerKey(items,pack,acta,details);

  const inReview=review?.checks.flatMap(c=>c.proposals)||[],inActa=items.filter(i=>i.action==='corregir').flatMap(i=>i.proposals);
  const source=stage==='acta'?inActa:inReview;
  const approved=[...new Map(source.filter(p=>p.kind==='auto'?picked[p.id]:p.kind==='input'&&(values[p.id]||'').trim().length>1).map(p=>[p.id+p.label,p])).values()];
  function apply(){
    run(async()=>{
      const ops=collect(approved,values),own=applyOwn({place,details,dimensions},ops.own,context);
      let source_=file,lines=approved.filter(p=>!p.ops.some(o=>['add_window','remove_window','rename_room'].includes(o.op))).map(p=>p.kind==='input'?`${p.label}: ${values[p.id].trim()}`:p.label);
      if(ops.model.length){
        setBusy('Corrigiendo el modelo.');
        const f=new FormData();f.append('file',file);f.append('edits',JSON.stringify(ops.model));
        const fixed=await post('correct',f,'No se pudo corregir el modelo.');
        source_=new File([fixed.ifc],file.name.replace(/(-corregido)?\.ifc$/i,'')+'-corregido.ifc');lines=[...lines,...fixed.applied];
      }
      const next={...now,...own,file:source_},made=await draw(next);
      if(!made)return;
      setFile(source_);setDetails(own.details);setDimensions(own.dimensions);
      if(own.place!==place){setPlace(own.place);setPlaceKey(k=>k+1);}
      setPicked({});setValues({});setLog(l=>[...l,...lines]);
      if(acta&&stage==='acta')await respond(items,made,own.details);
    });
  }
  const pick=(p,on,siblings)=>setPicked(v=>{const next={...v};if(on)siblings.forEach(s=>delete next[s.id]);if(on)next[p.id]=true;else delete next[p.id];return next;});
  const fill=(p,text)=>setValues(v=>({...v,[p.id]:text}));
  const toForm=target=>{go('proyecto');requestAnimationFrame(()=>document.getElementById('permit-'+target)?.scrollIntoView?.({block:'start'}));};

  const readNorms=upload=>run(async()=>{
    setBusy('Leyendo el certificado.');
    const f=new FormData();f.append('address',details.address);if(upload)f.append('file',upload);
    const out=await post('norms',f,'No se pudo leer el certificado.');
    if(mounted.current)setNorms(out);
  });
  const useNorms=(out=norms)=>{
    setPlace(p=>placeFrom(out,p));setPlaceKey(k=>k+1);setNorms({...out,used:true});
  };
  const startExample=()=>run(async()=>{
    setBusy('Abriendo el expediente de ejemplo.');
    const [ifc,cip]=await Promise.all([example('casa-con-observaciones.ifc'),example('certificado-ficticio.pdf')]);
    const f=new FormData();f.append('file',cip);
    const out=await post('norms',f,'No se pudo leer el certificado.'),placed=placeFrom(out,EXAMPLE.place);
    reset();setFile(ifc);setDetails(EXAMPLE.details);setNorms({...out,used:true});setPlace(placed);setPlaceKey(k=>k+1);
    if(await draw({file:ifc,details:EXAMPLE.details,place:placed,occupancy:EMPTY_OCCUPANCY,dimensions:true}))go('revision');
  });
  function reset(){release();setKept(null);setFile(null);setDetails(d=>({...NO_DETAILS,architect:d.architect}));setNorms(null);setPlace(null);setOccupancy(EMPTY_OCCUPANCY);setDimensions(true);setPapers([]);setLog([]);setPicked({});setValues({});setActa(null);setItems([]);setBefore(null);setAnswer(null);setShown('');setPrevious(null);setIssued(null);}
  const resume=()=>run(async()=>{
    const d=kept;release();setKept(null);setFile(d.file);setDetails(d.details);setNorms(d.norms);setPlace(d.place);setPlaceKey(k=>k+1);setOccupancy(d.occupancy);setDimensions(d.dimensions);setPapers(d.papers);setLog(d.log);setActa(d.acta);setItems(d.items);setBefore(d.before);setPrevious(d.previous||null);setIssued(d.issued||null);
    if(await draw(d))go(d.acta?'acta':'revision');
  });
  useEffect(()=>{if(model&&model.file!==file){replaceModel(model.file);}},[model]);// eslint-disable-line react-hooks/exhaustive-deps

  const readActa=({file:upload,text})=>run(async()=>{
    setBusy('Leyendo el acta.');
    const f=new FormData();if(upload)f.append('file',upload);if(text)f.append('text',text);
    const read=await post('acta',f,'No se pudo leer el acta.');
    const made=stale?await draw(now):pack;
    if(!made)return;
    setBusy('Relacionando cada observación con los planos.');
    const {items:planned}=await post('plan',{observations:read.observations,manifest:slim(made.manifest),review:made.review},'No se pudo relacionar el acta con el proyecto.');
    if(!mounted.current)return;
    const {observations,...head}=read,comuna=head.comuna||norms?.comuna||'';
    setActa({...head,comuna});setItems(planned.map(i=>({...i,action:firstAction(i),reply:i.draft||''})));setBefore(brief(made));setAnswer(null);setPicked({});
    remember(comuna,head.number,planned.map(i=>i.topic_name).filter(n=>n!=='Por interpretar'));
  });
  const exampleActa=()=>{if(!working.current)example('acta-ficticia.pdf').then(f=>readActa({file:f}),e=>setError(e.message));};

  const groups=sheetGroups(sets),sheets=groups.flatMap(g=>g.sheets),at=Math.max(0,sheets.findIndex(s=>s.key===shown)),sheet=sheets[at];
  const onSheet=code=>{setShown('arquitectura/'+code);if(window.matchMedia?.('(max-width:1080px)').matches)go('laminas');};
  const open=review?review.count.corregir+review.count.falta:0,unanswered=acta?items.length-(answer?answer.rows.filter(r=>r.state!=='pendiente').length:0):0;
  const changes=useMemo(()=>versionChanges(issued||previous,versionOf(sets)),[issued,previous,sets]),changed=new Set(changes?.sheets.map(s=>s.key)),keyOf=s=>[s.specialty_title||'',s.title,...s.drawings].join('|');
  const whole=()=>{setIssued(versionOf(sets));blobUrl(joinPackages(SETS.filter(s=>sets[s.id]?.pack).map(s=>({folder:s.id==='arquitectura'?'expediente':s.id,data:sets[s.id].pack.data,replace:sets[s.id].pack.listing?{[LISTING]:sets[s.id].pack.listing.bytes}:{}}))),'expediente-municipal.zip');};
  const choice={picked,values,busy:!!busy,onPick:pick,onValue:fill,onForm:toForm,onModel:replaceModel};
  const progress=<>{busy&&<Box role="status"><Typography variant="body2" color="text.secondary" sx={{mb:1}}>{busy}</Typography><LinearProgress/></Box>}{error&&<Alert severity="error">{error}</Alert>}</>;
  const viewer=sheet&&<div className="compiler-view">
    <a className="set-sheet" href={sheet.pdfUrl} target="_blank" rel="noreferrer" aria-label={`Abrir ${sheet.code} en PDF`}><img src={sheet.image} alt={`Lámina ${sheet.code}: ${sheet.drawings.join('; ')}`} width={sheet.manifest.paper_mm[0]} height={sheet.manifest.paper_mm[1]}/></a>
    <div className="set-caption"><span><strong>{sheet.code}</strong> {sheet.title}</span>{sheet.proposed&&<span>Borrador, la calcula y firma su especialista</span>}<span className="set-links"><a href={sheet.pdfUrl} target="_blank" rel="noreferrer">Abrir PDF</a><a href={sheet.dxfUrl} download={sheet.dxf.split('/').pop()}>DXF</a></span></div>
    <div className="set-step"><Button size="small" disabled={!at} onClick={()=>setShown(sheets[at-1].key)}>Anterior</Button><span>Lámina {at+1} de {sheets.length}</span><Button size="small" disabled={at===sheets.length-1} onClick={()=>setShown(sheets[at+1].key)}>Siguiente</Button></div>
  </div>;

  return <Stack spacing={4}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Expediente municipal</Typography><Typography color="text.secondary">Reúne las normas, las láminas y los documentos del permiso. Revisa el proyecto como lo haría la municipalidad y propone cada corrección. Cuando llegue el acta de observaciones, corrige los planos y redacta la respuesta.</Typography></Box>
    {kept&&!file&&<div className="permit-resume"><span>Tienes un expediente guardado en este navegador: <strong>{kept.details.project||kept.details.address||kept.file.name}</strong>{kept.acta?`, con el acta ${kept.acta.number||''}`:''}.</span><Button variant="contained" disabled={!!busy} onClick={resume}>Continuar</Button><Button disabled={!!busy} onClick={()=>{dropDraft();setKept(null);}}>Borrarlo</Button></div>}
    <div className="permit-steps" role="tablist" aria-label="Etapas del expediente">{STAGES.map(([id,name])=><button key={id} type="button" role="tab" id={'tab-'+id} aria-controls="permit-panel" aria-selected={stage===id} disabled={id!=='proyecto'&&!pack} onClick={()=>{setStage(id);setError('');}}>{name}{id==='revision'&&open>0&&<b aria-label={`${open} pendientes`}>{open}</b>}{id==='acta'&&unanswered>0&&<b aria-label={`${unanswered} sin responder`}>{unanswered}</b>}</button>)}</div>
    {stale&&!busy&&stage!=='proyecto'&&<Alert severity="info" action={<Button size="small" disabled={!ready} onClick={()=>build(now,stage)}>Actualizar</Button>}>Hay cambios que las láminas y la revisión todavía no incluyen.</Alert>}

    <div id="permit-panel" role="tabpanel" aria-labelledby={'tab-'+stage}>
    {stage==='proyecto'&&<div className="permit-work">
      <div className="compiler-form">
        <section><h2>Modelo</h2><Stack spacing={2}>
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
            <Button component="label" variant={file?'outlined':'contained'} disabled={!!busy}>{file?'Cambiar IFC':'Cargar IFC'}<input aria-label="Modelo IFC" type="file" hidden accept=".ifc" onChange={e=>{const next=e.target.files[0];e.target.value='';if(next)replaceModel(next);}}/></Button>
            {model?<Button onClick={onBack} disabled={!!busy}>Volver al plano</Button>:!file&&<Button component={Link} to="/desde-plano?expediente">Partir de un DWG o croquis</Button>}
            {!file&&<Button disabled={!!busy} onClick={startExample}>Usar un expediente ficticio</Button>}
          </Stack>
          <Typography variant="body2" color="text.secondary" className="set-file">{file?file.name:'Un IFC de arquitectura de hasta 16 MB, con sus pisos y recintos.'}</Typography>
          {model?.warnings.map(w=><Typography key={w} variant="body2">{w}</Typography>)}
          {file&&pack&&<Typography variant="body2" color="text.secondary">Si mueves un muro en tu programa, sube aquí el modelo nuevo: se conservan el terreno, los datos y el acta.</Typography>}
        </Stack></section>
        <section><h2>Datos del permiso</h2><Stack spacing={2}>{DETAILS.map(([key,label])=><TextField key={key} size="small" label={label} value={details[key]} placeholder={key==='project'?manifest?.project||'Se lee del modelo':''} InputLabelProps={{shrink:true}} inputProps={{maxLength:80}} disabled={!!busy} onChange={e=>setDetails(d=>({...d,[key]:e.target.value}))}/>)}</Stack></section>
        <section><h2>Normas del lugar</h2><Stack spacing={2} alignItems="flex-start">
          <Typography variant="body2" color="text.secondary">Sube el certificado de informaciones previas para leer sus valores. Sin él, la comuna de la dirección sólo da la región y su rasante.</Typography>
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
            <Button component="label" variant="outlined" disabled={!!busy}>Subir certificado<input aria-label="Certificado de informaciones previas" type="file" hidden accept=".pdf,.jpg,.jpeg,.png" onChange={e=>{const f=e.target.files[0];e.target.value='';if(f)readNorms(f);}}/></Button>
            {details.address.trim()&&!norms?.certificate&&<Button disabled={!!busy} onClick={()=>readNorms(null)}>Buscar la comuna</Button>}
          </Stack>
          {norms&&<>
            <Typography variant="body2">{norms.comuna?`${norms.comuna}, región ${norms.region}. Rasante máxima de la OGUC: ${norms.angle_deg}°.`:norms.certificate?'No se reconoció la comuna. Indica la región en el terreno.':'No se reconoció la comuna. Escríbela al final de la dirección, después de una coma.'}</Typography>
            {!!norms.certificate?.rows.length&&<table className="permit-read"><tbody>{norms.certificate.rows.map(r=><tr key={r.key}><td>{r.label}<small>{r.issue||`«${r.literal}»${r.page?`, página ${r.page}`:''}`}</small></td><td>{r.value===null?'Sin valor':`${written(r.value)}${r.unit==='°'?'°':r.unit?' '+r.unit:''}`}</td></tr>)}</tbody></table>}
            {(norms.region||norms.certificate?.rows.length)&&(norms.used?<Typography variant="body2" color="text.secondary">Estos valores están en el terreno. Compáralos con el certificado.</Typography>:<Button variant="outlined" disabled={!!busy} onClick={()=>useNorms()}>Comparé los valores, usarlos</Button>)}
          </>}
        </Stack></section>
        <div id="permit-site">{context?<SiteForm key={placeKey} context={context} busy={!!busy} initial={place} onChange={onPlace}/>:<section><h2>Emplazamiento</h2><Typography variant="body2" color="text.secondary">Se indica después del primer dibujo, sobre la planta de tu edificio.</Typography></section>}</div>
        {manifest&&<div id="permit-occupancy"><OccupancyLoad load={manifest.occupancy} areas={manifest.areas} value={occupancy} onChange={setOccupancy} disabled={!!busy} stale={stale}/></div>}
        <div className="set-action"><div className="compiler-go"><Button variant="contained" size="large" disabled={!ready||!!busy||(!!pack&&!stale)} onClick={()=>build(now,pack||place?'revision':'proyecto')}>{pack?'Actualizar el expediente':'Armar el expediente'}</Button>{!!pack&&!stale&&!busy&&<Typography variant="body2" color="text.secondary">El expediente está al día.</Typography>}</div>{progress}</div>
      </div>
      {viewer||<div className="compiler-view"><div className="set-blank" aria-hidden="true"/><Typography variant="body2" color="text.secondary">Aquí verás las láminas del expediente.</Typography></div>}
    </div>}

    {stage==='laminas'&&pack&&<div className="permit-work is-sheets">
      <div className="compiler-form">
        {!stale&&<PermitChanges changes={changes} issued={!!issued}/>}
        <section><h2>Láminas</h2><div className="set-groups">{groups.map(g=><div key={g.title} role="group" aria-label={g.title}><h3>{g.title}</h3><div>{g.sheets.map(s=><button type="button" key={s.key} className={changed.has(keyOf(s))?'is-changed':undefined} aria-pressed={s===sheet} onClick={()=>setShown(s.key)}><b>{s.code}</b> <span>{s.title}</span></button>)}</div></div>)}</div>
          {SETS.filter(s=>sets[s.id]?.reason).map(s=><Typography key={s.id} variant="body2" color="text.secondary" sx={{mt:2}}>Sin láminas de {s.name}. {sets[s.id].reason}</Typography>)}</section>
        <section><h2>Documentos preparados</h2><ul className="permit-docs">{pack.documents.map(d=><li key={d.file}><span>{d.name}</span><a href={d.url} download={d.file}>Descargar Word</a></li>)}</ul></section>
        <section><h2>Documentos que debes reunir</h2><Typography variant="body2" color="text.secondary" sx={{mb:1}}>Los que pide el artículo 5.1.6 de la OGUC para una obra nueva. Algunos proyectos necesitan otros.</Typography>
          <ul className="permit-docs">{PAPERS.map(p=><li key={p}><FormControlLabel control={<Checkbox size="small" checked={papers.includes(p)} onChange={e=>setPapers(v=>e.target.checked?[...v,p]:v.filter(x=>x!==p))}/>} label={p}/></li>)}</ul></section>
        <div className="set-action"><div className="compiler-go"><Button variant="contained" size="large" disabled={!!busy||stale} onClick={whole}>Descargar el expediente</Button><Typography variant="body2" color="text.secondary">Láminas en PDF y DXF, documentos y revisión, en un ZIP.</Typography>{log.length>0&&<Button onClick={()=>blobUrl(file,file.name)}>Descargar el IFC corregido</Button>}</div>{progress}</div>
      </div>{viewer}
    </div>}

    {(stage==='revision'||stage==='acta')&&pack&&<div className="permit-work is-list"><div>
      {stage==='revision'&&<PermitReview review={review} comuna={norms?.comuna||acta?.comuna} log={log} onSheet={onSheet} {...choice}/>}
      {stage==='acta'&&(acta?<PermitActa acta={acta} items={items} rows={answered?answer.rows:null} deadline={answer?.deadline} changed={answered?answer.changed:null} onActa={setActa} onItem={(id,change)=>setItems(list=>list.map(i=>i.id===id?{...i,...change}:i))} onSheet={onSheet}
        onReplace={<ActaInput replacing busy={!!busy} onRead={readActa} onExample={exampleActa}/>} {...choice}/>:<ActaInput busy={!!busy} onRead={readActa} onExample={exampleActa}/>)}
      {(stage==='revision'||acta)&&<div className="permit-apply">
        {approved.length>0?<Button variant="contained" disabled={!!busy||stale} onClick={apply}>{approved.length===1?'Aplicar 1 corrección':`Aplicar ${approved.length} correcciones`}{stage==='acta'?' y responder':''}</Button>
          :stage==='acta'&&(answered?<Button variant="contained" disabled={!!busy} onClick={()=>blobUrl(new Blob([Uint8Array.from(atob(answer.docx),c=>c.charCodeAt(0))]),'respuesta-acta-de-observaciones.docx')}>Descargar la respuesta en Word</Button>:<Button variant="contained" disabled={!!busy||!ready} onClick={()=>run(async()=>{const made=stale?await draw(now):pack;if(made)await respond(items,made);})}>Redactar la respuesta</Button>)}
        {stage==='acta'&&answered&&approved.length===0&&<Button disabled={!!busy} onClick={whole}>Descargar los planos corregidos</Button>}
        {stage==='revision'&&!approved.length&&!busy&&<Typography variant="body2" color="text.secondary">Marca las correcciones que apruebas. Nada cambia hasta que las apliques.</Typography>}
        <Box sx={{flexBasis:'100%'}}>{progress}</Box>
      </div>}
    </div>{viewer}</div>}
    </div>

    <section className="compiler-scope"><Typography component="h2" variant="h6">Qué hace y qué no hace este expediente</Typography>
      <Typography color="text.secondary">Compara medidas del modelo con la OGUC y con los valores que tú declaras. No conoce el plan regulador de tu comuna más allá de tu certificado, y lee las actas con reglas: lo que no entiende te lo deja a ti. Son borradores para que el arquitecto los revise y firme.{unsaved?' Este navegador no pudo guardar tu avance: descarga el expediente antes de cerrar.':file?' Tu avance se guarda sólo en este navegador.':''}</Typography></section>
  </Stack>;
}
