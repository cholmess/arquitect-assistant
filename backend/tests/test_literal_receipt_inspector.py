"""Declared receipt recognition only; never re-read authority or originals."""
import copy,json
import pytest
from fastapi.testclient import TestClient
from app.core import (office_literal_register as literal,office_literal_reverify as reverify,
                      gate_source_reverification as gate_replay,receipt_inspector as inspector,
                      release_closure as closure)
from tests.test_gate_source_reverification import inputs

SOURCE=b"ID,Value,Unit\nX-1,MODELO-A,u\nX-2,MODELO-B,u\n"
SELECTION={"delimiter":",","row_ranges":[[2,3]],"columns":[{"column":"A","label":"ID","kind":"id"},{"column":"B","label":"Value","kind":"literal"},{"column":"C","label":"Unit","kind":"unit"}]}

def encode(r):return json.dumps(r,ensure_ascii=False).encode()

def sealed(r,field,change):
    result=copy.deepcopy(r);change(result)
    result[field]=closure.digest({k:v for k,v in result.items() if k!=field})
    return encode(result)

@pytest.fixture
def receipts():
    derived,proof=literal.derive("original.csv",SOURCE,SELECTION)
    good=reverify.verify("original.csv","derived.csv",SOURCE,derived,encode(proof))
    blocked=reverify.verify("original.csv","derived.csv",SOURCE,derived+b"\n",encode(proof))
    invalid=reverify.verify("original.csv","derived.csv",SOURCE,derived,b"{}")
    return proof,good,blocked,invalid

def assert_only_json(raw,kind,status):
    r=inspector.inspect(raw)
    assert r["kind"]==kind and r["declared_status"]==status and r["file_sha256"]==closure.sha(raw)
    assert r["embedded_digest"]["sha256"]==json.loads(raw)[r["embedded_digest"]["field"]]
    assert r["source_artifact_bytes_reread"] is False and r["current_project_revision_verified"] is False
    assert r["professional_approval"] is False and r["authorship_authenticated"] is False
    assert r["receipt_integrity"]=="self_digest_and_declared_structure_consistent"
    return r


def test_literal_receipts_do_not_replay_or_claim_authority(receipts,monkeypatch):
    def no_original(*a,**k):pytest.fail("Receipt-only inspection attempted original read")
    monkeypatch.setattr(literal,"derive",no_original)
    monkeypatch.setattr(reverify,"verify",no_original)
    proof,good,blocked,invalid=receipts
    p=assert_only_json(encode(proof),"office_literal_register","literal_derivative_not_approved")
    a=assert_only_json(encode(good),"office_literal_reverification","literal_derivative_reverified")
    b=assert_only_json(encode(blocked),"office_literal_reverification","literal_derivative_reverification_blocked")
    c=assert_only_json(encode(invalid),"office_literal_reverification","literal_derivative_reverification_blocked")
    assert p["metrics"][-1]["value"]==6 and a["metrics"][-1]["value"]==6
    assert len(b["metrics"])==2 and len(c["metrics"])==2 # no verified scope for a blocked receipt
    assert "no se reabrió" in a["scope"] and "no adopta" in a["scope"]


@pytest.mark.parametrize("change",[
    lambda r:r.update(derived_register_approved=True),
    lambda r:r.update(source_approval_inferred=True),
    lambda r:r.update(selected_cells=True),
    lambda r:r.update(selected_cells=99),
    lambda r:r.update(selection_sha256="0"*64),
    lambda r:r["cell_provenance"][0]["cells"][0].update(source_coordinate="R999C9"),
    lambda r:r["cell_provenance"][0]["cells"][0].update(output_column=True),
    lambda r:r["cell_provenance"][0]["cells"][0].update(extra="unknown"),
    lambda r:r.update(unknown="field"),
    lambda r:r["limitations"].__setitem__(0,"Approved source and complete drawing"),
])
def test_literal_provenance_resealed_contradictions_rejected(receipts,change):
    with pytest.raises(ValueError):inspector.inspect(sealed(receipts[0],"report_sha256",change))

