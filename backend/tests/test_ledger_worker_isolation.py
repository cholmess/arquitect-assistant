"""Bounded subprocess verification of actual native release ledger receipts."""
import json
import struct
import pytest
from fastapi.testclient import TestClient
from app.core import cad_execution, ifc_runtime, release_ledger
from tests.test_release_ledger import native_fixture

BUILD="release_ledger_build"
TEMPLATE="release_ledger_template"


def files(data):
    return {k:(name,b) for k,name,b in zip(("closure","gate","register","mapping"),("closure.zip","gate.json","register.csv","mapping.csv"),data)}


def test_actual_mixed_native_routes_isolated_preserve_exact_manifest(monkeypatch):
    from main import app
    data=native_fixture()
    expected=release_ledger.build(*data)
    template=release_ledger.template(data[0])
    def forbidden(*args,**kwargs):pytest.fail("untrusted Office archive parsed in web process")
    monkeypatch.setattr(release_ledger,"build",forbidden)
    monkeypatch.setattr(release_ledger,"template",forbidden)
    client=TestClient(app)
    r=client.post("/api/v1/release-ledger/template",files={"closure":files(data)["closure"]})
    assert r.status_code==200,r.text
    assert r.json()==template
    r=client.post("/api/v1/release-ledger/build",files=files(data))
    assert r.status_code==200,r.text
    assert r.json()==expected
    release_ledger.checked_hash(json.loads(r.json()["manifest_json"]),"manifest_sha256")
    assert r.json()["manifest"]["counts"]["role_checks"]==3
    assert r.json()["manifest"]["professional_approval"] is False


def test_worker_failure_and_timeout_return_422_and_release_slots(monkeypatch):
    from main import app
    data=native_fixture()
    calls=[]
    def timeout(command,request,wall,max_output):
        n=struct.unpack(">I",request[:4])[0]
        header=json.loads(request[4:4+n]);calls.append(header["action"])
        expected=data if header["action"]==BUILD else data[:1]
        assert header["sizes"]==list(map(len,expected)) and request[4+n:]==b"".join(expected)
        assert command[1:4]==["-E","-s","-B"] and wall==120 and max_output==cad_execution.MAX_LEDGER_OUTPUT+1
        raise ifc_runtime.IFCWorkerError("worker timeout")
    monkeypatch.setattr(ifc_runtime,"_capture_worker",timeout)
    client=TestClient(app)
    for path,body in [("build",files(data)),("template",{"closure":files(data)["closure"]})]:
        r=client.post("/api/v1/release-ledger/"+path,files=body)
        assert r.status_code==422 and "excedió límites" in r.json()["detail"]
    assert calls==[BUILD,TEMPLATE]
    assert cad_execution._WORKER_SLOTS.acquire(False)
    assert cad_execution._WORKER_SLOTS.acquire(False)
    cad_execution._WORKER_SLOTS.release();cad_execution._WORKER_SLOTS.release()


def test_ledger_transport_enforces_distinct_field_limits_and_frame_count():
    with pytest.raises(ValueError,match="expediente documental fuera del límite"):
        cad_execution.run(BUILD,{},[b"only ZIP"])
    with pytest.raises(ValueError,match="expediente documental fuera del límite"):
        cad_execution.run(BUILD,{},[b"a",b"b",b"x"*(release_ledger.MAX_MAPPING+1),b"d"])
    with pytest.raises(ValueError,match="expediente documental fuera del límite"):
        cad_execution.run(TEMPLATE,{"danger":True},[b"zip"])
    # Empty ZIP crosses the transport intact and fails with the ledger's
    # actionable validation rather than a generic CAD framing error.
    with pytest.raises(ValueError,match="ZIP de cierre vacío"):
        cad_execution.run(TEMPLATE,{},[b""])
