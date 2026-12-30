# Explicit combined native stationery: editable INSERT plus selected paper geometry

New opt-in `office-native-titleblock-combined/v1` only for direct native IFC
compilation. Existing block-v1 and flat-v1 requests, content signatures,
legacy historical copies and UI remain unchanged. No implicit fallback,
no template rewrite/import of original drawing resources, no hybrid overlay,
no standalone export or arbitrary existing-paper composition in combined mode.

## Why

Frozen fourth blind case M52 had a conventional paper-space border, title
outline/grid and static title text plus a native editable INSERT with six
TEXT/six ATTDEF and **no geometry inside its block**. Existing block mode
refused the text-only block; flat mode could not preserve native attribute
bindings. A single paper rectangle bounding the entire outer border would also
overlap the viewport even though real edges do not. A fixed old draft warning
would sit directly on the source top border. These are concrete compatibility
problems, not justification to select geometry or shift the drawing silently.

## Explicit declaration and boundaries

Same exact original DXF bytes and known layout/INSERT handle. Combined request
adds:

* `paper_geometry_handles`, `paper_static_text_handles`,
  `excluded_paper_handles`: disjoint exact handles, partition **every** direct
  supported paper LINE/LWPOLYLINE/CIRCLE/ARC/TEXT entity in the layout. This
  explicitly excludes a nonprinting guide, rather than guessing its purpose.
  Source viewport and other unsupported layout objects are separately listed
  with handle/type/layer, never imported. Paper entities on hidden/nonprinting
  layers cannot be selected.
* `declared_paper` A3/A2/A1, validated against actual source paper mm and
  explicit compiler paper format. The new explicit `paper` field role (e.g.
  `PAPEL`) is available only in combined mode; value is the actual declared
  paper, not a copied old field. `ESTADO` may bind to explicitly declared
  `purpose`, never an approval field or inferred issue status.
* Normal explicit block selected static text handles and mapped ATTDEF
  tag/role/value, neutral stationery and units confirmation; explicit opt-ins
  for allowed paper font substitution and XDATA discard (recorded). Existing
  native geometry/style/extras guards and combined entity/vertex limits remain.

The chosen original block is reconstructed with its exact base and insertion,
editable attributes and selected neutral labels. The selected direct paper
entities are reconstructed **inside the same single native editable destination
block**, with exact reversible paper-to-block local coordinate translation,
source handles, original paper coordinates, and source-scope evidence. We do
not claim that their original direct-paper entity organization is preserved.
No source byte, prior attribute value or CAD resource is automatically copied.

Use `office-sheet-placement-combined/v1` with explicit `reserved_rect_mm`
(block contents), `viewport_rect_mm`, `paper_reserved_rects_mm` (1–12
rectangles covering the selected paper geometry, e.g. narrow border strips
and grid area), `draft_warning_insert_mm` (XY mm chosen by operator), and
`confirm_reserved_area:true`. All reserved regions must be separated from
viewport by ≥1mm. Combined paper geometry/stroke envelope must lie in the
union of declared paper regions; block shapes in block rectangle. Warning
must fit within paper and outside all declared regions/viewport. No automatic
relocation. New paper polylines produce separate PDF edges so the real outer
border cannot be misclassified as a model path based merely on its bounding
box; ambiguous path/viewport model-vector proof still refuses output.

Native combined v2 direct output independently re-reads model DXF/PDF vector
endpoint multiplicity and stationery/text/viewport evidence. The first-issue
work order additionally checks exact emitted source SHA/GUID/STEP and proper
scope. Any future combined prior reissue independently reproduces exact level
source report, native paper and PDF stationery; combined cannot downgrade to
legacy PDF proof. Historical unchanged native bytes may be retained under
existing unchanged content rules, not current STEP tag relabelling. Existing
v1 archive semantics are unchanged. No pixel, plot/CTB, design, safety,
professional approval, source authorship or submission claim.

## Local composer

Inventory all **explicitly chosen** paper layers including layers whose
handles will be excluded, for the one explicit layout:

```sh
python scripts/drawing_order_composer.py inventory ./sources --ifc model.ifc \
  --template stationery.dxf --combined-layout A3_APAISADO \
  --paper-layer FRAME --paper-layer TITLE --paper-layer GUIDE --output inventory.json
```

