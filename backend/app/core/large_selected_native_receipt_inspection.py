"""Receipt-only inspection for one partial selected large-IFC native sheet.

No source, plan, geometry proof, ZIP, DXF or PDF is loaded. The receipt has
only segment/sheet/artifact counts, not selected/omitted occurrence counts.
"""
from app.core import large_selected_ifc_native as selected
from app.core import large_selected_ifc_views as views, plan_compiler as compiler
from app.core import drawing_production_work_order as work, sheet_profile
from app.core import declared_ifc_native as native, native_pdf_vectors as vectors
from app.core.cad_revision import proposal_id

KIND = "large_selected_native_draft"
LABEL = "Recibo de borrador IFC parcial · ocurrencias seleccionadas"
STATUS = "received_documentary_review_required"
SCOPE = ("Selección parcial declarada, no planta completa: vista {view}, lámina {sheet}. "
         "El recibo no contiene conteos de ocurrencias seleccionadas, incluidas, omitidas o no seleccionadas; "
         "consulta la selección, prueba geométrica y plan originales. Sólo se inspeccionó el JSON y su estructura; "
         "no se recibió ni releyó IFC, DXF, PDF, ZIP, plantilla, receta, inventario, declaración, prueba geométrica o plan. "
         "La reproducción de fuente y comprobaciones nativas son declaraciones previas, no verificación actual de fuentes, "
         "cobertura, vigencia, visibilidad, diseño, autoría o aprobación. Adjuntar conserva únicamente evidencia recibida.")
REQ = "Recibo de selección parcial: estructura, alcance o conteos declarados incoherentes."
TRUE = ("source_tagged_endpoints_rechecked", "native_artifacts_semantically_rechecked", "source_plan_reproduced")
FALSE = ("pre_titleblock_source_dxf_hash_reproduced", "archive_bytes_reproduced", "professional_approval",
         "authorship_authenticated", "alignment_verified", "design_inferred", "legacy_reissue_compatible",
         "submission_performed")
PIN_FIELDS = (
    ("recipe_raw", selected.MAX_RECIPE),
    ("inventory_raw", selected.MAX_INVENTORY),
    ("declaration_raw", selected.MAX_DECLARATION),
    ("plan_raw", selected.MAX_PLAN),
    ("archive", selected.MAX_ARCHIVE),
    ("geometry_proof_raw", views.MAX_PLAN),
)
require = work.require


def _pin(value, cap):
    require(work.exact(value, ("bytes", "sha256")) and type(value["bytes"]) is int
            and 0 < value["bytes"] <= cap and work.digest(value["sha256"]), REQ)


def inspect(blob):
    """Accept only exact canonical producer JSON, no reformatted receipt."""
    r = work.decode(blob, selected.MAX_RECEIPT)
    keys = ("schema", "status", "source", "native_template", *(k for k, _ in PIN_FIELDS),
            "confirmation_sha256", "geometry_proof_sha256", "partial_scope", *TRUE, *FALSE,
            "limitations", "manifest_sha256", "sheet", "counts", "receipt_sha256")
    require(work.exact(r, keys) and r["schema"] == selected.RECEIPT and r["status"] == STATUS
            and r["partial_scope"] == selected.PARTIAL_SCOPE and r["limitations"] == selected.LIMITATIONS
            and work.canonical(r) == blob and work.digest(r["receipt_sha256"])
            and r["receipt_sha256"] == proposal_id({k: v for k, v in r.items() if k != "receipt_sha256"}), REQ)
    require(all(r[k] is True for k in TRUE) and all(r[k] is False for k in FALSE), REQ)
    source = r["source"]
    require(work.exact(source, ("name", "bytes", "sha256")) and compiler.valid_name(source["name"]), REQ)
    _pin({"bytes": source["bytes"], "sha256": source["sha256"]}, selected.MAX_SOURCE)
    work.source_identity(r["native_template"], ".dxf", selected.MAX_DXF)
    for k, cap in PIN_FIELDS:
        _pin(r[k], cap)
    require(all(work.digest(r[k]) for k in ("confirmation_sha256", "geometry_proof_sha256", "manifest_sha256")), REQ)
    # A valid producer's independently distinct exact source, declaration,
    # report, plan and output files cannot share byte identities.
    digests = [source["sha256"], r["native_template"]["sha256"], *(r[k]["sha256"] for k, _ in PIN_FIELDS),
               r["confirmation_sha256"], r["geometry_proof_sha256"], r["manifest_sha256"]]
    s = r["sheet"]
    require(work.exact(s, ("view_id", "sheet_id", "segments", "source_tagged_endpoint_sha256", "files", "native_pdf_emission"))
            and isinstance(s["view_id"], str) and views.TOKEN.fullmatch(s["view_id"])
            and work.digest(s["source_tagged_endpoint_sha256"]) and type(s["segments"]) is int
            and 0 < s["segments"] <= views.MAX_SEGMENTS
            and vectors.valid_marker(s["native_pdf_emission"], s["segments"]), REQ)
    code = sheet_profile.ident(s["sheet_id"])
    paths = native.sheet_paths(s["view_id"], code)
    require(work.exact(s["files"], paths) and all(work.digest(d) for d in s["files"].values()), REQ)
    digests += [s["source_tagged_endpoint_sha256"], *s["files"].values()]
    require(len(set(digests)) == len(digests), REQ)
    c = r["counts"]
    require(work.exact(c, ("verified_sheets", "verified_artifacts", "source_tagged_segments"))
            and all(type(v) is int for v in c.values())
            and c == {"verified_sheets": 1, "verified_artifacts": 2, "source_tagged_segments": s["segments"]}, REQ)
    require(r["archive"]["bytes"] >= 22 + sum(76 + 2 * len(n) + 1 for n in ["manifest.json", *paths]), REQ)
    from app.core.receipt_inspector import result, metric, ref
    metrics = [metric("Láminas parciales declaradas", 1), metric("Artefactos declarados", 2),
               metric("Trazos seleccionados declarados", s["segments"])]
    refs = [ref("IFC declarado", source["sha256"]), ref("Plantilla declarada", r["native_template"]["sha256"]),
            ref("Receta declarada", r["recipe_raw"]["sha256"]), ref("Inventario declarado", r["inventory_raw"]["sha256"]),
            ref("Selección declarada", r["declaration_raw"]["sha256"]), ref("Plan declarado", r["plan_raw"]["sha256"]),
            ref("Prueba geométrica cruda declarada", r["geometry_proof_raw"]["sha256"]),
            ref("Prueba geométrica declarada", r["geometry_proof_sha256"]),
            ref("ZIP declarado", r["archive"]["sha256"]), ref("Manifiesto declarado", r["manifest_sha256"]),
            ref("Confirmación declarada", r["confirmation_sha256"]),
            ref("Contenido de trazos declarado", s["source_tagged_endpoint_sha256"]),
            *(ref(n, s["files"][n]) for n in paths)]
    return result(KIND, LABEL, r, "receipt_sha256", STATUS, metrics, refs,
                  SCOPE.format(view=s["view_id"], sheet=code))
