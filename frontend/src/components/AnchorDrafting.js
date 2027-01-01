import React,{useState} from 'react';
import SheetProfileInput from './SheetProfileInput';
import RoomSchedule from './RoomSchedule';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const disciplines=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
const demoLibrary={DEMO_TERMINAL:[{kind:'circle',center:[0,0],radius:.1},{kind:'polyline',points:[[-.1,0],[.1,0]],closed:false}]};
export default function AnchorDrafting(){
  const [model,setModel]=useState(null),[levels,setLevels]=useState([{level:'N1',section_z:'1.2',band_bottom:'0',band_top:'3'}]),
        [catalog,setCatalog]=useState(null),[selected,setSelected]=useState([]),[search,setSearch]=useState(''),[library,setLibrary]=useState({}),[symbol,setSymbol]=useState(''),
        [disc,setDisc]=useState('electricidad'),[kind,setKind]=useState('symbol'),[label,setLabel]=useState('{name} {label}'),[dx,setDx]=useState('0'),[dy,setDy]=useState('0'),[rotation,setRotation]=useState('0'),
        [project,setProject]=useState('Proyecto documental'),[revision,setRevision]=useState('A'),[source,setSource]=useState(''),[scale,setScale]=useState(100),[paper,setPaper]=useState('A3'),
        [proposal,setProposal]=useState(null),[savedRules,setSavedRules]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [profile,setProfile]=useState(null),[profileDirty,setProfileDirty]=useState(false);
  const resetProposal=()=>{setProposal(null);setSavedRules(null);setConfirmed(false);setError('');};
  const resetCatalog=()=>{setCatalog(null);setSelected([]);resetProposal();};
  const change=(setter,value)=>{setter(value);resetProposal();};
  const config=()=>({levels:levels.map(l=>({...l,section_z:Number(l.section_z),band_bottom:Number(l.band_bottom),band_top:Number(l.band_top)})),...(profile?{sheet_profile:profile}:{})});
  async function run(action,build){
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('model',model);f.append('manifest',JSON.stringify(config()));
      if(action!=='catalog'){
        const rule={id_prefix:'RULE',kind,discipline:disc,anchor_ids:selected,offset_m:[Number(dx),Number(dy)],source_ref:source,
                    ...(kind==='symbol'?{symbol,rotation_deg:Number(rotation)}:{template:label})};
        const req=action==='export'?savedRules:{schema:'anchor-rules/v1',catalog_sha256:catalog.catalog_sha256,project,revision,scale,paper,symbols:library,rules:[rule]};
        f.append('rules',JSON.stringify(req));
        if(action==='export'){f.append('confirmation_sha256',proposal.confirmation_sha256);f.append('build',String(build));}
        else{setSavedRules(req);setConfirmed(false);setProposal(null);}
      }
      const r=await fetch('/api/v1/plan-compiler/anchors/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar.');}
      if(action==='catalog'){setCatalog(await r.json());setSelected([]);resetProposal();}
      else if(action==='propose')setProposal(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download=build?'planos-anclados-borrador.zip':'overlay-contract.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const filtered=catalog?.anchors.filter(a=>[a.name,a.label,a.level,a.guid].some(v=>String(v||'').toLowerCase().includes(search.toLowerCase())))||[];
  const valid=!profileDirty&&model&&levels.every(l=>l.level.trim()&&[l.section_z,l.band_bottom,l.band_top].every(v=>v.trim()&&Number.isFinite(Number(v)))&&Number(l.band_bottom)<Number(l.section_z)&&Number(l.section_z)<Number(l.band_top));
  const ready=catalog&&selected.length&&source.trim()&&project.trim()&&revision.trim()&&[dx,dy,rotation].every(v=>v.trim()&&Number.isFinite(Number(v)))&&(kind==='label'?label.trim():symbol);
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Producción por anclajes de recintos IFC</Typography><Typography color="text.secondary">Selecciona recintos de geometría existente y aplica repetidamente una regla documental explícita, sin teclear todas las coordenadas.</Typography></Box>
    <Alert severity="warning">El punto interior del recinto no es una ubicación de ingeniería validada. No determina cantidad, ubicación deseable, circuitos, conectividad, seguridad ni requerimientos. Debes aportar selección y símbolo/regla aprobados.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar IFC arquitectura<input type="file" hidden accept=".ifc" aria-label="IFC para anclajes" onChange={e=>{setModel(e.target.files[0]||null);resetCatalog();}}/></Button>
      {model&&<Typography>{model.name}</Typography>}
      {levels.map((l,i)=><Stack key={i} spacing={1}>
        {Object.entries({level:'Nivel ID',section_z:'Corte Z',band_bottom:'Banda inferior Z',band_top:'Banda superior Z'}).map(([k,v])=><TextField key={k} label={v+' '+(i+1)} value={l[k]} type={k==='level'?'text':'number'} disabled={busy} onChange={e=>{setLevels(prev=>prev.map((x,n)=>n===i?{...x,[k]:e.target.value}:x));resetCatalog();}}/>)}
        <Button disabled={busy||levels.length===1} onClick={()=>{setLevels(prev=>prev.filter((_,n)=>n!==i));resetCatalog();}}>Quitar nivel</Button>
      </Stack>)}
      <Button disabled={busy||levels.length>=8} onClick={()=>{setLevels(prev=>[...prev,{level:'N'+(prev.length+1),section_z:'',band_bottom:'',band_top:''}]);resetCatalog();}}>Agregar nivel</Button>
      <SheetProfileInput levels={levels} disciplines={['arquitectura',disc]} disabled={busy} onDirty={v=>{setProfileDirty(v);if(v)resetCatalog();}} onApply={p=>{setProfile(p);resetCatalog();}}/>
      <Button variant="contained" disabled={!valid||busy} onClick={()=>run('catalog')}>Extraer catálogo de recintos</Button>
    </Stack></Paper>
    {catalog&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{catalog.anchors.length} anclajes · {catalog.omitted.length} registros omitidos</Typography>
      <TextField label="Buscar recinto o nivel" value={search} onChange={e=>setSearch(e.target.value)}/>
      <Stack direction="row" spacing={1}><Button disabled={busy} onClick={()=>{setSelected(prev=>[...new Set([...prev,...filtered.map(a=>a.anchor_id)])]);resetProposal();}}>Seleccionar visibles</Button><Button disabled={busy} onClick={()=>{setSelected([]);resetProposal();}}>Limpiar selección</Button></Stack>
      <Box sx={{maxHeight:350,overflow:'auto'}}>{filtered.map(a=><FormControlLabel key={a.anchor_id} control={<Checkbox checked={selected.includes(a.anchor_id)} disabled={busy} onChange={()=>{setSelected(prev=>prev.includes(a.anchor_id)?prev.filter(x=>x!==a.anchor_id):[...prev,a.anchor_id]);resetProposal();}}/>} label={a.level+' · '+(a.name||a.guid)+' · '+(a.label||'Sin nombre')+' · '+a.position_m.join(', ')} sx={{display:'flex'}}/>)}</Box>
      <Typography>{selected.length} seleccionados explícitamente.</Typography>
      <TextField select label="Especialidad de regla" value={disc} disabled={busy} onChange={e=>change(setDisc,e.target.value)}>{disciplines.map(d=><MenuItem value={d} key={d}>{d}</MenuItem>)}</TextField>
      <TextField select label="Tipo de regla" value={kind} disabled={busy} onChange={e=>change(setKind,e.target.value)}><MenuItem value="symbol">Símbolo de biblioteca</MenuItem><MenuItem value="label">Etiqueta documental</MenuItem></TextField>
      {kind==='symbol'?<>
        <Stack direction="row" spacing={1}>
          <Button component="label" disabled={busy}>Biblioteca JSON<input hidden type="file" accept=".json" aria-label="Biblioteca de símbolos JSON" onChange={async e=>{try{const f=e.target.files[0];if(!f||f.size>256*1024)throw new Error('Máximo 256 KB.');const v=JSON.parse(await f.text());if(!v||Array.isArray(v)||typeof v!=='object')throw new Error('Biblioteca debe ser un objeto JSON.');setLibrary(v);setSymbol('');resetProposal();}catch(e){setError(e.message);}}}/></Button>
          <Button disabled={busy} onClick={()=>{setLibrary(demoLibrary);setSymbol('DEMO_TERMINAL');resetProposal();}}>Usar símbolo ilustrativo</Button>
        </Stack>
        <TextField select label="Símbolo declarado" value={symbol} disabled={busy} onChange={e=>change(setSymbol,e.target.value)}><MenuItem value="">Selecciona</MenuItem>{Object.keys(library).map(s=><MenuItem key={s} value={s}>{s}</MenuItem>)}</TextField>
        <TextField label="Rotación absoluta (grados)" type="number" value={rotation} disabled={busy} onChange={e=>change(setRotation,e.target.value)}/>
      </>:<TextField label="Plantilla ({name}, {label})" value={label} disabled={busy} onChange={e=>change(setLabel,e.target.value)}/>}
      <Stack direction="row" spacing={1}><TextField label="Offset X (m)" type="number" value={dx} disabled={busy} onChange={e=>change(setDx,e.target.value)}/><TextField label="Offset Y (m)" type="number" value={dy} disabled={busy} onChange={e=>change(setDy,e.target.value)}/></Stack>
      <TextField label="Fuente de decisión aprobada" value={source} disabled={busy} onChange={e=>change(setSource,e.target.value)}/>
      <TextField label="Proyecto" value={project} disabled={busy} onChange={e=>change(setProject,e.target.value)}/>
      <TextField label="Revisión" value={revision} disabled={busy} onChange={e=>change(setRevision,e.target.value)}/>
      <TextField select label="Papel" value={paper} disabled={busy} onChange={e=>change(setPaper,e.target.value)}>{['A3','A2','A1'].map(v=><MenuItem value={v} key={v}>{v}</MenuItem>)}</TextField>
      <TextField select label="Escala de plano" value={scale} disabled={busy} onChange={e=>change(setScale,Number(e.target.value))}>{[20,25,50,75,100,150,200,250,500].map(v=><MenuItem value={v} key={v}>1:{v}</MenuItem>)}</TextField>
      <Button variant="contained" disabled={!ready||busy} onClick={()=>run('propose')}>Proponer colocaciones ancladas</Button>
    </Stack></Paper>}
    {catalog&&<RoomSchedule model={model} config={config()} catalog={catalog}/>}
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
      <Typography variant="h6">{proposal.proposed}/{proposal.requested} colocaciones propuestas; {proposal.blocked.length} bloqueadas</Typography>
      <Box sx={{maxHeight:300,overflow:'auto'}}>{proposal.provenance.map(v=><Typography variant="body2" key={v.operation_id}>{v.level} · GUID {v.guid} · {v.position_m.join(', ')} · {v.operation_id}</Typography>)}
      {proposal.blocked.map((v,i)=><Typography color="error" variant="body2" key={i}>{v.guid} · {v.reason}</Typography>)}</Box>
      <Alert severity="warning">{proposal.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo estas colocaciones documentales y revisaré su validez profesional."/>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <Button disabled={!confirmed||busy} onClick={()=>run('export',false)}>Exportar contrato anclado</Button>
        <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export',true)}>Producir paquete IFC + símbolos</Button>
      </Stack>
    </Stack></Paper>}
  </Stack>;
}
