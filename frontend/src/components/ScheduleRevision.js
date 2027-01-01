import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';

const empty={block:'',id_tag:'',label_tag:'',aliases:'',prefixFrom:'',prefixTo:''};
const reason={alias_collision:'Alias en colisión',unsupported_file:'Archivo no compatible',not_located:'No localizado',duplicate_id:'ID repetido',unexpected_value:'Valor anterior discordante',already_current:'Ya actualizado',unsupported_attribute:'Atributo no compatible'};

export default function ScheduleRevision(){
  const [sources,setSources]=useState({baseline:null,current:null});
  const [files,setFiles]=useState([]);
  const [mapping,setMapping]=useState({});
  const [discovery,setDiscovery]=useState(null);
  const [report,setReport]=useState(null);
  const [approved,setApproved]=useState([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [done,setDone]=useState(false);
  const [ifcConfirmed,setIfcConfirmed]=useState(false);
  function reset(all=false){setReport(null);setApproved([]);setError('');setDone(false);if(all)setDiscovery(null);}
  function assign(name,values){setMapping(prev=>({...prev,[name]:{...prev[name],...values}}));reset();}
  function getConfig(){
    return Object.fromEntries(files.map(f=>{
      const {aliases,prefixFrom,prefixTo,...schema}=mapping[f.name];
      const pairs=aliases.trim()?aliases.trim().split(/\r?\n/).map(x=>x.trim().split('=')):[];
      if(pairs.some(p=>p.length!==2||!p[0].trim()||!p[1].trim())||new Set(pairs.map(p=>p[0].trim())).size!==pairs.length)throw new Error('Alias inválidos; usa una relación ID fuente=ID local por línea, sin repetir.');
      if(Boolean(prefixFrom.trim())!==Boolean(prefixTo.trim()))throw new Error('Declara ambos prefijos o deja ambos vacíos.');
      return [f.name,{...schema,aliases:Object.fromEntries(pairs.map(p=>p.map(v=>v.trim()))),...(prefixFrom.trim()?{prefix:{from:prefixFrom.trim(),to:prefixTo.trim()}}:{})}];
    }));
  }
  async function run(action){
    setBusy(true);setError('');setDone(false);
    if(action!=='apply'){setReport(null);setApproved([]);}
    try{
      const form=new FormData();
      form.append('baseline',sources.baseline);form.append('current',sources.current);
      files.forEach(f=>form.append('files',f));
      if(action!=='discover')form.append('manifest',JSON.stringify({mappings:getConfig(),confirm_ifc_metadata:ifcConfirmed,...(action==='apply'?{approved_ids:approved}:{})}));
      const res=await fetch('/api/v1/cad-revision/schedule/'+action,{method:'POST',body:form});
      if(!res.ok){const d=await res.json();throw new Error(typeof d.detail==='string'?d.detail:'No se pudo procesar.');}
      if(action==='discover')setDiscovery(await res.json());
      else if(action==='preview')setReport(await res.json());
      else{const url=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=url;a.download='copias-dxf-cuadro.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setDone(true);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const ready=sources.baseline&&sources.current&&files.length&&!busy;
  const isIfc=[sources.baseline,sources.current].every(f=>f?.name.toLowerCase().endsWith('.ifc'));
  const configured=ready&&(!isIfc||ifcConfirmed)&&files.every(f=>mapping[f.name]?.block&&mapping[f.name]?.id_tag&&mapping[f.name]?.label_tag);
  const delta=report?.source_delta||discovery?.source;
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Propagar cambios de cuadro de recintos</Typography><Typography color="text.secondary">Deriva correcciones de textos a partir de dos versiones de una fuente declarada y esquemas de especialidad.</Typography></Box>
    <Alert severity="warning">Solo documentación: dos CSV UTF-8 con columnas id,label o dos modelos IFC STEP de arquitectura con IfcSpace.Name y LongName explícitos. No es conversión DWG. Los esquemas sugeridos y alias requieren confirmación humana. No genera instalaciones ni modifica geometría, altas o bajas de recintos.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">1. Dos versiones del cuadro autorizado</Typography>
      {Object.entries({baseline:'Cuadro anterior CSV',current:'Cuadro nuevo CSV'}).map(([key,label])=><Box key={key}><Button component="label" variant="outlined" disabled={busy}>{label.replace(' CSV',' CSV/IFC')}<input aria-label={label} hidden type="file" accept=".csv,.ifc" onChange={e=>{setSources(prev=>({...prev,[key]:e.target.files[0]||null}));setIfcConfirmed(false);reset(true);}}/></Button> {sources[key]?.name}</Box>)}
      <Typography variant="h6">2. Planos de especialidades DXF</Typography>
      <Button component="label" variant="outlined" disabled={busy}>Cargar DXF de especialidades<input aria-label="DXF de especialidades" type="file" multiple hidden accept=".dxf" onChange={e=>{const list=Array.from(e.target.files);setFiles(list);setMapping(Object.fromEntries(list.map(f=>[f.name,{...empty}])));reset(true);}}/></Button>
      <Button disabled={!ready} onClick={()=>run('discover')} variant="contained">Detectar cambios y sugerir esquemas</Button>
      {delta&&<Box><Typography variant="body2">{delta.changes.length} cambios de etiqueta · {delta.added_ids.length} altas · {delta.removed_ids.length} bajas (no editables).</Typography>{delta.changes.map(c=><Typography variant="body2" key={c.id}>{c.id}: {c.before} → {c.after}</Typography>)}</Box>}
      {discovery&&<Alert severity="info">{discovery.warning}</Alert>}
      {delta?.kind==='ifc_space_name_longname'&&<Alert severity="warning">{delta.warning} · {delta.baseline_spaces}/{delta.current_spaces} recintos de origen · {delta.excluded.length} registros/identidades excluidos. {delta.excluded.map((v,i)=><Typography key={i} variant="caption" display="block">{v.id||v.baseline?.id||v.current?.id||v.guid||'Sin ID'} · {v.reason}</Typography>)}</Alert>}
      {isIfc&&<FormControlLabel control={<Checkbox disabled={busy} checked={ifcConfirmed} onChange={e=>{setIfcConfirmed(e.target.checked);reset();}}/>} label="Confirmo que Name es el ID de recinto y LongName la etiqueta autorizada de arquitectura."/>}
      {files.map((f,i)=><Paper variant="outlined" key={i} sx={{p:2}}><Stack spacing={1}>
        <Typography fontWeight={600}>{f.name}</Typography>
        {discovery?.files.find(x=>x.file===f.name)?.candidates.map(c=><Button key={[c.block,c.id_tag,c.label_tag].join('|')} disabled={busy} variant="outlined" onClick={()=>assign(f.name,{block:c.block,id_tag:c.id_tag,label_tag:c.label_tag})}>Usar {c.block} / {c.id_tag} / {c.label_tag} ({c.matching_pairs} pares)</Button>)}
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>{[['block','Bloque'],['id_tag','Tag ID'],['label_tag','Tag etiqueta']].map(([key,label])=><TextField key={key} label={label+' '+(i+1)} value={mapping[f.name]?.[key]||''} disabled={busy} onChange={e=>assign(f.name,{[key]:e.target.value})}/>)}</Stack>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}><TextField label={'Prefijo fuente '+(i+1)} value={mapping[f.name]?.prefixFrom||''} disabled={busy} onChange={e=>assign(f.name,{prefixFrom:e.target.value})}/><TextField label={'Prefijo local '+(i+1)} value={mapping[f.name]?.prefixTo||''} disabled={busy} onChange={e=>assign(f.name,{prefixTo:e.target.value})}/></Stack>
        <Typography variant="caption">Opcional: sustitución literal declarada (R- → SAN-). IDs que no coinciden se conservan; alias explícitos tienen prioridad. Revisa cada propuesta.</Typography>
        <TextField multiline rows={2} label={'Alias ID fuente=ID local '+(i+1)} value={mapping[f.name]?.aliases||''} disabled={busy} onChange={e=>assign(f.name,{aliases:e.target.value})} helperText="Opcional; una correspondencia explícita por línea."/>
      </Stack></Paper>)}
      <Button variant="contained" disabled={!configured} onClick={()=>run('preview')}>Confirmar esquemas y generar propuestas</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Stack spacing={2}>
      <Typography variant="h6">3. Propuestas derivadas de la fuente ({report.proposals.length})</Typography>
      {report.proposals.map(p=><Paper key={p.proposal_id} variant="outlined" sx={{p:2}}>
        <FormControlLabel control={<Checkbox disabled={busy} checked={approved.includes(p.proposal_id)} onChange={()=>{setApproved(prev=>prev.includes(p.proposal_id)?prev.filter(x=>x!==p.proposal_id):[...prev,p.proposal_id]);setDone(false);}}/>} label={p.file+' · '+p.canonical_id+' → '+p.local_id+' · '+p.before+' → '+p.after}/>
        <Typography variant="caption" display="block">{p.source.ifc_identity?'IFC '+p.source.ifc_identity.guid+' · STEP #'+p.source.ifc_identity.baseline_step_id+'/#'+p.source.ifc_identity.current_step_id:'Fuente filas '+p.source.before_row+'/'+p.source.after_row} · DXF atributo {p.attribute_handle} · huella {p.sha256.slice(0,12)}</Typography>
      </Paper>)}
      <Typography variant="h6">Casos no resueltos</Typography>
      {report.blockers.map((b,i)=><Typography variant="body2" key={i}>{b.file} {b.id||''}: {reason[b.reason]||b.reason}{b.actual?' ('+b.actual+')':''}</Typography>)}
      {report.coverage.map((c,i)=><Typography variant="body2" key={i}>{c.file}: {c.unkeyed_matching_blocks} sin ID, {c.matching_blocks_outside_modelspace} fuera de modelspace.</Typography>)}
      <Alert severity="warning">{report.limitations.join(' ')}</Alert>
      <Button variant="contained" disabled={!approved.length||busy} onClick={()=>run('apply')}>Descargar copias seleccionadas ({approved.length})</Button>
      {done&&<Alert severity="success">ZIP generado con copias DXF y auditoría de fuente y mapeo; revisa en CAD.</Alert>}
    </Stack>}
  </Stack>;
}
