import React from 'react';
import {Link} from 'react-router-dom';
import {Typography} from '@mui/material';
import {TOOL_GROUPS} from '../WorkspaceNavigation';
import './ToolsIndex.css';

export const TOOL_NOTES={
  '/proyectos':'Entregables, responsables y fechas, guardados en este navegador.',
  '/caso-entrega':'Un cambio ya decidido, llevado a cuadros, presupuesto y láminas.',
  '/coordinacion':'Láminas de varias especialidades, una sobre otra.',
  '/emisiones':'Qué láminas cambiaron entre dos entregas.',
  '/productos-ifc':'Lista de productos, medidas y recintos del modelo.',
  '/productos-ifc-revision':'Qué productos cambiaron entre dos modelos.',
  '/revision-proyecto':'Pendientes de una emisión hecha aquí.',
  '/juego':'Arquitectura, estructura e instalaciones de un solo modelo.',
  '/desde-terreno':'Qué cabe en un terreno, con alternativas medidas, y las láminas de la que elijas.',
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

export default function ToolsIndex(){
  return <div className="tools-index">
    <header className="tool-head"><Typography component="h1" variant="h4">Herramientas</Typography>
      <Typography color="text.secondary">Cada una resuelve una tarea puntual con tus archivos. Para un proyecto completo, parte por Planos o Expediente.</Typography></header>
    {TOOL_GROUPS.map(group=><section key={group.label} aria-labelledby={`tools-${group.id}`}>
      <h2 id={`tools-${group.id}`}>{group.label}</h2>
      <ul>{group.links.map(([name,to])=><li key={to}><Link to={to}>{name}</Link><span>{TOOL_NOTES[to]}</span></li>)}</ul>
    </section>)}
  </div>;
}
