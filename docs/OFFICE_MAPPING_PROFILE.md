# Perfil reutilizable de mapeo de oficina

Modelo y API independientes de un contrato aprobado. No guarda bytes, no modifica documentos y no presupone aprobación ni reutiliza IDs/valores de otra emisión.

## Proponer desde cierre verificado

POST /api/v1/office-mapping-profile/candidate, multipart closure = ZIP de cierre real (CSV/XLSX/DOCX/DXF). El worker documental existente, con gate, límites de CPU/memoria/tiempo/transporte y despacho fijo, llama a closure_contents para releer copias reales y verificar el recibo; en DXF también prueba bytes originales/copia. Se inspecciona después el esquema declarado de las mismas copias, incluso filas mapeadas no tocadas por el contrato anterior. Si un rol no es apto no se propone perfil parcial.

La respuesta separa profile (objeto portable) de provenance (SHA del ZIP/recibo verificado y estado de relectura). El perfil lleva SHA de contenido, formato y rol, localizadores exactos (separador/hoja/fila de encabezado/tabla/layout/bloque/ID tag), campos canónicos y vinculaciones valor/unidad, firmas estructurales verificadas. No incluye nombres de archivo anteriores, IDs/valores de filas, alias concretos, contrato, aprobación, actor o referencia previa. Los alias requieren declaración nueva por rol; la observación previa de si hubo alias queda en la respuesta de candidato, no en el perfil. Un SHA no autentica autor ni proveedor.

## Reutilizar en una nueva emisión

POST /api/v1/office-mapping-profile/apply, multipart:

- profile: JSON del objeto profile portable (no el recibo anterior ni la respuesta envolvente).
- files: nuevos archivos explícitamente seleccionados, uno por rol del perfil.
- selection: JSON mapa por rol, con file = nombre nuevo exacto y aliases = objeto de alias nuevos declarados (incluso vacío). No se vincula por nombre parecido ni se heredan alias.

Se valida hash/perfil, correspondencia exacta de roles y formatos, cada esquema/celda mapeada de archivos reales, firmas y alias. No se asigna alias por semejanza. Se rechazan nombres/archivos duplicados, rol ausente, alias reutilizado en varias identidades, cadena de alias, local no encontrado, coexistencia ID original+alias, duplicados de ID en alcance, encabezados/hoja/tabla/layout/bloque/tags distintos y estructura no soportada. Con cualquier bloqueo, mappings es null: no hay aplicación parcial.

Firmas estructurales:

- CSV: encabezados ordenados exactos, separador declarado, tipos de columna escalar, IDs token únicos en filas.
- XLSX/DOCX: hoja/tabla y encabezado explícitos, encabezados ordenados, tipos escalares de columnas mapeadas. Los adaptadores conservadores detectan estructura ambigua, celdas ocultas/mezcladas/complejas, fórmulas, protecciones, dependencias y rangos no modificables. No se presupone que un futuro valor nuevo sea representable (lo revalida el cierre).
- DXF: layout/bloque y tags literales exactos, ATTDEF y forma de ATTRIB uniforme en instancias de alcance, presencia de bloques fuera del layout y chequeo de cada ID/valor/unidad con el adaptador de atributo literal. No se interpreta geometría, visibilidad de PDF/viewport ni fidelidad visual. Otros layouts fuera del alcance no se editan ni se consideran revisados.
- Celdas de valor realmente vacías no son blancos autorizados; se cuentan como no pobladas y no forman parte de la firma de tipo. Si toda columna mapeada está vacía no hay evidencia de clase escalar para reutilizar; ID/unidad ausentes, celda en blanco oculta/mezclada/compleja, ID duplicado o formato no escalar bloquean. Se exige por lo menos un escalar observado en cada campo. No se conserva el contenido de celdas de valor o unidad.

Límites: 1 MB por CSV/XLSX/DOCX/DXF (máximo cuatro roles), perfil 512 KB, selección JSON 256 KB, ZIP de cierre hasta 16 MB, máximo 20.000 celdas mapeadas inspeccionadas por rol y límites nativos existentes. Se limita salida del worker a 2 MB; falla de capacidad bloquea la propuesta.

Resultado exitoso: mapping_proposal_requires_new_approved_contract, mappings por nombres nuevos, pruebas de SHA de fuentes y firmas, no aparece un contrato aprobado. Debe usarse con **otro contrato explícitamente aprobado**, nueva previsualización, revisión y confirmación de cambios por el flujo normal. Los valores/unidades nuevos y alias respecto del nuevo contrato se comprueban allí nuevamente. No es prueba de ingeniería, revisión visual, autoría ni emisión.

## Evidencia sintética de repetición — no ROI humano

