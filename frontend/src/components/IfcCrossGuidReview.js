import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,Paper,Stack,TextField,Typography} from '@mui/material';

const REASONS={missing_or_unsupported_exact_tag:'Tag ausente/no admitido',tag_not_globally_unique:'Tag no único entre todos los elementos',no_exact_unmatched_counterpart:'Sin contraparte exacta no observada',
  ambiguous_unmatched_tag:'Tag de contraparte ambiguo',exact_tag_different_ifc_class:'Tag exacto pero clase diferente',global_tag_evidence_not_same_unmatched_occurrence:'Evidencia global no coincide'};
function Hash({label,value}){return <Typography variant="caption" sx={{overflowWrap:'anywhere'}} display="block">{label}: {value}</Typography>;}
function Evidence({value}){return <Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',m:0,maxHeight:200,overflow:'auto'}}>{JSON.stringify(value,null,2)}</Typography>;}
function download(raw,name){const url=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export default function IfcCrossGuidReview({report,baseline,current,disabled}){
  const [candidates,setCandidates]=useState(null),[mappings,setMappings]=useState({}),[actor,setActor]=useState(''),[result,setResult]=useState(null),
    [busy,setBusy]=useState(false),[error,setError]=useState(''),[page,setPage]=useState(25),[unpairedLimit,setUnpairedLimit]=useState(15),
    [candidateRaw,setCandidateRaw]=useState(''),[resultRaw,setResultRaw]=useState('');
  const selected=Object.values(mappings);
  const enabled=Boolean(report?.baseline?.register_sha256&&report?.current?.register_sha256&&report?.confirmation_sha256&&baseline&&current&&!disabled&&!busy);
  const valid=selected.length>0&&selected.length<=100&&actor.trim()&&selected.every(m=>m.confirm_mapping&&m.note.trim());
  function resetDecision(){setResult(null);setResultRaw('');setError('');}
  function choose(c,on){
    resetDecision();
    setMappings(old=>{const next={...old};if(on){next[c.candidate_sha256]={candidate_sha256:c.candidate_sha256,before_guid:c.before.guid,after_guid:c.after.guid,confirm_mapping:true,note:''};}
      else delete next[c.candidate_sha256];return next;});
  }
  function note(c,text){resetDecision();setMappings(old=>({...old,[c.candidate_sha256]:{...old[c.candidate_sha256],note:text}}));}
  async function run(action){
    setBusy(true);setError('');setResult(null);setResultRaw('');
    if(action==='candidates'){setCandidates(null);setCandidateRaw('');setMappings({});setPage(25);setUnpairedLimit(15);}
    try{
      const f=new FormData();f.append('baseline',baseline);f.append('current',current);f.append('scope_profile',report.scope_profile||'products');
      f.append('confirm_common_coordinates',String(report.common_coordinates_confirmed===true));f.append('baseline_register_sha256',report.baseline.register_sha256);
      f.append('current_register_sha256',report.current.register_sha256);f.append('comparison_sha256',report.confirmation_sha256);
      if(action==='declare'){f.append('candidate_report_sha256',candidates.candidate_report_sha256);f.append('declared_by',actor.trim());f.append('mappings_json',JSON.stringify(selected.map(m=>({...m,note:m.note.trim()}))));}
      const r=await fetch('/api/v1/ifc-cross-guid/'+action,{method:'POST',body:f});const raw=await r.text();const data=JSON.parse(raw);
      if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo releer evidencia Tag.');
      if(action==='candidates'){setCandidates(data);setCandidateRaw(raw);}else{setResult(data);setResultRaw(raw);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const noCounterpart=(report?.coverage?.observed_only_before||0)+(report?.coverage?.observed_only_after||0);
  if(!enabled&&!candidates&&!busy&&!report?.baseline?.register_sha256)return null;
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Candidatos de identidad declarada entre GUID distintos</Typography>
    <Alert severity="warning">Tag exacto y único en todas las ocurrencias IfcProduct (incluidos proxies), misma clase exacta, sólo GUID no observados en la contraparte. No prueba identidad estable, creación ni eliminación. No se modifica el ledger original ni se genera contrato de cierre.</Alert>
    <Typography variant="body2">{noCounterpart} observaciones sin contraparte por GUID en la comparación original. Puedes releer ambos IFC para buscar candidatos Tag, incluidas colisiones con clases excluidas.</Typography>
    <Button variant="outlined" disabled={!enabled||noCounterpart===0} onClick={()=>run('candidates')}>Buscar candidatos Tag exactos</Button>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {candidates&&<Stack spacing={2}>
      <Typography variant="subtitle2">{candidates.coverage.candidate_pairs} pares candidatos · {candidates.coverage.unpaired_before} anteriores y {candidates.coverage.unpaired_after} actuales sin candidato</Typography>
      <Hash label="SHA informe de candidatos" value={candidates.candidate_report_sha256}/>
      <Typography variant="caption">Ocurrencias IFC escaneadas para unicidad global: {candidates.sources.baseline.ifc_products_scanned??candidates.sources.baseline.ifc_elements_scanned} anteriores / {candidates.sources.current.ifc_products_scanned??candidates.sources.current.ifc_elements_scanned} actuales.</Typography>
      <Button disabled={busy||disabled} onClick={()=>download(candidateRaw,'ifc-candidatos-tag.json')}>Descargar candidatos sin declarar</Button>
      {candidates.candidates.slice(0,page).map(c=><Paper key={c.candidate_sha256} variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
        <Typography fontWeight={600}>{c.tag} · {c.before.ifc_class}</Typography>
        <Typography variant="caption">Anterior: #{c.before.step_id} · {c.before.guid} · {c.before.name||'Sin nombre'}</Typography>
        <Typography variant="caption">Actual: #{c.after.step_id} · {c.after.guid} · {c.after.name||'Sin nombre'}</Typography>
        <Typography variant="caption">Tag global: {c.global_tag_before.count} referencia anterior / {c.global_tag_after.count} actual; no autentica equivalencia.</Typography>
        <FormControlLabel control={<Checkbox checked={Boolean(mappings[c.candidate_sha256])} disabled={busy||disabled||(!mappings[c.candidate_sha256]&&selected.length>=100)} onChange={e=>choose(c,e.target.checked)}/>} label="Declaro vínculo documental entre estas dos ocurrencias (no identidad certificada)."/>
        {mappings[c.candidate_sha256]&&<TextField fullWidth label={'Evidencia o motivo del vínculo '+c.tag} value={mappings[c.candidate_sha256].note} disabled={busy||disabled} onChange={e=>note(c,e.target.value)} inputProps={{maxLength:1000}} multiline/>}
      </Stack></Paper>)}
      {candidates.candidates.length>page&&<Button disabled={busy} onClick={()=>setPage(p=>p+25)}>Ver más candidatos</Button>}
      {candidates.unpaired.length>0&&<Stack spacing={1}>
        <Typography variant="subtitle2">Observaciones que se mantienen sin vínculo</Typography>
        <Typography variant="caption">{Object.entries(candidates.coverage.unpaired_reasons).map(([k,n])=>(REASONS[k]||k)+': '+n).join(' · ')}</Typography>
        {candidates.unpaired.slice(0,unpairedLimit).map((u,i)=><Paper variant="outlined" key={i} sx={{p:1}}>
          <Typography variant="body2">{u.side==='before'?'Anterior':'Actual'} · {u.identity.ifc_class} · {u.identity.tag||'Sin Tag'} · {REASONS[u.reason]||u.reason}</Typography>
          <Typography variant="caption">GUID {u.identity.guid} · STEP #{u.identity.step_id}</Typography>
        </Paper>)}
        {candidates.unpaired.length>unpairedLimit&&<Button onClick={()=>setUnpairedLimit(x=>x+15)}>Ver más sin vínculo</Button>}
      </Stack>}
      {candidates.candidates.length>0&&<>
        <TextField label="Responsable que declara los vínculos" value={actor} disabled={busy||disabled} onChange={e=>{resetDecision();setActor(e.target.value);}} inputProps={{maxLength:120}}/>
        <Button variant="contained" disabled={!enabled||!valid} onClick={()=>run('declare')}>Reverificar y comparar pares declarados ({selected.length}/100)</Button>
      </>}
    </Stack>}
    {result&&<Stack spacing={1}>
      <Alert severity="info">Comparación separada de {result.coverage.declared_pairs} pares declarados; {result.coverage.changes} hechos detectados y {result.coverage.unresolved} pendientes. Ledger original intacto.</Alert>
      <Hash label="SHA comparación declarada" value={result.declared_report_sha256}/>
      {result.declared_pairs.map(row=><Paper variant="outlined" key={row.row_sha256} sx={{p:1.5}}>
        <Typography variant="subtitle2">{row.candidate.tag} · {row.candidate.before.ifc_class} · {row.comparison_status==='declared_pair_with_detected_changes'?'Diferencias documentales':'Sin diferencias documentales detectadas'}</Typography>
        <Typography variant="caption">Declaración: {row.declared_mapping.note}</Typography>
        <Evidence value={{metadata_and_length_changes:row.metadata_and_length_changes,unresolved_evidence:row.unresolved_evidence}}/>
      </Paper>)}
      <Button variant="contained" disabled={busy||disabled} onClick={()=>download(resultRaw,'ifc-comparacion-pares-declarados.json')}>Descargar comparación de pares declarados</Button>
    </Stack>}
  </Stack></Paper>;
}
