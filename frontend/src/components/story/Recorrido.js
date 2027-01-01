import React,{useState} from 'react';
import {Alert,Button,LinearProgress,Typography} from '@mui/material';
import {Link,useNavigate} from 'react-router-dom';
import {moment,pesos,plural} from '../shared/officeWords';
import {sendModel} from '../shared/modelHandoff';
import StoryBoard from './StoryBoard';
import {changesOf,FOLDER,useStory} from './useStory';
import './Story.css';

const date=iso=>new Date(iso+'T12:00:00Z').toLocaleDateString('es-CL',{day:'numeric',month:'long'});

export default function Recorrido(){
  const {story,failed}=useStory();
  if(failed)return <Alert severity="error">No se pudo abrir el proyecto de ejemplo. Vuelve a cargar la página.</Alert>;
  return story?<Told story={story}/>:<LinearProgress aria-label="Abriendo el proyecto de ejemplo"/>;
}

function Told({story}){
  const {project:p,waiting}=story,[id,setId]=useState('v2'),navigate=useNavigate(),[error,setError]=useState(''),[opening,setOpening]=useState(false);
  const change=changesOf(story).find(c=>c.id===id),note=story.observations[0],late=Math.round((new Date(story.today)-new Date(note.due))/864e5);
  const touched=new Set(change.sheets?.changed.map(s=>s.code)),own=story.sheets.filter(s=>touched.has(s.code));
  const [code,setCode]=useState('A-01'),sheet=story.sheets.find(s=>s.code===code);
  async function open(){
    setOpening(true);setError('');
    try{const r=await fetch(FOLDER+'casa-los-robles.ifc');if(!r.ok)throw new Error();sendModel(new File([await r.blob()],'casa-los-robles.ifc'));navigate('/juego');}
    catch{setError('No se pudo abrir el modelo. Vuelve a intentar.');setOpening(false);}
  }
  return <div className="story">
    <header className="story-head">
      <div className="tool-head"><p className="story-mark">Proyecto ficticio</p><Typography component="h1" variant="h4">{p.name}</Typography>
        <Typography>{story.office} lleva cuatro versiones de esta casa y una quinta por decidir. Las personas, las fechas y los montos son inventados. Los dibujos, las superficies y las láminas salen del modelo.</Typography></div>
      <dl><div><dt>Cambios aprobados</dt><dd>{p.approved.changes}</dd></div><div><dt>Costo aprobado</dt><dd>{pesos(p.approved.cost)}</dd></div><div><dt>Plazo aprobado</dt><dd>{plural(p.approved.delay,'día','días')}</dd></div>
        <div className="is-open"><dt>Por decidir</dt><dd>{pesos(waiting.cost)}</dd></div></dl>
    </header>

    <section aria-labelledby="story-changes"><h2 id="story-changes">Qué cambió, quién lo pidió y cuánto cuesta</h2>
      <StoryBoard story={story} selected={id} onSelect={setId}/>
      <div className="story-why"><p><b>{change.open?`${change.author} lo propone.`:`${change.author} lo propuso y ${change.approver} lo aprobó.`}</b> {change.reason}</p>
        <p>{own.length?<>Cambia {plural(touched.size,'lámina','láminas')}: {[...touched].join(', ')}. {plural(change.sheets.same,'lámina queda igual','láminas quedan iguales')}.</>:null}</p></div>
    </section>

    <section aria-labelledby="story-note" className="story-note"><h2 id="story-note">La pregunta que nadie respondió</h2>
      <div><blockquote>{note.text}</blockquote><p>{note.author} se lo preguntó a {note.owner} el {date(note.created_at.slice(0,10))}, sobre «{waiting.title}». El plazo eran {note.days} días.</p></div>
      <ol><li><time>{date(note.created_at.slice(0,10))}</time>Se hace la observación</li><li className="is-late"><time>{date(note.due)}</time>Vence sin respuesta</li><li><time>{date(story.today)}</time>{plural(late,'día','días')} de atraso, a la vista de todos</li></ol>
    </section>

    <section aria-labelledby="story-sheets"><div className="story-bar"><h2 id="story-sheets">Las láminas de la versión {p.version}</h2><Button variant="outlined" disabled={opening} onClick={open}>Abrir este modelo en Planos</Button></div>
      {error&&<Alert severity="error">{error}</Alert>}
      <div className="story-sheets"><div role="group" aria-label="Láminas">{story.sheets.map(s=><button key={s.code} type="button" aria-pressed={s.code===code} onClick={()=>setCode(s.code)}><b>{s.code}</b>{s.title}</button>)}</div>
        <a href={`${FOLDER}${code}.svg`} target="_blank" rel="noreferrer" aria-label={`Ampliar la lámina ${code}`}><img src={`${FOLDER}${code}.svg`} alt={`Lámina ${code}, ${sheet.title}`}/></a></div>
    </section>

    <section aria-labelledby="story-log"><h2 id="story-log">Historial</h2>
      <ol className="story-log">{story.events.map((e,i)=><li key={i}><time dateTime={e.at}>{moment(e.at)}</time><span>{e.text}</span></li>)}</ol></section>

    <section className="story-end" aria-labelledby="story-end"><h2 id="story-end">Con tu proyecto</h2><p>Parte por el modelo que ya tienes. Sus planos salen en menos de un minuto.</p><Button component={Link} to="/juego" variant="contained" size="large">Dibujar mis planos</Button></section>
  </div>;
}
