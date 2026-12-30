# Checklist de fuentes para el piloto de oficina

**Objetivo:** revisión documental de especialidades, no diseño, certificación, revisión normativa ni promesa de ahorro.

## Antes de cargar, confirmar

- [ ] Autorización para procesar archivos y derivados, incluidos originales del ZIP de cierre. Custodiarlos en repositorio autorizado, sin publicarlos.
- [ ] Para producción nativa, estación Linux x86_64 confiable calificada por TI y custodia local autorizada. El perfil web Docker no habilita el operador nativo; no se promete compatibilidad Windows/WSL/Docker Desktop/macOS. Ver [inicio TI](PILOTO_TI_INICIO.md); si falta infraestructura, registrar bloqueo en vez de abrir proxy o traslado no autorizado.
- [ ] Proyecto, disciplina/rol, responsable, código de lámina, revisión esperada y versiones anterior/vigente. Registrar SHA-256 exacto, no sólo nombre de archivo.
- [ ] Por cambio: ID estable, campo, anterior/nuevo, unidad, roles, aprobación y responsable declarados, no autenticados.
- [ ] Mapeos exactos; si faltan roles, hay duplicados, revisión desactualizada o ambigüedad, detener y revisar.

## Matriz de compatibilidad

| Fuente | Entrega mínima apta para evaluación | Alcance y motivos de revisión |
|---|---|---|
| **CSV / XLSX / DOCX** | CSV UTF-8, delimitador/encabezados; XLSX hoja/fila; DOCX tabla directa/fila; ID, escalares y unidades explícitas. Cierre: ≤1 MiB/archivo, ≤12 archivos. | Copias literales parciales, relectura y recibo. Sin macros, relaciones externas, fórmulas dependientes, celdas combinadas o ambigüedad; no rediseño. |
| **DXF nativo** | DXF texto UTF-8 R2007–R2018; un archivo/layout por rol (≤1 MiB en cierre), bloque, tag ID inmutable, tags valor/unidad; atributos simples, visibles, únicos. | Sólo `ATTRIB` literal; bytes ajenos intactos. Sin xrefs, dinámicos/anidados, ocultos, expresiones ni geometría. Viñeta: plantilla/campos confirmados, sin firma. |
| **PDF de emisión** | PDF reimpreso exacto, registro código/revisión, página y cajas; campos de cambio con ZIP exacto e ID/campo vinculado. | Literal nativo estricto (fuentes Base14 admitidas, glifos/pintura). Escaneo, máscara, conflictos o ambigüedad: revisión. OCR separado sólo candidatos; nunca promueve rechazo nativo ni certifica plano. |
| **IFC ordinario** | IFC STEP texto ≤16 MiB/fuente, unidades y GUID explícitos, revisión exacta y marco común si se compara. | Inventario, comparación y borradores acotados; sin inferir identidad/sistema/cotas/conectividad. Abstención por límites o hechos ausentes. |
| **IFC grande, operador local** | Ruta **separada opt-in**, host dedicado autenticado localmente, ≤96 MiB. GUID+STEP de nivel, banda/corte m, papel/escala y alcance directo/espacios únicos. | Borrador DXF/PDF de mallas, omisiones explícitas. Referencias licenciadas: estructura/HVAC directos y HVAC con espacios generaron borrador; plomería 55,8 MB banda completa se abstuvo, sin parcial. No capacidad garantizada ni proxy remoto. Inventario explícito de espacios y borrador parcial local con GUID/STEP seleccionados, sin cobertura de recinto ni recorte. |
| **DWG** | Conservar DWG; exportar DXF editable + PDF trazado mismo layout/revisión en CAD autorizado; cotejar impresión/capas/fuentes/atributos/referencias. | **Sin soporte DWG nativo.** LibreDWG alteró impresión/atributos/viewports aun con éxito de proceso. No conversión por defecto ni sustitución de original. |

## Salida y aceptación

- [ ] Para un contrato de láminas generado por el compilador, sólo el operador local puede ensamblar una emisión documental completa a partir de ZIP previo, delta, contrato y retiro explícito. Consultar [operador local](FULL_CONTRACT_LOCAL_OPERATOR.md); el servicio web compartido no admite el presupuesto máximo del ensamblaje. No convertirlo en emisión contractual ni aprobación.

- [ ] Copia/ZIP y recibo ligado a SHA/alcance; dossier **recibido**, no revisado. Releer fuentes exactas para verificar; un hash no autentica autoría ni revisión vigente.
- [ ] Oficina coteja plano trazado, omisiones, revisión y contenido técnico antes de emitir. Medir tiempo/retrabajo/falsos positivos en caso autorizado; ejemplos no prueban ROI ni aceptación comercial.

**Detalle técnico:** [cierre documental](../RELEASE_CLOSURE.md) · [atributos DXF](native-equipment-dxf-closure.md) · [viñeta de oficina](office-native-titleblock.md) · [identidad PDF estricta](PDF_IDENTITY_GATE_POLICY.md) · [campos PDF](native-pdf-change-field-proof.md) · [OCR separado](pdf-field-ocr-corroboration.md) · [inventario IFC](IFC_PRODUCT_REGISTER.md) · [IFC grande local](LARGE_IFC_LOCAL.md) · [borradores de especialidad](LARGE_SPECIALTY_DRAFT.md) · [espacios explícitos](LARGE_SPECIALTY_SPACE_SCOPE.md) · [inventario de espacios](IFC_SPACE_MEMBERSHIP_WORKLIST.md) · [borrador parcial](SELECTED_SPACE_DOCUMENTARY_DRAFT.md) · [recibo local](LARGE_SPECIALTY_DRAFT_RECEIPT.md) · [diagnóstico DWG](DWG_FEASIBILITY.md).
