"""Actual original fictional source demo, no real owner or model data."""
import json
import sys
from pathlib import Path
import zipfile
import io

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import generate_office_floor_demo as demo
import verify_office_floor_demo as qa


def test_demo_generator_original_inputs_only_and_stable_unconfirmed_choices():
    files=demo.files()
    assert files==demo.files()
    assert set(files)=={demo.MODEL,demo.TEMPLATE,"SOURCE-INDEX.json","LEEME.md"}
    i=json.loads(files["SOURCE-INDEX.json"])
    assert i["synthetic"] is True and i["professional_approval"] is False
    assert i["frame_declaration"]["confirm_project_si_coordinates_no_transform"] is False
    assert i["template_request_choices"]["confirm_blank_stationery"] is False
    assert i["template_request_choices"]["confirm_paper_mm"] is False
    assert i["placement_choices"]["confirm_reserved_area"] is False
    assert [len(v["selected_occurrences"]) for v in i["views"]]==[12,6,6]
    assert [v["context_view_ids"] for v in i["views"]]==[[],["AR"],["AR"]]
    assert len({row["occurrence"]["guid"] for rs in i["authored_shapes"].values() for row in rs})==24
    assert i["paper"]=="A3" and i["scale"]==50


def test_actual_three_native_documentary_sheets_with_exact_receipt_and_shape_oracle():
    files=demo.files();before=files.copy()
    out=qa.verify_fixture(files)
    assert files==before
    report=json.loads(out["qa-aggregate.json"])
    assert report["synthetic_only"] and report["source_unchanged"] and report["template_unchanged"]
    assert report["independent_receipt_equal"] and report["native_artifacts"]==6 and not report["professional_approval"]
    assert [(s["view"],s["primary_occurrences"],s["context_occurrences"],s["native_line_count"],s["literal_tags"])
            for s in report["sheets"]]==[("AR",12,0,96,0),("EL",6,12,120,6),("EQ",6,12,120,6)]
    with zipfile.ZipFile(io.BytesIO(out["native-demo.zip"])) as z:
        assert len(z.namelist())==7 and len([p for p in z.namelist() if p.endswith(".pdf")])==3
