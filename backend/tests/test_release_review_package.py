import csv,hashlib,io,json,struct,zipfile
import pytest
from fastapi.testclient import TestClient
from app.core import release_review_package as package,release_ledger as ledger,issue_gate,release_closure as closure,cad_execution,ifc_runtime
from tests.test_release_ledger import fixture,native_fixture,rehash_json
from tests.test_release_dxf import mixed_inputs
from tests.test_release_closure import confirm

def inputs(data=None):
    base=data or fixture()
    preview=ledger.build(*base)
    return (*base,preview["manifest_json"].encode()),preview

def inspect(raw,blobs,preview):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert tuple(z.namelist())==package.ALL_MEMBERS
        assert all(i.compress_type==zipfile.ZIP_STORED for i in z.infolist())
        assert [z.read(name) for name in package.INPUT_MEMBERS]==list(blobs)
        assert z.read(package.CHECKLIST_NAME)==b"\xef\xbb\xbf"+preview["checklist_csv"].encode()
        m=json.loads(z.read(package.MANIFEST_NAME))
        ledger.checked_hash(m,"package_manifest_sha256")
        assert m["ledger_manifest_sha256"]==preview["manifest"]["manifest_sha256"]
        assert m["ledger_file_sha256"]==closure.sha(blobs[-1])
        assert m["counts"]==preview["manifest"]["counts"]
        assert m["ledger_exactly_reproduced"] is True and m["closure_zip_preserved_untouched"] is True
        assert m["ledger_declared_status"]==preview["manifest"]["status"]
        assert all(m[k] is False for k in ("gate_source_artifact_members_added","gate_source_artifact_bytes_rechecked","drawing_content_reviewed",
                 "receipt_authorship_authenticated","professional_approval","submission_performed","impact_scope_completeness_verified"))
        assert m["members"]==[{"name":name,"bytes":len(z.read(name)),"sha256":closure.sha(z.read(name))} for name in package.ALL_MEMBERS[:-1]]
        rows=list(csv.DictReader(io.StringIO(z.read(package.CHECKLIST_NAME).decode("utf-8-sig"))))
        assert rows and all(not any(row[k] for k in ("human_reviewer","human_decision","human_evidence_ref")) and row["drawing_content_status"]=="not_reviewed" for row in rows)
        assert all(not name.lower().endswith((".pdf",".dxf")) for name in z.namelist()) # outer only
        return m

def dxf_fixture():
    f,c,m=mixed_inputs();raw=closure.export(f,c,m,confirm(closure.preview(f,c,m)))
    _,gate,register,mapping=fixture()
    return raw,gate,register,mapping

@pytest.mark.parametrize("factory",[fixture,native_fixture,dxf_fixture])
def test_exact_ordinary_and_mixed_native_package_replay_without_gate_original_read(factory,monkeypatch):
    blobs,preview=inputs(factory())
    monkeypatch.setattr(issue_gate,"verify",lambda *a,**k:pytest.fail("Gate originals must not be replayed"))
    raw=package.build(*blobs)
    assert raw==package.build(*blobs)
    m=inspect(raw,blobs,preview)
    assert m["status"]=="human_drawing_review_required"
    # Mixed closure's original native DXF remains intact INSIDE untouched ZIP;
    # no separate control original is added or re-read.
    with zipfile.ZipFile(io.BytesIO(blobs[0])) as z:
        native=[n for n in z.namelist() if n.endswith(".dxf")]
    if factory is dxf_fixture:assert native

def test_blocked_ledger_remains_blocked_review_package():
    c,g,r,m=fixture();blobs,preview=inputs((c,g,r,m.replace(b"A101,B",b"A101,A")))
    assert preview["manifest"]["status"]=="blocked"
    result=inspect(package.build(*blobs),blobs,preview)
    assert result["status"]=="documentary_review_blocked" and result["counts"]["blockers"]>0

@pytest.mark.parametrize("change",[
    lambda b:b+b"\n",
    lambda b:b"\xef\xbb\xbf"+b,
    lambda b:rehash_json(b,"manifest_sha256",lambda m:m.update(professional_approval=True)),
    lambda b:rehash_json(b,"manifest_sha256",lambda m:m["counts"].update(drawing_content_reviewed=1)),
    lambda b:rehash_json(b,"manifest_sha256",lambda m:m["source_bindings"].update(mapping_csv_sha256="a"*64)),
])
def test_different_or_resealed_ledger_bytes_refused(change):
    blobs,_=inputs()
    with pytest.raises(ValueError,match="reproducción exacta"):package.build(*blobs[:4],change(blobs[4]))

