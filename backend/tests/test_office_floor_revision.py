"""Independent original fictional A/B witness; no mixed native reissue claim."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import generate_office_floor_demo as demo
import verify_office_floor_revision as qa


def test_original_b_independently_authored_single_marker_placement_and_explicit_revision():
    a,b=demo.files("A"),demo.files("B")
    assert a==demo.files() and b==demo.files("B")
    ia,ib=(json.loads(f["SOURCE-INDEX.json"]) for f in (a,b))
    marker=qa._source_change(a,b,ia,ib)
    assert marker["type"]=="IfcLightFixture"
    assert ib["synthetic_revision"]=="B"
    assert [v["sheet"]["revision"] for v in ia["views"]]==["DEMO-R0"]*3
    assert [v["sheet"]["revision"] for v in ib["views"]]==["DEMO-R0","DEMO-R1","DEMO-R0"]
    assert ia["views"][0]==ib["views"][0] and ia["views"][2]==ib["views"][2]
    assert ia["views"][1]["selected_occurrences"]==ib["views"][1]["selected_occurrences"]
    assert ib["frame_declaration"]["confirm_project_si_coordinates_no_transform"] is False


def test_actual_independent_native_plans_and_b_fresh_three_sheet_archive_no_reissue():
    report,prior,current=qa.verify_revision_pair()
    aggregate=json.loads(report["revision-aggregate.json"])
    assert aggregate["actual_source_entities_changed"]==1 and aggregate["paired_views"]==3
    assert aggregate["both_archives_independently_verified"] and aggregate["current_generated_fresh"]
    assert aggregate["legacy_reissue_refused"] and aggregate["prior_archive_as_current_refused"]
    assert aggregate["retained_prior_native_artifacts"]==0 and aggregate["current_native_artifacts"]==6
    assert aggregate["archive_reissue_supported"] is False and aggregate["professional_approval"] is False
    assert prior[demo.MODEL]!=current[demo.MODEL] and prior[demo.TEMPLATE]==current[demo.TEMPLATE]
    assert [r["changed_actual_model_endpoint_occurrences"] for r in aggregate["sheets"]]==[0,1,0]
    assert [r["changed_actual_label_positions"] for r in aggregate["sheets"]]==[0,1,0]
    assert [r["same_observed_pdf_vector_records"] for r in aggregate["sheets"]]==[True,False,True]
    assert not any(r["prior_current_dxf_bytes_equal_observed"] for r in aggregate["sheets"])
