"""Real core pipeline on entirely original, invented equipment handoff tokens."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from demo_foodservice_substitution import generate_inputs,run


def test_foodservice_exact_cross_company_handoff(tmp_path):
    inputs=tmp_path/"synthetic";out=tmp_path/"results"
    generate_inputs(inputs)
    summary=run(inputs,out)
    assert summary["synthetic"] and not summary["commercial_validation"]
    assert summary["gate_pdf_identity_policy"]=="strict-native-literal/v2"
    assert summary["role_instances"]==6 and summary["closure_proposals"]==5
    assert summary["selected_pdf_notes"]=={"stale":1,"current":1}
    assert summary["whole_drawing_reviews"]==0 and summary["quality"]["critical_silent_errors"]==[]
    assert len(summary["negative_cases"])==13
