# One source, explicit view scopes (local evidence prototype)

This is **not** a second IFC, full sheet compiler, discipline classifier,
production integration or approval. It addresses the narrower source-scope
problem exposed when a single IFC contains architecture and explicitly
authored equipment. The existing first-drawing order expects a distinct
source file per discipline; duplicating a file under another name, changing
its contents or inventing a discipline would destroy the source-bound
contract. Those workarounds are not supported.

## Reproduce read-only inventory and evidence

```sh
python scripts/declared_ifc_views.py inventory ./sources/mixed.ifc --output inventory.json
# Review original source identities and explicitly make choices.json.
python scripts/declared_ifc_views.py prove ./sources/mixed.ifc --inventory inventory.json --declaration choices.json --output evidence.json
```

The exact inventory is derived using the existing isolated authored-space
membership worker. It verifies the independent lexical STEP ID inventory
against the native parser, retains every accounted non-opening element,
and shows GUID/STEP/class, explicit direct-storey membership, represented
status, and ambiguity/unresolved membership. Spaces and unresolved members
are counted, but **not selectable** by this narrower direct-storey prototype.
Neither floor name/elevation nor element class selects a view automatically.

Example declaration (replace occurrence values and hashes with actual explicitly
reviewed source values; this is not executable as-is):

```json
{
  "schema":"declared-ifc-source-views/v1",
  "source":{"name":"mixed.ifc","bytes":123,"sha256":"<exact original SHA>"},
  "inventory_sha256":"<exact inventory digest>",
  "frame_declaration":{
    "reference":"Operator declares SI local project frame",
    "confirm_project_si_coordinates_no_transform":true
  },
  "views":[
    {"view_id":"A01","declared_role":"architecture-cut",
     "storey":{"step_id":31,"guid":"<exact floor GUID>"},"mode":"section",
     "plane_z":1.2,"band_bottom":0,"band_top":3,
     "selected_occurrences":[{"step_id":80,"guid":"<original occurrence GUID>","type":"IfcWall"}]},
    {"view_id":"E01","declared_role":"equipment-projection",
     "storey":{"step_id":31,"guid":"<exact floor GUID>"},"mode":"projection",
     "plane_z":1.2,"band_bottom":0,"band_top":1.2,
     "selected_occurrences":[{"step_id":224,"guid":"<original occurrence GUID>","type":"IfcSanitaryTerminal"}]}
  ]
}
```

The numbers are **absolute IFC project coordinates in metres**, not implicit
offsets from a name/elevation. A section uses the declared plane; a
projection uses clipped per-object mesh silhouettes within the declared
Z band, with the upper bound equal to the declared reference plane.
An occurrence intersecting the band need not be entirely below its upper
bound. No guarantee of full lower-level occurrence coverage, inferred
openings, systems, installed equipment, visibility, room assignment,
alignment, engineering or technical design. Projection does not produce
centre-lines, symbols or estimated equipment.

The source is read once per process invocation; the independent inventory
is freshly replayed from the exact bytes before any geometry. A self-hashed
invented inventory, altered/reformatted inventory, stale source, type/GUID/
STEP discrepancy, wrong direct-storey membership, duplicate or empty
selection, or ambiguous storey selection does not supply geometry. All
views are passed together to the **existing ordinary bounded geometry
worker** (one iterator, no source duplication, no worker or cap changes).
The worker still extracts the whole source, including unselected objects;
this is deliberately **not selected-only native extraction** and excluded
objects can consume the resource budget. The response for each view is
checked against the independent complete original source membership:
exact GUID/STEP/class, all emitted and omitted rows, representation
declaration, no duplicate/missing identities, complete segment accounting,
ordinary triangle/segment limits and SI-coordinate policy. Only then is
the explicit population filtered. Every selected occurrence is included
in the evidence as emitted segment count+canonical endpoint multiset
digest (multiplicity retained per occurrence), or an explicit omission
reason. Excluded identities have a digest and counts by class/reason
recomputable from the inventory and declaration. Empty or partially
omitted selected geometry is visibly flagged; no drawing is produced.
This is a replayable source-bound **geometry evidence** report, not
independent geometric algorithm certification or a rendered drawing.

