"""Distinct review-only copy set, actual original synthetic typed archives."""
import copy
import io
import json
import zipfile

import pytest

from app.core import mixed_historical_current_review as review
from app.core import declared_ifc_native as native,mixed_plan_revision as revision
from test_declared_ifc_literal_tags import labelled
from test_mixed_plan_revision import bundle,revise,pair

work=review.work


def archive_bundle(b):
    p=json.loads(b["plan"])
    args=(b["source_name"],*(b[k] for k in ("source","inventory","declaration","template","recipe")))
    archive,receipt=native.execute_with_receipt(*args,b["plan"],p["confirmation_sha256"])
    return {**b,"archive":archive,"receipt":receipt}


def request(a,b,pairing,origins=("HISTORICAL","CURRENT")):
    pairs=json.loads(pairing)["view_pairs"]
    return work.canonical({"schema":review.REQUEST,"pairing_raw":work.ident(pairing),
        "prior_archive_raw":work.ident(a["archive"]),"current_archive_raw":work.ident(b["archive"]),
        "prior_receipt_raw":work.ident(a["receipt"]),"current_receipt_raw":work.ident(b["receipt"]),
        "decisions":[{**p,"origin":o} for p,o in zip(pairs,origins)]})


@pytest.fixture(scope="module")
def exact():
    args,ids,_=labelled(False)
    a=bundle(args);b=revise(a,ids,shift_gear=True)
    pairing=pair(a,b)
    return archive_bundle(a),archive_bundle(b),pairing


@pytest.fixture(scope="module")
def completed(exact):
    a,b,pairing=exact;req=request(a,b,pairing)
    raw=review.plan(a,b,pairing,req);p=json.loads(raw)
    assert p["status"]=="ready_for_exact_review_package_confirmation"
    archive=review.export(a,b,pairing,req,raw,p["confirmation_sha256"])
    receipt=review.verify_review(a,b,pairing,req,raw,p["confirmation_sha256"],archive)
    return req,raw,p,archive,json.loads(receipt)


def test_actual_distinct_review_package_origin_bytes_and_independent_replay(exact,completed):
    a,b,_=exact;_,raw,p,archive,r=completed
    assert p["counts"]=={"view_pairs":2,"requested_current":1,"requested_historical":1,
                         "blocked_historical_choices":0,"planned_members":4}
    assert p["decisions"][0]["historical_reference_eligible"] is True
    assert p["decisions"][1]["historical_reference_eligible"] is False
    assert [d["planned_origin"] for d in p["decisions"]]==["HISTORICAL","CURRENT"]
    assert r["both_original_bundles_reverified"] and r["selected_package_member_bytes_reverified"] and r["exact_review_archive_bytes_reproduced"]
    assert not any(r[k] for k in ("current_issue","historical_bytes_are_current_source","native_reissue_supported",
                                   "professional_approval","source_replaced","retirement_performed","submission_performed"))
    with zipfile.ZipFile(io.BytesIO(archive)) as z,zipfile.ZipFile(io.BytesIO(a["archive"])) as old,zipfile.ZipFile(io.BytesIO(b["archive"])) as new:
        assert set(z.namelist())=={review.MANIFEST,"historical/views/A/A01.dxf","historical/views/A/A01.pdf","current/views/E/E01.dxf","current/views/E/E01.pdf"}
        m=json.loads(z.read(review.MANIFEST));assert m["schema"]==review.PACKAGE and m["plan_raw"]==work.ident(raw) and m["review_plan"]==p
        for item in r["members"]:
            prior=item["origin"]=="HISTORICAL"
            data=(old if prior else new).read(item["original_member_path"])
            assert z.read(item["name"])==data and item["sha256"]==review.sha(data)
            assert item["source"]["sha256"]==review.sha((a if prior else b)["source"])
            assert item["receipt_raw"]==work.ident((a if prior else b)["receipt"])
            assert item["plan_raw"]==work.ident((a if prior else b)["plan"])


