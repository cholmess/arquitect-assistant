import copy,json
import pytest
from fastapi.testclient import TestClient
from app.core import receipt_inspector as inspector,release_review_archive as archive,release_review_package as package,release_ledger as ledger
from tests.test_release_review_package import inputs
@pytest.fixture(scope="module")
def proofs():
    blobs,_=inputs();good=archive.replay(package.build(*blobs))
    base=(*blobs[:3],blobs[3].replace(b"A101,B",b"A101,A"))
    blocked=archive.replay(package.build(*base,ledger.build(*base)["manifest_json"].encode()))
    return good,blocked

def test_actual_receipts_only_declared_no_source_reread(proofs,monkeypatch):
    monkeypatch.setattr(archive,"replay",lambda *_:pytest.fail("Original archive reread"))
    for proof in proofs:
        r=inspector.inspect(json.dumps(proof,ensure_ascii=False).encode())
        assert r["kind"]=="review_archive_replay" and r["declared_status"]==proof["status"]
        assert not any(r[k] for k in ("source_artifact_bytes_reread","current_project_revision_verified","authorship_authenticated","professional_approval"))
        assert "no se recibió ni reabrió el ZIP" in r["scope"]

@pytest.mark.parametrize("mutate",[
 lambda r:r.update(professional_approval=True),lambda r:r.update(submission_performed=True),
 lambda r:r.update(gate_originals_reread=True),lambda r:r.update(authorship_authenticated=True),
 lambda r:r.update(exact_archive_bytes_reproduced=False),lambda r:r.update(current_project_revision_verified=True),
 lambda r:r.update(archive_bytes=r["archive_bytes"]+1),lambda r:r["members"][0].update(bytes=True),
 lambda r:r["members"][1].update(name=r["members"][0]["name"]),lambda r:r["members"][0].update(sha256="bad"),
 lambda r:r["counts"].update(role_checks=99),lambda r:r["counts"].update(drawing_content_reviewed=1),
 lambda r:r["counts"].update(metadata_matched_links=999),lambda r:r.update(status="review_archive_reproduced_pending"),
 lambda r:r["limitations"].__setitem__(0,"Approved"),lambda r:r.update(unknown=True),
])
def test_rehashed_blocked_contradiction(proofs,mutate):
    r=copy.deepcopy(proofs[1]);mutate(r);r.pop("replay_sha256");r["replay_sha256"]=ledger.digest(r)
    with pytest.raises(ValueError):inspector.inspect(json.dumps(r).encode())

def test_actual_worker_route(proofs):
    from main import app
    r=TestClient(app).post("/api/v1/receipt-inspect/inspect",files={"file":("replay.json",json.dumps(proofs[0]).encode())})
    assert r.status_code==200,r.text
    assert r.json()["kind"]=="review_archive_replay"

@pytest.mark.parametrize("counts",[
    dict(changes=10,role_checks=10,sheet_links=20,metadata_matched_links=0,blockers=1),
    dict(changes=10,role_checks=10,sheet_links=1,metadata_matched_links=1,blockers=1),
    dict(changes=1,role_checks=1,sheet_links=2,metadata_matched_links=2,blockers=2),
    dict(changes=1,role_checks=1,sheet_links=0,metadata_matched_links=0,blockers=0),
    dict(changes=1,role_checks=1,sheet_links=0,metadata_matched_links=0,blockers=3),
])
def test_rehashed_impossible_blocker_population(proofs,counts):
    r=copy.deepcopy(proofs[1]);r["counts"].update(counts)
    r["status"]="review_archive_reproduced_blocked" if counts["blockers"] else "review_archive_reproduced_pending"
    r.pop("replay_sha256");r["replay_sha256"]=ledger.digest(r)
    with pytest.raises(ValueError):inspector.inspect(json.dumps(r).encode())

def test_coherent_fabrication_remains_only_a_declaration(proofs,monkeypatch):
    # None of these invented fingerprints can be proved from JSON alone.
    r=copy.deepcopy(proofs[0])
    r["archive_sha256"]="1"*64;r["package_manifest_sha256"]="2"*64;r["ledger_manifest_sha256"]="3"*64
    for m in r["members"]:m["sha256"]="4"*64
    r.pop("replay_sha256");r["replay_sha256"]=ledger.digest(r)
    monkeypatch.setattr(archive,"replay",lambda *_:pytest.fail("Source archive reread"))
    result=inspector.inspect(json.dumps(r).encode())
    assert result["receipt_integrity"]=="self_digest_and_declared_structure_consistent"
    assert not any(result[k] for k in ("source_artifact_bytes_reread","current_project_revision_verified","authorship_authenticated","professional_approval"))
    assert "no se recibió ni reabrió el ZIP" in result["scope"]