The local CLI reuses strict input/output guards: regular files, no source
or declaration hardlinks/FIFOs/symlinked paths, no ascending path segments,
private 0600 exclusive output through a pinned directory descriptor.
Ordinary IFC ≤16 MiB, ≤3,500 non-opening elements, ≤8 views, worker ≤500,000
triangles and ≤100,000 aggregate whole-source segments; inventory/proof
≤2 MiB, declaration ≤512 KiB. Existing isolated process resource limits
and local parent 3 GiB/90 CPU seconds; external wall deadline recommended
for multiple bounded workers. No new route, worker, default activation,
source mutation, persisted geometry or CAD/PDF output.

## Evidence

Synthetic one-source fixture with lower wall/terminal, above-band
furniture and another storey's furniture: one actual IFC geometry iterator
with two independent declared views, exact four expected rectangle
segments from lower terminal; selected upper equipment explicitly omitted,
other-storey member excluded. Both repeated storey names remain distinct.
Negative tests exercise stale/resealed inventory, wrong class/GUID/STEP,
wrong/ambiguous storey, duplicate/missing selection, explicit frame/plane
and geometry response omissions/misrouting/count contradiction. Exact
CLI outputs are private, with source bytes unchanged. **Synthetic proof,
not customer time savings.**

Frozen fourth case (metadata-only read of authorized operator source,
no acceptance-oracle or raw data published): MIRADOR 52 synthetic IFC
15,558 bytes, SHA-256
`00ff014c38796a4481b325e40d81758d47d500ed5bf103995472ea55acf89e96`;
335 STEP identities, 16 non-opening elements and no openings; all 16
unique direct-storey members with no unresolved members. One explicit
access storey at origin Z=0 has 12 members (seven walls, slab, column,
two sanitary terminals, furniture). Two distinct storeys both named
ENTREPISO at Z=3 and Z=6 have two members each. Name-only ENTREPISO remains
ambiguous, no selection. No fixture geometry or drawing success claimed.

## Remaining integration barrier

The ordinary drawing compiler and first-issue/reissue artifacts require a
per-source discipline key, shared level/band config, separate source
report per discipline, and unique exact source-binding map. It is unsafe
to feed this proof into that contract by fake duplicate files or copying
source hashes under different roles. A future explicit new work-order
schema should normalize single source identity plus declared view IDs,
each binding the immutable inventory, source scope, exact selection and
cut. Context architecture must be separately explicitly included on the
equipment sheet, not inferred. It must integrate with sheet metadata,
stationery, registered viewports, independent exact DXF GUID/STEP/class
and endpoints, PDF native vector proof and existing output/resource caps.
Historical reissue schema remains untouched. The present evidence is a
bounded technical feasibility demonstration only; **no full frozen
fourth-case acceptance**.

### Correspondencia exacta de vistas del trabajador

La extracción ordinaria sigue usando el mismo iterador y los mismos límites.
Sólo para este prototipo se solicita un envelope de evidencia por vista:
SHA-256 de la fuente cruda realmente leída, ordinal, solicitud exacta de
modo/plano/banda, digest del resultado completo y digest de ese vínculo
fuente/ordinal/solicitud/resultado. Se exige el inventario exacto y ordenado;
una vista intercambiada, retitulada, ausente, adicional o con digest obsoleto
bloquea la prueba. El informe conserva ambos digests por vista. Además,
se comprueban las omisiones y los contadores compatibles con el modo
(p. ej. una proyección no podía omitir/contar caras coplanares de corte).
No se añade ninguna extracción nativa, ni se modifica el retorno normal
del compilador. Esto no es una firma del trabajador: se confía en su código
aislado y en su computación, no se autentica un proceso capaz de falsificar
y rehacer todos los digests. El CLI también vuelve a comprobar el directorio
de entrada anclado tras cada lectura.
