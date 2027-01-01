import React,{useState} from 'react';
import {Alert,Box,Button,Chip,Divider,LinearProgress,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material';

const FILES=[
  ['baseline','IFC anterior original','.ifc',16],
  ['current','IFC actual original','.ifc',16],
  ['draft','Borrador IFC JSON guardado','.json',2],
  ['closure','ZIP de cierre documental emitido','.zip',16]
];
const LABELS={all_exact_mappings_match:'Todos los mapeos seleccionados reproducidos y vinculados',matched_with_unlinked_changes:'Mapeos seleccionados coinciden; hay cambios aprobados sin vínculo IFC',mapping_mismatch:'Los IFC se reprodujeron, pero hay mapeos cambiados o ausentes'};
const ROW_STATUS={exact_mapping_match:'Mapeo exacto',mapping_changed:'Mapeo cambiado',missing_in_approved_contract:'Ausente del contrato declarado'};
const PIN=/^[a-f0-9]{64}$/;
function Hash({label,value}){return <Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>{label}: {value||'—'}</Typography>;}
function Roles({roles}){
  if(!roles?.length)return <Typography variant="caption">Sin copias vinculadas a esta fila.</Typography>;
  return <TableContainer component={Paper} variant="outlined"><Table size="small"><TableHead><TableRow>
    {['Rol / celda exacta','Valor previo declarado / releído DXF','Valor en copia releída','Unidad','SHA de copia'].map(h=><TableCell key={h}>{h}</TableCell>)}
  </TableRow></TableHead><TableBody>{roles.map(r=><TableRow key={r.role}>
    <TableCell>{r.native_reference}</TableCell><TableCell>{r.prior_declared_observed}{r.original_document_reread?" · fuente DXF releída":""}</TableCell><TableCell>{r.observed_value}</TableCell>
    <TableCell>{r.observed_unit}</TableCell><TableCell sx={{overflowWrap:'anywhere',maxWidth:250}}>{r.output_sha256}</TableCell>
  </TableRow>)}</TableBody></Table></TableContainer>;
}
export default function IfcClosureVerification(){
  const [files,setFiles]=useState({}),[expectedDraft,setExpectedDraft]=useState(''),[expectedContract,setExpectedContract]=useState(''),
    [busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState(null),[raw,setRaw]=useState(''),[visible,setVisible]=useState(20);
  function clear(){setResult(null);setRaw('');setError('');setVisible(20);}
  function choose(key,file,max){
    clear();
    if(file&&(file.size>max*1024**2||file.size===0)){setFiles(old=>({...old,[key]:null}));setError('Archivo vacío o superior a '+max+' MB.');return;}
    setFiles(old=>({...old,[key]:file||null}));
  }
  const pinsOK=(!expectedDraft.trim()||PIN.test(expectedDraft.trim()))&&(!expectedContract.trim()||PIN.test(expectedContract.trim()));
  const ready=FILES.every(([key])=>files[key])&&pinsOK&&!busy;
  async function run(){
    clear();setBusy(true);
    try{
      const body=new FormData();FILES.forEach(([key])=>body.append(key,files[key]));
      body.append('expected_draft_sha256',expectedDraft.trim());body.append('expected_contract_sha256',expectedContract.trim());
      const response=await fetch('/api/v1/ifc-closure-verification/verify',{method:'POST',body});
      const text=await response.text();const payload=JSON.parse(text);
      if(!response.ok)throw new Error(typeof payload.detail==='string'?payload.detail:'No fue posible reproducir la evidencia.');
      setResult(payload);setRaw(text);
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  function download(){
    const blob=new Blob([raw],{type:'application/json'});
    const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ifc-cierre-procedencia-verificada.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Reverificar origen IFC y cierre documental</Typography><Typography color="text.secondary">Reabre las dos fuentes IFC y las copias documentales emitidas. Compara el borrador conservado, los cambios declarados y las celdas reales, sin inferir equivalencia técnica.</Typography></Box>
    <Alert severity="warning">No certifica ingeniería, firma ni permiso. Se releen copias CSV/XLSX/DOCX emitidas y, si se declaró, fuente/copia de atributos DXF. No se relee Office anterior, PDF ni contenido gráfico técnico. Los archivos no se guardan como proyecto ni se modifican.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      {FILES.map(([key,label,accept,max])=><Stack key={key} direction={{xs:'column',sm:'row'}} spacing={1} alignItems={{sm:'center'}}>
        <Button component="label" variant="outlined" disabled={busy}>{label}<input type="file" hidden aria-label={label} accept={accept} onChange={e=>choose(key,e.target.files[0],max)}/></Button>
        <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{files[key]?.name||'Sin archivo'} · máximo {max} MB</Typography>
      </Stack>)}
      <Divider/><Typography variant="subtitle2">SHA-256 conservados previamente (opcional)</Typography>
      <TextField label="SHA del borrador IFC esperado" value={expectedDraft} disabled={busy} onChange={e=>{clear();setExpectedDraft(e.target.value);}} inputProps={{maxLength:64}} helperText="Si lo guardaste por separado antes del cierre. No autentica el autor."/>
      <TextField label="SHA del contrato de cierre esperado" value={expectedContract} disabled={busy} onChange={e=>{clear();setExpectedContract(e.target.value);}} inputProps={{maxLength:64}} helperText="El SHA mostrado por Cierre de cambios; si lo guardaste por separado."/>
      {!pinsOK&&<Alert severity="error">Los SHA deben tener 64 caracteres hexadecimales en minúscula.</Alert>}
      <Button variant="contained" disabled={!ready} onClick={run}>Releer IFC y comprobar copias emitidas</Button>
    </Stack></Paper>
    {busy&&<LinearProgress aria-label="Relectura de ambas fuentes y copias"/>}{error&&<Alert severity="error">{error}</Alert>}
    {result&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Alert severity={result.all_draft_changes_match&&result.all_approved_changes_linked?'success':'warning'}>{LABELS[result.status]||result.status}. No equivale a aprobación profesional.</Alert>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <Chip color="success" variant="outlined" label="IFC fuentes releídas"/><Chip color="success" variant="outlined" label="Copias emitidas releídas"/><Chip variant="outlined" label="Identidad no autenticada"/>
      </Stack>
      <Typography variant="body2">{result.coverage.exact_mapping_matches}/{result.coverage.draft_changes} mapeos seleccionados exactos; {result.coverage.changed_or_missing_mappings} cambiados o ausentes; {result.coverage.unlinked_approved_changes} cambios aprobados sin vínculo IFC; {result.coverage.output_roles_rechecked} roles/celdas releídos.</Typography>
      <Typography variant="subtitle2">Procedencia reproducida</Typography>
      {result.sources.map(s=><Box key={s.side} sx={{overflowWrap:'anywhere'}}><Typography variant="body2">{s.side==='baseline'?'Anterior':'Actual'}: {s.declared_filename} · {s.bytes} bytes</Typography>
        {!s.filename_matches&&<Typography variant="caption" color="warning.main">Nombre cargado distinto: {s.uploaded_filename}. SHA de bytes coincide; el cálculo usa el nombre declarado.</Typography>}
        <Hash label="SHA IFC" value={s.source_sha256}/><Hash label="SHA registro" value={s.register_sha256}/></Box>)}
      <Hash label="SHA comparación IFC" value={result.comparison_sha256}/><Hash label="SHA borrador reproducido" value={result.recomputed_draft_sha256}/>
      <Hash label="SHA contrato declarado" value={result.closure_contract_sha256}/><Hash label="SHA recibo de cierre" value={result.closure_receipt_sha256}/>
      <Typography variant="caption">SHA conservado del borrador: {result.draft_pin_supplied?'comparado':'no suministrado'} · SHA conservado del contrato: {result.contract_pin_supplied?'comparado':'no suministrado'}.</Typography>
      <Typography variant="subtitle2">Decisiones declaradas, no autenticadas</Typography>
      <Typography variant="body2">Mapeo documental confirmado en el borrador. Coordenadas comunes declaradas: {result.manual_declarations.common_coordinates_declared?'sí':'no'}. Profesional declarado: {result.manual_declarations.approval_declared_by} · referencia: {result.manual_declarations.approval_reference}.</Typography>
      <Divider/><Typography variant="h6">Mapeos de hechos IFC</Typography>
      {result.mapped_changes.slice(0,visible).map(row=><Paper key={row.canonical_id+'::'+row.field} variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
        <Typography fontWeight={600}>{row.canonical_id} · {row.field}</Typography>
        <Chip size="small" color={row.output_proof_for_exact_ifc_mapping?'success':'warning'} variant="outlined" label={ROW_STATUS[row.status]||row.status}/>
        <Typography variant="body2">IFC mapeado: {row.expected.old} → {row.expected.new} {row.expected.unit} · GUID {row.source_evidence.mapping.guid}</Typography>
        <Typography variant="caption">STEP ocurrencia anterior #{row.source_evidence.before_identity.step_id} / actual #{row.source_evidence.after_identity.step_id} · {row.source_evidence.ifc_change.field}</Typography>
        <Hash label="SHA fila IFC reproducida" value={row.recomputed_row_sha256}/>
        {row.differing_fields.length>0&&<Alert severity="warning">Campos distintos: {row.differing_fields.join(', ')}. Las copias siguientes corresponden al contrato declarado, no a este cambio IFC exacto.</Alert>}
        <Roles roles={row.closure_output_proof}/><Typography variant="caption">{row.manual_action}</Typography>
      </Stack></Paper>)}
      {result.mapped_changes.length>visible&&<Button onClick={()=>setVisible(n=>n+20)}>Ver más mapeos</Button>}
      {result.unlinked_approved_changes.length>0&&<Stack spacing={1}><Typography variant="h6">Cambios aprobados sin origen IFC vinculado</Typography>
        {result.unlinked_approved_changes.slice(0,visible).map(row=><Paper key={row.approved.id+'::'+row.approved.field} variant="outlined" sx={{p:1}}><Typography>{row.approved.id} · {row.approved.field}: {row.approved.old} → {row.approved.new} {row.approved.unit}</Typography><Roles roles={row.closure_output_proof}/><Typography variant="caption">{row.manual_action}</Typography></Paper>)}
        {result.unlinked_approved_changes.length>visible&&<Button onClick={()=>setVisible(n=>n+20)}>Ver más cambios sin vínculo</Button>}
      </Stack>}
      <Alert severity="info">{result.unsupported.join(' ')}</Alert>
      <Hash label="SHA paquete de evidencia" value={result.evidence_packet_sha256}/>
      <Button variant="contained" onClick={download}>Descargar paquete JSON de procedencia</Button>
    </Stack></Paper>}
  </Stack>;
}
