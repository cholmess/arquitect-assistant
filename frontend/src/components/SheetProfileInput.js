import React,{useState} from 'react';
import {Alert,Button,Paper,Stack,TextField,Typography} from '@mui/material';
const codes={arquitectura:'ARQ',estructura:'EST',electricidad:'ELE',alcantarillado:'ALC',agua_potable:'AP',hvac:'HVAC',calefaccion:'CAL',ventilacion:'VEN',gas:'GAS',telecomunicaciones:'TEL',residuos:'RES',aguas_lluvias:'ALL',incendios:'INC',otra:'OTR'};
export default function SheetProfileInput({levels,disciplines,disabled,onApply,onDirty=()=>{}}){
  const [raw,setRaw]=useState(''),[active,setActive]=useState(null),[error,setError]=useState('');
  function apply(v){
    try{
      const p=JSON.parse(v);
      if(!p||p.schema!=='office-sheet-profile/v1'||!Array.isArray(p.sheets))throw new Error('Perfil de oficina inválido.');
      onApply(p);onDirty(false);setActive(p);setError('');
    }catch(e){setError(e.message);}
  }
  function example(){
    const ds=[...new Set(disciplines.filter(Boolean))];
    const x={schema:'office-sheet-profile/v1',project_code:'DEMO-01',project_title:'Proyecto ejemplo (editar)',office:'Oficina ejemplo (editar)',purpose:'Coordinacion en borrador',
      sheets:levels.filter(l=>l.level.trim()).flatMap((l,i)=>(ds.length?ds:['arquitectura']).map(d=>({level:l.level,discipline:d,sheet_id:(codes[d]||'DOC')+'-'+String(i+1).padStart(2,'0'),title:'Planta '+d,revision:'A',date:new Date().toISOString().slice(0,10),prepared_by:'Equipo de ejemplo (editar)'})))};
    setRaw(JSON.stringify(x,null,2));onDirty(true);setError('');
  }
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={1}>
    <Typography variant="h6">Registro de láminas y viñeta (opcional)</Typography>
    <Typography variant="body2">Declara códigos únicos por nivel y especialidad, título, revisión individual, fecha y responsable de preparación. Perfil genérico de oficina, no formato oficial ni firma profesional.</Typography>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      <Button disabled={disabled} onClick={example}>Preparar plantilla editable</Button>
      <Button component="label" disabled={disabled}>Cargar perfil JSON<input hidden type="file" accept=".json" aria-label="Perfil de láminas de oficina" onChange={async e=>{try{const f=e.target.files[0];if(!f||f.size>256*1024)throw new Error('Máximo 256 KB.');setRaw(await f.text());onDirty(true);setError('');}catch(err){setError(err.message);}}}/></Button>
      {(active||raw)&&<Button disabled={disabled} onClick={()=>{onApply(null);onDirty(false);setActive(null);setRaw('');}}>Descartar perfil y borrador</Button>}
    </Stack>
    {raw&&<><TextField label="Registro y viñeta JSON" multiline minRows={5} maxRows={15} value={raw} disabled={disabled} onChange={e=>{setRaw(e.target.value);onDirty(true);setError('');}}/><Button disabled={disabled} variant="outlined" onClick={()=>apply(raw)}>Aplicar registro de oficina</Button></>}
    {active&&<Alert severity="info">{active.sheets.length} registros aplicados. Si modificas el texto, aplica de nuevo antes de generar.</Alert>}
    {error&&<Alert severity="error">{error}</Alert>}
  </Stack></Paper>;
}