@pytest.mark.parametrize("index",[0,1,2,3])
def test_source_change_refuses_previous_ledger(index):
    blobs,_=inputs();changed=list(blobs)
    # A different but self-consistent mapping/gate file, or malformed old
    # archive/register. No normalization to stale receipt allowed.
    if index==0:
        out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(blobs[0])) as old,zipfile.ZipFile(out,"w",zipfile.ZIP_STORED) as new:
            for name in old.namelist():new.writestr(name,old.read(name))
        changed[0]=out.getvalue()
    elif index==1:changed[1]=blobs[1]+b" "
    elif index==2:changed[2]=blobs[2]+b" "
    else:changed[3]=blobs[3].replace(b"A101,B",b"A101,A")
    assert changed[index]!=blobs[index]
    with pytest.raises(ValueError):package.build(*changed)

def test_nested_duplicate_zip_rejected_before_replay():
    blobs,_=inputs();out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blobs[0])) as old,zipfile.ZipFile(out,"w") as new:
        for n in old.namelist():new.writestr(n,old.read(n))
        new.writestr(old.namelist()[0],old.read(old.namelist()[0]))
    with pytest.raises(ValueError):package.build(out.getvalue(),*blobs[1:])

def files(blobs):
    return [(key,(name,blob)) for key,name,blob in zip(("closure","gate","register","mapping","ledger_json"),package.INPUT_MEMBERS,blobs)]

def test_actual_api_worker_binary_exact_and_headers_no_web_parsing(monkeypatch):
    from main import app
    blobs,preview=inputs(native_fixture())
    def forbidden(*a,**k):pytest.fail("Untrusted ledger parsed in web process")
    monkeypatch.setattr(package,"build",forbidden);monkeypatch.setattr(ledger,"build",forbidden)
    c=TestClient(app);r=c.post("/api/v1/release-ledger/review-package",files=files(blobs))
    assert r.status_code==200,r.text[:500]
    assert r.headers["content-type"]=="application/zip" and r.headers["cache-control"]=="no-store"
    assert r.headers["x-review-package-sha256"]==closure.sha(r.content) and r.headers["x-review-ledger-sha256"]==closure.sha(blobs[-1])
    inspect(r.content,blobs,preview)
    for extra in [("ledger_json",("extra.json",b"{}")),("unrequested",("source.pdf",b"%PDF"))]:
        r=c.post("/api/v1/release-ledger/review-package",files=files(blobs)+[extra])
        assert r.status_code==422 and "cinco archivos" in r.json()["detail"]

def test_isolated_transport_limit_and_timeout(monkeypatch):
    blobs,_=inputs()
    with pytest.raises(ValueError,match="fuera del límite"):
        cad_execution.run("release_ledger_review_package",{},list(blobs[:4]))
    with pytest.raises(ValueError,match="fuera del límite"):
        cad_execution.run("release_ledger_review_package",{},[b"x"]*4+[b"x"*(ledger.MAX_JSON+1)])
    def timeout(command,request,wall,max_output):
        hsize=struct.unpack(">I",request[:4])[0];header=json.loads(request[4:4+hsize])
        assert header["sizes"]==list(map(len,blobs)) and request[4+hsize:]==b"".join(blobs)
        assert command[1:4]==["-E","-s","-B"] and wall==120 and max_output==package.MAX_PACKAGE+1
        raise ifc_runtime.IFCWorkerError("timeout")
    monkeypatch.setattr(ifc_runtime,"_capture_worker",timeout)
    with pytest.raises(ValueError,match="excedió límites"):
        cad_execution.run("release_ledger_review_package",{},list(blobs))
    assert cad_execution._WORKER_SLOTS.acquire(False) and cad_execution._WORKER_SLOTS.acquire(False)
    cad_execution._WORKER_SLOTS.release();cad_execution._WORKER_SLOTS.release()

def test_exact_route_limit_preserves_ledger_family():
    from app.core.upload_admission import _route_limit,ROUTE_LIMITS,MIB
    s={"type":"http","method":"POST","path":"/api/v1/release-ledger/review-package"}
    assert _route_limit(s,ROUTE_LIMITS)==34*MIB
    assert _route_limit({**s,"path":"/api/v1/release-ledger/build"},ROUTE_LIMITS)==30*MIB
