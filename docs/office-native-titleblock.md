# Viñeta nativa de oficina: alcance del piloto

Objetivo: reutilizar geometría y posiciones existentes sin trasladar rótulos, firmas, valores antiguos, XREF, estilos externos ni el dibujo completo. Es una **viñeta separada editable**, no una hoja de construcción, una aprobación ni un formato institucional certificado. El titular debe usar su plantilla autorizada.

## Flujo técnico

Todos los endpoints pasan por el worker CAD aislado existente:

- `POST /api/v1/cad-base/office-titleblock/catalog`, archivo DXF de texto: inventaría INSERT y capas directas en layouts de papel.
- `POST /api/v1/cad-base/office-titleblock/flat-catalog`, archivo, `layout`, `layer`: geometrías candidatas directas, handles y rótulos explícitos. No selecciona región.
- `POST /api/v1/cad-base/office-titleblock/preview`, archivo, `request` JSON: propuesta ligada a SHA.
- `POST /api/v1/cad-base/office-titleblock/export`, mismos archivo/request y `confirmation_sha256`: recalcula propuesta, verifica y devuelve ZIP con DXF nativo de viñeta y registro JSON. Nunca modifica o incluye la fuente.

Dos modos:
1. `office-native-titleblock/v1`: selecciona un único INSERT de layout papel mm, nominal 1:1, escala unitaria, sin giro. Selección explícita de handles TEXT constantes y vinculación ATTDEF por tag, rol permitido y nuevo valor. Se omiten valores y etiquetas no seleccionadas. Rechaza un atributo de instancia manualmente desplazado respecto de su definición.
2. `office-native-titleblock-flat/v1`: para plantas/láminas explotadas, declara los handles de geometría y rótulos constantes, además de handles TEXT que se convierten a ATTDEF con tag, rol y valor nuevo. Solo las entidades señaladas se copian; la sustitución a Standard/txt de fuentes no nativas y el descarte de XDATA origen requieren confirmaciones independientes. No se interpreta la semántica de una región.

Ejemplo modo plano:

```json
{
  "schema": "office-native-titleblock-flat/v1",
  "source_sha256": "<SHA del archivo>",
  "layout": "SHEET",
  "geometry_handles": ["BD", "BE"],
  "static_text_handles": ["CE"],
  "fields": [
    {"source_handle": "CF", "tag": "TITLE", "role": "title", "value": "Borrador de prueba"}
  ],
  "confirm_blank_stationery": true,
  "confirm_paper_mm": true,
  "confirm_standard_font_substitution": true,
  "confirm_discard_xdata": true
}
```

Confirmación vinculada a todas las geometrías/posiciones, campos y source SHA. El exportador reconstruye LINE/LWPOLYLINE rectas/CIRCLE/ARC/TEXT/ATTDEF en un bloque nuevo, incorpora únicamente los ATTRIB declarados, relee el DXF, compara las coordenadas de primitivas y atributos y verifica que no haya modelo. Etiqueta persistente de borrador. No se infiere el tamaño de celda, no se firma, no se importa cualquier objeto opaco. CTB, fuentes, estilos, copias exactas de visualización, impresión y ajuste de texto requieren revisión CAD humana.

La función `append_titleblock(doc, paper, validated_preview)` permite futura composición interna con un plano completo del mismo tamaño y escala de papel. No aceptar un JSON arbitrario del cliente como propuesta verificada: recalcular desde el archivo original y su confirmación. Antes de colocar el bloque en una lámina IFC se debe aprobar explícitamente la región reservada del rótulo y ventana de dibujo para evitar colisiones; el rectángulo envolvente no permite inferirla si la viñeta contiene el marco de la hoja.

## Experimento y falsación

