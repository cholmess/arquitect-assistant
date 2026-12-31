import React,{useMemo,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material';

const DISCIPLINES=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
const DEMO={REF_MARK:[{kind:'circle',center:[0,0],radius:.05}]};
const PAGE=30;
export default function IfcProductRegister(){
  const [file,setFile]=useState(null),[report,setReport]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),
    [accepted,setAccepted]=useState(false),[query,setQuery]=useState(''),[classFilter,setClassFilter]=useState(''),[page,setPage]=useState(0),
    [selected,setSelected]=useState([]),[assignments,setAssignments]=useState({}),[levels,setLevels]=useState({}),
    [library,setLibrary]=useState({}),[symbol,setSymbol]=useState(''),[disc,setDisc]=useState('electricidad'),
    [rotationMode,setRotationMode]=useState('source'),[rotation,setRotation]=useState('0'),[rotationRef,setRotationRef]=useState(''),
    [project,setProject]=useState('Proyecto'),[revision,setRevision]=useState('A'),[scale,setScale]=useState(100),[paper,setPaper]=useState('A3'),
    [coordinates,setCoordinates]=useState(false),[preview,setPreview]=useState(null),[approved,setApproved]=useState(false),[savedRequest,setSavedRequest]=useState(null);
  const [scope,setScope]=useState("products");
  const metadataOnly=scope==="authored_elements";
  const resetProposal=()=>{setPreview(null);setApproved(false);setSavedRequest(null);};
  const resetSource=()=>{setReport(null);setAccepted(false);setSelected([]);setAssignments({});setLevels({});setCoordinates(false);setPage(0);resetProposal();};
  const products=report?.products||[];
  const storeys=useMemo(()=>Array.from(new Map(products.filter(p=>p.spatial.storey?.identity_status==='unique').map(p=>[p.spatial.storey.guid,p.spatial.storey])).values()),[products]);
  const filtered=products.filter(p=>(!classFilter||p.ifc_class===classFilter)&&
    [p.name,p.tag,p.guid,p.ifc_class,p.spatial.storey?.name,p.spatial.room?.name,...p.type_assignments.map(t=>t.target.name)].join(' ').toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  const selectable=filtered.filter(p=>p.identity_status==='unique').map(p=>p.guid);
  const placements=Object.values(assignments);
  const requiredStoreys=Array.from(new Set(products.filter(p=>Object.hasOwn(assignments,p.guid)&&p.spatial.storey?.identity_status==='unique').map(p=>p.spatial.storey.guid)));
  const canAssign=selected.length&&symbol&&(rotationMode==='source'||(rotation.trim()&&Number.isFinite(Number(rotation))&&Math.abs(Number(rotation))<=360&&rotationRef.trim()));
  const canPropose=placements.length>0&&placements.length<=2000&&coordinates&&project.trim()&&revision.trim()&&requiredStoreys.length>0&&requiredStoreys.every(g=>levels[g]?.trim());
  async function call(path,extra={},downloadName=null){
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',file);if(path==='inspect'||path==='export')f.append('scope_profile',scope);Object.entries(extra).forEach(([k,v])=>f.append(k,v));
      const r=await fetch('/api/v1/ifc-products/'+path,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar IFC.');}
      if(downloadName){const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download=downloadName;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);return null;}
      return await r.json();
    }catch(e){setError(e.message);return null;}finally{setBusy(false);}
  }
  function assign(){
    if(!canAssign)return;
    const values={...assignments};
    selected.forEach(guid=>{values[guid]={guid,symbol,discipline:disc,...(rotationMode==='author'?{absolute_rotation_deg:Number(rotation),rotation_source_ref:rotationRef}:{})};});
    if(Object.keys(values).length>2000){setError('Máximo 2000 productos seleccionados.');return;}
    setAssignments(values);setSelected([]);resetProposal();
  }
  async function propose(){
    resetProposal();
    const r={schema:'ifc-product-overlay/v1',register_sha256:report.register_sha256,project,revision,paper,scale,symbols:library,
      storey_levels:Object.fromEntries(requiredStoreys.map(g=>[g,levels[g]])),placements,confirm_common_coordinates:coordinates};
    const p=await call('overlay/preview',{request:JSON.stringify(r)});
    if(p){setPreview(p);setSavedRequest(r);}
  }
  const cell=v=>v??'—';
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Inventario de productos IFC existentes</Typography>
      <Typography color="text.secondary">Cuadro editable por ocurrencia, tipo y recinto vinculado. Evidencia de valores explícitos, no cálculo ni diseño de instalaciones.</Typography><Button href="/productos-ifc-revision">Comparar dos revisiones de productos IFC</Button></Box>
    <Alert severity="warning">No inferimos cantidades de diseño, dimensiones faltantes, ubicación por proximidad ni recinto exclusivo por límites. Un origen de producto no es su centro, ni punto de conexión. Los símbolos son documentación revisable.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" disabled={busy}>Seleccionar IFC STEP<input aria-label="IFC de productos" hidden type="file" accept=".ifc" onChange={e=>{setFile(e.target.files[0]||null);resetSource();setError('');}}/></Button>
      {file&&<Typography>{file.name}</Typography>}
      <TextField select label="Alcance IFC del inventario" value={scope} disabled={busy} onChange={e=>{setScope(e.target.value);setClassFilter('');setQuery('');resetSource();setError('');}}>
        <MenuItem value="products">Productos y equipos (alcance habitual)</MenuItem>
        <MenuItem value="authored_elements">Elementos clasificados arquitectura/estructura/MEP (sólo metadatos)</MenuItem>
      </TextField>
      {metadataOnly&&<Alert severity="info">Perfil ampliado: lista de familias IFC autorizadas, sin proxies, aperturas ni ensamblajes. No extrae colocación, no genera cantidades agrupadas ni marcadores.</Alert>}
      <Button variant="contained" disabled={!file||busy} onClick={async()=>{resetSource();const r=await call('inspect');if(r)setReport(r);}}>Extraer registro de productos</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
        <Typography variant="h6">{report.coverage.products} productos · {report.ifc_schema}</Typography>
        <Typography>{report.coverage.unique_product_identities} identidades únicas · {report.coverage.explicit_type_assignments} tipos explícitos · {report.coverage.products_with_explicit_length_facts} productos con hechos de longitud · {report.coverage.direct_room_associations} recintos por contención directa</Typography>
        {report.coverage.named_dimension_facts!==undefined&&<Typography>{report.coverage.named_dimension_facts} hechos de dimensión con nombres reconocidos · {report.coverage.other_typed_length_facts} otras medidas de longitud tipadas (sin inferir que sean tamaños)</Typography>}
        <Typography>{report.coverage.storey_associations} vínculos de nivel {metadataOnly?'· orígenes no solicitados':<>· {report.coverage.explicit_local_placements} orígenes locales · {report.coverage.upright_placements} orientaciones XY sin reflexión</>}</Typography>
        {report.scope_coverage&&<Alert severity="info">Objetos IfcElement observados en fuente: {report.scope_coverage.observed_ifc_elements}; incluidos en perfil: {report.scope_coverage.included_occurrences}; excluidos: {report.scope_coverage.excluded_occurrences}. Clases fuera de alcance: {Object.entries(report.scope_coverage.excluded_classes).slice(0,20).map(([c,n])=>c+': '+n).join(', ')}. Lista completa en JSON. No son cantidades de materiales.</Alert>}
        <Typography variant="body2">Unidad de proyecto: {report.length_unit.status==='explicit'?report.length_unit.metres_per_unit+' m por unidad':report.length_unit.status}</Typography>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA de fuente: {report.source_sha256}</Typography>
        <Alert severity="info">{report.limitations.join(' ')}</Alert>
        <Typography variant="caption">En Excel importa desde texto/CSV y selecciona tipo Texto para GUID, SHA, códigos y Tag; abrir directamente puede perder ceros o precisión.</Typography>
        <FormControlLabel control={<Checkbox checked={accepted} disabled={busy} onChange={e=>setAccepted(e.target.checked)}/>} label="He revisado el alcance y quiero exportar las tablas editables y evidencia."/>
        <Button variant="contained" disabled={!accepted||busy} onClick={()=>call('export',{confirmation_sha256:report.register_sha256},'ifc-product-register.zip')}>{metadataOnly?"Descargar elementos, dimensiones y relaciones (CSV + JSON)":"Descargar producto, dimensiones, relaciones y cantidades existentes (CSV + JSON)"}</Button>
      </Stack></Paper>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
        <Typography variant="h6">{metadataOnly?"Explorar elementos clasificados":"Explorar productos y seleccionar instancias"}</Typography>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <TextField fullWidth disabled={busy} label="Buscar nombre, tipo, recinto, nivel o GUID" value={query} onChange={e=>{setQuery(e.target.value);setPage(0);}}/>
          <TextField select label="Clase IFC" sx={{minWidth:160}} value={classFilter} disabled={busy} onChange={e=>{setClassFilter(e.target.value);setPage(0);}}>
            <MenuItem value="">Todas</MenuItem>{Object.keys(report.coverage.classes).map(c=><MenuItem key={c} value={c}>{c}</MenuItem>)}
          </TextField>
        </Stack>
        <Typography>{filtered.length} resultados {!metadataOnly&&<>· {selected.length} seleccionados · {placements.length} asignados a símbolo</>}</Typography>
        {!metadataOnly&&<Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <Button disabled={busy||!selectable.length||new Set([...selected,...selectable]).size>2000} onClick={()=>setSelected([...new Set([...selected,...selectable])])}>Seleccionar todos los resultados con GUID único</Button>
          <Button disabled={busy||!selected.length} onClick={()=>setSelected([])}>Limpiar selección</Button>
        </Stack>}
        <TableContainer><Table size="small"><TableHead><TableRow>{[...(!metadataOnly?['Sel.'] : []),'Clase / identidad','Tipo explícito','Nivel / recinto directo','Medidas',...(!metadataOnly?['Origen / giro']:[])].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead><TableBody>
          {filtered.slice(page*PAGE,(page+1)*PAGE).map(p=><TableRow key={p.step_id}>
            {!metadataOnly&&<TableCell><Checkbox inputProps={{'aria-label':'Seleccionar producto '+p.step_id}} disabled={busy||p.identity_status!=='unique'} checked={selected.includes(p.guid)}
                onChange={e=>setSelected(e.target.checked?[...selected,p.guid]:selected.filter(g=>g!==p.guid))}/></TableCell>}
            <TableCell><Typography variant="body2">{p.ifc_class} · {cell(p.name)}</Typography><Typography variant="caption">#{p.step_id} · {cell(p.tag)} · {cell(p.guid)}</Typography>{assignments[p.guid]&&<Typography color="primary" variant="caption" display="block">Símbolo: {assignments[p.guid].symbol}</Typography>}</TableCell>
            <TableCell>{p.type_status==='explicit'?cell(p.type_assignments[0]?.target.name):p.type_status}</TableCell>
            <TableCell>{cell(p.spatial.storey?.name)} / {cell(p.spatial.room?.name)}{p.spatial.space_boundaries.length>0&&<Typography variant="caption" display="block">{p.spatial.space_boundaries.length} límites (candidatos)</Typography>}</TableCell>
            <TableCell>{p.dimensions.length||'—'}</TableCell>
            {!metadataOnly&&<TableCell>{p.placement.origin_m?p.placement.origin_m.map(n=>n.toFixed(3)).join(', ')+' m':p.placement.status}<Typography variant="caption" display="block">{p.placement.upright_xy?p.placement.rotation_deg.toFixed(1)+'°':'Giro XY no reutilizable'}</Typography></TableCell>}
          </TableRow>)}
        </TableBody></Table></TableContainer>
        <Stack direction="row"><Button disabled={page===0||busy} onClick={()=>setPage(p=>p-1)}>Anterior</Button><Typography sx={{alignSelf:'center'}}>Página {page+1} / {Math.max(1,Math.ceil(filtered.length/PAGE))}</Typography><Button disabled={(page+1)*PAGE>=filtered.length||busy} onClick={()=>setPage(p=>p+1)}>Siguiente</Button></Stack>
      </Stack></Paper>
      {!metadataOnly&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
        <Typography variant="h6">Propuesta de símbolos en orígenes existentes</Typography>
        <Typography variant="body2">Selecciona un grupo arriba y asigna un símbolo explícito por ocurrencia, incluso si su tipo no se resuelve; no es mapeo automático tipo a símbolo. Puedes repetir para diferentes tipos. El contrato se exporta para revisión y composición IFC, no modifica la fuente.</Typography>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <Button component="label" disabled={busy}>Biblioteca de símbolos JSON<input hidden type="file" accept=".json" aria-label="Biblioteca de símbolos de productos" onChange={async e=>{try{const f=e.target.files[0];if(!f||f.size>256*1024)throw new Error('Máximo 256 KB.');const v=JSON.parse(await f.text());if(!v||Array.isArray(v)||typeof v!=='object')throw new Error('Biblioteca inválida.');setLibrary(v);setSymbol('');setAssignments({});resetProposal();setError('');}catch(err){setError(err.message);}}}/></Button>
          <Button disabled={busy} onClick={()=>{setLibrary(DEMO);setSymbol('REF_MARK');setAssignments({});resetProposal();}}>Marcador ilustrativo (no técnico)</Button>
        </Stack>
        <TextField label="Símbolo para grupo seleccionado" select value={symbol} disabled={busy} onChange={e=>setSymbol(e.target.value)}>{Object.keys(library).map(s=><MenuItem value={s} key={s}>{s}</MenuItem>)}</TextField>
        <TextField label="Especialidad de producto" select disabled={busy} value={disc} onChange={e=>setDisc(e.target.value)}>{DISCIPLINES.map(d=><MenuItem key={d} value={d}>{d}</MenuItem>)}</TextField>
        <TextField label="Orientación del símbolo" select disabled={busy} value={rotationMode} onChange={e=>setRotationMode(e.target.value)}>
          <MenuItem value="source">Usar giro IFC sólo si eje Z hacia arriba</MenuItem><MenuItem value="author">Rotación absoluta dada por autor</MenuItem>
        </TextField>
        {rotationMode==='author'&&<><TextField label="Rotación absoluta (°)" type="number" disabled={busy} value={rotation} onChange={e=>setRotation(e.target.value)}/><TextField label="Evidencia de rotación del símbolo" disabled={busy} value={rotationRef} onChange={e=>setRotationRef(e.target.value)}/></>}
        <Button variant="outlined" disabled={!canAssign||busy} onClick={assign}>Asignar símbolo a selección ({selected.length})</Button>
        {placements.length>0&&<Button disabled={busy} onClick={()=>{setAssignments({});resetProposal();}}>Eliminar todas las asignaciones ({placements.length})</Button>}
        {requiredStoreys.map(g=><TextField key={g} label={'Nivel documental para '+(storeys.find(s=>s.guid===g)?.name||g)} value={levels[g]||''} disabled={busy} onChange={e=>{setLevels(p=>({...p,[g]:e.target.value}));resetProposal();}}/>)}
        <TextField label="Proyecto documental" disabled={busy} value={project} onChange={e=>{setProject(e.target.value);resetProposal();}}/>
        <TextField label="Revisión documental" disabled={busy} value={revision} onChange={e=>{setRevision(e.target.value);resetProposal();}}/>
        <TextField label="Escala documental" select disabled={busy} value={scale} onChange={e=>{setScale(Number(e.target.value));resetProposal();}}>{[20,25,50,75,100,150,200,250,500].map(v=><MenuItem value={v} key={v}>1:{v}</MenuItem>)}</TextField>
        <TextField label="Papel documental" select disabled={busy} value={paper} onChange={e=>{setPaper(e.target.value);resetProposal();}}>{['A3','A2','A1'].map(v=><MenuItem value={v} key={v}>{v}</MenuItem>)}</TextField>
        <FormControlLabel control={<Checkbox checked={coordinates} disabled={busy} onChange={e=>{setCoordinates(e.target.checked);resetProposal();}}/>} label="Confirmo coordenadas comunes, niveles y biblioteca documental (no ingeniería)."/>
        <Button variant="contained" disabled={!canPropose||busy} onClick={propose}>Revisar propuesta de símbolos</Button>
        {preview&&<>
          <Typography variant="h6">{preview.proposed} propuestas / {preview.requested} seleccionadas</Typography>
          {preview.blocked.length>0&&<Alert severity="error">{preview.blocked.length} bloqueadas. Ajusta selección o reinicia asignaciones; la exportación parcial no está permitida.{preview.blocked.slice(0,10).map(b=><Typography key={b.guid} variant="caption" display="block">{b.guid} · {b.reason}</Typography>)}</Alert>}
          <Alert severity="warning">{preview.limitations.join(' ')}</Alert>
          <FormControlLabel control={<Checkbox checked={approved} disabled={busy||preview.blocked.length>0||!preview.proposed} onChange={e=>setApproved(e.target.checked)}/>} label="Confirmo estas propuestas documentales; validaré el resultado en CAD/BIM."/>
          <Button variant="contained" disabled={!approved||busy||preview.blocked.length>0||!preview.proposed} onClick={()=>call('overlay/export',{request:JSON.stringify(savedRequest),confirmation_sha256:preview.confirmation_sha256},'ifc-product-overlay.zip')}>Exportar contrato trazable</Button>
        </>}
      </Stack></Paper>}
    </>}
  </Stack>;
}
