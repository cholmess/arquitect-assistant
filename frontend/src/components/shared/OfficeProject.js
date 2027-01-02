import React,{useEffect,useState} from 'react';
import {Link,useLocation,useNavigate,useParams} from 'react-router-dom';
import {Alert,Button,LinearProgress,TextField,Typography} from '@mui/material';
import {ask,saveFile} from './officeClient';
import {late,moment,pesos,plural} from './officeWords';
import {sendModel} from './modelHandoff';
import {Due,History,ProjectForm,useAction,useOffice} from './SharedOffice';
import ChangeOnPlan from './ChangeOnPlan';
import {Changes,Declared,Proposal,Sheets} from './OfficeProposal';
import {Observations,ObserveForm} from './OfficeObservations';
import {Lessons} from './OfficeMemory';

const FIELD={InputLabelProps:{shrink:true},size:'small'};
const ASKED=['Mandante','Arquitectura','Constructora','Calculista','Municipalidad'];
const slug=name=>name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'proyecto';

const clientNews=c=>c?[c.objected&&`${c.company} objetó ${plural(c.objected,'cambio','cambios')}.`,c.unsent&&`${c.unsent===1?'Hay una versión':`Hay ${c.unsent} versiones`} sin presentar a ${c.company}.`].filter(Boolean).join(' '):'';

const engineerNews=e=>e?[e.status==='objected'&&`${e.company} observó la revisión ${e.number}.`,e.days_late>0&&`${e.company} no ha respondido la revisión ${e.number}: ${late(e.days_late,'venció hace')}.`,
  e.number?e.touching.length&&`${e.company} no ha revisado ${plural(e.touching.length,'cambio que toca','cambios que tocan')} o puede${e.touching.length===1?'':'n'} tocar la estructura: ${e.touching.join(', ')}.`:e.unsent&&`${e.company} todavía no recibe una versión.`].filter(Boolean).join(' '):'';

const builderNews=b=>b?[b.status==='objected'&&`${b.company} objetó la entrega ${b.delivery}.`,b.days_late>0&&`${b.company} no ha respondido la entrega ${b.delivery}: ${late(b.days_late,'venció hace')}.`,
  b.contract_objected&&`${b.company} objetó el plano contratado que propusiste.`,b.unsent&&(b.delivery?`${b.unsent===1?'Hay una versión':`Hay ${b.unsent} versiones`} que ${b.company} todavía no recibe.`:`${b.company} todavía no recibe planos.`)].filter(Boolean).join(' '):'';