- JSCAD (muestra MIT normalizada anteriormente), CADCraft [apartment.dxf](https://github.com/cetienne16/cad-craft/blob/main/examples/apartment.dxf) MIT/Apache y la lámina de ejemplo Apache-2.0 Drawing Format Standard [EXA-CIV-SEC-001.dxf](https://github.com/African-River-Corridors/drawing-format-standard/blob/main/drawings/example/simple-section/out/EXA-CIV-SEC-001.dxf) tienen cero INSERT de papel. Por eso el modo solo-bloque no es una solución suficiente.
- El último espécimen, generado externamente y sintético, tiene 344 entidades directas en `SHEET`. Se seleccionaron manualmente 17 líneas de viñeta, 6 rótulos neutros y 6 campos por handle; no se seleccionaron las etiquetas de comprobación/aprobación. 29 entidades nativas verificadas y 6 atributos editables. Las 12 entidades de texto requirieron sustitución de fuente confirmada y las 29 descarte explícito de XDATA fuente. No se traslada su metadata oculta ni los otros 315 elementos de la lámina.
- Reproducir con `python scripts/benchmark_office_titleblock.py /ruta/EXA-CIV-SEC-001.dxf`. No se redistribuye el archivo ni su resultado. Esto prueba geometría del subset, no compatibilidad de todas las viñetas reales, fidelidad visual o tiempo ahorrado al profesional.

La función sola no es defendible: [planex2d](https://planex2d.org/docs/core/drawings/title-blocks.html) ya admite viñetas DXF con atributos, [tsdraft](https://github.com/Surfside-Software/tsdraft/blob/main/docs/title-blocks.md) usa campos de viñeta y referencias DWG, y [Drawing Format Standard](https://github.com/African-River-Corridors/drawing-format-standard) genera hojas con registros, campos y formato. La [norma CAD de MIT 2022](https://web.mit.edu/facilities/maps/DesignStandards/T03%20-%20BIM%20and%20CAD%20Drawing%20Standards%202022.pdf) ilustra requisitos reales de una única viñeta de entrega y campos de identificación, no el cumplimiento local. La oportunidad es integrar una viñeta válida en un flujo de revisiones/QA con DXF/IFC heterogéneos y formalizar límites/abstenciones. Se necesita un piloto medido con plantilla de oficina autorizada y contraste con trabajo CAD nativo.

## Composición con lámina de modelo IFC (contrato interno)

`app.core.office_sheet_composition` ofrece una unión conservadora, **no un endpoint habilitado para cargar JSON auto-firmado**. Mantener el DXF fuente autorizado y su solicitud original; en cada generación volver a ejecutar:

```python
prepared = prepare_sheet(
    template_blob, template_request, original_confirmation_sha256,
    {"schema": "office-sheet-placement/v1",
     "reserved_rect_mm": [295, 2, 405, 50],
     "viewport_rect_mm": [15, 60, 405, 250],
     "confirm_reserved_area": True},
    {"project_code": "P-01", "sheet_id": "A-01"}, scale=50,
)
signature_payload["native_titleblock"] = prepared["content_signature_component"]
final_dxf, evidence = compose_generated_dxf(fresh_dxf, prepared)
```

Todas las vinculaciones se resuelven explícitamente por lámina. Si existe rol `scale`, es obligatorio que su valor coincida exactamente con `1:{scale}`. El componente de firma es determinístico por hash fuente, geometría normalizada, área reservada, ventana, escala y valores reales de esa lámina; no usa fecha de serialización ni valores de ejemplo de la confirmación de plantilla. El hash de confirmación de origen queda por separado para auditoría. No representa firma digital ni autorización de emisión. Un cambio en otro plano no altera por sí mismo el componente de esta lámina; un cambio de fuente conservadoramente sí.

El compilador debe emitir primero un layout `LAMINA` milimétrico 1:1 con modelo en metros, viewport único activo/bloqueado/plano, área exacta declarada y aviso `BORRADOR DOCUMENTAL - REVISION PROFESIONAL` visible. El helper **no modifica** escala, centro, clipping, papelería existente ni contenido de modelo. Si el área asignada se superpone al viewport (margen mínimo 1 mm), texto o geometría existente, aborta. La prueba con el compilador actual confirma que su viewport A3 por defecto intersecta la viñeta sintética inferida aquí: no se puede acoplar sin rediseñar el dibujo de ambos formatos desde su entrada. La envolvente de texto es conservadora, no un motor de fuentes ni certificación de ajuste de texto en celdas. Un marco completo que rodee viewport no es una viñeta rectangular reservada; seleccionar únicamente su región de cajetín.

La futura rama de compilación debe calcular fit/escala con ancho/alto de viewport **antes** de generar, donde el PDF utilice esa misma ventana, y retirar cabecera/pie genéricos solo al crear la lámina nueva (nunca editando la existente), conservando aviso fuera de reserva. No publicar DXF nativo y PDF genérico como visualmente equivalentes. Si se reutilizan primitivas nativas para renderizar PDF, es necesaria la verificación independiente de orientación, fuentes y CTB/estilos. Aún no realizada.

Para la salida, se relee estrictamente el nuevo DXF, se comparan todos los fingerprints de entidades gráficas previas (incluidos XDATA y atributos), identidad y escala del viewport, unidades, tags de layout, base del bloque, geometría, estilos y campos de la viñeta nativa. El hash de archivo final, el del DXF generado antes de inserción y el componente de firma se vinculan al informe. No se compara configuración global de impresión fuera de layout; no alegar equivalencia visual, DWG, normativa, seguridad, aprobación ni fidelidad de impresora.

Pruebas: `cd backend && python -m pytest -q tests/test_office_titleblock.py tests/test_office_sheet_composition.py`.

## Integración de primera generación IFC

En "Producción de planos desde modelos IFC", aplicar primero el registro de láminas. Activar la viñeta nativa, cargar DXF de origen, seleccionar y revisar papelería, vincular al menos código, revisión y escala, confirmar y usar propuesta. Los valores introducidos al revisar son ejemplos: los reales salen del registro de cada lámina y escala seleccionada. Declarar ambos rectángulos en mm desde esquina inferior izquierda, confirmar áreas y generar. La fuente se conserva solo durante esa petición; el ZIP no incluye el DXF original. El mismo layout puede servir a todas las láminas del lote, con valores independientes.

Las rutas multipart `POST /api/v1/plan-compiler/generate` y `/generate-hybrid` aceptan `native_template` (DXF de origen, máximo 15 MB) y en `manifest` el objeto:

```json
{
  "native_titleblock": {
    "schema": "ifc-office-template/v1",
    "request": {"...": "solicitud completa usada en office-titleblock/preview"},
    "confirmation_sha256": "hash exacto de la propuesta",
    "placement": {
      "schema": "office-sheet-placement/v1",
      "reserved_rect_mm": [295, 2, 405, 50],
      "viewport_rect_mm": [15, 60, 405, 250],
      "confirm_reserved_area": true
    }
  }
}
```

La generación verifica fuente y solicitud confirmadas una vez por lote (no guarda ni acepta IR de clientes). Genera DXF sin cabecera/pie genéricos ni marco de fábrica, con viewport explícito en ventana y aviso de borrador en franja superior independiente. Valida que la extensión completa IFC y operaciones quepan antes de generar al 1:N declarado. El PDF representa las mismas primitivas vectoriales y campos en coordenadas de papel: escala nominal exacta del modelo, líneas/polilíneas/círculos, arcos como polilínea vectorial de sagita nominal máxima 0,02 mm, texto Helvetica sustituto y alineación aproximada. Para esta integración sólo se acepta texto horizontal con factor de ancho 1 y sin oblicuidad. No imprime ni simula CTB ni fuentes CAD. No se añade leyenda o escala gráfica genérica que invada las áreas; el rol `scale` es obligatorio.

La firma de cada lámina incluye, además de geometría y metadatos existentes, hash de fuente, solicitud exacta y confirmación, geometría de viñeta, valores concretos, escala y rectángulos. Cambiar revisión de una lámina sin modificar plantilla o otras láminas conserva sus respectivas firmas. Evidencia de composición y hashes se incluyen en manifiesto. El cambio de plantilla, aun neutro, requiere nueva confirmación y cambia las firmas de todas las láminas.

**Primera generación completa solamente.** No se permite `preview_only`, `only_sheets`, o configuración de viñeta sin fuente original. Los flujos de reemisión anclada sólo aceptan sus actuales configuraciones explícitas, y el ZIP de generación directa no lleva receta de reemisión anclada. No convertirlo silenciosamente. Una futura reemisión nativa deberá solicitar archivo original exacto de cada versión de plantilla, verificar hash/confirmación en la receta contra la fuente aportada, verificar hashes de las láminas conservadas, y requerir confirmación al cambiar plantilla. No confiar en un hash generado por el cliente como autorización independiente.

Pruebas integradas: `tests/test_native_ifc_compiler.py` carga IFC sintético real mediante IfcOpenShell y comprueba coordenadas de PDF/DXF, viewport bloqueado, atributos, filtro de datos privados, perfiles y firmas, rechazos y API. El test UI confirma la selección de plantilla + áreas, invalida al editarlas y verifica el multipart. No sustituye validación en CAD propietario ni con una oficina piloto.

## Reemisión IFC nativa local, ligada a la fuente exacta

La extensión de reemisión sustituye la restricción de «primera generación solamente» **únicamente** para emisiones directas IFC con viñeta nativa: no para híbridas, overlay o recetas ancladas, ni para cambiar plantilla, áreas reservadas, vinculaciones de campo o proyecto. Estos cambios requieren una generación inicial nueva con la correspondiente confirmación. No hay almacenamiento remoto ni archivo fuente oculto.

En Producción IFC → Reemisión IFC con viñeta nativa, aportar:
1. ZIP de la emisión directa anterior, o ZIP de una reemisión nativa anterior.
2. Todos los IFC de esa emisión, nombre y bytes exactos; todos los IFC de la versión actual (se pueden reutilizar los mismos archivos explícitamente).
3. El DXF de plantilla original exacto, no el DXF de viñeta reconstruido ni un dibujo equivalente.
4. La configuración/registro nuevos; revisar y cambiar la revisión individual de cada lámina cuyo contenido cambia. No reasignar códigos del proyecto ni de una lámina activa. La receta de viñeta se mantiene inmutable en la interfaz y se valida en servidor.

El inventario inicial solo valida rutas, tamaños y hashes internos del ZIP. Antes de proponer/ejecutar la reemisión se verifica el SHA-256 de la fuente DXF, se reproduce el preview confirmado y su mapeo, se verifican hashes de los IFC anteriores, y se recompilan en modo de firma (sin producir archivos) las láminas anteriores y actuales. Todas las firmas de la base deben reproducirse con las fuentes exactas; si una actualización del software modifica la política de validez o firma, se rechaza la base antigua y no se migra en silencio. En un proceso CAD aislado se releen además DXF anteriores (modelo en metros, papel, posición/escala de viewport, bloque y atributos completos de viñeta) y PDF (papel, aviso y texto de campos dentro del área). También se verifica independientemente el multiset canónico de modelspace IFC directo: LINE con capa, GUID y extremos XY; TEXT con GUID, valor, posición, altura y alineación, estilo/capa visibles y XDATA de fuente histórica. El digest esperado `native_model_sha256` nace de los IFC exactos, no de hashes autocertificados del DXF previo. Una línea o etiqueta omitida/alterada, geometría ajena, capa oculta o procedencia fuera de fuentes históricas aborta incluso si se actualizaron los hashes declarativos. Se ignoran handles, orden, dirección de línea continua, hash IFC/STEP id en la identidad geométrica para conservar bytes históricos cuando el contenido permanece; el XDATA de archivo se valida por pertenencia a los hashes históricos. Esto **no** autentica externamente el ZIP original, no verifica equivalencia gráfica completa del PDF y no comprueba configuración global de plot. Conserva e identifica el paquete suministrado, no una firma profesional.

El informe de revisión enumera `copied_unchanged`, `regenerated`, `added`, `retired_review_required`. El hash de confirmación vincula el ZIP previo, modelo IFC viejo/nuevo, configuración nueva, plantilla exacta y todas las acciones. Cualquier cambio exige confirmar de nuevo. Sólo se renderizan las láminas nuevas/modificadas al exportar; las demás se copian byte por byte del ZIP previo. Las retiradas no aparecen en el ZIP de nueva emisión, pero quedan en la revisión confirmada. Se conserva la procedencia original por lámina en `artifact_origin`: revisión, fuentes IFC de su generación, hash del conjunto de fuentes, y referencia de paquete anterior para artefactos iniciales o hash de confirmación de reemisión para regenerados. El registro CSV usa esa revisión y digest de conjunto; `native-reissue-review.json` contiene las acciones. El manifiesto de nivel identifica los modelos actuales y la procedencia por lámina identifica los artefactos históricos conservados. Un ZIP reemitido se puede volver a usar como base con sus fuentes IFC actuales y el mismo DXF original.

Rutas multipart:
- `POST /api/v1/plan-compiler/native-reissue/inspect`: `previous`.
- `POST /api/v1/plan-compiler/native-reissue/preview`: `previous`, `old_files`, `new_files`, `native_template`, `manifest` (configuración JSON completa, incluido el mismo `native_titleblock` exacto).
- `POST /api/v1/plan-compiler/native-reissue/export`: mismos campos y `confirmed_sha256` devuelto por el preview.

Límites: ZIP previo y salida verificable hasta 48 MB comprimidos/120 MB expandidos, 72 láminas, DXF fuente máximo 15 MB, hasta seis IFC por versión/16 MB cada uno/60 MB total, configuración hasta 2 MB. No se guarda ningún archivo original en el ZIP nuevo ni en el servidor entre peticiones. No implica aprobación ni validación de impresión CAD o normativa.