In choices template request use combined schema plus the three paper handle
lists, old block selection, existing confirmations (neutral, paper, optional
font/XDATA). Do not provide `source_sha256`, sample field `value` or
`declared_paper`: the composer copies measured identity and explicit declared
sample sheet/paper values only. Combined placement fields are explicit in
choices. Complete source roles, storey GUID/STEP, world section/band, format,
scale, sheet metadata and common-coordinate declaration as before. Exact
outer composer confirmation binds every choice/layout and template preview;
then use ordinary drawing plan/confirmation/execute/verify separately. No
automatic confirmation or geometry execution. Other tool paths unchanged.

## Frozen synthetic blind subset evidence

Reproducible against the original private synthetic M52 task:

```sh
python scripts/benchmark_combined_stationery_blind.py /path/blind-native-four/operator
```

Exact original hashes in aggregate `scripts/benchmark_results/combined_stationery_blind_subset.json`;
no input, inventory, source DXF, generated DXF/PDF or ZIP bytes committed.
Research operator explicitly selected original source `NIVEL ACCESO` STEP31,
cut +1.20m, 1:50 A3, architecture-only `M52-AR-101/R0`, six original tags
(including PAPEL=A3) and the selected original paper handles: border34, outline35,
grid36–38 and static text51; nonprinting guide39 explicitly excluded, source
viewport not imported. Draft warning explicit (20,65)mm clear of source border,
reserved block and drawing viewport. Date in research profile is a benchmark
declaration, not an actual issue date. Actual composer → template review →
plan → confirmed execution → independent verify succeeded: one sheet/two
artifacts, **6 selected paper records at exact source coordinates, 6 editable
native attrs and 64 exact source-tagged PDF/DXF model lines**, v2 endpoint
proof at 0.002pt, original source/template exact bytes unchanged. Independent
PDF field/draft/selected stationery evidence verified. No raw publication.

This is strictly the requested **architectural subset**. The original second
sheet requested a different equipment projection from the same IFC. Existing
one-source/one-discipline direct compiler rejects that mixed view scope; no
source duplication or inferred equipment design was used to force success.
Two observed `ENTREPISO` levels have distinct GUID/STEP and elevations; neither
was selected, because the separate ambiguous request lacked an explicit
identity. Overall original two-role blind task remains incomplete, not a
commercial/willingness-to-pay/time-saving proof.

Final isolated combined tests cover exact paper partition and guide exclusion,
attrs and paper format, direct-native-only boundary, viewport/region and
warning collisions, native and PDF exact output, no legacy downgrade,
rehashed prior stationery loss rejection, unchanged combined reissue byte
retention and explicit composer layers/confirmation. Legacy block/flat,
native compiler and previous composer regression exercised separately.

### Guardas de contenido y recursos de PDF combinados

La coincidencia de trayectos extraídos no basta para detectar un recorte:
un PDF puede conservar extremos y texto extraíble aunque su papel se haya
ocultado. El modo combinado limita ahora el PDF a la estructura realmente
emitida por el compilador (una página simple, Helvetica Type1 estándar,
sin recursos adicionales). Se comparan los flujos descomprimidos de
papelería y de etiquetas de recintos con el oráculo elaborado a partir de
la plantilla y fuentes reproducidas, incluyendo su orden. El único flujo
intercalado permitido es el de trazos de modelo con gramática explícita
m/l y estilos del compilador, cuyo inventario se contrasta además con los
extremos del DXF por la verificación nativa existente. Los recortes,
recursos/fuentes sustituidos, flujos adicionales y cambios de geometría
o etiquetas bloquean generación o copia histórica. No se autentica la
impresión física, el CTB, el renderizador o la equivalencia píxel a píxel.
Los modos nativos y planos anteriores no cambian de política.

Al releer el bloque combinado, las definiciones ATTDEF reconstruidas deben
seguir en blanco y las entidades y atributos deben conservar la capa 0
exactamente generada. Los valores vigentes se mantienen exclusivamente
en sus ATTRIB explícitos; un valor viejo en la definición reutilizable o
una capa añadida no se acepta como papelería neutra. La fuente original
permanece intacta y no se importan recursos externos.

