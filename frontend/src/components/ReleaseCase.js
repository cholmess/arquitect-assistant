import React,{useEffect,useRef,useState} from 'react';
import {ReleaseSessionBanner,useReleaseSession} from './ReleaseSession';
import {Accordion,AccordionDetails,AccordionSummary,Alert,Box,Button,Chip,Divider,FormControl,FormControlLabel,LinearProgress,Paper,Radio,RadioGroup,Stack,Typography,Checkbox} from '@mui/material';
import {Link} from 'react-router-dom';
import NativePartialOperatorGuide from './NativePartialOperatorGuide';

// Handoffs are explicit transient session choices or manual downloads/uploads.
// Preparation marks never approve or submit a step.
const TOOLS={
  ifc:{title:'Evidencia IFC (opcional)',description:'Consulta dimensiones, tipos, relaciones y posiciones explícitas de productos o diferencias entre versiones. Sólo inventario/comparación, no produce planos editables.',
    input:'Un IFC STEP, o dos versiones IFC con GUID comparables.',output:'Registro de productos o historial de diferencias ZIP con evidencia JSON y CSV.',
    boundary:'No determina qué cambio adoptar, no sustituye revisión geométrica y no vincula automáticamente la evidencia IFC al contrato de cambio.',
    actions:[['Inventario IFC','/productos-ifc'],['Comparar revisiones IFC','/productos-ifc-revision']]},
  closure:{title:'Cierre de cambios literales',description:'Un cambio concreto, valor anterior y nuevo, dependencias declaradas de registros o atributos existentes.',
    input:'Contrato autorizado por el responsable competente, CSV/XLSX/DOCX o ATTRIB DXF literal visible admitido, mapeos explícitos de ID, valor y unidad por rol.',output:'cierre-documental.zip: recibo y copias verificadas de los documentos declarados.',
    boundary:'Relee valores escalares y atributos DXF explícitos (sin modificar geometría, modelos ni PDF); no infiere texto libre, no aprueba ingeniería ni emite cierre parcial cuando hay bloqueos.',
    actions:[['Abrir cierre de cambios','/cierre-cambios']],check:'Tengo el ZIP de cierre documental'},
  gate:{title:'Control de entrega externa',description:'Comprueba que código y revisión de las láminas PDF/DXF coincidan con el registro autorizado.',
    input:'Registro de láminas actual, vínculos de páginas/layouts, PDF y DXF, campos de viñeta explícitos.',output:'control-documental.json: reporte íntegro de metadatos, incluidos pendientes.',
    boundary:'Una coincidencia de metadatos no demuestra que el plano muestre el cambio ni que PDF y CAD sean geométricamente equivalentes.',
    actions:[['Abrir control de entrega','/control-entrega']],check:'Tengo el reporte JSON del control'},
  ledger:{title:'Expediente exacto del cambio',description:'Relaciona los valores literales emitidos con las láminas cuyo contenido debe revisarse.',
    input:'ZIP de cierre, JSON de control, mismo registro actual y CSV que declara cambio, campo, lámina y revisión.',output:'expediente-cambio.json con hashes y revision-planos.csv con lista de decisiones.',
    boundary:'Relee las copias documentales admitidas y comprueba consistencia del recibo de metadatos; no revisa de nuevo el PDF/DXF ni el contenido real de los planos.',
    actions:[['Abrir expediente','/expediente-cambio']],check:'Tengo el expediente y la lista de revisión'},
  human:{title:'Revisión humana de contenido',description:'El profesional comprueba el cambio en cada plano real e identifica la evidencia exacta de la decisión.',
    input:'ZIP exacto de revisión archivado, los planos/revisiones originales que consulta el profesional y sus referencias de evidencia.',output:'En Expediente, registra las declaraciones humanas por lámina: responsable, fecha, decisión y referencia concreta; descarga las declaraciones y su recibo exacto.',
    boundary:'La revisión real sigue siendo humana. El recibo representa declaraciones, no verifica las notas ni relee los planos originales; no autentica al responsable, aprueba, emite ni cambia automáticamente el estado del proyecto.',
    actions:[['Abrir expediente y declaraciones de revisión','/expediente-cambio']]},
  internal:{title:'QA de emisión interna',description:'Prioriza omisiones, bloqueos de anclajes, procedencia y láminas afectadas en un proyecto producido por la aplicación.',
    input:'ZIP de emisión interna compilada/anclada/ensamblada. No es el expediente de cambio externo.',output:'Cola de evidencias y checklist de revisión, con decisiones humanas y pendientes explícitos.',
    boundary:'No valida una emisión contractual, norma ni aprobación profesional. No acepta la lista del expediente externo como emisión interna.',
    actions:[['Abrir QA de proyecto','/revision-proyecto'],['Preparar proyecto','/proyecto']]},
};
const MODES=[
  {id:'full',name:'Cambio y expediente de revisión',description:'De evidencia opcional a expediente y revisión humana pendiente.',steps:['ifc','closure','gate','ledger','human'],required:['closure','gate','ledger']},
  {id:'ifc',name:'Solo evidencia IFC',description:'Inventario o diferencias entre versiones; no genera planos.',steps:['ifc'],required:[]},
  {id:'native',name:'Borrador IFC parcial editable',description:'Genera DXF/PDF de ocurrencias seleccionadas en el operador local dedicado.',steps:['native'],required:[]},
  {id:'closure',name:'Solo cambios literales',description:'Actualizar CSV/XLSX/DOCX y atributos DXF existentes; no geometría.',steps:['closure'],required:['closure']},
  {id:'gate',name:'Solo control de entrega',description:'Validar códigos y revisiones PDF/DXF.',steps:['gate'],required:['gate']},
  {id:'ledger',name:'Ya tengo ambos recibos',description:'Unir evidencias y preparar revisión de planos.',steps:['ledger','human'],required:['ledger']},
  {id:'internal',name:'QA de emisión interna',description:'Revisar una emisión propia del proyecto.',steps:['internal'],required:[]},
];
const DEMO_BASE='/examples/retail-mep-pilot/';
const SCRATCH_ZIP='/examples/office-from-scratch/lumen-prueba-oficina.zip';
const ASSET_GROUPS=[
  {name:'1. Cierre de cambios',files:['closure-config.json','local017-equipos.xlsx','local017-boq.csv','local017-eett.docx'],
    instruction:'Abre “Importar contrato y mapeos JSON” en Cierre de cambios, pega closure-config.json, importa, carga las tres fuentes en los roles correspondientes y reconfirma el contrato únicamente para el ejemplo. Verifica dependencias, revisa y confirma cada propuesta; guarda cierre-documental.zip.'},
  {name:'2. Control de entrega',files:['sheet-register.csv','sheet-bindings.csv','local-017-planos.pdf','local-017-planos.dxf','gate-config.json'],
    instruction:'Carga el registro, los vínculos y ambos archivos; introduce las cajas y etiquetas de gate-config.json en los campos de la viñeta. Verifica y guarda control-documental.json.'},
  {name:'3. Expediente y revisión',files:['change-sheet-mapping.csv'],
    instruction:'Carga los dos recibos que acabas de generar, el mismo sheet-register.csv y el mapeo. Descarga el expediente y su lista; vuelve al plano físico a comprobar la llamada de modelo.'},
];
function StageCard({id,index,marked,onMark,full,sessionLinked=null}){
  const stage=TOOLS[id], isHuman=id==='human';
  return <Paper component="section" aria-label={stage.title} variant="outlined" sx={{p:{xs:2,sm:2.5},borderColor:isHuman?'warning.main':'divider'}}>
    <Stack spacing={1.5}>
      <Stack direction="row" alignItems="flex-start" spacing={1.5}>
        <Box aria-hidden="true" sx={{minWidth:34,height:34,borderRadius:1.5,bgcolor:isHuman?'#fff0d7':'#e9f0f7',color:isHuman?'#8a5100':'#173b60',display:'grid',placeItems:'center',fontWeight:700}}>{index+1}</Box>
        <Box sx={{flex:1}}>
          <Typography component="h3" variant="h6">{id==='ifc'&&!full?'Evidencia IFC':stage.title}</Typography>
          <Typography color="text.secondary" variant="body2">{stage.description}</Typography>
        </Box>
      </Stack>
      <Box sx={{display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',sm:'minmax(0,1fr) minmax(0,1fr)'},gap:1.5}}>
        <Box sx={{p:1.5,bgcolor:'#f6f8fb',borderRadius:1}}><Typography variant="overline" color="text.secondary">Necesitas</Typography><Typography variant="body2">{stage.input}</Typography></Box>
        <Box sx={{p:1.5,bgcolor:'#f0f6fb',borderRadius:1}}><Typography variant="overline" color="text.secondary">Resultado que guardas</Typography><Typography variant="body2">{stage.output}</Typography></Box>
      </Box>
      <Typography color="text.secondary" variant="body2"><strong>Alcance:</strong> {stage.boundary}</Typography>
      <Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} spacing={1}>
        {stage.actions.map(([label,path],i)=><Button key={path} component={Link} to={path} variant={i===0&&!isHuman?'contained':'outlined'} sx={{alignSelf:{sm:'flex-start'}}}>{label}</Button>)}
      </Stack>
      {stage.check&&sessionLinked!==null&&<Chip size="small" color={sessionLinked?'info':'default'} label={sessionLinked?'Archivo exacto conservado · no aprobación':'Aún no conservado en sesión'} sx={{alignSelf:'flex-start'}}/>}
      {stage.check&&sessionLinked===null&&<Box sx={{display:'flex',alignItems:'center',flexWrap:'wrap',gap:1,borderTop:'1px solid',borderColor:'divider',pt:.5}}>
        <FormControlLabel control={<Checkbox checked={marked} onChange={e=>onMark(id,e.target.checked)}/>} label={stage.check}/>
        <Chip size="small" color={marked?'info':'default'} label={marked?'Preparado · declarado':'Por preparar'}/>
      </Box>}
      {isHuman&&<Chip color="warning" label="Contenido: revisión humana pendiente" sx={{alignSelf:'flex-start',maxWidth:'100%'}}/>}
    </Stack>
  </Paper>;
}
export default function ReleaseCase(){
  const release=useReleaseSession();const [demoBusy,setDemoBusy]=useState(false),[demoError,setDemoError]=useState('');
  const demoVersion=useRef(0),nextActionRef=useRef(null),focusAfterDemo=useRef(false);
  async function startDemo(){const v=++demoVersion.current;focusAfterDemo.current=true;setDemoBusy(true);setDemoError('');setMarked({});try{await release.startDemo();}catch(e){if(v===demoVersion.current)setDemoError(e.message);}finally{if(v===demoVersion.current)setDemoBusy(false);}}
  const [mode,setMode]=useState('full'),[marked,setMarked]=useState({});
  useEffect(()=>{setMarked({});},[release?.state.session?.id]);
  const selected=MODES.find(x=>x.id===mode)||MODES[0];
  const n=selected.required.filter(id=>marked[id]).length,total=selected.required.length;
  const next=selected.required.find(id=>!marked[id]);
  const mark=(id,value)=>setMarked(previous=>({...previous,[id]:value}));
  const current=release?.current(),activeSession=current?.session,e=current?.entries||{};
  useEffect(()=>{if(focusAfterDemo.current&&activeSession?.kind==='demo'&&current?.demoInputs){focusAfterDemo.current=false;nextActionRef.current?.focus();}},[activeSession?.id,current?.demoInputs]);
  const linked={closure:!!e.closure,gate:!!(e.gate&&e.register),ledger:!!e.ledger};
  const attachments=activeSession?.kind==='project'?release.ledgerAttachments():[];
  const currentAttachments=attachments.filter(x=>x.current);
  const fullNextSession= !linked.closure?['Conservar cierre','/cierre-cambios']:!linked.gate?['Conservar control y registro','/control-entrega']:!e.mapping?['Declarar y conservar mapeo','/expediente-cambio']:!linked.ledger?['Preparar y conservar expediente','/expediente-cambio']:
    activeSession?.kind==='project'&&!currentAttachments.length?['Elegir requisito y adjuntar expediente','/proyectos']:
    activeSession?.kind==='project'?['Revisar requisitos del proyecto','/proyectos']:['Revisar contenido de planos','/verificacion-campos-pdf'];

  const needsDemoInputs=activeSession?.kind==='demo'&&!current?.demoInputs;
  const nativeMode=mode==='native';
  const firstDemo=release&&!nativeMode&&(!activeSession||needsDemoInputs);
  const fullNextLabel= !linked.closure?'1 · Actualiza los registros':!linked.gate?'2 · Comprueba títulos de láminas':!e.mapping||!linked.ledger?'3 · Vincula cambios con láminas':activeSession?.kind==='project'?'4 · Registra y revisa evidencia':'4 · Revisa el contenido real de los planos';
  const scopeNext={
    full:[...fullNextSession,fullNextLabel],
    closure:[linked.closure?'Abrir cierre de cambios':'Conservar cierre','/cierre-cambios',linked.closure?'Cierre conservado · revisión profesional pendiente':'Actualiza los registros'],
    gate:[linked.gate?'Abrir control de entrega':'Conservar control y registro','/control-entrega',linked.gate?'Control y registro conservados · contenido pendiente':'Comprueba títulos de láminas'],
    ledger:[linked.ledger?'Abrir expediente y revisión':'Abrir expediente','/expediente-cambio',linked.ledger?'Expediente conservado · revisión humana pendiente':'Vincula los recibos del cambio'],
    ifc:['Inventario IFC','/productos-ifc','Consulta inventario o comparaciones IFC'],
    internal:['Abrir QA de proyecto','/revision-proyecto','Revisa la emisión interna'],
  }[mode]||[...fullNextSession,fullNextLabel];
  const selectedLinked=selected.required.filter(id=>linked[id]).length;
  const showLedgerContext=mode==='full'||mode==='ledger';
  return <Stack spacing={{xs:1.5,sm:2}}>
    <Paper id="inicio-flujo" sx={{p:{xs:2,sm:3},bgcolor:'#102b47',color:'white',borderRadius:3}}>
      <Typography variant="overline" sx={{letterSpacing:1.2,color:'#c7d8e9'}}>Flujo de trabajo · control documental</Typography>
      <Typography component="h1" variant="h4" gutterBottom sx={{maxWidth:760,fontSize:{xs:'1.45rem',sm:'2.125rem'},lineHeight:1.2}}>{nativeMode?'De un IFC a un borrador parcial revisable':'De una decisión declarada a un expediente revisable'}</Typography>
      <Typography sx={{color:'#c7d8e9',maxWidth:780}}>{nativeMode?'Selecciona ocurrencias explícitas, revisa el plan y conserva un borrador parcial DXF/PDF.':'Actualiza registros y verifica la entrega con evidencia.'}</Typography>
      {activeSession&&!needsDemoInputs&&!nativeMode&&<Box sx={{mt:2}} aria-live="polite">
        <Typography sx={{color:'#c7d8e9'}} variant="caption">Sesión: {activeSession.name} · {mode==='full'?'siguiente paso':'alcance elegido'}</Typography>
        <Typography fontWeight={700}>{scopeNext[2]}</Typography>
      </Box>}
      {!activeSession&&release&&<Typography variant="caption" display="block" sx={{color:'#c7d8e9',mt:.5}}>Sin sesión de entrega. Archivos en memoria, sólo por elección explícita.</Typography>}
      {firstDemo&&<Typography sx={{color:'#c7d8e9',mt:1}} variant="body2">Ejemplo con archivos ficticios, sin datos propios ni proyecto.</Typography>}
      <Stack direction={{xs:'column',sm:'row'}} spacing={.75} sx={{mt:1.5}}>
        {firstDemo&&<Button variant="contained" disabled={demoBusy} onClick={startDemo} sx={{bgcolor:'#e4effb',color:'#15395c','&:hover':{bgcolor:'#c8e1f5'}}}>{demoBusy?'Preparando ejemplo…':needsDemoInputs?'Reintentar cargar ejemplo':'Iniciar ejemplo con archivos en memoria'}</Button>}
        {activeSession&&!needsDemoInputs&&!nativeMode&&<Button ref={nextActionRef} component={Link} to={scopeNext[1]} variant="contained" sx={{bgcolor:'#e4effb',color:'#15395c','&:hover':{bgcolor:'#c8e1f5'}}}>{scopeNext[0]}</Button>}
        {nativeMode&&<Button component="a" href="#operador-ifc-parcial" variant="contained" sx={{bgcolor:'#e4effb',color:'#15395c','&:hover':{bgcolor:'#c8e1f5'}}}>Ver operador IFC parcial</Button>}
        {!activeSession&&<Button component={Link} to="/proyectos" variant="outlined" color="inherit">Trabajar con mi proyecto</Button>}
      </Stack>
      <Stack direction="row" useFlexGap flexWrap="wrap" spacing={.5} sx={{mt:.75}}><Button component="a" href="#elegir-flujo" size="small" variant="text" color="inherit">{activeSession&&mode==='full'?'Ver todos los pasos':'Elegir flujo'}</Button>{!nativeMode&&<Button component="a" href="#demo-sintetica" size="small" variant="text" color="inherit">Ver ejemplo completo</Button>}</Stack>
      {!activeSession&&!nativeMode&&<Box sx={{mt:.5}}><Typography variant="caption" display="block" sx={{color:'#c7d8e9'}}>Prueba sin configuración: ocho archivos ficticios, sin iniciar sesión ni rellenar campos.</Typography><Button component="a" href={SCRATCH_ZIP} download color="inherit" variant="text" size="small" sx={{px:0,textAlign:'left',textTransform:'none'}}>Descargar prueba de oficina desde cero (ZIP)</Button></Box>}
      {firstDemo&&demoBusy&&<LinearProgress sx={{mt:1}}/>}
      {demoError&&<Alert severity="error" sx={{mt:1}}>{demoError}</Alert>}
      {activeSession?.kind==='demo'&&current?.demoInputs&&!nativeMode&&<Typography variant="body2" sx={{mt:1,color:'#c7d8e9'}}>10 archivos sintéticos verificados por SHA-256. Abre el siguiente paso, elige cargar sus fuentes y confirma explícitamente cada acción.</Typography>}
    </Paper>
    {activeSession&&<ReleaseSessionBanner/>}
    {nativeMode&&activeSession&&<Alert severity="info">El operador IFC parcial es independiente de esta sesión de cierre documental; no consume ni conserva sus tres recibos.</Alert>}
    <Alert severity="warning">{nativeMode?"Sólo originales autorizados y ocurrencias explícitas. La producción parcial no demuestra integridad de una planta ni sustituye la revisión humana.":"Sólo cambios autorizados. Metadatos no prueban contenido: revisión humana pendiente. No es aprobación profesional."}</Alert>
    <Paper component="section" id="elegir-flujo" variant="outlined" sx={{p:{xs:2,sm:2.5},scrollMarginTop:12}}>
      <Typography component="h2" variant="h6">¿Qué necesitas hacer hoy?</Typography>
      <Typography color="text.secondary" variant="body2" sx={{mb:1.5}}>Selecciona solo el alcance que corresponde a tu trabajo.</Typography>
      <FormControl fullWidth>
        <RadioGroup aria-label="Flujo de trabajo" name="release-case-mode" value={mode} onChange={e=>setMode(e.target.value)}
          sx={{display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',sm:'repeat(2,minmax(0,1fr))',md:'repeat(3,minmax(0,1fr))'},gap:1}}>
          {MODES.map(m=><Paper key={m.id} variant="outlined" sx={{borderColor:m.id===mode?'primary.main':'divider',bgcolor:m.id===mode?'#f0f6fb':'background.paper'}}>
            <FormControlLabel value={m.id} control={<Radio />} sx={{m:0,p:.8,alignItems:'flex-start',width:'100%'}}
              label={<Box sx={{py:.9,pr:1}}><Typography fontWeight={600}>{m.name}</Typography><Typography variant="body2" color="text.secondary">{m.description}</Typography></Box>}/>
          </Paper>)}
        </RadioGroup>
      </FormControl>
    </Paper>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.2}>
      <Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} justifyContent="space-between" spacing={1}>
        <Typography component="h2" variant="h6">{selected.name}</Typography>
        {!activeSession&&total>0&&<Button size="small" disabled={!Object.values(marked).some(Boolean)} onClick={()=>setMarked({})}>Limpiar marcas de preparación</Button>}
      </Stack>
      {nativeMode?<Typography variant="body2" color="text.secondary">Primera producción parcial separada. Revisa las instrucciones del operador, no se genera ni se conserva automáticamente ningún archivo.</Typography>:activeSession&&total>0?<><Typography fontWeight={700}>{selectedLinked} de {total} recibos exactos conservados {mode==='full'?'en esta sesión':'del alcance elegido'}</Typography>
        <LinearProgress variant="determinate" value={100*selectedLinked/total} aria-label={mode==='full'?'Recibos exactos conservados':'Recibos exactos del alcance elegido'}/>
        <Stack direction="row" spacing={.5} useFlexGap flexWrap="wrap">
          {selected.required.includes('closure')&&<Chip label={linked.closure?'Cierre conservado':'Cierre pendiente'} color={linked.closure?'info':'default'}/>}
          {selected.required.includes('gate')&&<Chip label={linked.gate?'Control y registro conservados':'Control y registro pendientes'} color={linked.gate?'info':'default'}/>}
          {showLedgerContext&&<Chip label={e.mapping?'Mapeo conservado':'Mapeo pendiente'} color={e.mapping?'info':'default'}/>}
          {selected.required.includes('ledger')&&<Chip label={linked.ledger?'Expediente conservado':'Expediente pendiente'} color={linked.ledger?'info':'default'}/>}
        </Stack>
        {showLedgerContext&&activeSession.kind==='project'&&linked.ledger&&<Alert severity={currentAttachments.length?'info':'warning'}>{currentAttachments.length?'Metadatos de evidencia recibida registrados en '+currentAttachments.length+' requisito(s) de revisión vigente.':'Aún no se adjuntó este recibo a un requisito vigente.'}{attachments.length>currentAttachments.length?' Existen también vínculos de revisión anterior o inactivos.':''} No significa revisión ni aprobación.</Alert>}
        {showLedgerContext&&activeSession.kind==='demo'&&linked.ledger&&<Alert severity="info">Expediente sintético conservado. No se asocia a un proyecto real desde esta sesión.</Alert>}

        <Typography variant="caption" color="text.secondary">Disponibilidad exacta de archivos, no estados aprobados. El control puede contener pendientes; los planos mantienen revisión humana.</Typography>
      </>:total>0?<><Typography variant="body2" fontWeight={600}>{n} de {total} entregables marcados como preparados (declaración personal)</Typography>
        <LinearProgress variant="determinate" value={100*n/total} aria-label="Preparación declarada de archivos"/>
        <Typography variant="body2" color="text.secondary">{next?'Siguiente archivo por preparar: '+TOOLS[next].title+'.':'Los archivos están marcados como preparados. Verifica sus estados en las herramientas; la revisión profesional sigue pendiente.'}</Typography>
        <Typography variant="caption" color="text.secondary">Las marcas existen solo mientras esta vista está abierta; no validan archivos, no se guardan en el navegador y no significan aprobación.</Typography>
      </>:<Typography variant="body2" color="text.secondary">Abre la herramienta correspondiente y lee su resultado; aquí no se comprueba ningún archivo ni se da por finalizada la revisión.</Typography>}
    </Stack></Paper>
    {selected.steps.map((id,index)=>id==='native'?<NativePartialOperatorGuide key={id} project={activeSession?.kind==='project'?{name:activeSession.name}:null} showReturnLink/>:<StageCard key={id} id={id} index={index} marked={!!marked[id]} onMark={mark} full={mode==='full'} sessionLinked={activeSession?!!linked[id]:null}/>)}
    {!nativeMode&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
      <Typography variant="subtitle1" fontWeight={700}>¿El cambio proviene de un IFC?</Typography>
      <Typography variant="body2" color="text.secondary">Si conservaste el borrador IFC, vuelve a cargar ambas fuentes y el ZIP de cierre para reproducir sus hechos y comprobar las copias emitidas, incluidos atributos DXF declarados. No sustituye la revisión profesional.</Typography>
      <Button component={Link} to="/verificar-cierre-ifc" variant="outlined" sx={{alignSelf:'flex-start'}}>Reverificar origen IFC y copias</Button>
      <Typography variant="subtitle1" fontWeight={700}>¿Reemitiste las láminas PDF?</Typography>
      <Typography variant="body2" color="text.secondary">Vincula un campo de cambio a una caja explícita de una página y contrasta texto nativo con la versión aprobada. Si la evidencia gráfica es ambigua u oculta, queda revisión humana. No se valida el resto del plano.</Typography>
      <Button component={Link} to="/verificacion-campos-pdf" variant="outlined" sx={{alignSelf:'flex-start'}}>Contrastar campos de PDF</Button>
    </Stack></Paper>}
    {!nativeMode&&<Paper component="section" id="demo-sintetica" variant="outlined" sx={{p:{xs:2,sm:2.5},scrollMarginTop:12}}>
      <Stack spacing={1.5}>
        <Stack direction="row" alignItems="center" spacing={1} flexWrap="wrap"><Typography component="h2" variant="h6">Ejemplo completo · local comercial</Typography><Chip size="small" label="Sintético · no producción" color="warning"/></Stack>
        <Typography variant="body2">Un cambio de modelo de equipo sanitario exige actualizar un cuadro XLSX, un presupuesto CSV y una especificación DOCX. La revisión de título del PDF/DXF coincide, pero la llamada del producto en una lámina conserva el modelo antiguo. Es una demostración de por qué el contenido debe revisarse por separado.</Typography>
        {release&&activeSession?.kind==='project'&&<Button variant="outlined" color="warning" disabled={demoBusy} onClick={startDemo}>Cambiar a sesión del ejemplo (borra sesión anterior)</Button>}
        {firstDemo&&<Button component="a" href="#inicio-flujo">Ir al inicio del ejemplo en memoria</Button>}
        {activeSession&&<Box sx={{border:'1px solid',borderColor:'divider',borderRadius:2,p:1.5}}>
          <Typography fontWeight={600}>Prueba de oficina desde cero · LUMEN 12</Typography>
          <Typography variant="body2" color="text.secondary">Ejercicio alternativo sin configuración ni vínculos preparados. Descargarlo no cambia esta sesión, no implica aprobación ni demuestra ahorro comercial.</Typography>
          <Button component="a" href={SCRATCH_ZIP} download variant="text" sx={{px:0,textAlign:'left',textTransform:'none'}}>Descargar prueba de oficina desde cero (ZIP)</Button>
        </Box>}
        <Accordion disableGutters>
          <AccordionSummary expandIcon={<span aria-hidden="true">⌄</span>}><Typography fontWeight={600}>Abrir archivos e instrucciones del ejemplo</Typography></AccordionSummary>
          <AccordionDetails><Stack spacing={2}>
            <Button component="a" href={DEMO_BASE+'retail-mep-pilot.zip'} download variant="contained" aria-label="Descargar paquete completo del ejemplo">Descargar paquete completo ZIP</Button>
            <Typography variant="body2" color="text.secondary">Descomprime el paquete localmente, o descarga los archivos individuales.</Typography>
            {ASSET_GROUPS.map(group=><Box key={group.name}><Typography fontWeight={700}>{group.name}</Typography>
              <Typography variant="body2" color="text.secondary" sx={{my:1}}>{group.instruction}</Typography>
              <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1}>
                {group.files.map(file=><Button key={file} component="a" href={DEMO_BASE+file} download size="small" variant="outlined" aria-label={'Descargar '+file} sx={{textTransform:'none',overflowWrap:'anywhere',maxWidth:'100%'}}>{file}</Button>)}
              </Stack>
            </Box>)}
            <Divider/>
            <Typography variant="subtitle2">Datos del control de entrega</Typography>
            <Box component="dl" sx={{display:'grid',gridTemplateColumns:{xs:'1fr',sm:'auto minmax(0,1fr)'},gap:1,m:0,py:1}}>
              <Typography component="dt" variant="body2" fontWeight={600}>Caja de código PDF</Typography><Typography component="dd" variant="body2" sx={{m:0,fontFamily:'monospace'}}>[0.68, 0.79, 0.99, 0.90]</Typography>
              <Typography component="dt" variant="body2" fontWeight={600}>Caja de revisión PDF</Typography><Typography component="dd" variant="body2" sx={{m:0,fontFamily:'monospace'}}>[0.68, 0.90, 0.99, 0.99]</Typography>
              <Typography component="dt" variant="body2" fontWeight={600}>Prefijos PDF</Typography><Typography component="dd" variant="body2" sx={{m:0}}>SHEET / REV</Typography>
              <Typography component="dt" variant="body2" fontWeight={600}>Bloque y tags CAD</Typography><Typography component="dd" variant="body2" sx={{m:0}}>TITLE · SHEET · REV</Typography>
            </Box>
            <Alert severity="info">Resultado esperado del ejemplo: cierre tabular verificado, metadatos coincidentes, expediente con revisión humana pendiente. La llamada vieja en el plano no se corrige por cambiar los registros ni por coincidir sus títulos. No es una validación comercial ni profesional.</Alert>
            <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
              <Button component={Link} to="/cierre-cambios" variant="contained">Empezar cierre del ejemplo</Button>
              <Button component={Link} to="/control-entrega" variant="outlined">Ir al control del ejemplo</Button>
              <Button component={Link} to="/expediente-cambio" variant="outlined">Ir al expediente</Button>
            </Stack>
          </Stack></AccordionDetails>
        </Accordion>
      </Stack>
    </Paper>}
  </Stack>;
}
