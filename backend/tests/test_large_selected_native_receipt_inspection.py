"""Actual producer receipt fixture from the synthetic padded >16 MiB IFC case.

Only the tiny generated JSON receipt and inspection are kept, no IFC/PDF/DXF.
"""
import copy
import json
from pathlib import Path

import pytest
from app.core import receipt_inspector, large_selected_ifc_native as native, large_selected_ifc_views as views
from app.core import drawing_production_work_order as work
from app.core.cad_revision import proposal_id

FIXTURE = Path(__file__).resolve().parents[2] / "frontend/src/components/__fixtures__/large-selected-native-receipt.json"


def fixture():
    f=json.loads(FIXTURE.read_text(encoding="utf-8"))
    return f["raw"].encode(),f["inspection"]


def test_actual_public_synthetic_receipt_read_only_worker():
    raw,expected=fixture()
    r=json.loads(raw);assert r["source"]["bytes"]>16*1024*1024
    assert receipt_inspector.inspect(raw)==expected
    from app.core import cad_execution
    assert cad_execution.run("receipt_inspect",{},[raw])==expected
    assert expected["kind"]=="large_selected_native_draft"
    assert expected["metrics"]==[{"label":"Láminas parciales declaradas","value":1},
                                  {"label":"Artefactos declarados","value":2},{"label":"Trazos seleccionados declarados","value":8}]
    assert "no contiene conteos" in expected["scope"] and "no planta completa" in expected["scope"]
    assert all(expected[k] is False for k in ("source_artifact_bytes_reread","current_project_revision_verified","professional_approval","authorship_authenticated"))
    assert set(x["sha256"] for x in expected["references"]) >= {r["geometry_proof_raw"]["sha256"],r["geometry_proof_sha256"]}


@pytest.mark.parametrize("mutate",[
 lambda r:r.update(partial_scope="WHOLE LEVEL"),
 lambda r:r.update(schema="declared-ifc-native-receipt/v1"),
 lambda r:r.update(professional_approval=True),
 lambda r:r.update(source_plan_reproduced=False),
 lambda r:r.update(source_tagged_endpoints_rechecked=1),
 lambda r:r.update(legacy_reissue_compatible=True),
 lambda r:r.update(selected_omitted=1),
 lambda r:r["source"].update(name="../private.ifc"),
 lambda r:r["source"].update(bytes=native.MAX_SOURCE+1),
 lambda r:r["geometry_proof_raw"].update(bytes=views.MAX_PLAN+1),
 lambda r:r["geometry_proof_raw"].update(sha256=r["plan_raw"]["sha256"]),
 lambda r:r["geometry_proof_raw"].update(sha256=r["geometry_proof_sha256"]),
 lambda r:r["archive"].update(bytes=1),
 lambda r:r["counts"].update(verified_sheets=2),
 lambda r:r["counts"].update(verified_artifacts=True),
 lambda r:r["counts"].update(source_tagged_segments=9),
 lambda r:r["sheet"].update(view_id="OTHER"),
 lambda r:r["sheet"].update(sheet_id=".."),
 lambda r:r["sheet"]["files"].update({"../unknown.dxf":"a"*64}),
 lambda r:r["sheet"]["files"].update({next(iter(r["sheet"]["files"])):r["source"]["sha256"]}),
 lambda r:r["sheet"]["native_pdf_emission"].update(pixel_visibility_verified=True),
 lambda r:r["sheet"]["native_pdf_emission"].update(endpoint_tolerance_pt=0.02),
 lambda r:r["sheet"]["native_pdf_emission"].update(line_occurrences=9),
])
def test_coherently_resealed_structure_or_scope_contradictions_refused(mutate):
    r=json.loads(fixture()[0]);mutate(r)
    r["receipt_sha256"]=proposal_id({k:v for k,v in r.items() if k!="receipt_sha256"})
    with pytest.raises(ValueError):receipt_inspector.inspect(work.canonical(r))


def test_resealed_segment_totals_above_dedicated_cap_and_alternate_raw_refused():
    raw,_=fixture()
    r=json.loads(raw);n=views.MAX_SEGMENTS+1
    r["counts"]["source_tagged_segments"]=r["sheet"]["segments"]=r["sheet"]["native_pdf_emission"]["line_occurrences"]=n
    r["receipt_sha256"]=proposal_id({k:v for k,v in r.items() if k!="receipt_sha256"})
    with pytest.raises(ValueError):receipt_inspector.inspect(work.canonical(r))
    with pytest.raises(ValueError):receipt_inspector.inspect(raw+b"\n")
    with pytest.raises(ValueError):receipt_inspector.inspect(raw.replace(b'"verified_sheets":1',b'"verified_sheets":1.0'))
    with pytest.raises(ValueError):receipt_inspector.inspect(raw[:-1]+b',"professional_approval":false}')