La prueba del subconjunto arquitectónico congelado se repitió después
de estas guardas, incluida la abstención BYBLOCK: 9,13 s preparación/inventario/plan, 2,41 s ejecución,
1,65 s relectura independiente; ZIP 13.840 B, dos artefactos, 64/64
trazos de modelo y seis registros/atributos de papelería exactos. La
guía no imprimible quedó explícitamente excluida y las fuentes intactas.
Son tiempos de máquina local, no ahorro humano. Veintinueve pruebas
específicas independientes pasaron, incluyendo el recorte de área cero
rehasheado en copia histórica, el valor de definición viejo y un caso
real sintético con etiquetas de recinto. Todavía no es la prueba ciega
positiva de ambas láminas solicitadas.

Se rechaza además BYBLOCK en las entidades directas de papel seleccionadas:
sin INSERT padre, su color/grosor/linetype se resuelven de modo distinto
que dentro del bloque de destino. En una muestra sintética con capa roja
y grosor 0,70 mm, el resolver CAD de la biblioteca observó negro/0,25 mm,
pero la reconstrucción anterior lo habría convertido a rojo/0,70 mm. No
se sustituye silenciosamente por BYLAYER. La muestra arquitectónica congelada
sólo tenía BYLAYER en sus entidades de papel; no requiere esta sustitución.

### Optional local drawing portal

An already composed canonical drawing order with the explicit combined template
can also be selected in the opt-in, loopback-only local drawing portal (see
[local portal](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md)). Select the exact original
IFC and DXF bytes, review the combined paper selections, exclusions, region
declaration, and read-only plan; confirm the exact plan separately before
generating a draft ZIP and receipt. The browser checks the combined layout
schema, declared paper/fields, exact request hash, region and warning position,
and the ZIP manifest, member hashes and native audit. This is not a template
composer, geometry or print/appearance proof, professional approval, or
submission. The architecture-only synthetic browser test does not establish
support for a particular office's models or multidisciplinary coverage.

### Refusals with explicit original geometry and regions

The combined composer still refuses the same uncovered conservative geometry/text
envelope, sub-1 mm viewport clearance, or draft-warning intersection/outside-paper
cases. It does not expand/reposition any selection or suggest a safe design.
A refusal now identifies the original selected handle/type (and editable field
role where relevant), observed conservative envelope in paper mm (XY from lower
left), and applicable reserved-region indexes. The local composer writes a bounded
`office-combined-placement-diagnostic/v1` JSON record to stderr after the Spanish
error, with exact source SHA, layout, original INSERT, full-precision envelope and
declared rectangles. No titleblock text or field values are printed. Review these
coordinates in the original office drawing, explicitly revise the declared
region if justified and submit a fresh review. An envelope is conservative, not a
glyph-fit or print-equivalence certificate. The independent PDF glyph guard can
also report an observed character bbox when the original baseline was matched;
otherwise it explicitly does not invent one. No output file is written on
refusal; legacy mode retains its original errors and behavior.

Research replay on the unchanged frozen synthetic M52 stationery
SHA-256 `93af5fff5fadcbab3ee470a4492455d0ad01a087123c372b3afd71ed578ae3f2`
used the original two failed operator region choices, not a modified fixture.
Both still refused and exposed original paper TEXT handle 51, observed envelope
`[20,18.5,191,23]` mm contrasting with paper region 6
`[15,15,170,30]` mm. The third existing conservative operator choice still
returned precisely the original composition review confirmation
`8021168bf0fe79899bf640be242d19f683c1bcf0c02fb11b048896d0297e61de`.
No native drawing was generated or source changed. This makes a specific refusal
actionable; it is not a measured reduction in human effort.

### Repetición independiente de usabilidad (mismas fuentes congeladas)

El operador reprodujo las tres elecciones originales de región rechazadas
sin modificarlas. Las tres devolvieron el handle 51 de la entidad TEXT
directa, layout e INSERT exactos y SHA de plantilla, la envolvente
conservadora [20, 18.5, 191, 23] mm y la región declarada insuficiente
(máximo X de 160 o 170 mm). Se distingue explícitamente la envolvente de
seguridad de la anchura de glifos observada; la corrección corresponde a
una región declarada por el operador, no a mover geometría o reducir
márgenes automáticamente. Ninguna configuración rechazada publicó JSON.
La misma selección conservadora anteriormente válida produjo inventario,
preview y candidata byte a byte idénticos al flujo previo, sin invocar
plan de geometría ni generar planos; cuatro fuentes/instrucciones
originales permanecieron exactas. La prueba fue independiente y duró
27 s de operación de agente sintético, no una medición humana o de ROI.
