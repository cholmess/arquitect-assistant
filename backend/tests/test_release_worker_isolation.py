"""Actual mixed Office endpoint, worker limits and failure regressions."""
import io
import json
import struct
import zipfile

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from docx import Document

from app.core import cad_execution,ifc_runtime,release_closure
from app.core.release_closure import digest,sha
from test_release_docx import inputs,confirmation


PREVIEW='release_closure_preview'
EXPORT='release_closure_export'


def options(files,contract,mappings):
    return {'names':[n for n,_ in files],'contract':contract,'mappings':mappings}


def parts(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return {name:z.read(name) for name in z.namelist()}


def multipart(files):
    return [('files',(name,blob,'application/octet-stream')) for name,blob in files]


def payload(contract,mappings):
    return {'contract':json.dumps(contract,ensure_ascii=False),'mappings':json.dumps(mappings,ensure_ascii=False)}


def test_mixed_api_worker_preserves_preview_receipt_and_every_output_byte(monkeypatch):
    from main import app
    files,contract,mappings=inputs(replacement='MX-B <&>')
    before=release_closure.preview(files,contract,mappings)
    assert len(before['proposals'])==3 and not before['blockers']
    conf=confirmation(before)
    direct=parts(release_closure.export(files,contract,mappings,conf))
    def forbidden(*args,**kwargs):
        pytest.fail('Office closure unexpectedly executed in web process')
    monkeypatch.setattr(release_closure,'preview',forbidden)
    monkeypatch.setattr(release_closure,'export',forbidden)
    client=TestClient(app)
    request=payload(contract,mappings)
    report=client.post('/api/v1/release-closure/preview',files=multipart(files),data=request)
    assert report.status_code==200,report.text
    assert report.json()==before
    exported=client.post('/api/v1/release-closure/export',files=multipart(files),data={**request,'confirmation':json.dumps(conf)})
    assert exported.status_code==200,exported.text
    assert exported.headers['content-type']=='application/zip'
    assert exported.headers['cache-control']=='no-store'
    assert exported.headers['content-disposition']=='attachment; filename="cierre-documental.zip"'
    worker=parts(exported.content)
    # Outer ZIP envelope timestamps were never an identity guarantee. Compare
    # every exact member byte, including the full closure receipt JSON.
    assert worker==direct
    receipt=json.loads(worker['closure-evidence.json']);receipt_hash=receipt.pop('receipt_sha256')
    assert digest(receipt)==receipt_hash
    for name,blob in worker.items():
        if name.startswith('copies/'):
            assert sha(blob)==receipt['outputs'][name.removeprefix('copies/')]['sha256']
    assert Document(io.BytesIO(worker['copies/eett.docx'])).tables[1].cell(2,1).text=='MX-B <&>'
    assert load_workbook(io.BytesIO(worker['copies/equipos.xlsx']))['Equipos']['B2'].value=='MX-B <&>'
    assert b'FX-01,MX-B <&>,texto' in worker['copies/boq.csv']


def test_empty_office_input_preserves_blocked_report_and_cad_still_rejects_empty():
    files,contract,mappings=inputs()
    files=[(n,b'' if n=='boq.csv' else b) for n,b in files]
    expected=release_closure.preview(files,contract,mappings)
    actual=cad_execution.run(PREVIEW,options(files,contract,mappings),[b for _,b in files])
    assert actual==expected and actual['blockers']
    with pytest.raises(ValueError,match='bloqueada'):
        cad_execution.run(EXPORT,{**options(files,contract,mappings),'confirmation':confirmation(expected)},[b for _,b in files])
    with pytest.raises(ValueError,match='CAD fuera del límite'):
        cad_execution.run('inventory',{},[b''])


def test_release_transport_preserves_frame_and_releases_shared_gate_on_timeout(monkeypatch):
    files,contract,mappings=inputs()
    expected=options(files,contract,mappings)
    def timeout(command,request,wall,limit):
        assert command[1:4]==['-E','-s','-B'] and command[-1].endswith('cad_worker.py')
        size=struct.unpack('>I',request[:4])[0]
        header=json.loads(request[4:4+size]);assert header['options']==expected
        assert header['action']==PREVIEW
        assert header['sizes']==[len(b) for _,b in files]
        assert request[4+size:]==b''.join(b for _,b in files)
        assert wall==120 and limit==cad_execution.MAX_OUTPUT+1
        raise ifc_runtime.IFCWorkerError('IFC worker wall time exceeded')
    monkeypatch.setattr(ifc_runtime,'_capture_worker',timeout)
    with pytest.raises(ValueError,match='excedió límites'):
        cad_execution.run(PREVIEW,expected,[b for _,b in files])
    assert cad_execution._WORKER_SLOTS.acquire(False)
    assert cad_execution._WORKER_SLOTS.acquire(False)
    try:
        with pytest.raises(ValueError,match='ocupado'):
            cad_execution.run(PREVIEW,expected,[b for _,b in files])
    finally:
        cad_execution._WORKER_SLOTS.release();cad_execution._WORKER_SLOTS.release()


def test_release_limits_and_api_failures_do_not_spawn_or_publish_partial_archive(monkeypatch):
    from main import app
    files,contract,mappings=inputs()
    client=TestClient(app)
    def no_spawn(*args,**kwargs):pytest.fail('oversize request spawned parser')
    monkeypatch.setattr(ifc_runtime,'_capture_worker',no_spawn)
    oversized=[(files[0][0],b'x'*(release_closure.MAX_BYTES+1)),*files[1:]]
    result=client.post('/api/v1/release-closure/preview',files=multipart(oversized),data=payload(contract,mappings))
    assert result.status_code==413
    with pytest.raises(ValueError,match='fuera del límite'):
        cad_execution.run(PREVIEW,options(oversized,contract,mappings),[b for _,b in oversized])
    with pytest.raises(ValueError,match='fuera del límite'):
        cad_execution.run(PREVIEW,{},[b'x']*(release_closure.MAX_FILES+1))
    def expired(*args,**kwargs):raise ifc_runtime.IFCWorkerError('timeout')
    monkeypatch.setattr(ifc_runtime,'_capture_worker',expired)
    result=client.post('/api/v1/release-closure/export',files=multipart(files),data={**payload(contract,mappings),'confirmation':'{}'})
    assert result.status_code==422 and result.headers['content-type']=='application/json'
    assert 'excedió límites' in result.json()['detail']
