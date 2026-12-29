"""Compact local artifact inventory receipt, never a professional approval."""
import io
import zipfile
from app.core import large_specialty_compare as checked

MAX_RECEIPT=16*1024
SCHEMA="large-specialty-portable-receipt/v1"


def portable_receipt(raw):
    """Use same bounded strict archive and DXF inspection as comparison.

    Original IFC isn't supplied; PDF is hash/header checked, not rendered or
    vector reread. Receipt is a self-digest summary, not an authenticated
    signature, independent source proof or current dossier revision proof.
    """
    verified=checked.inspect(raw)
    m=verified["manifest"]
    c=m["coverage"];model=m["model_scope"]
    expanded=m["schema"]==checked.EXPANDED
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members={x.filename:{"bytes":x.file_size,"sha256":m["artifacts"].get(x.filename)} for x in z.infolist()}
        members["manifest.json"]["sha256"]=checked.sha(z.read("manifest.json"))
    receipt={"schema":SCHEMA,"status":"documentary_draft_review_required",
             "archive":{"bytes":len(raw),"sha256":verified["archive_sha256"],"members":members},
             "source_reference":m["source"],"manifest_sha256":m["manifest_sha256"],
             "draft_schema":m["schema"],"ifc_schema":m["ifc_schema"],"declared_config":m["config"],
             "displayed_ifc_level":m["displayed_ifc_level"],"nominal_extent_m":m["extent_m"],
             "segment_content_sha256":m["segment_content_sha256"],
             "counts":{"selected_elements":c["selected_elements"],"included_elements":c["included_elements"],
                       "selected_omitted":c["selected_omitted"],"unselected_elements":c["unselected_elements"],
                       "excluded_opening_elements":model["excluded_opening_elements"],"model_ifc_elements_total":model["model_ifc_elements_total"],
                       "direct_selected":c["direct_selected_elements"] if expanded else c["selected_elements"],
                       "direct_included":c["direct_included_elements"] if expanded else c["included_elements"],
                       "direct_omitted":c["direct_selected_omitted"] if expanded else c["selected_omitted"],
                       "space_descendant_selected":c["space_descendant_selected_elements"] if expanded else 0,
                       "space_descendant_included":c["space_descendant_included_elements"] if expanded else 0,
                       "space_descendant_omitted":c["space_descendant_selected_omitted"] if expanded else 0,
                       "declared_mesh_triangles":c["triangles"],"projected_dxf_segments":c["segments"]},
             "boundaries":{"zip_member_bytes_hash_checked":True,"declared_manifest_consistency_checked":True,
                           "dxf_line_identity_segments_and_nominal_viewport_reread":True,
                           "pdf_member_hash_and_header_checked":True,"pdf_vectors_reread":False,
                           "original_ifc_bytes_reread":False,"source_geometry_verified":False,
                           "current_project_revision_verified":False,"authorship_authenticated":False,
                           "professional_approval":False,"whole_level_coverage_verified":False,"design_inferred":False},
             "limitations":["Local exact ZIP/DXF consistency only. References are declared by the archive; hashes are not signatures.",
                            "No original IFC or PDF drawing vectors reread; no engineering geometry, design, visibility or approval verified.",
                            "Attach as received evidence only; independently confirm project revision and retain exact archive separately."]}
    receipt["receipt_sha256"]=checked.digest(receipt)
    checked.require(len(checked.canonical(receipt))<=MAX_RECEIPT,"Portable receipt exceeds compact limit")
    return receipt
