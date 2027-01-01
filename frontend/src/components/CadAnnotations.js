import React,{useState} from 'react';
import {Link} from 'react-router-dom';
import CadCalibration from './CadCalibration';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const disciplines=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
const demo={MARKER:[{kind:'circle',center:[0,0],radius:.05}]};

export default function CadAnnotations(){
  const [file,setFile]=useState(null),[inventory,setInventory]=useState(null),[layer,setLayer]=useState(''),[unit,setUnit]=useState('mm'),[level,setLevel]=useState('N1'),[unitsConfirmed,setUnitsConfirmed]=useState(false),[calibratedMode,setCalibratedMode]=useState(false),[calibration,setCalibration]=useState(null),
    [sourceAnalysis,setSourceAnalysis]=useState(null),[analysisCertificate,setAnalysisCertificate]=useState(null),[catalog,setCatalog]=useState(null),[query,setQuery]=useState(''),[selected,setSelected]=useState([]),[library,setLibrary]=useState({}),[symbol,setSymbol]=useState(''),[disc,setDisc]=useState('electricidad'),
    [dx,setDx]=useState('0'),[dy,setDy]=useState('0'),[rotation,setRotation]=useState('0'),[source,setSource]=useState(''),[project,setProject]=useState('Proyecto CAD'),[revision,setRevision]=useState('A'),
    [proposal,setProposal]=useState(null),[request,setRequest]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const resetProposal=()=>{setProposal(null);setConfirmed(false);setRequest(null);setError('');};
  const resetCatalog=()=>{setCatalog(null);setSelected([]);resetProposal();};
  const resetSource=()=>{setInventory(null);setSourceAnalysis(null);setAnalysisCertificate(null);setCalibration(null);setCalibratedMode(false);setUnitsConfirmed(false);setLayer('');resetCatalog();};
  const config=()=>({level,unit:calibratedMode?'calibrated':unit,tag_layer:layer,confirm_units:unitsConfirmed,...(calibratedMode?{calibration}: {}),...(analysisCertificate?{source_analysis:analysisCertificate}:{})});
  function confirmAnalysis(accepted){
    setAnalysisCertificate(accepted?{source_sha256:sourceAnalysis.source_sha256,confirmation_sha256:sourceAnalysis.confirmation_sha256,confirm_analysis_only:true}:null);
    setCalibration(null);setCalibratedMode(false);setUnitsConfirmed(false);setLayer('');resetCatalog();
    if(!accepted){setInventory(null);return;}
    const byLayer=new Map();
    for(const row of sourceAnalysis.anchor_layers){
      if(!byLayer.has(row.layer))byLayer.set(row.layer,{name:row.layer,entities:{}});
      byLayer.get(row.layer).entities[row.entity_type]=row.count;
    }
    setInventory({sha256:sourceAnalysis.source_sha256,dxf_version:sourceAnalysis.dxf_version,insunits:sourceAnalysis.units,layers:[...byLayer.values()]});
    const u=({4:'mm',5:'cm',6:'m',1:'in',2:'ft'})[sourceAnalysis.units];if(u)setUnit(u);
  }
  async function run(action){
    if(action==='analysis'||action==='inventory')resetSource();
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('file',file);
      if(action!=='inventory'&&action!=='analysis')f.append('manifest',JSON.stringify(config()));
      if(action==='propose'||action==='export'){
        const r=action==='export'?request:{schema:'cad-text-rule/v1',catalog_sha256:catalog.catalog_sha256,project,revision,paper:'A3',scale:50,symbols:library,rule:{discipline:disc,symbol,offset_m:[Number(dx),Number(dy)],rotation_deg:Number(rotation),source_ref:source,anchor_ids:selected}};
        f.append('rules',JSON.stringify(r));
        if(action==='export')f.append('confirmation_sha256',proposal.confirmation_sha256);else{setRequest(r);setProposal(null);setConfirmed(false);}
      }
      const url='/api/v1/cad-base/'+(action==='inventory'?'inventory':action==='analysis'?'analysis/preview':'annotation/'+action);
      const r=await fetch(url,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar CAD.');}
      if(action==='inventory'){const i=await r.json();setInventory(i);const u=({4:'mm',5:'cm',6:'m',1:'in',2:'ft'})[i.insunits];if(u)setUnit(u);setUnitsConfirmed(false);setCalibration(null);setCalibratedMode(false);setLayer('');resetCatalog();}
      else if(action==='analysis')setSourceAnalysis(await r.json());
      else if(action==='catalog'){setCatalog(await r.json());setSelected([]);resetProposal();}
      else if(action==='propose')setProposal(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='overlay-cad-anotaciones.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const layers=inventory?.layers.filter(l=>l.entities.TEXT||l.entities.MTEXT)||[];
  const visible=catalog?.anchors.filter(a=>(a.text+' '+a.handle).toLowerCase().includes(query.toLowerCase()))||[];
  const valid=dx.trim()&&dy.trim()&&rotation.trim()&&[dx,dy,rotation].every(v=>Number.isFinite(Number(v)))&&source.trim()&&project.trim()&&revision.trim()&&selected.length&&symbol;
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Overlay CAD separado por anotaciones</Typography><Typography color="text.secondary">Usa textos existentes como puntos de referencia seleccionados cuando no hay polígonos de recintos. Genera un DXF nativo separado sin reserializar el dibujo original.</Typography></Box>
    <Alert severity="warning">Un texto no define un recinto. Debes confirmar escala/unidades verdaderas y coordenadas, seleccionar puntos pertinentes y aportar desplazamiento y símbolo. No se comprueba contención, interferencias ni diseño de instalaciones.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar DXF base<input hidden type="file" accept=".dxf" aria-label="DXF para anclajes de texto" onChange={e=>{setFile(e.target.files[0]);resetSource();}}/></Button>
      {file&&<Typography>{file.name}</Typography>}
      <Button variant="contained" disabled={!file||busy} onClick={()=>run('inventory')}>Inspeccionar textos y unidades</Button>
      <Button variant="outlined" color="warning" disabled={!file||busy} onClick={()=>run('analysis')}>Analizar original sin normalizar (opcional)</Button>
      {sourceAnalysis&&<Stack spacing={1}>
        <Alert severity="warning">Solo lectura original. No repara, normaliza ni certifica el DXF. Sus problemas de metadatos siguen intactos. Solo se permite exportar un overlay separado de anotaciones tras otra confirmación.</Alert>
        <Typography variant="body2">Fuente SHA-256: {sourceAnalysis.source_sha256}</Typography>
        <Typography>{sourceAnalysis.graphical_entities_checked} entidades gráficas comparadas · {sourceAnalysis.metadata_warnings.length} advertencias de metadatos · {sourceAnalysis.reference_warnings.length} referencias conservadas</Typography>
        <Box sx={{maxHeight:200,overflow:'auto'}}>{sourceAnalysis.metadata_warnings.map((w,i)=><Typography variant="body2" key={'m'+i}>{w.kind} · {w.handle}{w.key?' · '+w.key:''}{w.target?' → '+w.target:''}</Typography>)}{sourceAnalysis.reference_warnings.map((w,i)=><Typography variant="body2" key={'r'+i}>Referencia conservada: {w.entity_type||'LAYER_INDEX'} {w.handle} → {w.target} · grupo {w.group_code}</Typography>)}</Box>
        <Alert severity="warning">{sourceAnalysis.limitations.join(' ')}</Alert>
        <FormControlLabel control={<Checkbox checked={!!analysisCertificate} disabled={busy} onChange={e=>confirmAnalysis(e.target.checked)}/>} label="Confirmo solo lectura de esta fuente exacta sin reparación, con sus advertencias; revisaré manualmente la alineación y validez en CAD."/>
      </Stack>}
      <Button component={Link} to="/cad-normalizar">¿DXF requiere reparación? Normalización limitada</Button>
      {inventory&&<>
        <Typography>{inventory.dxf_version} · {analysisCertificate?'solo análisis original':inventory.modelspace_entities+' entidades'} · INSUNITS {inventory.insunits}</Typography>
        <TextField label="Nivel de anotaciones" value={level} onChange={e=>{setLevel(e.target.value);resetCatalog();}} disabled={busy}/>
        <FormControlLabel control={<Checkbox checked={calibratedMode} disabled={busy} onChange={e=>{setCalibratedMode(e.target.checked);setCalibration(null);setUnitsConfirmed(false);resetCatalog();}}/>} label="Calibrar escala mediante dos longitudes independientes (cabecera no fiable)."/>
        {calibratedMode?<CadCalibration file={file} inventory={inventory} sourceAnalysis={analysisCertificate} onConfirmed={c=>{setCalibration(c);setUnitsConfirmed(false);resetCatalog();}}/>:<TextField label="Unidad real de anotaciones" select value={unit} onChange={e=>{setUnit(e.target.value);setUnitsConfirmed(false);resetCatalog();}} disabled={busy}>{['mm','cm','m','in','ft'].map(u=><MenuItem value={u} key={u}>{u}</MenuItem>)}</TextField>}
        <TextField label="Capa de anotaciones de referencia" select value={layer} onChange={e=>{setLayer(e.target.value);resetCatalog();}} disabled={busy}>{layers.map(l=><MenuItem key={l.name} value={l.name}>{l.name} ({(l.entities.TEXT||0)+(l.entities.MTEXT||0)} textos)</MenuItem>)}</TextField>
        <FormControlLabel control={<Checkbox checked={unitsConfirmed} disabled={busy} onChange={e=>{setUnitsConfirmed(e.target.checked);resetCatalog();}}/>} label="Confirmo unidad real de dibujo y coordenadas WCS."/>
        <Button variant="contained" disabled={!layer||!level.trim()||!unitsConfirmed||(calibratedMode&&!calibration)||busy} onClick={()=>run('catalog')}>Extraer puntos de texto explícitos</Button>
      </>}
    </Stack></Paper>
    {catalog&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{catalog.anchors.length} puntos de texto · {catalog.omitted.length} omitidos</Typography>
      {catalog.calibration&&<Alert severity="info">Escala por dos referencias confirmadas: {catalog.calibration.m_per_raw_unit.toPrecision(6)} m/unidad; coordenadas de overlay revertidas a unidad cruda original.</Alert>}
      <TextField label="Buscar texto o handle" value={query} onChange={e=>setQuery(e.target.value)}/>
      <Stack direction="row" spacing={1}><Button disabled={busy} onClick={()=>{setSelected(prev=>[...new Set([...prev,...visible.map(a=>a.anchor_id)])]);resetProposal();}}>Seleccionar puntos visibles</Button><Button disabled={busy} onClick={()=>{setSelected([]);resetProposal();}}>Limpiar</Button></Stack>
      <Box sx={{maxHeight:300,overflow:'auto'}}>{visible.map(a=><FormControlLabel sx={{display:'flex'}} key={a.anchor_id} control={<Checkbox checked={selected.includes(a.anchor_id)} disabled={busy} onChange={()=>{setSelected(prev=>prev.includes(a.anchor_id)?prev.filter(x=>x!==a.anchor_id):[...prev,a.anchor_id]);resetProposal();}}/>} label={a.text+' · '+a.handle+' · '+a.at_m.join(', ')+' m'}/>)}</Box>
      <Typography>{selected.length} puntos seleccionados.</Typography>
      <TextField select label="Especialidad de overlay" value={disc} disabled={busy} onChange={e=>{setDisc(e.target.value);resetProposal();}}>{disciplines.map(d=><MenuItem value={d} key={d}>{d}</MenuItem>)}</TextField>
      <Stack direction="row"><Button component="label" disabled={busy}>Biblioteca de símbolos<input hidden type="file" accept=".json" aria-label="Biblioteca para overlay de texto" onChange={async e=>{try{const f=e.target.files[0];if(!f||f.size>256*1024)throw new Error('Máximo 256 KB.');const v=JSON.parse(await f.text());if(!v||Array.isArray(v)||typeof v!=='object')throw new Error('Biblioteca inválida.');setLibrary(v);setSymbol('');resetProposal();}catch(err){setError(err.message);}}}/></Button><Button disabled={busy} onClick={()=>{setLibrary(demo);setSymbol('MARKER');resetProposal();}}>Usar marcador ilustrativo</Button></Stack>
      <TextField label="Símbolo de overlay" select value={symbol} disabled={busy} onChange={e=>{setSymbol(e.target.value);resetProposal();}}>{Object.keys(library).map(s=><MenuItem value={s} key={s}>{s}</MenuItem>)}</TextField>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>{[[dx,setDx,'Offset X (m)'],[dy,setDy,'Offset Y (m)'],[rotation,setRotation,'Rotación absoluta']].map(([v,set,l])=><TextField key={l} label={l} type="number" value={v} disabled={busy} onChange={e=>{set(e.target.value);resetProposal();}}/>)}</Stack>
      <TextField label="Fuente de decisión de overlay" value={source} disabled={busy} onChange={e=>{setSource(e.target.value);resetProposal();}}/>
      <TextField label="Proyecto de overlay" value={project} disabled={busy} onChange={e=>{setProject(e.target.value);resetProposal();}}/>
      <TextField label="Revisión de overlay" value={revision} disabled={busy} onChange={e=>{setRevision(e.target.value);resetProposal();}}/>
      <Button variant="contained" disabled={!valid||busy} onClick={()=>run('propose')}>Proponer símbolos separados</Button>
    </Stack></Paper>}
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{proposal.proposed} posiciones documentales sin verificación de recinto</Typography>
      <Box sx={{maxHeight:250,overflow:'auto'}}>{proposal.provenance.map(p=><Typography key={p.operation_id} variant="body2">{p.text} · {p.handle} · {p.anchor_m.join(', ')} → {p.proposed_m.join(', ')}</Typography>)}</Box>
      <Alert severity="warning">{proposal.limitations.join(' ')}</Alert>
      {proposal.source_analysis&&<Alert severity="warning">El DXF original conserva {proposal.source_analysis.metadata_warnings.length} problemas de metadatos y {proposal.source_analysis.reference_warnings.length} referencias observadas. El ZIP no es una reparación ni una certificación.</Alert>}
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo referencias y posiciones explícitas; revisaré el overlay alineado en CAD."/>
      <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Exportar overlay separado y original</Button>
    </Stack></Paper>}
  </Stack>;
}