scripts/benchmark_office_mapping_reuse.py: un cierre inicial y tres cierres sucesivos de una plantilla de tienda sintética, cuatro formatos y roles distintos (cuadro XLSX, presupuesto CSV, especificaciones DOCX, ATTRIB DXF). Cada nueva emisión cambia nombres de archivo, equipos/IDs y valores; se reintroducen alias y un contrato nuevo. La firma portable fue idéntica en todas las emisiones; cada una generó 4 celdas de salida realmente releídas. Proxy de esfuerzo por emisión: **4 vinculaciones campo+unidad y 11 opciones de localizador reutilizadas**, 4 selecciones de archivos/rol y 3 alias nuevos aún declarados, más contrato/aprobación/confirmación independientes. Candidato inicial .383 s; inspecciones de aplicación .179/.128/.167 s en una ejecución local del núcleo. Estos son tiempos de máquina y recuentos de controles, no minutos humanos ahorrados ni estimación de retorno comercial.

Pruebas: tests/test_office_mapping_profile.py (perfiles portables sin datos antiguos, actual cierre nativo mixto, repetición exacta, deriva de encabezado/hoja, celdas ocultas/dependientes, DOCX complejo, DXF con tag/atributo cambiado, duplicados, alias erróneos, recibo adulterado y API aislada). UI se integra por separado; al exportar, usar sólo el objeto profile.

## Panel de usuario independiente

`OfficeMappingProfile({onApplyMappings?, disabled?})` permite releer un ZIP de cierre candidato, descargar exclusivamente el perfil portable, e importar dicho perfil en una nueva emisión. Cada rol exige archivo elegido y confirmación explícita de alias nuevos (también vacío). Se muestra la firma y localizadores esperados, resultados exactos por fuente, SHA, bloqueos completos y recuento de decisiones reutilizadas. Cambiar fuente o alias borra propuestas y obliga a reconfirmar ese rol; cambiar perfil reinicia todas las selecciones. Descargar evidencia conserva el JSON crudo de la respuesta del servidor para verificar su SHA nativo; descargar exclusivamente mapeos no incluye la envolvente.

La acción opcional y explícita `onApplyMappings(mappings,{files,report,rawProof})` entrega nuevos archivos y mapeos al flujo de cierre; no entrega contrato, aprobación ni confirmación. El callback puede rechazar (devolver false o lanzar error). El cierre integrado debe invalidar previsualización anterior, conservar la exigencia de nuevo contrato aprobado, y releer las fuentes.

`scripts/smoke_office_mapping_profile.py` compila un panel autónomo y monta el router nativo en un servidor local. Chromium repitió tres aperturas de tienda sintéticas, cada una con 4 archivos nuevos, 4 confirmaciones de rol/alias y 3 alias nuevos; se evitaron reintroducir 4 vinculaciones campo/unidad y 11 opciones de localizador. El flujo descargó perfil y prueba SHA exacta, propuso 4 mapeos, ejerció callback explícito y obtuvo 4 celdas de salida releídas mediante contrato, previsualización y confirmación sintéticos separados por emisión. También bloqueó deriva de encabezado y borró la oferta obsoleta al editar alias. No es estudio de esfuerzo/tiempo de usuarios.

### Integración con Cierre de cambios y sesión de entrega

En Cierre, **Abrir perfil reutilizable de oficina** abre un diálogo explícito. Si existe un ZIP de cierre en la sesión, puede seleccionarse con **Usar ZIP de cierre de esta sesión**; no inicia una verificación por sí solo. El servidor vuelve a releer el ZIP antes de formar el candidato. Al declarar **Reutilizar estos mapeos en cierre actual**, el cliente verifica además el SHA-256 de cada File nuevo contra la observación de servidor; rechaza una propuesta incompleta o si cambió la sesión/borrador durante la lectura. Se reemplazan todos los mapeos/archivos actuales, se elimina todo el contrato anterior (incluidos responsable, referencia, IDs, valores y roles), y se invalidan previsualización, confirmación, ZIP y mapeo aguas abajo de la sesión. El usuario declara otra decisión explícita y vuelve a ejecutar el cierre normal. No se persiste el perfil ni la evidencia cruda. Descárgalos por separado desde el diálogo antes de cerrarlo.

Reemplazar un archivo ligado al perfil, incluso con otro de igual nombre, limpia sus localizadores/campos/alias y revoca aprobación/confirmación; editar cualquier mapeo ligado invalida la referencia estructural anterior. Puedes reconstruir manualmente el mapeo o repetir la relectura del perfil. Cambiar un contrato no borra los mapeos por sí solo, pero revoca aprobación, revisión y ZIP anterior. No se convierte un ejemplo de sesión en emisión profesional.

`scripts/smoke_office_profile_closure.py`: Chromium con el componente Cierre real y proveedor de sesión real, APIs nativas acotadas, ZIP inicial generado y entregado a sesión. Selección explícita del ZIP de sesión, importación del perfil y tres repeticiones nuevas con CSV/XLSX/DOCX/DXF. Cada repetición pobló fuentes y mapeos mediante el perfil (4 vinculaciones de campo/unidad y 11 localizadores), sin rellenar controles de mapeo manual; se redactó y aprobó un nuevo contrato en UI, se revisaron y confirmaron cuatro cambios, y se descargó ZIP con 4 celdas reales independientemente releídas. Total 12 celdas en tres emisiones, contratos y mapeos exactos; no son datos de obra ni medición de tiempo humano. La prueba confirma revocación de aprobación y recibo de sesión previos y bloqueo de deriva incluso en fuente de igual nombre.