def test_actual_changed_or_omitted_historical_blocks_whole_package(exact):
    a,b,pairing=exact;req=request(a,b,pairing,("HISTORICAL","HISTORICAL"))
    raw=review.plan(a,b,pairing,req);p=json.loads(raw)
    assert p["status"]=="blocked" and p["counts"]["planned_members"]==0
    assert all(d["planned_origin"] is None and not d["members"] for d in p["decisions"])
    assert "selected_endpoints_not_all_emitted_and_equal" in p["decisions"][1]["historical_abstention_reasons"]
    assert "literal_label_evidence_not_equal" in p["decisions"][1]["historical_abstention_reasons"]
    with pytest.raises(ValueError,match="unblocked"):review.export(a,b,pairing,req,raw,p["confirmation_sha256"])


@pytest.mark.parametrize("mutation",["missing","duplicate","origin","stale_archive","stale_receipt","unpaired","bool_size","wrong_view","stale_source"])
def test_explicit_scope_and_exact_pins_fail_before_verification(exact,monkeypatch,mutation):
    a,b,pairing=exact;a=dict(a);b=dict(b);req=json.loads(request(a,b,pairing))
    if mutation=="missing":req["decisions"].pop()
    elif mutation=="duplicate":req["decisions"][1]=copy.deepcopy(req["decisions"][0])
    elif mutation=="origin":req["decisions"][1]["origin"]="copied"
    elif mutation=="stale_archive":req["prior_archive_raw"]["sha256"]="0"*64
    elif mutation=="stale_receipt":req["current_receipt_raw"]["sha256"]="0"*64
    elif mutation=="unpaired":
        p=json.loads(pairing);p["view_pairs"].pop();pairing=work.canonical(p);req["pairing_raw"]=work.ident(pairing);req["decisions"].pop()
    elif mutation=="bool_size":req["prior_receipt_raw"]["bytes"]=True
    elif mutation=="wrong_view":req["decisions"][0]["current_view_id"]="UNKNOWN"
    elif mutation=="stale_source":b["source"]+=b" "
    monkeypatch.setattr(native,"verify",lambda *_:pytest.fail("Invalid request reached native verifier"))
    with pytest.raises(ValueError):review.plan(a,b,pairing,work.canonical(req))


def test_actual_resealed_receipt_does_not_replace_independent_original_verification(exact):
    a,b,pairing=exact;forged=dict(a);r=json.loads(a["receipt"])
    r["professional_approval"]=True;r["receipt_sha256"]=review.proof_id({k:v for k,v in r.items() if k!="receipt_sha256"})
    forged["receipt"]=work.canonical(r)
    with pytest.raises(ValueError,match="receipt does not reproduce"):
        review.plan(forged,b,pairing,request(forged,b,pairing))


def test_stale_or_resealed_confirmation_and_forged_origin_refused(exact,completed,monkeypatch):
    a,b,pairing=exact;req,raw,p,archive,_=completed
    # Pre-confirmation guard before any source/worker replay.
    with monkeypatch.context() as m:
        m.setattr(native,"verify",lambda *_:pytest.fail("Wrong token reached worker"))
        with pytest.raises(ValueError,match="confirmation"):review.export(a,b,pairing,req,raw,"0"*64)
    forged=copy.deepcopy(p);forged["decisions"][0]["members"][0]["origin"]="CURRENT"
    forged["confirmation_sha256"]=review.proof_id({k:v for k,v in forged.items() if k!="confirmation_sha256"})
    with pytest.raises(ValueError,match="no longer matches"):
        review.export(a,b,pairing,req,work.canonical(forged),forged["confirmation_sha256"])


