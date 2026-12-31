import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
import RoomSchedule from './RoomSchedule';
import DirectCadOverlay from './DirectCadOverlay';
const demo={DEMO_TERMINAL:[{kind:'circle',center:[0,0],radius:.1}]};

export default function CadRoomDrafting(){
  const [file,setFile]=useState(null),[inventory,setInventory]=useState(null),[catalog,setCatalog]=useState(null),
    [unit,setUnit]=useState('mm'),[confirmedUnits,setConfirmedUnits]=useState(false),[level,setLevel]=useState('N1'),
    [boundary,setBoundary]=useState(''),[boundaryMode,setBoundaryMode]=useState('closed_polylines'),[mode,setMode]=useState('text'),
    [tagLayer,setTagLayer]=useState(''),[appid,setAppid]=useState(''),[block,setBlock]=useState(''),[idTag,setIdTag]=useState(''),[labelTag,setLabelTag]=useState(''),
    [selected,setSelected]=useState([]),[lib,setLib]=useState({}),[symbol,setSymbol]=useState(''),[discipline,setDiscipline]=useState('electricidad'),
    [source,setSource]=useState(''),[dx,setDx]=useState('0'),[dy,setDy]=useState('0'),[rotation,setRotation]=useState('0'),[proposal,setProposal]=useState(null),[rules,setRules]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const clearProposal=()=>{setProposal(null);setRules(null);setConfirmed(false);setError('');};
  const clearCatalog=()=>{setCatalog(null);setSelected([]);clearProposal();};
  function field(set,v){set(v);clearCatalog();}
  function placement(set,v){set(v);clearProposal();}
  const manifest=()=>({level,unit,confirm_units:confirmedUnits,boundary_layer:boundary,boundary_mode:boundaryMode,tag_mode:mode,
    ...(mode==='xdata_pair'?{xdata_appid:appid}:mode==='text'?{tag_layer:tagLayer}:{tag_layer:tagLayer,tag_block:block,id_tag:idTag,label_tag:labelTag})});
  async function run(action){
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',file);
      if(action!=='inventory')f.append('manifest',JSON.stringify(manifest()));
      if(action==='propose'||action==='export'){
        const req=action==='export'?rules:{schema:'anchor-rules/v1',catalog_sha256:catalog.catalog_sha256,
          project:'Documentacion CAD',revision:'A',paper:'A3',scale:100,symbols:lib,rules:[
            {id_prefix:'CAD',kind:'symbol',discipline,anchor_ids:selected,offset_m:[Number(dx),Number(dy)],rotation_deg:Number(rotation),source_ref:source,symbol}]};
        f.append('rules',JSON.stringify(req));
        if(action==='export')f.append('confirmation_sha256',proposal.confirmation_sha256);
        else{setProposal(null);setConfirmed(false);setRules(req);}
      }
      const r=await fetch('/api/v1/cad-base/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar DXF.');}
      if(action==='inventory'){const v=await r.json();setInventory(v);const map={4:'mm',5:'cm',6:'m',1:'in',2:'ft'};if(map[v.insunits])setUnit(map[v.insunits]);setConfirmedUnits(false);clearCatalog();}
      else if(action==='catalog'){setCatalog(await r.json());setSelected([]);clearProposal();}
      else if(action==='propose')setProposal(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='copias-cad-documentales.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const catReady=inventory&&confirmedUnits&&boundary&&level.trim()&&(mode==='xdata_pair'?appid.trim():mode==='text'?tagLayer:tagLayer&&block.trim()&&idTag.trim()&&labelTag.trim());
  const proposalReady=catalog&&selected.length&&symbol&&source.trim()&&[dx,dy,rotation].every(v=>v.trim()&&Number.isFinite(Number(v)));
  const layerSelect=(name,value,setter)=><TextField select label={name} value={value} disabled={busy} onChange={e=>field(setter,e.target.value)}><MenuItem value="">Selecciona</MenuItem>{inventory.layers.map(l=><MenuItem key={l.name} value={l.name}>{l.name} ({l.closed_polylines} cerradas)</MenuItem>)}</TextField>;
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Producción sobre planos CAD existentes</Typography><Typography color="text.secondary">Ancla símbolos documentales sobre recintos explícitos de un DXF, conserva el original y genera copias por especialidad con entidades CAD editables.</Typography></Box>
    <Alert severity="warning">DXF de texto R2000–R2018, no DWG. No reconstruye habitaciones ambiguas, no diseña instalaciones. La relectura compara etiquetas normalizadas de entidades gráficas originales, no conserva bytes, objetos no gráficos o fidelidad de impresión garantizada. PDF opcional es vista ajustada a página para revisión.</Alert>
    <Stack direction={{xs:"column",sm:"row"}} spacing={1}><Button component={Link} to="/cad-normalizar">Normalizar DXF con metadatos huérfanos</Button><Button component={Link} to="/cad-anotaciones">Sin contornos de recintos: overlay por textos</Button><Button component={Link} to="/vineta-cad">Preparar viñeta CAD nativa</Button></Stack>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" disabled={busy} variant="outlined">Cargar plano DXF<input hidden type="file" accept=".dxf" aria-label="DXF arquitectónico base" onChange={e=>{setFile(e.target.files[0]||null);setInventory(null);clearCatalog();}}/></Button>
      {file&&<Typography>{file.name}</Typography>}
      <Button variant="contained" onClick={()=>run('inventory')} disabled={!file||busy}>Inspeccionar capas y unidades</Button>
      {inventory&&<>
        <Typography>{inventory.dxf_version} · {inventory.modelspace_entities} entidades modelspace · unidades DXF {inventory.insunits}</Typography>
        <TextField label="ID de nivel CAD" value={level} disabled={busy} onChange={e=>field(setLevel,e.target.value)}/>
        <TextField select label="Unidades del dibujo" value={unit} disabled={busy} onChange={e=>{field(setUnit,e.target.value);setConfirmedUnits(false);}}>{['mm','cm','m','in','ft'].map(v=><MenuItem value={v} key={v}>{v}</MenuItem>)}</TextField>
        <FormControlLabel control={<Checkbox checked={confirmedUnits} disabled={busy} onChange={e=>field(setConfirmedUnits,e.target.checked)}/>} label="Confirmo unidades y que las capas seleccionadas representan recintos."/>
        {layerSelect('Capa de límites de recintos',boundary,setBoundary)}
        <TextField select label="Tipo de contorno CAD" value={boundaryMode} disabled={busy} onChange={e=>{field(setBoundaryMode,e.target.value);if(e.target.value==='line_loops'&&mode==='xdata_pair')setMode('text');}}>
          <MenuItem value="closed_polylines">Polilíneas cerradas rectas</MenuItem><MenuItem value="line_loops">Lazos de líneas exactos (sin cerrar huecos)</MenuItem>
        </TextField>
        <TextField select label="Fuente de identidad del recinto" value={mode} disabled={busy} onChange={e=>field(setMode,e.target.value)}><MenuItem value="text">Texto único dentro del recinto</MenuItem><MenuItem value="block">Bloque de atributos ID/nombre</MenuItem>{boundaryMode==='closed_polylines'&&<MenuItem value="xdata_pair">XDATA explícito, par JSON ID/nombre</MenuItem>}</TextField>
        {mode==='xdata_pair'?<TextField label="APPID de XDATA" value={appid} disabled={busy} onChange={e=>field(setAppid,e.target.value)}/>:layerSelect('Capa de identidad',tagLayer,setTagLayer)}
        {mode==='block'&&<><TextField label="Bloque de recinto" value={block} disabled={busy} onChange={e=>field(setBlock,e.target.value)}/><TextField label="Tag ID" value={idTag} disabled={busy} onChange={e=>field(setIdTag,e.target.value)}/><TextField label="Tag nombre" value={labelTag} disabled={busy} onChange={e=>field(setLabelTag,e.target.value)}/></>}
        <Button variant="contained" disabled={!catReady||busy} onClick={()=>run('catalog')}>Extraer recintos CAD</Button>
      </>}
    </Stack></Paper>
    {catalog&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{catalog.anchors.length} recintos elegibles · {catalog.omitted.length} omisiones</Typography>
      <Button disabled={busy} onClick={()=>{setSelected(catalog.anchors.map(a=>a.anchor_id));clearProposal();}}>Seleccionar todos los recintos elegibles</Button>
      <Box sx={{maxHeight:330,overflow:'auto'}}>{catalog.anchors.map(a=><FormControlLabel key={a.anchor_id} control={<Checkbox disabled={busy} checked={selected.includes(a.anchor_id)} onChange={()=>{setSelected(v=>v.includes(a.anchor_id)?v.filter(x=>x!==a.anchor_id):[...v,a.anchor_id]);clearProposal();}}/>} label={a.name+' · '+a.label+' · '+a.position_m.join(', ')} sx={{display:'flex'}}/>)}</Box>
      <Stack direction="row" spacing={1}><Button disabled={busy} onClick={()=>{setLib(demo);setSymbol('DEMO_TERMINAL');clearProposal();}}>Símbolo ilustrativo</Button><Button component="label" disabled={busy}>Biblioteca JSON<input type="file" hidden accept=".json" aria-label="Biblioteca CAD símbolos" onChange={async e=>{try{const f=e.target.files[0];if(!f||f.size>256*1024)throw new Error('Máximo 256 KB.');const v=JSON.parse(await f.text());if(!v||Array.isArray(v)||typeof v!=='object')throw new Error('Biblioteca inválida.');setLib(v);setSymbol('');clearProposal();}catch(e){setError(e.message);}}}/></Button></Stack>
      <TextField select label="Símbolo CAD declarado" value={symbol} disabled={busy} onChange={e=>placement(setSymbol,e.target.value)}><MenuItem value="">Selecciona</MenuItem>{Object.keys(lib).map(s=><MenuItem key={s} value={s}>{s}</MenuItem>)}</TextField>
      <TextField select label="Especialidad CAD" value={discipline} disabled={busy} onChange={e=>placement(setDiscipline,e.target.value)}>{['electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','estructura','arquitectura','otra'].map(s=><MenuItem key={s} value={s}>{s}</MenuItem>)}</TextField>
      <Stack direction="row" spacing={1}><TextField type="number" label="Offset X metros" value={dx} disabled={busy} onChange={e=>placement(setDx,e.target.value)}/><TextField type="number" label="Offset Y metros" value={dy} disabled={busy} onChange={e=>placement(setDy,e.target.value)}/><TextField type="number" label="Rotación" value={rotation} disabled={busy} onChange={e=>placement(setRotation,e.target.value)}/></Stack>
      <TextField label="Fuente de decisión CAD" value={source} disabled={busy} onChange={e=>placement(setSource,e.target.value)}/>
      <Button variant="contained" disabled={!proposalReady||busy} onClick={()=>run('propose')}>Proponer colocaciones sobre CAD</Button>
    </Stack></Paper>}
    {inventory&&<DirectCadOverlay file={file} unit={unit} level={level} unitsConfirmed={confirmedUnits}/>}
    {catalog&&<RoomSchedule sourceMode="cad" model={file} config={manifest()} catalog={catalog}/>}
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Stack spacing={2}><Typography variant="h6">{proposal.proposed}/{proposal.requested} colocaciones propuestas</Typography>
      {proposal.blocked.length>0&&<Alert severity="warning">{proposal.blocked.length} bloqueadas por geometría o identidad.</Alert>}
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo las colocaciones documentales, no aprobación técnica."/>
      <Button disabled={!confirmed||busy} variant="contained" onClick={()=>run('export')}>Exportar copias CAD verificadas</Button>
    </Stack>}
  </Stack>;
}
