import React,{useMemo,useState,useEffect} from 'react';
import {Alert,Box,Button,Chip,Divider,FormControlLabel,Checkbox,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const states={documentary_review_recorded:'Revisión documental anotada',correction_requested:'Corrección solicitada',deferred:'Aplazado',pending:'Pendiente'};
const priorities={corregir:'Bloqueo de origen',revisar:'Revisión requerida',alcance:'Confirmar alcance'};
const categories={geometry_omitted:'Geometría',room_omitted:'Recintos / rótulos',anchor_omitted:'Anclajes omitidos',warning:'Advertencias',blocked:'Colocaciones',schedule_blocked:'Cuadro',unresolved:'Selecciones',revision_conflict:'Revisión de lámina',anchor_change:'Cambios de recintos',baseline_blocked:'Bloqueos históricos',retired:'Retiros',sheet:'Láminas',unused_register:'Registro sin salida'};
const reasonLabels={initial_or_uncompared:'Inicial o sin comparación',new:'Lámina nueva',regenerate:'Regenerar por cambio',keep_prior:'Conservar byte a byte',not_reissued:'No reemitida',outside_or_no_section:'Fuera de alcance o sin sección',coplanar_or_outside_cut:'Coplanar o fuera de corte',unsupported_geometry:'Geometría no soportada',kernel_no_output:'Motor sin salida geométrica',no_representation:'Sin representación',offset_outside_room:'Desplazamiento fuera de recinto',symbol_footprint_outside_room:'Símbolo fuera de recinto',duplicate_symbol_position:'Símbolo repetido en la misma posición',room_not_unique_or_missing:'Recinto no único o ausente',room_cut_not_unique_closed_polygon:'Recinto sin polígono de corte único',missing_symbol_template_or_quantity_mismatch:'Símbolo, plantilla o cantidad incoherente',duplicate_schedule_row:'Fila duplicada',architecture_no_section:'Arquitectura sin sección',empty_or_disjoint_extent_no_overlay:'Sin extensión común',missing_or_ambiguous_identity:'Identidad ausente o ambigua',missing_or_unresolved:'Identidad ausente o sin resolver',new_unselected:'Recinto nuevo sin seleccionar',changed:'Recinto cambiado',ambiguous:'Identidad ambigua'};
const reasonLabel=r=>reasonLabels[r]||r;
const empty=()=>({state:'',note:'',assignee:''});
const shortHash=h=>h?`${h.slice(0,12)}…`: 'No declarado';
const colorFor=p=>p==='corregir'?'error':p==='revisar'?'warning':'default';
function Evidence({record}){
  const sheet=record.files&&typeof record.files==='object';
  return <Paper variant="outlined" sx={{p:1.5,overflowWrap:'anywhere',bgcolor:'grey.50'}}>
    <Typography variant="body2" fontWeight={600}>{sheet?`${record.sheet_id||record.level+' / '+record.discipline} · ${reasonLabel(record.revision_impact)}`:(record.guid||record.old_anchor_id||record.anchor_id||(record.row?'Fila '+record.row:record.name)||'Registro de evidencia')}</Typography>
    {sheet&&<Typography variant="caption" display="block">{record.elements??'–'} elementos · {record.segments??'–'} segmentos · revisión propia {record.sheet_revision||'sin registro'}</Typography>}
    {record.file_origin&&<Typography variant="caption" display="block">Origen: rev. {record.file_origin.revision} · fuente <span title={record.file_origin.source_sha256}>{shortHash(record.file_origin.source_sha256)}</span></Typography>}
    {record.declared_current_level_sources?.map((s,i)=><Typography key={i} variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>Fuente declarada para el nivel actual: {s.file} · <span title={s.sha256}>{shortHash(s.sha256)}</span></Typography>)}
    {record.reason&&<Typography variant="caption" display="block">Causa: {reasonLabel(record.reason)}</Typography>}
    {record.position_m&&<Typography variant="caption" display="block">Posición proyecto (m): {record.position_m.join(', ')}</Typography>}
    <Box component="details" sx={{mt:.5}}><Box component="summary" sx={{cursor:'pointer',fontSize:12,color:'primary.main'}}>Registro exacto</Box><Box component="pre" sx={{fontSize:11,whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:260,overflow:'auto',mb:0}}>{JSON.stringify(record,null,2)}</Box></Box>
  </Paper>;
}
export default function ProjectReview(){
  const [file,setFile]=useState(null),[queue,setQueue]=useState(null),[reviewer,setReviewer]=useState(''),[decisions,setDecisions]=useState({}),[selected,setSelected]=useState(null),[draft,setDraft]=useState(empty),[ack,setAck]=useState(false),[detail,setDetail]=useState(null);
  const [sheetImage,setSheetImage]=useState(null);
  useEffect(()=>()=>{if(sheetImage)URL.revokeObjectURL(sheetImage);},[sheetImage]);
  const [priority,setPriority]=useState('all'),[status,setStatus]=useState('all'),[category,setCategory]=useState('all'),[search,setSearch]=useState(''),[limit,setLimit]=useState(25),[busy,setBusy]=useState(''),[error,setError]=useState(''),[message,setMessage]=useState('');
  const items=queue?.items||[],item=items.find(i=>i.id===selected);
  const counts=useMemo(()=>{
    const c={pending:0,documentary_review_recorded:0,correction_requested:0,deferred:0};
    for(const i of items)c[decisions[i.id]?.state||'pending']++;
    return c;
  },[items,decisions]);
  const filtered=useMemo(()=>items.filter(i=>{
    const st=decisions[i.id]?.state||'pending';
    return (priority==='all'||i.priority===priority)&&(status==='all'||st===status)&&(category==='all'||i.category===category)&&(!search.trim()||[i.title,i.level,i.discipline,i.reason,i.source,JSON.stringify(i.examples)].join(' ').toLocaleLowerCase().includes(search.toLocaleLowerCase()));
  }),[items,decisions,priority,status,category,search]);
  const dirty=item&&JSON.stringify(draft)!==JSON.stringify(decisions[item.id]||empty());
  function pick(i,saved=decisions){setSelected(i.id);setDraft(saved[i.id]||empty());setAck(false);setDetail(null);setSheetImage(null);setMessage('');}
  function reset(){setQueue(null);setSelected(null);setDecisions({});setDraft(empty());setAck(false);setDetail(null);setSheetImage(null);setMessage('');setError('');setPriority('all');setStatus('all');setCategory('all');setSearch('');setLimit(25);}
  async function call(action,fields={},binary=false){
    setBusy(action);setError('');setMessage('');
    try{
      const f=new FormData();f.append('package',file);Object.entries(fields).forEach(([k,v])=>f.append(k,v));
      const r=await fetch('/api/v1/project-review/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar la revisión.');}
      return binary?await r.blob():await r.json();
    }catch(e){setError(e.message);return null;}finally{setBusy('');}
  }
  async function inspect(){
    reset();const r=await call('inspect');if(!r)return;setQueue(r);if(r.items.length)pick(r.items[0],{});
  }
  async function showDetail(offset=0){
    const r=await call('detail',{queue_sha256:queue.queue_sha256,item_id:item.id,offset:String(offset)});if(r)setDetail(r);
  }
  async function download(path){
    const b=await call('artifact',{queue_sha256:queue.queue_sha256,path},true);if(b)save(b,path.replaceAll('/','_'));
  }
  async function previewSheet(path){
    const b=await call('preview-sheet',{queue_sha256:queue.queue_sha256,path},true);if(b)setSheetImage(URL.createObjectURL(b));
  }
  function save(b,name){const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
  function record(){
    setDecisions(old=>({...old,[item.id]:{...draft,note:draft.note.trim(),assignee:draft.assignee.trim()}}));setDraft(d=>({...d,note:d.note.trim(),assignee:d.assignee.trim()}));setAck(false);setMessage('Nota registrada en esta sesión. Exporta el checklist para conservarla.');
  }
  function clear(){setDecisions(old=>{const x={...old};delete x[item.id];return x;});setDraft(empty());setAck(false);setMessage('Grupo devuelto a pendiente.');}
  async function exportChecklist(){
    const b=await call('export',{queue_sha256:queue.queue_sha256,reviewer:reviewer.trim(),decisions:JSON.stringify(decisions)},true);
    if(b){save(b,'checklist-revision-documental.zip');setMessage('Checklist exportado. Conserva también el ZIP original.');}
  }
  async function restore(f){
    try{
      setError('');if(!f||f.size>32*1024*1024)throw new Error('Registro JSON no compatible o superior a 32 MB.');
      const r=JSON.parse(await f.text());if(r.queue_sha256!==queue.queue_sha256||r.archive_sha256!==queue.archive_sha256||!Array.isArray(r.entries))throw new Error('El registro no corresponde a este ZIP y cola exactos.');
      const map={},byId=Object.fromEntries(items.map(i=>[i.id,i])),seen=new Set();
      for(const e of r.entries){
        const i=byId[e.id];if(!i||seen.has(e.id)||e.evidence_sha256!==i.evidence_sha256)throw new Error('Evidencias de tarea no coinciden.');seen.add(e.id);
        if(e.state==='pending')continue;
        if(!['documentary_review_recorded','correction_requested','deferred'].includes(e.state)||typeof e.note!=='string'||!e.note.trim()||e.note.length>2000||typeof e.assignee!=='string'||e.assignee.length>100||(e.state!=='documentary_review_recorded'&&!e.assignee.trim())||(i.priority==='corregir'&&e.state==='documentary_review_recorded'))throw new Error('Hay notas no compatibles.');
        map[e.id]={state:e.state,note:e.note,assignee:e.assignee};
      }
      if(seen.size!==items.length)throw new Error('Faltan tareas en el registro.');
      setDecisions(map);setReviewer(typeof r.reviewer_self_reported==='string'?r.reviewer_self_reported.slice(0,100):'');if(item)pick(item,map);setMessage('Notas recuperadas. Verifica y exporta nuevamente; no son una firma ni una aprobación.');
    }catch(e){setError(e.message);}
  }
  const canRecord=!!draft.state&&!!draft.note.trim()&&draft.note.length<=2000&&(!['correction_requested','deferred'].includes(draft.state)||!!draft.assignee.trim())&&ack;
  const readyExport=queue&&reviewer.trim()&&!dirty&&!busy;
  return <Stack spacing={3}>
    <Box><Typography variant="overline" color="primary.main" sx={{fontWeight:700,letterSpacing:1.5}}>Control de entrega · Documentación</Typography><Typography component="h1" variant="h4">Revisión de proyecto</Typography><Typography color="text.secondary">Una cola de revisión a partir del paquete real de producción, con evidencia por nivel, especialidad y lámina.</Typography></Box>
    <Alert severity="warning">QA documental, no aprobación profesional. Los hashes verifican los bytes declarados y las notas se atribuyen al nombre aportado; no son firma ni certificación BIM.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={1} direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}}>
      <Button variant="outlined" component="label" disabled={!!busy}>Seleccionar ZIP de producción<input type="file" hidden accept=".zip" aria-label="ZIP de producción para revisión" onChange={e=>{setFile(e.target.files[0]||null);reset();}}/></Button>
      <Typography sx={{flex:1,overflowWrap:'anywhere'}} color={file?'text.primary':'text.secondary'}>{file?.name||'Paquete IFC inicial, delta o emisión ensamblada'}</Typography>
      <Button variant="contained" disabled={!file||!!busy} onClick={inspect}>Analizar evidencia</Button>
    </Stack></Paper>
    {busy&&<LinearProgress aria-label="Procesando revisión"/>}{error&&<Alert severity="error">{error}</Alert>}{message&&<Alert severity="info">{message}</Alert>}
    {queue&&<>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
        <Stack direction="row" justifyContent="space-between" alignItems="center"><Box><Typography variant="h6">{queue.project} · {queue.revision}</Typography><Typography variant="caption" color="text.secondary">{queue.package_type==='delta'?'Delta de reemisión':queue.package_type==='assembled'?'Emisión ensamblada':'Paquete de producción'} · {queue.sheets} láminas · {queue.evidence_count} registros agrupados</Typography></Box><Chip label="Borrador" color="warning" variant="outlined"/></Stack>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>ZIP SHA-256: {queue.archive_sha256}</Typography>
        {queue.package_type==='delta'&&<Alert severity="info">Las láminas conservadas pueden no tener archivos en este delta. Para su inspección, abre el paquete anterior o ensambla la emisión completa.</Alert>}
        <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr 1fr',sm:'repeat(4,1fr)'},gap:1}}>{[['Pendientes',counts.pending,'#64748b'],['Bloqueos de origen (grupos)',queue.priority_counts.corregir||0,'#b91c1c'],['Notas de revisión',counts.documentary_review_recorded,'#1d4ed8'],['Corrección / aplazadas',counts.correction_requested+counts.deferred,'#b45309']].map(([label,n,c])=><Box key={label} sx={{border:'1px solid',borderColor:'divider',borderRadius:1,p:1.5}}><Typography variant="h5" fontWeight={700} color={c}>{n}</Typography><Typography variant="caption">{label}</Typography></Box>)}</Box>
      </Stack></Paper>
      <Box sx={{display:'grid',gridTemplateColumns:{xs:'1fr',md:'minmax(310px, 2fr) minmax(360px,3fr)'},gap:2,alignItems:'start'}}>
        <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
          <Typography variant="h6">Cola de revisión</Typography>
          <TextField label="Buscar nivel, especialidad o causa" size="small" value={search} onChange={e=>{setSearch(e.target.value);setLimit(25);}}/>
          <Box sx={{display:'grid',gridTemplateColumns:'1fr 1fr',gap:1}}>
            <TextField select size="small" label="Prioridad" value={priority} onChange={e=>{setPriority(e.target.value);setLimit(25);}}><MenuItem value="all">Todas</MenuItem>{Object.entries(priorities).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}</TextField>
            <TextField select size="small" label="Estado" value={status} onChange={e=>{setStatus(e.target.value);setLimit(25);}}><MenuItem value="all">Todos</MenuItem>{Object.entries(states).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}</TextField>
          </Box>
          <TextField select size="small" label="Tipo de evidencia" value={category} onChange={e=>{setCategory(e.target.value);setLimit(25);}}><MenuItem value="all">Todos</MenuItem>{Object.entries(categories).filter(([k])=>items.some(i=>i.category===k)).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}</TextField>
          <Typography variant="caption" color="text.secondary">{filtered.length} grupos de {queue.item_count} · cambia los filtros sin perder notas.</Typography>
          <Stack spacing={1} sx={{maxHeight:620,overflow:'auto',pr:.5}}>{filtered.slice(0,limit).map(i=><Button key={i.id} variant="text" color="inherit" disabled={!!busy||dirty} onClick={()=>pick(i)} aria-pressed={i.id===selected} sx={{display:'block',textAlign:'left',textTransform:'none',p:1.25,border:'1px solid',borderColor:i.id===selected?'primary.main':'divider',bgcolor:i.id===selected?'action.selected':'background.paper'}}>
            <Stack spacing={.5}><Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1}><Chip size="small" variant="outlined" label={priorities[i.priority]} color={colorFor(i.priority)}/><Typography fontSize={12}>{i.count} reg.</Typography></Stack><Typography fontWeight={600}>{i.title}</Typography><Typography variant="caption" color="text.secondary">{i.level} · {i.discipline} · {states[decisions[i.id]?.state||'pending']}</Typography><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>{reasonLabel(i.reason)}</Typography></Stack>
          </Button>)}</Stack>
          {filtered.length>limit&&<Button onClick={()=>setLimit(x=>x+25)}>Cargar más grupos</Button>}
          {!filtered.length&&<Alert severity="info">No quedan grupos con estos filtros.</Alert>}
        </Stack></Paper>
        {item&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
          <Stack direction="row" justifyContent="space-between" alignItems="center"><Chip label={priorities[item.priority]} color={colorFor(item.priority)}/><Chip label={states[decisions[item.id]?.state||'pending']} variant="outlined"/></Stack>
          <Box><Typography variant="h6">{item.title}</Typography><Typography color="text.secondary">{item.level} · {item.discipline} · {item.count} {item.count===1?'registro':'registros'}</Typography></Box>
          <Alert severity={item.priority==='corregir'?'error':'info'}>{item.action}</Alert>
          {item.source&&<Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Fuente: {item.source} · SHA-256: {item.source_sha256||'no declarado'}</Typography>}
          <Typography variant="subtitle2">Evidencia {detail?`${detail.offset+1}–${detail.offset+detail.records.length} de ${detail.total}`:`(muestra ${item.examples.length} de ${item.count})`}</Typography>
          <Stack spacing={1}>{(detail?.records||item.examples).map((r,i)=><Evidence key={i} record={r}/>)}</Stack>
          {item.category==='sheet'&&<Stack direction={{xs:'column',sm:'row'}} spacing={1}>{Object.keys(item.examples[0]?.files||{}).filter(p=>p.endsWith('.pdf')).map(p=><Button key={'preview'+p} variant="contained" disabled={!!busy} onClick={()=>previewSheet(p)}>Vista previa PDF</Button>)}{Object.keys(item.examples[0]?.files||{}).map(p=><Button key={p} variant="outlined" disabled={!!busy} onClick={()=>download(p)}>Descargar {p.endsWith('.pdf')?'PDF':'DXF'} verificado</Button>)}{!Object.keys(item.examples[0]?.files||{}).length&&<Typography variant="caption" color="text.secondary">Archivos conservados: ausentes del delta.</Typography>}</Stack>}
          {sheetImage&&<Box><Box component="img" src={sheetImage} alt="Vista previa de lámina PDF verificada" sx={{width:'100%',border:'1px solid',borderColor:'divider'}}/><Typography variant="caption">Vista raster de referencia · no valida impresión a escala ni contenido técnico.</Typography></Box>}
          {!detail&&item.count>item.examples.length&&<Button disabled={!!busy} onClick={()=>showDetail(0)}>Consultar evidencia completa</Button>}
          {detail&&<Stack direction="row" justifyContent="space-between"><Button disabled={!!busy||detail.offset===0} onClick={()=>showDetail(Math.max(0,detail.offset-50))}>Anterior</Button><Button disabled={!!busy||detail.offset+detail.records.length>=detail.total} onClick={()=>showDetail(detail.offset+detail.records.length)}>Siguiente</Button></Stack>}
          <Divider/><Typography variant="subtitle1" fontWeight={600}>Decisión del revisor</Typography>
          <TextField select label="Decisión documental" value={draft.state} onChange={e=>{setDraft(d=>({...d,state:e.target.value}));setAck(false);}} disabled={!!busy}><MenuItem value="">Elegir decisión</MenuItem>{Object.entries(states).filter(([k])=>k!=='pending'&&(item.priority!=='corregir'||k!=='documentary_review_recorded')).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}</TextField>
          <TextField label="Nota y próxima acción" multiline minRows={3} maxRows={6} inputProps={{maxLength:2000}} value={draft.note} onChange={e=>{setDraft(d=>({...d,note:e.target.value}));setAck(false);}} disabled={!!busy}/>
          <TextField label="Responsable de corrección o seguimiento" size="small" inputProps={{maxLength:100}} value={draft.assignee} onChange={e=>{setDraft(d=>({...d,assignee:e.target.value}));setAck(false);}} disabled={!!busy}/>
          <FormControlLabel control={<Checkbox checked={ack} onChange={e=>setAck(e.target.checked)} disabled={!!busy}/>} label={`La nota aplica a los ${item.count} registros del grupo. He consultado la evidencia pertinente.`}/>
          <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="contained" disabled={!canRecord||!!busy} onClick={record}>Registrar nota</Button><Button disabled={!decisions[item.id]||!!busy} onClick={clear}>Volver a pendiente</Button>{dirty&&<Button disabled={!!busy} onClick={()=>{setDraft(decisions[item.id]||empty());setAck(false);}}>Descartar edición</Button>}</Stack>
          {dirty&&<Typography variant="caption" color="warning.main">Registra o descarta esta edición antes de seleccionar otro grupo o exportar.</Typography>}
        </Stack></Paper>}
      </Box>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
        <Typography variant="h6">Entregar seguimiento documental</Typography><Typography color="text.secondary">Se exportan CSV de acciones y JSON con toda la evidencia, incluso pendientes y bloqueos. No sustituye ni modifica el ZIP de producción.</Typography>
        <TextField label="Nombre del revisor (autodeclarado)" value={reviewer} onChange={e=>setReviewer(e.target.value)} inputProps={{maxLength:100}} disabled={!!busy}/>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}><Button variant="contained" disabled={!readyExport} onClick={exportChecklist}>Exportar checklist y evidencia</Button><Button variant="outlined" component="label" disabled={!!busy||dirty}>Recuperar notas de JSON<input type="file" hidden accept=".json" aria-label="Registro JSON de revisión anterior" onChange={e=>restore(e.target.files[0])}/></Button></Stack>
        <Typography variant="caption">{counts.pending+counts.correction_requested+counts.deferred} grupos mantienen acción pendiente. Las notas de esta sesión no se guardan en el servidor; exporta el checklist antes de cerrar.</Typography>
      </Stack></Paper>
    </>}
  </Stack>;
}