def test_strict_review_zip_rejects_member_substitution_or_origin_relabel(exact,completed,monkeypatch):
    a,b,pairing=exact;req,raw,p,archive,_=completed
    with zipfile.ZipFile(io.BytesIO(archive)) as z:expected={n:z.read(n) for n in z.namelist()}
    members={n:v for n,v in expected.items() if n!=review.MANIFEST}
    # The successful actual independent replay above established this exact
    # plan and original copy set. Exercise archive layer attacks separately
    # without repeatedly rerunning costly source workers for each bad ZIP.
    monkeypatch.setattr(review,"_confirmed",lambda *_:(p,members))
    wrong=copy.deepcopy(expected);name="historical/views/A/A01.dxf"
    with zipfile.ZipFile(io.BytesIO(b["archive"])) as z:wrong[name]=z.read("views/A/A01.dxf")
    bad_m=copy.deepcopy(expected);m=json.loads(bad_m[review.MANIFEST]);m["review_plan"]["decisions"][0]["members"][0]["origin"]="CURRENT"
    m["manifest_sha256"]=review.proof_id({k:v for k,v in m.items() if k!="manifest_sha256"});bad_m[review.MANIFEST]=work.canonical(m)
    for forged in (review._pack(wrong),review._pack(bad_m),archive+b"trailing",b"prefix"+archive,
                   review._pack({**expected,"hidden.txt":b"fake"})):
        with pytest.raises(ValueError):review.verify_review(a,b,pairing,req,raw,p["confirmation_sha256"],forged)


def _row(id,context=()):
    return {"prior_view_id":id,"current_view_id":id,"scope_status":"explicit_scope_comparable_for_selected_endpoints",
            "selected_comparison_performed":True,"selected_rows":[{"status":"same_observed_selected_endpoints",
                "endpoint_comparison_performed":True,"prior":{"result":"emitted"},"current":{"result":"emitted"}}],
            "prior_label_count":0,"current_label_count":0,
            "presentation":{"changed_components":[],"sheet_metadata_changed_fields":[],"native_component_changed_fields":[]},
            "prior_context_view_ids":list(context),"current_context_view_ids":list(context),
            "context_comparison":{"status":"same_declared_context_pairing_order","prior_unpaired_context_view_ids":[],
                                  "current_unpaired_context_view_ids":[],"any_paired_context_scope_abstained":False}}


def test_conservative_historical_guard_unknown_scope_context_and_label_evidence():
    a,e=_row("A"),_row("E",("A",))
    assert review._historical_reasons(e,{"A":a,"E":e})==[]
    bad=copy.deepcopy(a);bad.update(scope_status="comparison_abstained_scope",selected_comparison_performed=False,selected_rows=[])
    assert "selected_scope_not_comparable" in review._historical_reasons(bad,{"A":bad})
    assert "context_dependency_not_equal" in review._historical_reasons(e,{"A":bad,"E":e})
    changed=copy.deepcopy(a);changed["prior_label_count"]=1
    assert "literal_label_evidence_not_equal" in review._historical_reasons(changed,{"A":changed})
    a["prior_context_view_ids"]=["E"]
    assert "context_cycle_not_supported" in review._historical_reasons(e,{"A":a,"E":e})


def test_missing_placement_witness_blocks_historical_even_with_actual_verified_archives(exact,monkeypatch):
    a,b,pairing=exact
    # Simulate only unavailable independent bounded placement witness, not a
    # forged comparator response. Both actual source plans and typed archives
    # still replay exactly; comparator must abstain rather than infer scope.
    monkeypatch.setattr(revision,"_placement_witness",lambda *_a:({},None))
    raw=review.plan(a,b,pairing,request(a,b,pairing));p=json.loads(raw)
    assert p["status"]=="blocked" and p["counts"]["planned_members"]==0
    assert p["decisions"][0]["scope_status"]=="comparison_abstained_scope"
    assert "storey_orientation_unverified" in p["decisions"][0]["scope_abstention_reasons"]
    assert "selected_scope_not_comparable" in p["decisions"][0]["historical_abstention_reasons"]
    # CURRENT is an explicit compatible artifact-origin choice even though
    # this scope cannot be compared. Whole requested package remains blocked.
    assert p["decisions"][1]["origin"]=="CURRENT" and p["decisions"][1]["choice_compatible"] is True
    assert all(x["planned_origin"] is None for x in p["decisions"])
