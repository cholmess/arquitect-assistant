import React,{useState} from 'react';
import IfcProductClosureDraft,{eligible,mappingFor} from './IfcProductClosureDraft';
import IfcCrossGuidReview from './IfcCrossGuidReview';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material';

const LABELS={matched_changed:'Coincidencia con diferencias',matched_no_detected_changes:'Sin diferencias detectadas',observed_only_before:'Sólo observado en fuente anterior',
  observed_only_after:'Sólo observado en fuente actual',identity_blocked:'Identidad bloqueada'};
const PAGE=20;

function Evidence({value}){return <Typography component="pre" variant="caption" sx={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',m:0,maxHeight:250,overflow:'auto'}}>{JSON.stringify(value,null,2)}</Typography>;}

export default function IfcProductDelta(){
  const [baseline,setBaseline]=useState(null),[current,setCurrent]=useState(null),[coordinates,setCoordinates]=useState(false),[busy,setBusy]=useState(false),
    [error,setError]=useState(''),[report,setReport]=useState(null),[confirmed,setConfirmed]=useState(false),
    [status,setStatus]=useState('changed'),[query,setQuery]=useState(''),[page,setPage]=useState(0),[expanded,setExpanded]=useState(null);
  const [mappings,setMappings]=useState([]),[scope,setScope]=useState("products"),[classFilter,setClassFilter]=useState("");
  const metadataOnly=scope==="authored_elements";
  const reset=()=>{setMappings([]);setReport(null);setConfirmed(false);setPage(0);setExpanded(null);setError('');};
  async function run(action){
    if(action==='preview'){reset();}
    setBusy(true);setError('');
    try{
      const f=new FormData();f.append('baseline',baseline);f.append('current',current);f.append('confirm_common_coordinates',String(coordinates));f.append('scope_profile',scope);
      if(action==='export')f.append('confirmation_sha256',report.confirmation_sha256);
      const r=await fetch('/api/v1/ifc-product-delta/'+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo comparar versiones IFC.');}
      if(action==='preview')setReport(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='ifc-product-revision.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const rows=(report?.products||[]).filter(r=>{
    const matchesStatus=status==='all'||(status==='changed'&&r.status!=='matched_no_detected_changes')||(status==='pending'&&r.unresolved.length>0)||r.status===status;
    const matchesQuery=!query||[r.guid,JSON.stringify(r.before),JSON.stringify(r.after),...r.changes.map(c=>c.field),...r.unresolved.map(c=>c.reason)].join(' ').toLocaleLowerCase().includes(query.toLocaleLowerCase());
    const classes=[r.before,r.after].flat().filter(Boolean).map(p=>p.ifc_class);
    return matchesStatus&&matchesQuery&&(!classFilter||classes.includes(classFilter));
  });
  return <Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Comparar revisiones de productos IFC</Typography><Typography color="text.secondary">Registro de cambios explícitos de productos, tipos, dimensiones, recinto/nivel y orígenes. Identidad por GUID exacto y clase.</Typography></Box>
    <Alert severity="warning">Ausencias indican «no observado» dentro del alcance, no creación o eliminación comprobada. Sin diferencias detectadas no equivale a igual geometría o ingeniería. No hay inferencia por nombre, proximidad ni cambio de dimensiones faltantes.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" disabled={busy}>Fuente anterior<input type="file" accept=".ifc" hidden aria-label="IFC anterior de productos" onChange={e=>{setBaseline(e.target.files[0]||null);reset();}}/></Button>
      {baseline&&<Typography>{baseline.name}</Typography>}
      <Button component="label" disabled={busy}>Fuente actual<input type="file" accept=".ifc" hidden aria-label="IFC actual de productos" onChange={e=>{setCurrent(e.target.files[0]||null);reset();}}/></Button>
      {current&&<Typography>{current.name}</Typography>}
      <TextField select label="Alcance IFC de comparación" value={scope} disabled={busy} onChange={e=>{setScope(e.target.value);setCoordinates(false);setClassFilter('');reset();}}>
        <MenuItem value="products">Productos y equipos (alcance habitual)</MenuItem>
        <MenuItem value="authored_elements">Elementos clasificados arquitectura/estructura/MEP (sólo metadatos)</MenuItem>
      </TextField>
      {metadataOnly?<Alert severity="info">Perfil ampliado: compara únicamente metadatos, longitudes tipadas y vínculos IFC explícitos. Sin proxies, aperturas, ensamblajes, coordenadas ni puente de cierre.</Alert>:<FormControlLabel control={<Checkbox disabled={busy} checked={coordinates} onChange={e=>{setCoordinates(e.target.checked);reset();}}/>} label="Confirmo mismo marco de coordenadas; comparar también orígenes y giros válidos."/>}
      {!metadataOnly&&!coordinates&&<Alert severity="info">Sin confirmar marco común se comparan metadatos y relaciones, pero no coordenadas.</Alert>}
      <Button variant="contained" disabled={!baseline||!current||busy} onClick={()=>run('preview')}>Comparar registros de productos</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {report&&<>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
        <Typography variant="h6">{report.changed_facts} hechos con diferencias detectadas</Typography>
        {report.scope_profile&&<Typography>Perfil clasificado: {report.baseline.scope_coverage.included_occurrences}/{report.baseline.scope_coverage.observed_ifc_elements} anteriores · {report.current.scope_coverage.included_occurrences}/{report.current.scope_coverage.observed_ifc_elements} actuales. Clases excluidas en evidencia JSON.</Typography>}
        {Object.entries(report.coverage).map(([k,v])=><Typography key={k}>{v} · {LABELS[k]||k}</Typography>)}
        <Typography>{report.unresolved_comparisons} comparaciones irresueltas (faltantes, ambigüedad u origen no comparable).</Typography>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Fuente anterior {report.baseline.source_file}: {report.baseline.source_sha256}</Typography>
        <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>Fuente actual {report.current.source_file}: {report.current.source_sha256}</Typography>
        <Alert severity="warning">{report.limitations.join(' ')}</Alert>
        <Typography variant="caption">En Excel importa identificadores GUID, SHA y códigos como Texto desde Datos &gt; Desde texto/CSV. No abras directamente un CSV que pueda redondear o eliminar ceros.</Typography>
        <FormControlLabel control={<Checkbox disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>} label="He revisado el alcance y quiero exportar las diferencias y pendientes, sin asumir aprobación."/>
        <Button variant="contained" disabled={!confirmed||busy} onClick={()=>run('export')}>Exportar historial de productos (CSV + evidencia JSON)</Button>
      </Stack></Paper>
      <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
        <Typography variant="h6">Explorar diferencias por instancia</Typography>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <TextField select label="Estado de comparación" value={status} onChange={e=>{setStatus(e.target.value);setPage(0);setExpanded(null);}} disabled={busy} sx={{minWidth:250}}>
            <MenuItem value="changed">Cambios y bloqueados</MenuItem><MenuItem value="all">Todas las instancias</MenuItem><MenuItem value="pending">Con evidencia irresuelta</MenuItem>{Object.entries(LABELS).map(([k,v])=><MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <TextField fullWidth label="Buscar GUID, nombre, campo o razón" disabled={busy} value={query} onChange={e=>{setQuery(e.target.value);setPage(0);setExpanded(null);}}/>
        </Stack>
        {metadataOnly&&<TextField select label="Clase exacta IFC" value={classFilter} onChange={e=>{setClassFilter(e.target.value);setPage(0);setExpanded(null);}} disabled={busy} sx={{maxWidth:300}}>
          <MenuItem value="">Todas las clases detectadas</MenuItem>{Array.from(new Set(report.products.flatMap(r=>[r.before,r.after].flat().filter(Boolean).map(p=>p.ifc_class)))).sort().map(c=><MenuItem value={c} key={c}>{c}</MenuItem>)}
        </TextField>}
        <Typography>{rows.length} resultados</Typography>
        <TableContainer><Table size="small"><TableHead><TableRow>{['GUID / identidad','Estado','Hechos / pendientes','Evidencia'].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead>
          <TableBody>{rows.slice(page*PAGE,(page+1)*PAGE).map((r,i)=>{
            const id=page*PAGE+i;return <React.Fragment key={id}>
              <TableRow><TableCell><Typography variant="body2">{r.guid||'GUID ausente'}</Typography><Typography variant="caption">{r.before?.name||r.after?.name||'—'}</Typography>{metadataOnly&&<Typography variant="caption" display="block">{[r.before,r.after].flat().filter(Boolean).map(p=>p.ifc_class).filter((v,i,a)=>a.indexOf(v)===i).join(" / ")}</Typography>}</TableCell>
                <TableCell>{LABELS[r.status]||r.status}</TableCell><TableCell>{r.changes.length} / {r.unresolved.length}</TableCell>
                <TableCell><Button size="small" onClick={()=>setExpanded(expanded===id?null:id)}>{expanded===id?'Ocultar':'Ver'} evidencia</Button></TableCell></TableRow>
              {expanded===id&&<TableRow><TableCell colSpan={4}><Stack spacing={1}>
                {r.changes.map((c,j)=><Paper key={j} variant="outlined" sx={{p:1}}><Typography variant="subtitle2">{c.field} · {c.status}</Typography><Stack direction={{xs:'column',sm:'row'}} spacing={2}><Box sx={{flex:1}}><Typography variant="caption">Anterior</Typography><Evidence value={c.before}/></Box><Box sx={{flex:1}}><Typography variant="caption">Actual</Typography><Evidence value={c.after}/></Box></Stack>{!metadataOnly&&eligible(r,c)?<Button size="small" disabled={busy||mappings.length>=100||mappings.some(m=>m.guid===r.guid&&m.change_index===j)} onClick={()=>setMappings(before=>[...before,mappingFor(r,c,j)])}>Mapear al cierre</Button>:<Typography variant="caption">No trasladable automáticamente a un campo documental.</Typography>}</Paper>)}
                {r.unresolved.map((u,j)=><Typography variant="caption" display="block" key={j}>{u.field}: {u.reason}</Typography>)}
                <Typography variant="caption">Identidad anterior / actual</Typography><Evidence value={{before:r.before,after:r.after}}/>
              </Stack></TableCell></TableRow>}
            </React.Fragment>;
          })}</TableBody>
        </Table></TableContainer>
        <Stack direction="row"><Button disabled={page===0} onClick={()=>{setPage(p=>p-1);setExpanded(null);}}>Anterior</Button><Typography sx={{alignSelf:'center'}}>Página {page+1} / {Math.max(1,Math.ceil(rows.length/PAGE))}</Typography><Button disabled={(page+1)*PAGE>=rows.length} onClick={()=>{setPage(p=>p+1);setExpanded(null);}}>Siguiente</Button></Stack>
      </Stack></Paper>
      <IfcCrossGuidReview key={"cross-"+report.confirmation_sha256} report={report} baseline={baseline} current={current} disabled={busy}/>
      {!metadataOnly&&<IfcProductClosureDraft key={report.confirmation_sha256} report={report} baseline={baseline} current={current} coordinates={coordinates} mappings={mappings} setMappings={setMappings} disabled={busy}/>}
    </>}
  </Stack>;
}