@pytest.mark.parametrize("change",[
    lambda r:r.update(professional_approval_inferred=True),
    lambda r:r.update(source_authority_authenticated=True),
    lambda r:r.update(derived_register_adopted=True),
    lambda r:r["checks"].update(source_bytes_match=False),
    lambda r:r["checks"].update(semantic_provenance_reproduced=False),
    lambda r:r["checks"].update(proof_integrity=1),
    lambda r:r.update(failure="source_bytes_mismatch"),
    lambda r:r.update(reverified=False),
    lambda r:r.update(status="literal_derivative_reverification_blocked"),
    lambda r:r["reproduced_proof"].update(proof_report_sha256="0"*64),
    lambda r:r["reproduced_proof"].update(derived_csv_sha256="0"*64),
    lambda r:r["verified_counts"].update(selected_rows=True),
    lambda r:r["verified_counts"].update(selected_cells=999),
    lambda r:r.update(declared_proof=None),
    lambda r:r.update(reproduced_proof=None),
    lambda r:r["limitations"].__setitem__(0,"Approved source"),
])
def test_success_reverification_resealed_contradictions_rejected(receipts,change):
    with pytest.raises(ValueError):inspector.inspect(sealed(receipts[1],"reverification_sha256",change))

@pytest.mark.parametrize("change",[
    lambda r:r.update(verified_counts={"selected_rows":1,"selected_columns":2,"selected_cells":2}),
    lambda r:r["checks"].update(scope_reproduced=True),
    lambda r:r["checks"].update(semantic_provenance_reproduced=True),
    lambda r:r.update(failure="semantic_provenance_mismatch"),
    lambda r:r.update(reverified=True),
])
def test_blocked_reverification_cannot_claim_scope_resealed(receipts,change):
    with pytest.raises(ValueError):inspector.inspect(sealed(receipts[2],"reverification_sha256",change))


def test_gate_source_replay_receipts_pending_stays_pending(monkeypatch):
    complete=gate_replay.reverify(*inputs())
    pending=gate_replay.reverify(*inputs(attack=True))
    def no_original(*a,**k):pytest.fail("Receipt-only inspection attempted gate source replay")
    monkeypatch.setattr(gate_replay,"reverify",no_original)
    for r,status in ((complete,"strict_gate_replay_metadata_match_declared"),(pending,"strict_gate_replay_with_pending_declared")):
        out=assert_only_json(encode(r),"gate_source_reverification",status)
        assert "no se recibieron PDF/DXF" in out["scope"]
    assert pending["counts"]["review_required"]==1 and complete["counts"]["review_required"]==0

@pytest.mark.parametrize("change",[
    lambda r:r.update(register_authority_authenticated=True),
    lambda r:r.update(professional_approval=True),
    lambda r:r.update(whole_drawing_content_verified=True),
    lambda r:r.update(current_project_revision_verified=True),
    lambda r:r.update(source_artifact_bytes_reread=False),
    lambda r:r.update(report_semantically_reproduced=False),
    lambda r:r.update(gate_status="document_metadata_verified"),
    lambda r:r.update(pdf_identity_policy="legacy"),
    lambda r:r["counts"].update(metadata_verified=2),
    lambda r:r["counts"].update(review_required=True),
    lambda r:r["counts"].update(unsupported_files=999),
    lambda r:r["source_bindings"].update(replayed_report_sha256="0"*64),
    lambda r:r["input_files"][1].update(filename=r["input_files"][0]["filename"]),
    lambda r:r["input_files"][0].update(bytes=0),
    lambda r:r["input_files"][0].update(filename="../a.pdf"),
    lambda r:r["limitations"].__setitem__(0,"Approved release"),
])
def test_resealed_gate_replay_incoherent_pending_not_promoted(change):
    r=gate_replay.reverify(*inputs(attack=True))
    with pytest.raises(ValueError):inspector.inspect(sealed(r,"proof_sha256",change))


def test_worker_accepts_new_receipts_only_json_and_legacy_unchanged(receipts,monkeypatch):
    from main import app
    def forbidden(*a,**kw):pytest.fail("Receipt inspection ran in web process")
    monkeypatch.setattr(inspector,"inspect",forbidden)
    c=TestClient(app)
    for raw,kind in ((encode(receipts[0]),"office_literal_register"),(encode(receipts[1]),"office_literal_reverification")):
        r=c.post("/api/v1/receipt-inspect/inspect",files={"file":("proof.json",raw)})
        assert r.status_code==200,r.text
        assert r.json()["kind"]==kind and not r.json()["source_artifact_bytes_reread"]
    bad=c.post("/api/v1/receipt-inspect/inspect",files={"file":("proof.json",b'{"schema":"office-literal-register/v1","schema":"office-literal-register/v1"}')})
    assert bad.status_code==422
