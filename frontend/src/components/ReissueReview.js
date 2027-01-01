import React,{useState} from 'react';
import {Alert,Box,Button,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const states={new_pair_found:'Par nuevo localizado (texto nativo)',old_pair_found:'Par anterior localizado',mixed_pairs:'Coexisten ambos pares',ambiguous_pairs:'Múltiples coincidencias',pair_not_located:'No localizado: revisar',pdf_not_assigned:'PDF sin vincular'};

export default function ReissueReview(){
  const [archive,setArchive]=useState(null),[inventory,setInventory]=useState(null),[files,setFiles]=useState([]),[mapping,setMapping]=useState({}),[report,setReport]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const clear=()=>{setReport(null);setError('');};
  async function run(action){
    setBusy(true);setError('');
    try{
      const form=new FormData();
      form.append('archive',archive);
      if(action!=='inspect'){
        const selected=Object.fromEntries(Object.entries(mapping).filter(([,v])=>v));
        files.filter(f=>Object.values(selected).includes(f.name)).forEach(f=>form.append('files',f));
        form.append('manifest',JSON.stringify(selected));
      }
      const res=await fetch('/api/v1/cad-revision/reissue/'+action,{method:'POST',body:form});
      if(!res.ok){const d=await res.json();throw new Error(typeof d.detail==='string'?d.detail:'No se pudo verificar el paquete.');}
      if(action==='package'){const u=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=u;a.download='reemision-para-revision.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
      else if(action==='inspect'){setInventory(await res.json());setMapping({});setReport(null);}
      else setReport(await res.json());
    }catch(e){setError(e.message);if(action==='verify')setReport(null);}finally{setBusy(false);}
  }
  const chosen=Object.values(mapping).filter(Boolean);
  const valid=chosen.length>0&&new Set(chosen).size===chosen.length;
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Preparar reemisión para revisión</Typography><Typography color="text.secondary">Reúne las copias DXF seleccionadas y las impresiones PDF que generó el equipo; contrasta pares ID + etiqueta de la documentación.</Typography></Box>
    <Alert severity="warning">No emite ni certifica planos. Verifica consistencia interna del ZIP y texto nativo exacto en PDF, no visibilidad, geometría, calidad de impresión ni identidad espacial. La aprobación sigue siendo profesional.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar ZIP de revisión CAD<input type="file" hidden accept=".zip" aria-label="ZIP de revisión CAD" onChange={e=>{setArchive(e.target.files[0]||null);setInventory(null);setMapping({});setFiles([]);clear();}}/></Button>
      <Typography variant="body2">{archive?.name||'ZIP descargado de CAD o Cuadros.'}</Typography>
      <Button onClick={()=>run('inspect')} disabled={!archive||busy}>Releer copia CAD y selección</Button>
      {inventory&&<>
        <Typography variant="body2">{inventory.outputs.length} copias, {inventory.unselected_proposals} propuestas no seleccionadas y {inventory.reported_blockers} bloqueos declarados.</Typography>
        <Button component="label" variant="outlined" disabled={busy}>Cargar impresiones PDF<input type="file" hidden multiple accept=".pdf" aria-label="Impresiones PDF" onChange={e=>{setFiles(Array.from(e.target.files));setMapping({});clear();}}/></Button>
        {inventory.outputs.map(o=><TextField key={o.source_file} select label={'PDF de '+o.source_file} value={mapping[o.source_file]||''} disabled={busy} onChange={e=>{setMapping(prev=>({...prev,[o.source_file]:e.target.value}));clear();}}>
          <MenuItem value="">Sin vínculo</MenuItem>{files.map((f,i)=><MenuItem value={f.name} key={i}>{f.name}</MenuItem>)}
        </TextField>)}
        {new Set(chosen).size!==chosen.length&&<Alert severity="warning">No reutilices un PDF para dos copias.</Alert>}
        <Button variant="contained" disabled={!valid||busy} onClick={()=>run('verify')}>Contrastar impresiones y preparar paquete</Button>
      </>}
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<Stack spacing={2}>
      <Typography variant="h6">Resultados de contraste</Typography>
      {Object.entries(report.summary).map(([k,n])=><Typography key={k} variant="body2">{states[k]}: {n}</Typography>)}
      {report.results.map(r=><Paper variant="outlined" key={r.proposal_id} sx={{p:2}}>
        <Typography fontWeight={600}>{r.source_file} · {r.id} · {r.before} → {r.after}</Typography>
        <Typography variant="body2">{states[r.status]}</Typography>
        {[...r.evidence_new,...r.evidence_old].map((e,i)=><Typography variant="caption" display="block" key={i}>{e.file}, página {e.page}: {e.text} · caja {e.bbox_pt.join(', ')}</Typography>)}
      </Paper>)}
      {report.pdfs.map(p=><Typography key={p.file} variant="caption">{p.file}: {p.pages_without_native_text.length} páginas sin texto nativo de {p.pages}</Typography>)}
      <Alert severity="warning">{report.unselected_proposals} no seleccionadas · {report.reported_blockers} bloqueos. {report.limitations.join(' ')}</Alert>
      <Button variant="contained" disabled={busy} onClick={()=>run('package')}>Descargar paquete para revisión humana</Button>
    </Stack>}
  </Stack>;
}
