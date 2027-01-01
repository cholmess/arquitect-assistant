import React,{useState} from 'react';
import {Button} from '@mui/material';
import {Link} from 'react-router-dom';
import {TOOL_GROUPS} from '../WorkspaceNavigation';
import {PlanDrawing} from './PlanDrawing';
import {disciplineColor} from './disciplines';
import plan from './casaPatioDrawing.json';
import './StudioHome.css';

const STARTS=[
  ['Un modelo IFC','Arquitectura y las especialidades que traiga, en láminas DXF y PDF, con superficies y cantidades.','/juego','Dibujar los planos'],
  ['Un DWG o un croquis, sin modelo','Las mismas láminas de arquitectura, después de que revises escala, alturas y vanos.','/desde-plano','Partir del plano'],
  ['Un permiso por pedir, o un acta por responder','La revisión del expediente con su artículo, las correcciones en los planos y la respuesta a la municipalidad.','/expediente','Armar el expediente'],
  ['Un IFC por cada especialidad','Todos los modelos sobre la misma planta, en DXF editable y PDF a escala.','/produccion','Producir por especialidad'],
  ['Un plano en DXF','Copias por especialidad dibujadas sobre tu plano, con el original intacto.','/cad-base','Dibujar sobre el plano'],
  ['Un cambio ya decidido','Cuadros, presupuesto y especificaciones actualizados, y la lista de láminas por revisar.','/caso-entrega','Actualizar documentos'],
  ['Láminas de otros equipos','Código y revisión de cada PDF y DXF contrastados con tu registro.','/control-entrega','Revisar láminas'],
];
export const TOOL_NOTES={
  '/coordinacion':'Láminas de varias especialidades, una sobre otra.',
  '/emisiones':'Qué láminas cambiaron entre dos entregas.',
  '/productos-ifc':'Lista de productos, medidas y recintos del modelo.',
  '/productos-ifc-revision':'Qué productos cambiaron entre dos modelos.',
  '/revision-proyecto':'Pendientes de una emisión hecha aquí.',
  '/juego':'Arquitectura, estructura e instalaciones de un solo modelo.',
  '/desde-plano':'Láminas de arquitectura a partir de un DWG o un croquis.',
  '/expediente':'De las normas del lugar a la respuesta del acta.',
  '/produccion':'Plantas por especialidad desde el modelo.',
  '/contrato':'Láminas desde medidas y símbolos ya definidos.',
  '/anclajes':'Un símbolo repetido en los recintos que elijas.',
  '/cad-base':'Símbolos por recinto sobre un DXF existente.',
  '/vineta-cad':'La viñeta de tu oficina, con campos nuevos.',
  '/cad':'Etiquetas corregidas en varios DXF.',
  '/cuadros':'Cambios del cuadro de recintos llevados a los planos.',
  '/cad-normalizar':'Para archivos DXF que no se dejan abrir.',
  '/cad-anotaciones':'Una capa nueva ubicada según los textos del plano.',
  '/proyecto':'Una entrega anterior, puesta al día.',
  '/reemision':'DXF y PDF corregidos, reunidos y comparados.',
  '/reemitir':'Las mismas reglas aplicadas al modelo nuevo.',
  '/emision':'Láminas nuevas y vigentes en un solo paquete.',
  '/control-entrega':'Código y revisión de láminas recibidas.',
  '/verificacion-campos-pdf':'El valor que quedó impreso en la lámina.',
  '/cierre-cambios':'Un cambio en cuadros, presupuesto y textos.',
  '/verificar-cierre-ifc':'Un cierre contrastado con sus modelos.',
  '/expediente-cambio':'Cada cambio unido a las láminas que toca.',
};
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
        <span className="home-credit">Geometría leída del DXF que Edivetra generó desde tres IFC ficticios. Aquí los muros se ven rellenos.</span>
      </figcaption>
    </figure>

    <section className="home-starts" aria-labelledby="home-starts-title">
      <h2 id="home-starts-title">¿Qué tienes hoy?</h2>
      <ul>{STARTS.map(([have,get,to,action])=><li key={to}><Link to={to}><strong>{have}</strong><span>{get}</span><em>{action}</em></Link></li>)}</ul>
      <p>Para ordenar entregables, fechas y responsables, abre tu <Link to="/proyectos">cartera de proyectos</Link>.</p>
    </section>

    <section className="home-index" aria-labelledby="home-index-title">
      <h2 id="home-index-title">Todas las herramientas</h2>
      <div>{TOOL_GROUPS.map(group=><section key={group.label}><h3>{group.label}</h3>
        <ul>{group.links.map(([name,to])=><li key={to}><Link to={to}>{name}</Link><span>{TOOL_NOTES[to]}</span></li>)}</ul>
      </section>)}</div>
    </section>
    <p className="home-note">Edivetra prepara borradores. El diseño, la revisión y la firma son del equipo profesional.</p>
  </div>;
}
