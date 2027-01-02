# Project Workspace local (v1)

Integrar `ProjectWorkspace.js` como puerta de entrada, por ejemplo `/proyectos`, sin cambiar rutas antiguas. Desde el workspace se abre `DossierDashboard.js` (fuente única del checklist) y `/caso-entrega`. Props opcionales `ProjectReporting` y `PortfolioReporting` permiten incorporar las vistas derivadas sin duplicar registros: `<ProjectWorkspace ProjectReporting={ProjectReporting} PortfolioReporting={PortfolioReporting}/>`.

Con una oficina compartida activa en el navegador, `/proyectos` lleva a `/oficina` cuando no queda ningún proyecto sin pasar. Un proyecto que ya se pasó queda aquí como respaldo de sólo lectura.

## Funcionalidad

- Cartera de hasta 30 proyectos: crear con plantilla inicial, editar nombre/código/responsable/fecha, archivar/restaurar con razón y actor declarados, eliminar de la cartera activa sólo escribiendo el nombre exacto. Archivo conserva historial y deja sólo lectura. Con guardado habilitado, la eliminación exige escritura local satisfactoria con la base esperada; un fallo conserva el proyecto visible. Con guardado desactivado, sólo elimina de la vista en memoria: la copia guardada previa puede reaparecer al recargar. No borra originales, exportaciones, copias históricas v1, otros perfiles o copias remotas independientes.
- Plantillas orientativas: entrega técnica contractual, expediente de solicitud genérico y referencia documental DOM Chile obra nueva ordinaria (con alcance, advertencias y fuentes oficiales). No se presenta ningún listado como mínimos legales universales. Cada usuario confirma requisitos, añade especialidades y requisitos personalizados, edita requerido/opcional, fase, responsable, rol, fecha y revisión.
- Recibido significa evidencia SHA-256 de bytes de la revisión actual; no se almacena el contenido ni se interpreta. Revisado documentalmente y presentado son declaraciones locales diferentes con actor, nota/referencia y hashes vigentes, no aprobación profesional ni aprobación de la autoridad. Cambiar revisión/campo o añadir evidencia reinicia el estado actual a pendiente/recibido; decisiones anteriores quedan en historial. N/A exige razón y responsable, se excluye expresamente del denominador.
- Avance documental por fase y especialidad, evidencia vigente, revisión y presentación separadas, bloqueos y fechas objetivo. No se estima progreso físico de construcción. Los reportes/ledger pueden adjuntarse como evidencia explícita de un ítem; nunca cambian automáticamente a revisado.
- Persistencia de **metadatos locales únicamente**, schema `project-workspace/v1`, clave versionada `arquitect-assistant:project-workspace:v1`, límite 4 MB, 200 requisitos/proyecto, 20 evidencias/requisito, historial 5000 eventos. Una evidencia puede ser hasta 50 MB, leída temporalmente para calcular SHA-256 (HTTPS/localhost), no se guardan bytes ni archivos originales. Opción de desactivar guardado y de eliminar copia local con confirmación. Sin autenticación, colaboración, sincronización ni respaldo remoto. Se exige base guardada esperada y se muestra conflicto de otra pestaña; no reemplazar a ciegas. Exporta frecuentemente.
- JSON portátil de proyecto (`project-dossier/v1`) y cartera (`project-workspace/v1`) con schema explícito, hash SHA-256 de JSON canónico de metadatos, validación de estructura y decisiones, importación con confirmación de reemplazo. Es integridad local, no firma/autenticidad.

## Pruebas

`cd frontend && CI=true npm test -- src/components/dossierModel.test.js src/components/ProjectWorkspace.test.js src/components/ReleaseCase.test.js`

Los fixtures son sintéticos. El tablero no certifica cumplimiento ni capacidad profesional.
