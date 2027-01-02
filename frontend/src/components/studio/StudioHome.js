import React from 'react';
import {Button} from '@mui/material';
import {Link} from 'react-router-dom';
import brand from '../../brand.json';
import StoryBoard from '../story/StoryBoard';
import {useStory} from '../story/useStory';
import './StudioHome.css';

const STARTS=[
  ['Un terreno y un programa','Qué cabe con tus normas, en alternativas que puedes mover, y las láminas de la que elijas.','/desde-terreno','Partir del terreno'],
  ['Un modelo IFC','Arquitectura y las especialidades que traiga, en láminas DXF y PDF, con superficies y cantidades.','/juego','Dibujar los planos'],
  ['Un DWG o un croquis, sin modelo','Las mismas láminas de arquitectura, después de que revises escala, alturas y vanos.','/desde-plano','Partir del plano'],
  ['Un permiso por pedir, o un acta por responder','La revisión del expediente con su artículo, las correcciones en los planos y la respuesta a la municipalidad.','/expediente','Armar el expediente'],
];

export default function StudioHome(){
  const {story,failed}=useStory();
  return <div className="home">
    <header className="home-head">
      <h1>Qué cambió, quién lo pidió y cuánto cuesta</h1>
      <div>
        <p>Cada cambio de la obra queda dibujado sobre la planta, con su costo y su plazo, antes de que alguien lo apruebe. Los planos salen de ese mismo modelo.</p>
        <div className="home-actions">
          <Button component={Link} to="/recorrido" variant="contained" size="large">Ver un proyecto completo</Button>
          <Button component={Link} to="/juego" variant="outlined" size="large">Dibujar mis planos</Button>
        </div>
      </div>
    </header>

    {!failed&&<section className="home-story" aria-label="Cambios de un proyecto ficticio">
      {story?<StoryBoard story={story} start={1}/>:<div className="home-wait"/>}
      <p className="home-credit">Casa Los Robles es un proyecto ficticio. {brand.name} dibujó estos cambios comparando los modelos de cada versión.</p>
    </section>}

    <section className="home-starts" aria-labelledby="home-starts-title">
      <h2 id="home-starts-title">¿Qué tienes hoy?</h2>
      <ul>{STARTS.map(([have,get,to,action])=><li key={to}><Link to={to}><strong>{have}</strong><span>{get}</span><em>{action}</em></Link></li>)}</ul>
      <p>Para una tarea puntual con un DXF, un cuadro o láminas de otros equipos, mira <Link to="/herramientas">todas las herramientas</Link>.</p>
    </section>

    <p className="home-note">{brand.name} prepara borradores. El diseño, la revisión y la firma son del equipo profesional.</p>
  </div>;
}