export default function OfficeProject(){
  const {id}=useParams(),{key,state}=useOffice(),{busy,error,run}=useAction(),navigate=useNavigate(),{hash}=useLocation();
  const project=state.projects.find(p=>p.id===id),[detail,setDetail]=useState(null),[failed,setFailed]=useState(''),[open,setOpen]=useState('');
  useEffect(()=>{let here=true;ask(key,`/projects/${id}`).then(r=>{if(here){setDetail(r);setFailed('');}},e=>{if(here)setFailed(e.message);});return()=>{here=false;};},[key,id,state.rev]);
  const ready=!!detail;
  useEffect(()=>{if(ready&&/^#obs-\d+$/.test(hash))document.getElementById(hash.slice(1))?.scrollIntoView?.({block:'center'});},[ready,hash]);
  if(!project)return <Alert severity="info" action={<Button component={Link} to="/oficina">Volver</Button>}>Este proyecto no existe o no tienes acceso.</Alert>;
  const can=what=>project.can.includes(what),file=n=>`${slug(project.name)}-v${n}.ifc`;
  const waiting=detail?.proposals.filter(p=>p.status==='open')||[],past=detail?.proposals.filter(p=>['rejected','withdrawn'].includes(p.status))||[];
  const draw=n=>run(async()=>{const data=await ask(key,`/projects/${id}/versions/${n}`);sendModel(new File([data],file(n)));navigate('/juego');});
  return <div className="office">
    <header className="office-head">
      <div className="tool-head"><Link className="office-back" to="/oficina">{state.office}</Link><Typography component="h1" variant="h4">{project.name}</Typography>
        <p className="office-facts"><span>{project.stage}</span><span>{project.lead_name?`A cargo de ${project.lead_name}`:'Nadie a cargo'}</span><Due project={project}/></p></div>
      <nav aria-label="Proyecto"><Link to={`/oficina/proyecto/${id}/documentos`}>Documentos</Link><Link to={`/oficina/proyecto/${id}/mandante`}>{project.client?'Mandante':'Compartir con el mandante'}</Link><Link to={`/oficina/proyecto/${id}/constructora`}>{project.builder?'Constructora':'Sumar a la constructora'}</Link><Link to={`/oficina/proyecto/${id}/calculista`}>{project.engineer?'Calculista':'Sumar al calculista'}</Link>{can('manage')&&open!=='edit'&&<button type="button" onClick={()=>setOpen('edit')}>Editar datos</button>}</nav>
    </header>
    {open==='edit'&&<ProjectForm project={project} onDone={()=>setOpen('')}/>}
    {failed&&<Alert severity="error">{failed}</Alert>}{error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    {!detail?!failed&&<LinearProgress/>:<>
      <section aria-labelledby="project-now"><h2 id="project-now">{project.version?`Versión vigente: ${project.version}`:'Falta el primer modelo'}</h2>
        {!!project.approved?.changes&&<dl className="office-sum"><div><dt>Cambios aprobados</dt><dd>{project.approved.changes}</dd></div><div><dt>Costo declarado</dt><dd>{project.approved.priced?pesos(project.approved.cost):'Sin declarar'}</dd>{!!project.approved.priced&&project.approved.priced<project.approved.changes&&<small>{plural(project.approved.changes-project.approved.priced,'cambio no lo declara','cambios no lo declaran')}</small>}</div><div><dt>Plazo declarado</dt><dd>{project.approved.delay?plural(project.approved.delay,'día','días'):'Sin cambio'}</dd></div></dl>}
        {project.version?<p>{project.version_title}. Aprobada el {moment(project.version_at)}.</p>:<p>{can('propose')?'Sube el IFC del proyecto. Cuando se apruebe será la versión 1, y todos partirán de ella.':'Un arquitecto o un socio debe subir el IFC del proyecto.'}</p>}
        <div className="office-actions">
          {can('propose')&&!project.archived&&open!=='propose'&&<Button variant="contained" onClick={()=>setOpen('propose')}>{project.version?'Proponer un cambio':'Subir el modelo'}</Button>}
          {can('download')&&!!project.version&&<><Button variant="outlined" disabled={busy} onClick={()=>run(()=>saveFile(key,`/projects/${id}/versions/${project.version}`,file(project.version)))}>Descargar IFC</Button><Button variant="outlined" disabled={busy} onClick={()=>draw(project.version)}>Dibujar sus planos</Button></>}
        </div>
        {open==='propose'&&<ProposeForm project={project} versions={detail.versions} onDone={()=>setOpen('')}/>}
      </section>

      {clientNews(project.client)&&<p className="office-note">{clientNews(project.client)} <Link to={`/oficina/proyecto/${id}/mandante`}>Ver lo del mandante</Link></p>}
      {builderNews(project.builder)&&<p className="office-note">{builderNews(project.builder)} <Link to={`/oficina/proyecto/${id}/constructora`}>Ver lo de la constructora</Link></p>}
      {engineerNews(project.engineer)&&<p className="office-note">{engineerNews(project.engineer)} <Link to={`/oficina/proyecto/${id}/calculista`}>Ver lo del calculista</Link></p>}

      {!!waiting.length&&<section aria-labelledby="project-waiting"><h2 id="project-waiting">{plural(waiting.length,'propuesta por aprobar','propuestas por aprobar')}</h2>
        {waiting.map((p,i)=><Proposal key={p.id} drawn={!i} proposal={p} project={project} observations={detail.observations.filter(o=>o.proposal===p.id)}/>)}</section>}

      <section aria-labelledby="project-notes"><div className="office-bar"><h2 id="project-notes">Observaciones</h2>{can('comment')&&open!=='observe'&&<Button variant="outlined" onClick={()=>setOpen('observe')}>Hacer una observación</Button>}</div>
        {open==='observe'&&<ObserveForm project={project} onDone={()=>setOpen('')}/>}
        <Observations list={detail.observations.filter(o=>!waiting.some(p=>p.id===o.proposal))} project={project} empty={waiting.length?'Las observaciones de cada propuesta están junto a ella.':'Cada observación tiene un responsable y un plazo. Si nadie responde a tiempo, queda registrado.'}/></section>

      {!!detail.versions.length&&<section aria-labelledby="project-versions"><h2 id="project-versions">Versiones</h2><Versions project={project} versions={detail.versions} draw={draw} file={file}/></section>}

      {!!past.length&&<details className="office-more"><summary>{plural(past.length,'propuesta no aprobada','propuestas no aprobadas')}</summary>{past.map(p=><article className="office-row" key={p.id}><h3>{p.title}</h3><p>De {p.author}. {p.status==='rejected'?`La rechazó ${p.decider} el ${moment(p.decided_at)}: ${p.note}`:`La retiró el ${moment(p.decided_at)}.`}</p></article>)}</details>}
      <details className="office-more" onToggle={e=>{if(e.target===e.currentTarget)setOpen(o=>e.currentTarget.open?'history':o==='history'?'':o);}}><summary>Historial del proyecto</summary>{open==='history'&&<History project={id}/>}</details>
    </>}
  </div>;
}

function ProposeForm({project,versions,onDone}){
  const {key}=useOffice(),{busy,error,run}=useAction();
  const [file,setFile]=useState(null),[base,setBase]=useState(project.version),[title,setTitle]=useState(project.version?'':'Modelo inicial'),[reason,setReason]=useState(''),[asked,setAsked]=useState(''),[cost,setCost]=useState(''),[delay,setDelay]=useState('');
  const number=v=>v.replace(/[$.\s]/g,''),bad=v=>v.trim()!==''&&!/^-?\d+$/.test(number(v));
  async function submit(e){
    e.preventDefault();
    const form=new FormData();form.append('file',file);form.append('base',base);form.append('title',title);form.append('reason',reason);form.append('asked_by',asked);
    for(const [name,v] of [['cost',cost],['delay',delay]])if(v.trim())form.append(name,number(v));
    if(await run(()=>ask(key,`/models/${project.id}`,{method:'POST',form})))onDone();
  }
  return <form className="office-form is-wide" onSubmit={submit}>
    <div className="office-file"><Button component="label" variant={file?'outlined':'contained'} disabled={busy}>{file?'Cambiar IFC':'Elegir IFC'}<input hidden type="file" accept=".ifc" aria-label="Modelo con tus cambios" onChange={e=>{setFile(e.target.files[0]||null);e.target.value='';}}/></Button><span>{file?file.name:'El modelo completo, con tus cambios, de hasta 16 MB.'}</span></div>
    {!!project.version&&<label className="office-select">Trabajaste desde la <select value={base} disabled={busy} onChange={e=>setBase(Number(e.target.value))}>{versions.map(v=><option key={v.number} value={v.number}>versión {v.number}{v.number===project.version?' (vigente)':''}</option>)}</select></label>}
    <Lessons/>
    <TextField {...FIELD} required label="Qué cambiaste" placeholder="Ventana más ancha en el estar" value={title} disabled={busy} inputProps={{maxLength:80}} onChange={e=>setTitle(e.target.value)}/>
    <TextField {...FIELD} required multiline minRows={2} label="Por qué" value={reason} disabled={busy} inputProps={{maxLength:400}} onChange={e=>setReason(e.target.value)}/>
    {!!project.version&&<div className="office-declare">
      <TextField {...FIELD} label="Quién lo pidió" placeholder="Mandante" value={asked} disabled={busy} inputProps={{maxLength:80,list:'office-asked'}} onChange={e=>setAsked(e.target.value)}/>
      <datalist id="office-asked">{ASKED.map(a=><option key={a} value={a}/>)}</datalist>
      <TextField {...FIELD} label="Costo, en pesos" placeholder="1.240.000" value={cost} error={bad(cost)} helperText={bad(cost)?'Sólo números':' '} disabled={busy} inputProps={{inputMode:'numeric',maxLength:16}} onChange={e=>setCost(e.target.value)}/>
      <TextField {...FIELD} label="Días de plazo" placeholder="5" value={delay} error={bad(delay)} helperText={bad(delay)?'Sólo números':' '} disabled={busy} inputProps={{inputMode:'numeric',maxLength:5}} onChange={e=>setDelay(e.target.value)}/>
      <p className="is-muted">Si ahorra o acorta, escribe un signo menos. Lo que dejes en blanco queda como «sin declarar».</p></div>}
    {error&&<Alert severity="error">{error}</Alert>}{busy&&<LinearProgress/>}
    <div className="office-actions"><Button type="submit" variant="contained" disabled={busy||!file||bad(cost)||bad(delay)}>{busy?'Comparando el modelo':'Enviar propuesta'}</Button><Button disabled={busy} onClick={onDone}>Cancelar</Button></div>
  </form>;
}

function Versions({project,versions,draw,file}){
  const {key}=useOffice(),{busy,error,run}=useAction(),can=what=>project.can.includes(what);
  const [pair,setPair]=useState(null),[found,setFound]=useState(null),[back,setBack]=useState(0),[note,setNote]=useState('');
  const look=async(a,b)=>{setPair([a,b]);setFound(null);setFound(await run(()=>ask(key,`/projects/${project.id}/compare?before=${a}&after=${b}`)));};
  async function restore(e){e.preventDefault();if(await run(()=>ask(key,`/projects/${project.id}/restore`,{method:'POST',json:{number:back,version:project.version,note}}))){setBack(0);setNote('');}}
  return <>
    {versions.length>1&&<form className="office-compare" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);look(Number(f.get('a')),Number(f.get('b')));}}>
      <label>Comparar la <select name="a" defaultValue={versions[versions.length-1].number}>{versions.map(v=><option key={v.number} value={v.number}>versión {v.number}</option>)}</select></label>
      <label>con la <select name="b" defaultValue={versions[0].number}>{versions.map(v=><option key={v.number} value={v.number}>versión {v.number}</option>)}</select></label>
      <Button type="submit" variant="outlined" disabled={busy}>Comparar</Button></form>}
    {error&&<Alert severity="error">{error}</Alert>}
    {pair&&found&&<div className="office-found" role="status"><h3>De la versión {pair[0]} a la {pair[1]}</h3><ChangeOnPlan key={pair.join()} open path={`/projects/${project.id}/plan?before=${pair[0]}&after=${pair[1]}`} items={found.items} title={`De la versión ${pair[0]} a la ${pair[1]}`}/><Changes changes={found} empty="Son iguales."/><Sheets sheets={found.sheets}/></div>}
    {versions.map(v=><article className="office-row" key={v.number}>
      <header><h3>Versión {v.number}. {v.title}</h3><time dateTime={v.created_at}>{moment(v.created_at)}</time></header>
      <p>{v.author===v.approver?`La hizo y aprobó ${v.author}.`:`La hizo ${v.author} y la aprobó ${v.approver}.`}{!!v.received.length&&<span className="is-muted"> La descargaron: {v.received.join(', ')}.</span>}</p>
      {!!v.reason&&v.number>1&&<p>{v.reason}</p>}{v.number>1&&v.reason!==null&&<Declared change={v}/>}
      {v.number>1&&<ChangeOnPlan path={`/projects/${project.id}/plan?before=${v.number-1}&after=${v.number}`} items={v.changes?.items} title={v.title}/>}
      <Changes changes={v.changes}/>{v.number>1&&<Sheets sheets={v.sheets}/>}
      <div className="office-actions">{can('download')&&<Button size="small" disabled={busy} onClick={()=>run(()=>saveFile(key,`/projects/${project.id}/versions/${v.number}`,file(v.number)))}>Descargar IFC</Button>}
        {can('download')&&<Button size="small" disabled={busy} onClick={()=>draw(v.number)}>Dibujar planos</Button>}
        {can('approve')&&v.number!==project.version&&back!==v.number&&<Button size="small" disabled={busy} onClick={()=>setBack(v.number)}>Volver a esta versión</Button>}</div>
      {back===v.number&&<form className="office-form is-wide" onSubmit={restore}><p>Se crea la versión {project.version+1} con el modelo de la {v.number}. Las demás se conservan.</p>
        <TextField {...FIELD} required label="Por qué" value={note} inputProps={{maxLength:400}} onChange={e=>setNote(e.target.value)}/>
        <div className="office-actions"><Button type="submit" variant="contained" disabled={busy}>Volver a la versión {v.number}</Button><Button onClick={()=>setBack(0)}>Cancelar</Button></div></form>}
    </article>)}
  </>;
}
