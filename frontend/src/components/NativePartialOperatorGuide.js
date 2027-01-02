import React from 'react';
import {Alert,Box,Button,Chip,Paper,Stack,Typography} from '@mui/material';
import {Link} from 'react-router-dom';

export const PARTIAL_LAUNCH='python -I -B scripts/large_selected_ifc_portal.py --enable-large-selected-local-portal --confirm-dedicated-trusted-linux --port 8766';
export const PARTIAL_DOC='docs/LOCAL_LARGE_SELECTED_IFC_PORTAL.md';
export const OPERATOR_PREFLIGHT='docs/LOCAL_OPERATOR_ADMIN_PREFLIGHT.md';

// Guidance only. Never opens the operator or carries a token/file/project
// mutation. The actual project, if supplied, is a visible return reference,
// not an inferred requirement or a verified receipt-to-project association.
export default function NativePartialOperatorGuide({project=null,readOnly=false,onReturn,showReturnLink=false,returnTo='/proyectos'}){
 return <Paper id="operador-ifc-parcial" component="section" aria-label="Operador dedicado de IFC parcial editable" variant="outlined" sx={{p:{xs:1.5,sm:2},scrollMarginTop:16,minWidth:0,overflowWrap:'anywhere'}}>
  <Stack spacing={1.25}>
   <Stack direction="row" gap={.6} flexWrap="wrap" alignItems="center"><Typography component="h3" variant="h6" fontWeight={700}>Borrador IFC parcial editable · operador local dedicado</Typography><Chip size="small" color="warning" label="Experimental · selección parcial"/></Stack>
   <Typography variant="body2">Usa este flujo sólo si necesitas producir un DXF editable y PDF de ocurrencias concretas de un IFC original, incluso de mayor tamaño. No es inventario IFC ni cierre literal de atributos existentes. Tampoco es una planta completa, reemisión histórica, diseño de especialidad o aprobación.</Typography>
   {project?<Alert severity="info">Referencia de retorno: {project.name}{project.code?' · '+project.code:''}. Identifica el requisito, revisión esperada y responsable antes de salir. No se ha elegido ni comprobado un requisito automáticamente.</Alert>:<Alert severity="info">Aún no hay proyecto de retorno vinculado por esta guía. Antes de comenzar, identifica explícitamente el proyecto, requisito y revisión en tu cartera.</Alert>}
   {readOnly&&<Alert severity="warning">Este proyecto no admite registrar cambios ahora. Consulta las instrucciones sin iniciar un encargo desde esta copia; restaura o resuelve el estado de sólo lectura antes de adjuntar evidencia.</Alert>}
   <Box>
    <Typography fontWeight={700} variant="body2">1. Inicia el operador dedicado, no el portal ordinario</Typography>
    <Typography variant="body2">Con TI, desde la raíz del repositorio y con las dependencias exactas del backend instaladas en un Linux x86_64 dedicado y confiable. Requiere preflight (al menos 8 GiB totales, 6 GiB disponibles y 2 CPU visibles), autorización de los originales y una sesión local aislada. Es una comprobación de capacidad, no garantía de procesar cualquier IFC.</Typography>
    <Typography component="pre" variant="body2" sx={{fontFamily:'monospace',whiteSpace:'pre-wrap',overflowWrap:'anywhere',bgcolor:'#f3f6f8',borderRadius:1,p:1,my:.75}}>{PARTIAL_LAUNCH}</Typography>
    <Typography variant="caption" display="block">Documentación del repositorio: <code>{PARTIAL_DOC}</code>. Preflight TI: <code>{OPERATOR_PREFLIGHT}</code>.</Typography>
    <Typography variant="body2" sx={{mt:.6}}>Abre únicamente el enlace de sesión que imprime la terminal, en un navegador limpio del mismo equipo. No copies el token a la cartera, no uses proxy, túnel ni acceso remoto y cierra el proceso al terminar. Esta aplicación no inicia ni conecta el operador y no envía los originales.</Typography>
   </Box>
   <Box>
    <Typography fontWeight={700} variant="body2">2. Declara lo que realmente debe entrar en la lámina</Typography>
    <Typography variant="body2">Selecciona el IFC exacto y una plantilla DXF de bloque neutra autorizada. Revisa nivel por GUID/STEP y elige ocurrencias individuales, rol de presentación, marco SI, corte o proyección, banda, escala y viñeta. El propósito editable debe ser <strong>PARTIAL SELECTED OCCURRENCES</strong>. Un perfil de papelería o una lista previa de candidatas no transfiere decisiones ni consentimiento. Revisa por separado la muestra, el plan exacto y sus omisiones/exclusiones; confirma sólo la generación del borrador parcial. Si se bloquea, detente.</Typography>
   </Box>
   <Box>
    <Typography fontWeight={700} variant="body2">3. Conserva exactamente estos archivos de retorno</Typography>
    <Typography variant="body2">Guárdalos juntos en la ubicación autorizada de la oficina, no en la sesión de cierre documental. No sustituyas un recibo por un plan.</Typography>
    <Box component="ul" sx={{pl:2.5,my:.5,'& li':{mb:.4}}}>
     <Typography component="li" variant="body2"><strong>Originales IFC y plantilla DXF:</strong> mismos bytes y nombres declarados.</Typography>
     <Typography component="li" variant="body2"><strong>inventory.json, declaration.json, recipe.json:</strong> identidades, decisiones actuales y papelería exactas.</Typography>
     <Typography component="li" variant="body2"><strong>plan.json:</strong> prueba geométrica parcial, seleccionadas, omitidas, no seleccionadas y confirmación exacta.</Typography>
     <Typography component="li" variant="body2"><strong>partial-selected-draft.zip:</strong> PDF, DXF editable y manifiesto comprobados por el operador.</Typography>
     <Typography component="li" variant="body2"><strong>receipt.json:</strong> recibo exacto <code>large-selected-ifc-native-receipt/v1</code>. Usa el CLI <code>large_selected_ifc_native.py verify</code> documentado para reproducir el origen y los artefactos si corresponde.</Typography>
    </Box>
   </Box>
   <Box>
    <Typography fontWeight={700} variant="body2">4. Vuelve al requisito del proyecto y revisa el contenido real</Typography>
    <Typography variant="body2">Elige manualmente el mismo proyecto, requisito y revisión. En ese requisito, usa «Inspeccionar recibo JSON», selecciona <strong>receipt.json</strong> (no el ZIP ni el plan), coteja destino y hashes y, si corresponde, pulsa «Adjuntar como recibido». El checklist sólo registra metadatos y SHA; no reabre IFC, ZIP, CAD o PDF ni autentica al autor. Contrasta los borradores con originales, alcance y omisiones antes de registrar revisión humana. No se presenta, emite ni aprueba nada.</Typography>
   </Box>
   {onReturn&&<Button variant="outlined" onClick={onReturn} sx={{alignSelf:'flex-start'}}>Volver a requisitos y evidencias de este proyecto</Button>}
   {showReturnLink&&<Button variant="outlined" component={Link} to={returnTo} sx={{alignSelf:'flex-start'}}>Volver a la cartera y localizar el proyecto</Button>}
  </Stack>
 </Paper>;
}
