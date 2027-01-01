import React,{useState} from 'react';
import {Button} from '@mui/material';
import {Link} from 'react-router-dom';
import brand from '../../brand.json';
import {PlanDrawing} from './PlanDrawing';
import {disciplineColor} from './disciplines';
import plan from './casaPatioDrawing.json';
import './StudioHome.css';

const STARTS=[
  ['Un modelo IFC','Arquitectura y las especialidades que traiga, en láminas DXF y PDF, con superficies y cantidades.','/juego','Dibujar los planos'],
  ['Un DWG o un croquis, sin modelo','Las mismas láminas de arquitectura, después de que revises escala, alturas y vanos.','/desde-plano','Partir del plano'],
  ['Un permiso por pedir, o un acta por responder','La revisión del expediente con su artículo, las correcciones en los planos y la respuesta a la municipalidad.','/expediente','Armar el expediente'],
];
const LAYERS=[['alcantarillado','Alcantarillado'],['otra','Mobiliario']];

export default function StudioHome(){
  const [hidden,setHidden]=useState([]);
  const toggle=id=>setHidden(h=>h.includes(id)?h.filter(x=>x!==id):[...h,id]);
  return <div className="home">
    <header className="home-head">
      <h1>Del modelo a la lámina</h1>
      <div>
        <p>Carga un IFC y obtén plantas, cortes, elevaciones y cubierta en láminas DXF editables y PDF. Cuando el proyecto cambie, actualiza sólo lo que cambió.</p>
        <div className="home-actions">
          <Button component={Link} to="/juego" variant="contained" size="large">Producir planos</Button>
          <Button component={Link} to="/produccion?ejemplo=casa-patio" variant="outlined" size="large">Probar con esta casa</Button>
        </div>
      </div>
    </header>

    <figure className="home-plan">
      <PlanDrawing layers={plan.layers} labels={plan.labels} hidden={hidden} label="Planta de la Casa Patio: muros, puertas, ventanas, recintos, mobiliario y red de alcantarillado"/>
      <figcaption>
        <span><strong>Casa Patio</strong> Planta nivel 1</span>
        <span>1:{plan.scale} en A3</span>
        <span className="home-layers">{LAYERS.map(([id,name])=><button key={id} type="button" aria-pressed={!hidden.includes(id)} onClick={()=>toggle(id)}><i style={{background:disciplineColor(id)}}/>{name}</button>)}</span>
        <span className="home-credit">Geometría leída del DXF que {brand.name} generó desde tres IFC ficticios. Aquí los muros se ven rellenos.</span>
      </figcaption>
    </figure>

    <section className="home-starts" aria-labelledby="home-starts-title">
      <h2 id="home-starts-title">¿Qué tienes hoy?</h2>
      <ul>{STARTS.map(([have,get,to,action])=><li key={to}><Link to={to}><strong>{have}</strong><span>{get}</span><em>{action}</em></Link></li>)}</ul>
      <p>Para una tarea puntual con un DXF, un cuadro o láminas de otros equipos, mira <Link to="/herramientas">todas las herramientas</Link>.</p>
    </section>

    <p className="home-note">{brand.name} prepara borradores. El diseño, la revisión y la firma son del equipo profesional.</p>
  </div>;
}
