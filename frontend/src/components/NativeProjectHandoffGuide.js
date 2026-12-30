import React from 'react';
import {Accordion,AccordionSummary,AccordionDetails,Alert,Box,Stack,Typography} from '@mui/material';

// Operator instructions only. No portal address, credential, source file,
// project mutation or inferred requirement/discipline enters this component.
export default function NativeProjectHandoffGuide(){
 return <Accordion disableGutters variant="outlined">
  <AccordionSummary expandIcon={<span aria-hidden="true">⌄</span>}><Typography fontWeight={600}>Preparar borradores de planos IFC en el operador local</Typography></AccordionSummary>
  <AccordionDetails><Stack spacing={1.25}>
   <Typography variant="body2">Sólo si el encargo requiere una primera producción de borradores PDF/DXF desde IFC existente. No es una actualización de planos históricos, diseño de especialidades ni una obligación automática de este proyecto.</Typography>
   <Box>
    <Typography fontWeight={700} variant="body2">1. Antes de salir del proyecto</Typography>
    <Typography variant="body2">Identifica el requisito de planos que corresponda, su revisión esperada y responsable. Si falta, agrégalo o edítalo explícitamente. Conserva el proyecto JSON si trabajas sin guardado local. No copies tokens, vínculos de acceso ni fuentes al checklist.</Typography>
   </Box>
   <Box>
    <Typography fontWeight={700} variant="body2">2. Elige el flujo según los originales autorizados</Typography>
    <Typography variant="body2"><strong>IFC separados por especialidad:</strong> en el operador abre «Primera producción de planos desde IFC nativo» y el inventario/composición de orden. Declara una especialidad por IFC, marco común, niveles, cortes y plantilla DXF. Completa las decisiones en el formulario guiado sin editar JSON; el editor avanzado o la importación son opcionales. Ninguna selección se deduce.</Typography>
    <Typography variant="body2" sx={{mt:.75}}><strong>Un único IFC con vistas de varias especialidades:</strong> abre «Preparar vistas IFC mixtas · asistente de decisiones explícitas». El formulario guía la elección de ocurrencias observadas, vistas, cortes, contexto, plantilla y, si corresponde, Tags literales y colocación. No dupliques un mismo IFC para simular varias especialidades.</Typography>
    <Typography variant="caption" color="text.secondary" display="block" sx={{mt:.5}}>Necesitas el operador local opcional instalado en un equipo Linux confiable. Si aún no está habilitado, pide a tu administrador que lo inicie allí. Esta página no lo abre, conecta ni transfiere fuentes; el portal tiene su propio acceso de sesión.</Typography>
   </Box>
   <Box>
    <Typography fontWeight={700} variant="body2">3. Revisa, confirma y conserva los archivos exactos</Typography>
    <Typography variant="body2">Confirma por separado la composición y luego el plan de sólo lectura. Si quedan bloqueos, detente. Después de generar los borradores confirmados, descarga la orden de dibujo o candidata mixta, el plan JSON, el ZIP de borradores y el recibo JSON exacto. Conserva también originales y decisiones en tu carpeta autorizada; no sustituyas el recibo por el plan.</Typography>
   </Box>
   <Box>
    <Typography fontWeight={700} variant="body2">4. Vuelve a este mismo proyecto, requisito y revisión</Typography>
    <Typography variant="body2">En el requisito elegido usa «Inspeccionar recibo JSON», selecciona el recibo de dibujo o vistas exacto (no el ZIP ni el botón de paquete documental), inspecciona y contrasta el destino mostrado y los hashes con tus archivos. Si corresponde, pulsa «Adjuntar como recibido». No se coteja automáticamente que el borrador corresponda a esa revisión del proyecto; tú debes comprobarlo.</Typography>
   </Box>
   <Alert severity="warning">El proyecto conserva sólo metadatos y SHA-256 del recibo; guarda el ZIP y los originales fuera del checklist. La inspección no reabre el IFC ni el ZIP, no autentica al autor ni revisa geometría, impresión o normativa. Todavía se requiere revisión humana; no se registra aprobación ni presentación.</Alert>
  </Stack></AccordionDetails>
 </Accordion>;
}
