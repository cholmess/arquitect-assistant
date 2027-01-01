import React from 'react';
import {Alert,Button,Stack,Typography} from '@mui/material';
import brand from '../brand.json';
export default function PlusProjectDraftBanner({draft,onPrepare,onDismiss,disabled=false}){
 if(!draft)return null;
 return <Alert severity="warning" role="region" aria-label="Borrador experimental Plus"><Stack spacing={1}>
  <Typography fontWeight={700}>Preparar expediente desde {brand.name} Plus: {draft.name}</Typography>
  <Typography variant="body2">{draft.source_status==='synthetic'?'Escenario ficticio; no corresponde a un terreno real.':'Datos declarados sin verificación externa.'} Solo se propone el nombre, su origen y una referencia SHA-256 pendiente al informe. El formulario propone la plantilla Prefactibilidad de prospecto; guarda el JSON exacto que descargaste y adjúntalo manualmente al requisito correspondiente cuando hayas confirmado la revisión esperada. No se adjunta, aprueba ni revisa evidencia automáticamente.</Typography>
  <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
   <Button variant="outlined" disabled={disabled} onClick={onPrepare}>Abrir formulario de nuevo proyecto Plus</Button>
   <Button color="inherit" onClick={onDismiss}>Descartar borrador Plus</Button>
  </Stack>
 </Stack></Alert>;
}
