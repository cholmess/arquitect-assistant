import React, {useEffect, useState} from 'react';
import {AppBar, Box, Button, Collapse, Container, Paper, Stack, Toolbar, Typography} from '@mui/material';
import {Link, useLocation} from 'react-router-dom';
import {plusEnabled} from './plusProjectDraft';
import FolderOpenOutlined from '@mui/icons-material/FolderOpenOutlined';
import KeyboardArrowDown from '@mui/icons-material/KeyboardArrowDown';
import KeyboardArrowUp from '@mui/icons-material/KeyboardArrowUp';

// Tool routes remain individually addressable and share the same document-workflow
// vocabulary. The portfolio is the primary navigation, not another technical utility.
export const TOOL_GROUPS = [
  {label:'Preparar y revisar', links:[
    ['Cabidas','/cabidas'], ['Coordinación','/coordinacion'], ['Emisiones','/emisiones'],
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
  const activeTool=TOOL_GROUPS.flatMap(g=>g.links).find(([,path])=>path===pathname);
  const projects=pathname==='/'||pathname.startsWith('/proyectos');
  const routeButton=(label,to,selected,icon)=>(
    <Button component={Link} to={to} color="inherit" startIcon={icon}
      aria-current={selected?'page':undefined} sx={{fontWeight:selected?700:500,
        bgcolor:selected?'rgba(255,255,255,.16)':'transparent',textTransform:'none',whiteSpace:'nowrap'}}>
      {label}
    </Button>
  );
  return (
    <AppBar elevation={0} position="static" sx={{bgcolor:'#16344c',borderBottom:'1px solid #234861'}}>
      <Container maxWidth="xl">
        <Toolbar disableGutters sx={{minHeight:'68px!important',py:{xs:.5,sm:1.2},gap:{xs:.5,sm:1.5},flexWrap:'wrap'}}>
          <Stack component={Link} to="/proyectos" aria-label="Edivetra · Cartera de proyectos"
            sx={{color:'inherit',textDecoration:'none',mr:'auto',minWidth:0,maxWidth:'100%'}}>
            <Typography component="span" variant="h6" sx={{fontWeight:800,lineHeight:1.1,letterSpacing:'-.02em'}}>Edivetra</Typography>
            <Typography variant="caption" lang="en" sx={{color:'#d1e0e8',lineHeight:1.35}}>The AI production agent for architecture</Typography>
          </Stack>
          <Box component="nav" aria-label="Navegación principal" sx={{display:'flex',gap:{xs:.25,sm:1},flexWrap:'wrap'}}>
            {routeButton('Cartera','/proyectos',projects,<FolderOpenOutlined />)}
            {plusEnabled()&&routeButton('Plus experimental','/plus',pathname==='/plus')}
            {routeButton('Flujo de entrega','/caso-entrega',pathname==='/caso-entrega')}
            <Button color="inherit" id="tools-toggle" onClick={()=>setOpen(v=>!v)} aria-expanded={open} aria-controls="tools-panel"
              endIcon={open?<KeyboardArrowUp/>:<KeyboardArrowDown/>}
              sx={{textTransform:'none',fontWeight:activeTool?700:500,bgcolor:activeTool?'rgba(255,255,255,.16)':'transparent'}}>Herramientas</Button>
          </Box>
        </Toolbar>
        {activeTool && !open && <Typography variant="caption" sx={{display:'block',pb:1.1,color:'#d1e0e8'}}>Herramientas · {activeTool[0]}</Typography>}
        <Collapse in={open} unmountOnExit>
          <Paper id="tools-panel" component="nav" aria-label="Herramientas de trabajo" elevation={0}
            onKeyDown={e=>{if(e.key==='Escape'){setOpen(false);document.getElementById('tools-toggle')?.focus();}}}
            sx={{p:{xs:2,sm:2.5},mb:2,bgcolor:'#f5f8fa',color:'#16344c',borderRadius:2,
              display:'grid',gridTemplateColumns:{xs:'1fr',sm:'repeat(3,minmax(0,1fr))'},gap:2}}>
            {TOOL_GROUPS.map(group=><Box key={group.label}>
              <Typography variant="overline" sx={{fontWeight:800,color:'#426078',letterSpacing:'.06em'}}>{group.label}</Typography>
              <Stack spacing={.5} alignItems="stretch">
                {group.links.map(([label,path])=><Button key={path} component={Link} to={path}
                  aria-current={path===pathname?'page':undefined} onClick={()=>setOpen(false)}
                  sx={{textAlign:'left',justifyContent:'flex-start',textTransform:'none',color:'#16344c',
                    bgcolor:path===pathname?'#dcece6':'transparent',fontWeight:path===pathname?700:500}}>{label}</Button>)}
              </Stack>
            </Box>)}
          </Paper>
        </Collapse>
      </Container>
    </AppBar>
  );
}
