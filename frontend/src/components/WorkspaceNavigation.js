import React, {useEffect, useState} from 'react';
import {Box, Button, Collapse, Stack, Typography} from '@mui/material';
import {Link, useLocation} from 'react-router-dom';
import {plusEnabled} from './plusProjectDraft';
import {cabidasEnabled} from './cabidasExperimental';
import {sharedEnabled} from './shared/officeClient';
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
    ['Planos desde un IFC','/juego'], ['Planos desde un DWG o croquis','/desde-plano'], ['Expediente municipal','/expediente'], ['Producción IFC','/produccion'], ['Producción por contrato','/contrato'],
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
  const [shared,setShared]=useState(false);
  useEffect(()=>{setOpen(false);},[pathname]);
  // Shared projects appear only where the server keeps them.
  useEffect(()=>{let here=true;sharedEnabled().then(r=>{if(here)setShared(r.enabled);});return()=>{here=false;};},[]);
  const groups=cabidasEnabled() ? TOOL_GROUPS.map((g,i)=>i===0?{...g,links:[['Cabidas experimental','/cabidas'],...g.links]}:g) : TOOL_GROUPS;
  const plans=pathname==='/juego'||pathname==='/desde-plano';
  const activeTool=!plans&&pathname!=='/expediente'&&groups.flatMap(g=>g.links).find(([,path])=>path===pathname);
  const projects=pathname.startsWith('/proyectos');
  const routeButton=(label,to,selected)=>(
    <Button component={Link} to={to} className="studio-nav-link" aria-current={selected?'page':undefined}>{label}</Button>
  );
  return (
    <Box component="aside" className="studio-nav">
      <Stack component={Link} to="/proyectos" aria-label="Edivetra · Cartera de proyectos" className="studio-wordmark">
        <span className="studio-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M3 3h26v26H19M3 3v26h8" stroke="currentColor" strokeWidth="4"/><path d="M19 29V19" stroke="currentColor" strokeWidth="1.5"/></svg></span>
        <Typography component="span" className="studio-brand-name">Edivetra</Typography>
        <Typography component="span" lang="en" className="studio-brand-tagline">The AI production agent for architecture</Typography>
      </Stack>
      <nav aria-label="Navegación principal" className="studio-navigation-main">
        {routeButton('Inicio','/',pathname==='/')}
        {routeButton('Planos','/juego',plans)}
        {shared&&routeButton('Oficina','/oficina',pathname.startsWith('/oficina'))}
        {routeButton('Expediente','/expediente',pathname==='/expediente')}
        {routeButton('Cartera','/proyectos',projects)}
        {routeButton('Flujo de entrega','/caso-entrega',pathname==='/caso-entrega')}
        {plusEnabled()&&routeButton('Plus experimental','/plus',pathname==='/plus')}
        <Button id="tools-toggle" className="studio-nav-link studio-tools-toggle" onClick={()=>setOpen(v=>!v)} aria-expanded={open} aria-controls="tools-panel" aria-current={activeTool?'true':undefined}
          endIcon={open?<KeyboardArrowUp/>:<KeyboardArrowDown/>}>
          Herramientas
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
      <footer className="studio-navigation-footer">Espacio de trabajo local</footer>
    </Box>
  );
}
