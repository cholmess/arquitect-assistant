import React,{useRef,useState} from 'react';
import {Alert,Box,Button,Chip,Divider,LinearProgress,Paper,Stack,Typography} from '@mui/material';
import {Link} from 'react-router-dom';

const paths={closure:'/cierre-cambios',gate:'/control-entrega'};
const labels={
  gate_package_review_required:'El control de entrega contiene pendientes, archivos no verificables o documentos sin vínculo.',
  missing_sheet_mapping:'Falta indicar la lámina afectada por este cambio.',
  missing_current_sheet:'La lámina indicada no existe en el registro actual.',
  stale_or_conflicting_sheet_revision:'La revisión declarada para el cambio no coincide con la revisión actual.',
  sheet_metadata_review_required:'El control de código y revisión de la lámina todavía tiene pendientes.',
  metadata_receipt_matches_current_register:'Código y revisión coinciden según el recibo del control.'
};
function download(data,name,mime){
  const url=URL.createObjectURL(new Blob([data],{type:mime})), a=document.createElement('a');
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function cellLocation(r){
  if(r.format==='dxf')return 'layout '+r.layout+' · INSERT '+r.insert_handle+' · ATTRIB '+r.attribute_tag+' ('+r.attribute_handle+')';
  if(r.format==='xlsx')return r.worksheet+'!'+r.cell_reference;
  if(r.format==='docx')return 'tabla '+r.table_index+' · fila '+r.table_row+' · columna '+r.cell_column+' ('+r.cell_reference+')';
  return 'registro '+r.record+' · '+r.column;
}
function FileInput({label,accept,value,disabled,onChange,description}){
  return <Box sx={{p:1.5,border:'1px solid',borderColor:'divider',borderRadius:2}}>
    <Typography fontWeight={600}>{label}</Typography>
    <Typography variant="body2" color="text.secondary" sx={{mb:1}}>{description}</Typography>
    <Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} spacing={1}>
      <Button variant="outlined" component="label" disabled={disabled}>Seleccionar archivo<input hidden disabled={disabled} type="file" aria-label={label} accept={accept} onChange={e=>onChange(e.target.files[0]||null)}/></Button>
      <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{value?.name||'Sin archivo'}</Typography>
    </Stack>
  </Box>;
}
export default function ReleaseLedger(){
  const [files,setFiles]=useState({closure:null,gate:null,register:null,mapping:null});
  const [report,setReport]=useState(null),[template,setTemplate]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const epoch=useRef(0);
  const change=(key,value)=>{epoch.current++;setFiles(f=>({...f,[key]:value,...(key==='closure'?{mapping:null}: {})}));setReport(null);setError('');if(key==='closure')setTemplate(null);};
  const complete=Object.values(files).every(Boolean);
  async function run(action){
    const version=epoch.current;setBusy(action);setError('');if(action==='build')setReport(null);
    try{
      const form=new FormData();
      if(action==='template')form.append('closure',files.closure);
      else Object.entries(files).forEach(([key,value])=>form.append(key,value));
      const res=await fetch('/api/v1/release-ledger/'+action,{method:'POST',body:form});
      const body=await res.json();
      if(version!==epoch.current)return;
      if(!res.ok)throw new Error(typeof body.detail==='string'?body.detail:'No se pudo verificar la evidencia.');
      if(action==='template')setTemplate(body);
      else setReport(body);
    }catch(e){if(version===epoch.current)setError(e.message);}
    finally{setBusy('');}
  }
  const m=report?.manifest;
  return <Stack spacing={2.5}>
    <Paper sx={{p:{xs:2,sm:3},color:'white',bgcolor:'#102b47',borderRadius:3}}>
      <Typography variant="overline">Expediente de cambio · entrega documental</Typography>
      <Typography variant="h4" gutterBottom>Une el cambio con los planos que toca</Typography>
      <Typography sx={{color:'#c7d8e9'}}>Reconcilia el cierre de cuadros de especialidades con el control de entrega PDF/DXF. Deja una lista verificable de lo que falta revisar antes de emitir.</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1} sx={{mt:2}}><Button color="inherit" variant="outlined" component={Link} to={paths.closure}>1. Cierre tabular</Button><Button color="inherit" variant="outlined" component={Link} to={paths.gate}>2. Control de entrega</Button></Stack>
    </Paper>
    <Alert severity="warning">El registro reúne evidencia, no aprueba una emisión. Relee las copias tabulares y los ATTRIB del DXF de cierre (original y copia) mediante adaptadores validados; comprueba hashes y consistencia del recibo PDF/DXF contra el registro actual, sin volver a abrir los planos vinculados por el control de entrega. Los hashes de recibos no autentican su origen. El contenido real de cada lámina afectada requiere revisión humana.</Alert>
    <Paper variant="outlined" sx={{p:{xs:1.5,sm:2}}}><Stack spacing={1.5}>
      <Typography variant="h6">1. Evidencias y alcance declarado</Typography>
      <FileInput label="ZIP de cierre de cambios" accept=".zip" value={files.closure} disabled={!!busy} description="Archivo exportado por Cierre de cambios, con recibo y copias CSV, XLSX, DOCX o DXF (original DXF incluido si aplica)." onChange={v=>change('closure',v)}/>
      <FileInput label="JSON de control de entrega" accept=".json" value={files.gate} disabled={!!busy} description="Reporte actual descargado de Control de entrega, con inventario y vínculos; repite el control si el recibo es anterior." onChange={v=>change('gate',v)}/>
      <FileInput label="Registro actual de láminas" accept=".csv" value={files.register} disabled={!!busy} description="Misma versión exacta del registro autorizado que se usó en el control. Si cambió, repite ese control." onChange={v=>change('register',v)}/>
      <Divider/>
      <Typography fontWeight={700}>2. Declara qué plano debe reflejar cada cambio</Typography>
      <Typography variant="body2" color="text.secondary">Completa el código y la revisión esperada por cambio. Repite una fila para vincular otra lámina. No se infieren vínculos automáticamente.</Typography>
      <Button variant="outlined" disabled={!files.closure||!!busy} onClick={()=>run('template')}>Preparar plantilla de vínculos</Button>
      {template&&<Alert severity="info" action={<Button color="inherit" onClick={()=>download('\ufeff'+template.mapping_template_csv,'vinculos-cambio-lamina.csv','text/csv;charset=utf-8')}>Descargar CSV</Button>}>{template.changes} {template.changes===1?'cambio':'cambios'} en el recibo. Completa su alcance documental.</Alert>}
      <FileInput label="Vínculos cambio a lámina" accept=".csv" value={files.mapping} disabled={!!busy} description="CSV con canonical_id, field, sheet_id y sheet_revision." onChange={v=>change('mapping',v)}/>
      <Button variant="contained" size="large" disabled={!complete||!!busy} onClick={()=>run('build')}>Preparar expediente de cambio</Button>
      {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    </Stack></Paper>
    {m&&<Stack spacing={2}>
      <Alert severity={m.status==='blocked'?'error':'warning'}>
        <Typography fontWeight={700}>{m.status==='blocked'?'Expediente bloqueado: faltan evidencias o hay discrepancias':'Evidencias conciliadas: falta revisar el contenido real de los planos'}</Typography>
        <Typography variant="body2">No existe aprobación automática. El expediente identifica exactamente qué tiene que comprobar el profesional.</Typography>
      </Alert>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1.5}>
        <Typography variant="h6">3. Estado de la revisión</Typography>
        <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
          <Chip label={m.counts.changes+(m.counts.changes===1?' cambio':' cambios')}/>
          <Chip color="info" label={m.counts.role_checks+(m.verification_boundaries?.native_dxf_source_output_bytes_rechecked?' dependencias documentales verificadas':' dependencias tabulares verificadas')}/>
          <Chip label={m.counts.metadata_matched_links+(m.counts.metadata_matched_links===1?' vínculo de metadatos coincide':' vínculos de metadatos coinciden')}/>
          <Chip color="warning" label={m.counts.drawing_content_reviewed+' planos revisados en contenido'}/>
          <Chip color={m.counts.blockers?'error':'default'} label={m.counts.blockers+' bloqueos'}/>
        </Stack>
        <Typography variant="body2">Aprobación tabular declarada: {m.approval.declared_by} · {m.approval.reference} (identidad no autenticada).</Typography>
        {m.blockers.map((b,i)=><Alert key={i} severity="error">{labels[b.reason]||b.reason}{b.canonical_id&&' '+b.canonical_id+' · '+b.field}{b.sheet_id&&' · '+b.sheet_id}{b.current_revision&&' · revisión actual '+b.current_revision}</Alert>)}
        {m.tabular_warnings?.length>0&&<Alert severity="warning">Los documentos conservan celdas originales que pueden interpretarse como fórmulas. Consulta advertencias detalladas en el expediente.</Alert>}
      </Stack></Paper>
      {m.cases.map(c=><Paper key={c.canonical_id+'-'+c.field} variant="outlined" sx={{p:2}}><Stack spacing={1.2}>
        <Typography fontWeight={700}>{c.canonical_id} · {c.field}</Typography>
        <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{c.old} → <strong>{c.new}</strong> ({c.unit})</Typography>
        <Typography variant="overline" color="text.secondary">{c.native_dxf_attribute_status?'Dependencias documentales · relectura de copias y ATTRIB':'Dependencias tabulares · relectura de las copias'}</Typography>
        {c.native_dxf_attribute_status&&<Alert severity="info">Fuente y copia DXF de cierre verificadas byte por byte fuera de los textos ATTRIB autorizados. No equivale a revisión de contenido de las láminas vinculadas.</Alert>}
        {c.roles.map(r=><Typography key={r.role} variant="body2" sx={{overflowWrap:'anywhere'}}>{r.role} · {r.file} · {cellLocation(r)}: {r.observed} {r.observed_unit}</Typography>)}
        <Divider/>
        <Typography variant="overline" color="text.secondary">Láminas afectadas · revisión de contenido pendiente</Typography>
        {!c.sheet_links.length&&<Alert severity="error">Sin vínculo declarado.</Alert>}
        {c.sheet_links.map(l=><Paper key={l.sheet_id} variant="outlined" sx={{p:1.5,bgcolor:'#f8fafc'}}><Stack spacing={.5}>
          <Typography fontWeight={700}>{l.sheet_id} · REV {l.declared_revision}{l.discipline?' · '+l.discipline:''}</Typography>
          <Typography variant="body2">{labels[l.metadata_status]||l.metadata_status}</Typography>
          {l.evidence&&Object.entries(l.evidence).map(([fmt,e])=><Typography variant="body2" key={fmt} sx={{overflowWrap:'anywhere'}}>{fmt.toUpperCase()} · {e.filename||'archivo pendiente'} · {e.page?'página '+e.page:e.layout||''}</Typography>)}
          <Chip size="small" color="warning" label="Contenido del plano: no revisado" sx={{alignSelf:'flex-start'}}/>
          <Typography variant="body2" color="text.secondary">{l.next_action}</Typography>
        </Stack></Paper>)}
      </Stack></Paper>)}
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
        <Typography variant="h6">4. Expediente para revisión profesional</Typography>
        <Typography variant="body2">El JSON conserva las evidencias y hashes exactos. La lista CSV incluye una fila por vínculo, el archivo/página/layout y campos en blanco para responsable, decisión y referencia de evidencia. Completar la lista no equivale a firma ni aprobación.</Typography>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <Button variant="contained" onClick={()=>download(report.manifest_json,'expediente-cambio.json','application/json')}>Descargar expediente JSON</Button>
          <Button variant="outlined" onClick={()=>download('\ufeff'+report.checklist_csv,'revision-planos.csv','text/csv;charset=utf-8')}>Descargar lista de revisión CSV</Button>
        </Stack>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Hash del expediente: {m.manifest_sha256}</Typography>
      </Stack></Paper>
    </Stack>}
  </Stack>;
}
