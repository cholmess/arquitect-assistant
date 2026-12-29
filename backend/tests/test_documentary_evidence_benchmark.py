"""Offline synthetic calibration guard; licensed artifacts never required in CI."""
from pathlib import Path
import io
import json
import sys
import zipfile

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from benchmark_documentary_evidence import calibration,product_demo,contract_inputs,closed,pdf_field_fixture,dxf_fixture,register,binding,csv_bytes,CID,FIELD,PDF,DXF,CFG
from app.core import issue_gate,release_closure,release_ledger


def test_seeded_documentary_calibration_strict_identity_and_role_links():
    result=calibration()
    assert result["case_order_seed"]==20261229
    assert result["gate_false_green_cases"]==[]
    assert result["gate_false_block_cases"]==[]
    assert result["field_exact_expected_status"]==10 and result["field_total"]==12
    assert result["field_safe_abstentions"]==2 and result["field_false_current"]==0
    assert result["role_and_link_blocked"]==4
    cases={c["case"]:c for c in result["cases"]}
    assert cases["spoofed_revision_cmap"]["actual_gate"]=="document_metadata_review_required"
    assert cases["wrong_field_page"]["actual_field"]=="new_value_observed"
    assert not cases["wrong_field_page"]["field_sheet_page_hash_link"]
    assert cases["discipline_declared_only"]["truth_gate_code_revision_and_package"] is None
    assert not cases["discipline_declared_only"]["discipline_observed"]
    assert all(not c["professional_approval"] for c in result["cases"])


def test_exact_product_demo_remains_human_drawing_review():
    r=product_demo()
    assert r["gate_identity_policy"]==issue_gate.PDF_IDENTITY_POLICY
    assert r["metadata_matched_links"]==2 and r["drawing_content_reviewed"]==0
    assert r["ledger_status"]=="human_drawing_review_required" and not r["professional_approval"]
    assert all(f["native_status"]=="visibility_unverified" for f in r["fields"])


def test_conflicting_required_role_and_stale_copy_never_close():
    files,c,m=contract_inputs()
    wrong=[(n,b.replace(b"GR-100",b"GR-999") if n=="spec.csv" else b) for n,b in files]
    r=release_closure.preview(wrong,c,m)
    assert r["status"]=="blocked" and "conflicting_value" in {x["reason"] for x in r["blockers"]}
    z,_=closed((files,c,m))
    with zipfile.ZipFile(io.BytesIO(z)) as archive:parts={n:archive.read(n) for n in archive.namelist()}
    parts["copies/spec.csv"]=parts["copies/spec.csv"].replace(b"GR-200",b"GR-100")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as archive:
        for n,b in parts.items():archive.writestr(n,b)
    reg=register();gate=issue_gate.verify(reg,binding(),[(PDF,pdf_field_fixture()),(DXF,dxf_fixture())],
                                        CFG)
    links=csv_bytes([["canonical_id","field","sheet_id","sheet_revision"],[CID,FIELD,"A101","B"]])
    with pytest.raises(ValueError):release_ledger.build(out.getvalue(),json.dumps(gate).encode(),reg,links)
