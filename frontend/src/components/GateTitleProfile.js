import React,{useEffect,useRef,useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,Paper,Stack,Typography} from '@mui/material';
import {readFile} from './dossierModel';
import {importGateTitleProfile} from './gateTitleProfileModel';

export default function GateTitleProfile({ready,disabled,onApply}){
 const [open,setOpen]=useState(false),[profile,setProfile]=useState(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const epoch=useRef(0),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;epoch.current++;};},[]);
 async function choose(file){
  const n=++epoch.current;setProfile(null);setConfirmed(false);setNotice('');setError('');setBusy(true);
  try{if(!file)return;if(file.size<1||file.size>16*1024)throw new Error('Selecciona un perfil JSON de hasta 16 KB.');
   const p=await importGateTitleProfile(await readFile(file,true));
   if(mounted.current&&epoch.current===n)setProfile(p);
  }catch(e){if(mounted.current&&epoch.current===n)setError(e.message);}
  finally{if(mounted.current&&epoch.current===n)setBusy(false);}
 }
 function apply(){
  if(!ready||disabled||busy||!profile||!confirmed)return;
  setError('');setNotice('');
  try{onApply(profile.config);setConfirmed(false);setNotice('Se copiaron únicamente los siete campos de viñeta. Puedes editarlos; ejecuta el control estricto sobre los archivos actuales. Si cambias las fuentes, vuelve a confirmar el perfil.');}
  catch(e){setError(e.message);}
 }
 return <Paper component="section" aria-label="Perfil reutilizable de viñeta" variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
  <Typography fontWeight={700}>Opcional · reutiliza campos de una viñeta</Typography>
  <Typography variant="body2" color="text.secondary">Si tu oficina repite una plantilla PDF/DXF, puedes evitar declarar de nuevo las cajas y tags. No se reutilizan archivos, códigos, revisiones, vínculos ni aprobaciones.</Typography>
  <Button variant="outlined" aria-expanded={open} aria-controls="gate-profile-fields" disabled={disabled||busy} onClick={()=>setOpen(v=>!v)}>{open?'Ocultar perfil de viñeta':'Abrir perfil reutilizable de viñeta'}</Button>
  {open&&<Box id="gate-profile-fields"><Stack spacing={1.2}>
   {!ready&&<Alert severity="info">Selecciona primero el registro y los nuevos archivos PDF y DXF. El perfil nunca los elige por ti.</Alert>}
   <Typography variant="caption">Elige un perfil JSON descargado desde un control completo. Su SHA verifica integridad, no autenticidad ni aprobación previa. Declara individualmente las páginas y layouts de esta emisión.</Typography>
   <input type="file" accept=".json" aria-label="Perfil de viñeta JSON" disabled={!ready||disabled||busy} onChange={e=>{const f=e.target.files?.[0];e.target.value='';choose(f);}}/>
   {profile&&<><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>SHA-256 perfil: {profile.sha256}</Typography>
    <Paper variant="outlined" sx={{p:1}}><Stack spacing={.5}>
     <Typography variant="body2">Caja PDF código: [{profile.config.pdf_code_box.join(', ')}] · prefijo: {profile.config.pdf_code_prefix||'(vacío)'}</Typography>
     <Typography variant="body2">Caja PDF revisión: [{profile.config.pdf_revision_box.join(', ')}] · prefijo: {profile.config.pdf_revision_prefix||'(vacío)'}</Typography>
     <Typography variant="body2">DXF bloque: {profile.config.dxf_block} · tag código: {profile.config.dxf_code_tag} · tag revisión: {profile.config.dxf_revision_tag}</Typography>
    </Stack></Paper>
    <FormControlLabel control={<Checkbox checked={confirmed} disabled={!ready||disabled||busy} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo que estos campos corresponden a la plantilla de los archivos actuales; aún deben verificarse."/>
    <Button variant="contained" disabled={!ready||disabled||busy||!confirmed} onClick={apply}>Copiar sólo campos de viñeta al control actual</Button>
   </>}
   {error&&<Alert severity="error">{error}</Alert>}{notice&&<Alert severity="info">{notice}</Alert>}
  </Stack></Box>}
 </Stack></Paper>;
}
