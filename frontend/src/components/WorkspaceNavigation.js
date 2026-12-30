import React, {useEffect, useState} from 'react';
import {Box, Button, Collapse, Stack, Typography} from '@mui/material';
import {Link, useLocation} from 'react-router-dom';
import {plusEnabled} from './plusProjectDraft';
import {cabidasEnabled} from './cabidasExperimental';
import './StudioNavigation.css';
import KeyboardArrowDown from '@mui/icons-material/KeyboardArrowDown';
import KeyboardArrowUp from '@mui/icons-material/KeyboardArrowUp';

// Tool routes remain individually addressable and share the same document-workflow
// vocabulary. The portfolio is the primary navigation, not another technical utility.
export const TOOL_GROUPS = [
  {label:'Preparar y revisar', links:[
    ['Coordinación','/coordinacion'], ['Emisiones','/emisiones'],
    ['Productos IFC','/productos-ifc'], ['Revisión IFC','/productos-ifc-revision'],
    ['Revisión de proyecto','/revision-proyecto'],
  ]},
  {label:'Producir y actualizar', links:[
    ['Producción IFC','/produccion'], ['Producción por contrato','/contrato'],
    ['Anclajes','/anclajes'], ['Producción CAD','/cad-base'], ['Viñeta de oficina','/vineta-cad'],
    ['CAD','/cad'], ['Cuadros','/cuadros'], ['Normalizar DXF','/cad-normalizar'],
    ['Anotaciones DXF','/cad-anotaciones'],
  ]},
  {label:'Emitir y cerrar', links:[
    ['Proyecto','/proyecto'], ['Reemisión','/reemision'], ['Reemisión anclada','/reemitir'],
    ['Emisión completa','/emision'], ['Control de entrega','/control-entrega'], ['Verificar campos PDF','/verificacion-campos-pdf'],
    ['Cierre de cambios','/cierre-cambios'], ['Reverificar origen IFC','/verificar-cierre-ifc'], ['Expediente de cambio','/expediente-cambio'],
  ]},
];

export default function WorkspaceNavigation() {
  const {pathname}=useLocation();
  const [open,setOpen]=useState(false);
  useEffect(()=>{setOpen(false);},[pathname]);
  const groups=cabidasEnabled() ? TOOL_GROUPS.map((g,i)=>i===0?{...g,links:[['Cabidas experimental','/cabidas'],...g.links]}:g) : TOOL_GROUPS;
  const activeTool=groups.flatMap(g=>g.links).find(([,path])=>path===pathname);
  const projects=pathname==='/'||pathname.startsWith('/proyectos');
  const routeButton=(label,to,selected,index)=>(
    <Button component={Link} to={to} className="studio-nav-link" aria-current={selected?'page':undefined}>
      <span className="studio-nav-index" aria-hidden="true">{index}</span><span>{label}</span>
    </Button>
  );
  return (
    <Box component="aside" className="studio-nav">
      <Stack component={Link} to="/proyectos" aria-label="Edivetra · Cartera de proyectos" className="studio-wordmark">
        <span className="studio-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M4 4h24v24H4zM4 16h24M16 4v24" stroke="currentColor" strokeWidth="1.5"/><path d="M16 16h12v12H16z" fill="currentColor"/></svg></span>
        <Typography component="span" className="studio-brand-name">Edivetra</Typography>
        <Typography component="span" lang="en" className="studio-brand-tagline">The AI production agent for architecture</Typography>
      </Stack>
      <nav aria-label="Navegación principal" className="studio-navigation-main">
        <span className="studio-navigation-label" aria-hidden="true">ESTUDIO / 01</span>
        {routeButton('Cartera','/proyectos',projects,'01')}
        {routeButton('Flujo de entrega','/caso-entrega',pathname==='/caso-entrega','02')}
        {plusEnabled()&&routeButton('Plus experimental','/plus',pathname==='/plus','03')}
        <Button id="tools-toggle" className="studio-nav-link studio-tools-toggle" onClick={()=>setOpen(v=>!v)} aria-expanded={open} aria-controls="tools-panel" aria-current={activeTool?'true':undefined}
          endIcon={open?<KeyboardArrowUp/>:<KeyboardArrowDown/>}>
          <span className="studio-nav-index" aria-hidden="true">+</span><span>Herramientas</span>
        </Button>
      </nav>
      {activeTool && !open && <Typography variant="caption" className="studio-active-tool">Herramientas · {activeTool[0]}</Typography>}
      <Collapse in={open} unmountOnExit>
        <Box id="tools-panel" component="nav" aria-label="Herramientas de trabajo" className="studio-tools-panel"
          onKeyDown={e=>{if(e.key==='Escape'){setOpen(false);document.getElementById('tools-toggle')?.focus();}}}>
          {groups.map(group=><Box key={group.label} className="studio-tool-group">
            <Typography component="h2" variant="overline">{group.label}</Typography>
            <Stack spacing={0} alignItems="stretch">
              {group.links.map(([label,path])=><Button key={path} component={Link} to={path}
                aria-current={path===pathname?'page':undefined} onClick={()=>setOpen(false)} className="studio-tool-link">{label}</Button>)}
            </Stack>
          </Box>)}
        </Box>
      </Collapse>
      <footer className="studio-navigation-footer"><span className="studio-nav-status-dot" aria-hidden="true"/> <span>Espacio local</span><span className="studio-nav-edition" aria-hidden="true">ED / 01</span></footer>
    </Box>
  );
}
