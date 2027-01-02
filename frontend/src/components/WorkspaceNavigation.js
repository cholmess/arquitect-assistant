import React, {useEffect, useState, useSyncExternalStore} from 'react';
import {Box, Button, Collapse, Stack, Typography} from '@mui/material';
import {Link, useLocation} from 'react-router-dom';
import {plusEnabled} from './plusProjectDraft';
import {cabidasEnabled} from './cabidasExperimental';
import {isClient,savedKey,sharedEnabled,watchClient} from './shared/officeClient';
import brand from '../brand.json';
import './StudioNavigation.css';
import KeyboardArrowDown from '@mui/icons-material/KeyboardArrowDown';
import KeyboardArrowUp from '@mui/icons-material/KeyboardArrowUp';

// Every tool keeps its own address. The menu shows the work itself; the rest is one step away.
export const TOOL_GROUPS = [
  {id:'ordenar',label:'Ordenar documentos', links:[['Cartera documental','/proyectos'],['Flujo de entrega','/caso-entrega']]},
  {id:'revisar',label:'Preparar y revisar', links:[
    ['Coordinación','/coordinacion'], ['Emisiones','/emisiones'],
    ['Productos IFC','/productos-ifc'], ['Revisión IFC','/productos-ifc-revision'],
    ['Revisión de proyecto','/revision-proyecto'],
  ]},
  {id:'producir',label:'Producir y actualizar', links:[
    ['Proyecto desde el terreno','/desde-terreno'], ['Planos desde un IFC','/juego'], ['Planos desde un DWG o croquis','/desde-plano'], ['Expediente municipal','/expediente'], ['Producción IFC','/produccion'], ['Producción por contrato','/contrato'],
    ['Anclajes','/anclajes'], ['Producción CAD','/cad-base'], ['Viñeta de oficina','/vineta-cad'],
    ['CAD','/cad'], ['Cuadros','/cuadros'], ['Normalizar DXF','/cad-normalizar'],
    ['Anotaciones DXF','/cad-anotaciones'],
  ]},
  {id:'emitir',label:'Emitir y cerrar', links:[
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
  const groups=TOOL_GROUPS.map(g=>g.id==='revisar'&&cabidasEnabled()?{...g,links:[['Cabidas experimental','/cabidas'],...g.links]}:
    // With an office there is one list of projects, and it is there.
    g.id==='ordenar'&&shared&&savedKey()?{...g,links:g.links.filter(([,path])=>path!=='/proyectos')}:g);
  const plans=['/juego','/desde-plano','/desde-terreno'].includes(pathname);
  const activeTool=!plans&&pathname!=='/expediente'&&(shared||pathname!=='/proyectos')&&groups.flatMap(g=>g.links).find(([,path])=>path===pathname);
  const projects=pathname.startsWith('/proyectos');
  const client=useSyncExternalStore(watchClient,isClient);
  const routeButton=(label,to,selected)=>(
    <Button component={Link} to={to} className="studio-nav-link" aria-current={selected?'page':undefined}>{label}</Button>
  );
  return (
    <Box component="aside" className="studio-nav">
      <Link to="/" aria-label={`${brand.name} · Inicio`} className="studio-wordmark">
        <span className="studio-mark" aria-hidden="true"><svg viewBox="0 0 32 32" dangerouslySetInnerHTML={{__html:brand.mark}}/></span>
        <span className="studio-brand-name">{brand.name}</span>
      </Link>
      {client?<nav aria-label="Navegación principal" className="studio-navigation-main">{routeButton('Tus proyectos','/oficina',pathname.startsWith('/oficina'))}</nav>:<nav aria-label="Navegación principal" className="studio-navigation-main">
        {routeButton('Inicio','/',pathname==='/')}
        {shared?routeButton('Oficina','/oficina',pathname.startsWith('/oficina')||projects&&!!savedKey()):routeButton('Cartera','/proyectos',projects)}
        {routeButton('Planos','/juego',plans)}
        {routeButton('Expediente','/expediente',pathname==='/expediente')}
        {plusEnabled()&&routeButton('Plus experimental','/plus',pathname==='/plus')}
        <Button id="tools-toggle" className="studio-nav-link studio-tools-toggle" onClick={()=>setOpen(v=>!v)} aria-expanded={open} aria-controls="tools-panel" aria-current={activeTool?'true':undefined}
          endIcon={open?<KeyboardArrowUp/>:<KeyboardArrowDown/>}>
          Herramientas
        </Button>
      </nav>}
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
          <Button component={Link} to="/herramientas" onClick={()=>setOpen(false)} className="studio-tool-link studio-tools-all">Para qué sirve cada una</Button>
        </Box>
      </Collapse>
    </Box>
  );
}
