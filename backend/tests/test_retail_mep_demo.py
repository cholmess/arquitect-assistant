"""Regression of the checked-in synthetic cross-artifact pilot assets."""
import importlib.util
from pathlib import Path


def test_real_retail_pilot_assets_through_closure_gate_and_ledger(tmp_path):
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("retail_pilot_demo", root / "scripts" / "demo_retail_mep_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    summary = module.run(module.DEMO, tmp_path / "output")
    assert summary["release_status"] == "human_drawing_review_required"
    assert summary["verified_tabular_cells"] == 3
    assert summary["ledger_counts"]["metadata_matched_links"] == 2
    assert summary["ledger_counts"]["drawing_content_reviewed"] == 0
    assert summary["negative_cases"]["conflicting_boq"] == "blocked_no_export"
