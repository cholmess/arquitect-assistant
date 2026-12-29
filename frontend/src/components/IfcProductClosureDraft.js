import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';

const ROLES={schedule:'Cuadro de equipos',boq:'Presupuesto / cubicación',spec_register:'Registro de especificaciones',native_dxf:'Atributos DXF nativos'};
const LENGTH=['explicit_length_value_changed','explicit_other_typed_length_changed'];
export function eligible(row,c){
  if(row.status!=='matched_changed'||row.before?.identity_status!=='unique'||row.after?.identity_status!=='unique'||row.before?.ifc_class!==row.after?.ifc_class)return false;
  if(c.kind==='metadata'&&c.status==='explicit_metadata_changed')return true;
  if(c.kind!=='length_fact'||!LENGTH.includes(c.status)||c.before?.value_m==null||c.after?.value_m==null||c.before?.value_ifc_type!==c.after?.value_ifc_type)return false;
  return c.before.scope!=='type'||(!row.changes.some(x=>x.field==='type_assignment')&&!row.unresolved.some(x=>x.field==='type_assignment'));
}
export const mappingFor=(row,c,i)=>({guid:row.guid,change_index:i,id:'',field:'',unit:'',required_roles:[],confirm_mapping:false,...(c.kind==='length_fact'?{formatted_old:'',formatted_new:''}:{})});
const keyFor=m=>m.guid+':'+m.change_index;
export default function IfcProductClosureDraft({report,baseline,current,coordinates,mappings,setMappings,disabled}){
  const [result,setResult]=useState(null),[raw,setRaw]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  // A result may only be downloaded if it still corresponds to the exact
  // author mapping that generated it, not stale edits or removed rows.
  const [submitted,setSubmitted]=useState('');
  const [copied,setCopied]=useState('');
  const valid=mappings.length>0&&mappings.every(m=>m.id.trim()&&m.field.trim()&&m.unit&&m.required_roles.length&&m.confirm_mapping);
  const edit=(i,patch)=>{setMappings(before=>before.map((m,j)=>i===j?{...m,...patch,confirm_mapping:patch.confirm_mapping===true}:m));setResult(null);setError('');};
  async function preview(){
    setBusy(true);setResult(null);setRaw('');setError('');setCopied('');
    try{
      const f=new FormData();f.append('baseline',baseline);f.append('current',current);
      f.append('confirm_common_coordinates',String(coordinates));f.append('confirmation_sha256',report.confirmation_sha256);
      const request=JSON.stringify(mappings);f.append('mappings_json',request);
      const r=await fetch('/api/v1/ifc-product-delta/closure-draft',{method:'POST',body:f});
      const text=await r.text();const body=JSON.parse(text);if(!r.ok)throw new Error(typeof body.detail==='string'?body.detail:'No se pudo verificar el borrador.');
      setResult(body);setRaw(text);setSubmitted(request);
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  function download(){
    const u=URL.createObjectURL(new Blob([raw],{type:'application/json'})),a=document.createElement('a');
    a.href=u;a.download='ifc-closure-draft.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
  }
  if(!mappings.length)return <Alert severity="info">En una diferencia IFC apta, selecciona «Mapear al cierre» para preparar una propuesta documental. No se trasladan cambios de geometría, clase, relaciones o datos ausentes.</Alert>;
  const exact=result&&submitted===JSON.stringify(mappings);
  async function copy(){try{await navigator.clipboard.writeText(JSON.stringify(result,null,2));setCopied('JSON copiado. Conserva también el archivo de evidencia.');}catch(e){setCopied('No se pudo copiar. Descarga el JSON y abre el archivo como texto.');}}
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Borrador de cierre de cambios IFC ({mappings.length}/100)</Typography>
    <Alert severity="warning">Elige equivalencia documental, unidad y roles explícitamente. No se infiere significado ni se aprueba el cambio. Las longitudes se convierten desde el valor numérico IFC parseado y factor decimal, sin redondeo; no es escritura STEP literal. El cierre compara texto exacto. Puedes declarar una representación decimal equivalente a la celda documental. Conserva el JSON como evidencia.</Alert>
    {mappings.map((m,i)=>{
      const row=report.products.find(p=>p.guid===m.guid),c=row.changes[m.change_index],length=c.kind==='length_fact';
      return <Paper key={keyFor(m)} variant="outlined" sx={{p:2}}><Stack spacing={1}>
        <Typography variant="subtitle2">{m.guid} · {c.field}</Typography>
        <Typography variant="caption">Anterior: {length?c.before?.raw_numeric_repr+' × '+c.before?.metres_per_unit_decimal+' m':JSON.stringify(c.before)} / Actual: {length?c.after?.raw_numeric_repr+' × '+c.after?.metres_per_unit_decimal+' m':JSON.stringify(c.after)}</Typography>
        <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <TextField label="ID canónico de equipo" value={m.id} disabled={busy||disabled} onChange={e=>edit(i,{id:e.target.value})}/>
          <TextField label="Campo canónico documental" value={m.field} disabled={busy||disabled} onChange={e=>edit(i,{field:e.target.value})}/>
          <TextField select label="Unidad documental" value={m.unit} disabled={busy||disabled} onChange={e=>edit(i,{unit:e.target.value})} sx={{minWidth:150}}>
            {(length?['m','cm','mm']:['texto']).map(u=><MenuItem value={u} key={u}>{u}</MenuItem>)}
          </TextField>
        </Stack>
        {length&&<Stack direction={{xs:'column',sm:'row'}} spacing={1}>
          <TextField fullWidth label="Texto anterior de celda (opcional)" helperText="Formato decimal equivalente, p. ej. 1,00. Vacío: valor decimal canónico." value={m.formatted_old||''} disabled={busy||disabled} onChange={e=>edit(i,{formatted_old:e.target.value})}/>
          <TextField fullWidth label="Texto nuevo de celda (opcional)" helperText="Debe ser el mismo valor IFC en la unidad elegida, sin redondeo." value={m.formatted_new||''} disabled={busy||disabled} onChange={e=>edit(i,{formatted_new:e.target.value})}/>
        </Stack>}
        <Box>{Object.entries(ROLES).map(([r,label])=><FormControlLabel key={r} control={<Checkbox checked={m.required_roles.includes(r)} disabled={busy||disabled} onChange={e=>edit(i,{required_roles:e.target.checked?[...m.required_roles,r]:m.required_roles.filter(x=>x!==r)})}/>} label={label}/>)}</Box>
        <FormControlLabel control={<Checkbox checked={m.confirm_mapping} disabled={busy||disabled} onChange={e=>edit(i,{confirm_mapping:e.target.checked})}/>} label="Confirmo este mapeo entre el dato IFC y el campo documental, incluida su representación textual (no aprobación técnica)."/>
        <Button disabled={busy||disabled} onClick={()=>{setMappings(before=>before.filter((_,j)=>j!==i));setResult(null);}}>Quitar del borrador</Button>
      </Stack></Paper>;
    })}
    <Button variant="contained" disabled={busy||disabled||!valid} onClick={preview}>Verificar borrador contra ambas fuentes IFC</Button>
    {error&&<Alert severity="error">{error}</Alert>}
    {exact&&<Stack spacing={1}>
      <Alert severity="success">Borrador verificado contra los dos IFC; sin aprobación.</Alert>
      {result.contract.changes.map((c,i)=><Typography key={i}>{c.id} · {c.field}: {c.old} → {c.new} {c.unit} · {c.required_roles.join(', ')}</Typography>)}
      <Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA de evidencia: {result.evidence_sha256}</Typography>
      <Button variant="contained" disabled={disabled||busy} onClick={download}>Descargar borrador JSON para Cierre de cambios</Button>
      <Button disabled={disabled||busy} onClick={copy}>Copiar JSON de importación</Button>{copied&&<Typography variant="caption">{copied}</Typography>}
      <Typography variant="caption">Importa el JSON en Cierre de cambios, declara archivos y columnas y obtén aprobación profesional antes de ejecutar. Conserva el sobre de evidencia original.</Typography>
    </Stack>}
  </Stack></Paper>;
}
