"""Actual-source reproof of the strict gate; never upgrades approval."""
import copy
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.core import issue_gate as gate,gate_source_reverification as proof,release_ledger as ledger,receipt_inspector
from app.core import cad_execution
from tests.test_issue_gate import pdf,dxf,reg,BIND,CFG
from tests.test_strict_identity_independent import _malicious,OLD
from tests.test_release_ledger import fixture,MAP

ROOT=Path(__file__).resolve().parents[2]
DEMO=ROOT/'frontend/public/examples/retail-mep-pilot'


def inputs(attack=False):
    p=_malicious() if attack else pdf()
    r=reg(sha_pdf=gate.sha(p))
    docs=[('a.pdf',p),('a.dxf',dxf())]
    report=gate.verify(r,BIND,docs,CFG)
    return json.dumps(report,ensure_ascii=False).encode(),r,docs


def repack(receipt,change):
    r=json.loads(receipt);change(r);r.pop('report_sha256',None);r['report_sha256']=ledger.digest(r)
    return json.dumps(r,ensure_ascii=False).encode()


def assert_proof(result,receipt,register,files):
    assert result['status']=='strict_gate_report_reproduced'
    assert result['report_semantically_reproduced'] and result['source_artifact_bytes_reread']
    assert all(result[k] is False for k in ('register_authority_authenticated','current_project_revision_verified',
                                           'authorship_authenticated','professional_approval','whole_drawing_content_verified'))
    r=json.loads(receipt)
    b=result['source_bindings']
    assert b['receipt_file_sha256']==gate.sha(receipt)
    assert b['register_sha256']==gate.sha(register)
    assert b['gate_report_sha256']==b['replayed_report_sha256']==r['report_sha256']
    assert b['bindings_sha256']==r['bindings_sha256'] and b['config_sha256']==ledger.digest(r['config'])
    assert result['gate_status']==r['status'] and result['counts']==r['counts']
    assert result['input_files']==[{'filename':n,'sha256':gate.sha(d),'bytes':len(d)} for n,d in files]
    ledger.checked_hash(result,'proof_sha256')


def test_exact_clean_receipt_and_real_worker_replay_reorders_actual_upload_order(monkeypatch):
    from main import app
    receipt,register,files=inputs()
    expected=proof.reverify(receipt,register,files)
    assert_proof(expected,receipt,register,files)
    assert expected['gate_status']=='document_metadata_verified'
    # API must not parse receipt or run source replay in web process.
    def forbidden(*args,**kwargs):pytest.fail('source replay executed in web process')
    monkeypatch.setattr(proof,'reverify',forbidden)
    client=TestClient(app)
    r=client.post('/api/v1/issue-gate/reverify',files=[
        ('receipt',('gate.json',receipt)),('register',('register.csv',register)),
        *[('files',(n,d)) for n,d in reversed(files)]])
    assert r.status_code==200,r.text
    assert r.headers['cache-control']=='no-store'
    assert r.json()==expected


def test_actual_pinned_retail_bundle_reproduces_full_gate_without_approval():
    register=(DEMO/'sheet-register.csv').read_bytes()
    files=[(n,(DEMO/n).read_bytes()) for n in ('local-017-planos.pdf','local-017-planos.dxf')]
    report=gate.verify(register,(DEMO/'sheet-bindings.csv').read_bytes(),files,json.loads((DEMO/'gate-config.json').read_bytes()))
    raw=json.dumps(report,ensure_ascii=False).encode()
    result=proof.reverify(raw,register,files)
    assert_proof(result,raw,register,files)
    assert result['counts']['metadata_verified']==2


def test_strict_blocked_original_report_reproduced_does_not_promote():
    receipt,register,files=inputs(attack=True)
    result=proof.reverify(receipt,register,files)
    assert_proof(result,receipt,register,files)
    assert result['gate_status']=='document_metadata_review_required'
    assert result['counts']['metadata_verified']==0 and result['counts']['review_required']==1


def test_complete_rehash_spoof_internally_consistent_but_source_replay_rejects():
    receipt,register,files=inputs(attack=True)
    # The exact files are the malicious PDF and legitimate DXF. Fabricate a
    # fully internally coherent legacy-style observed receipt, then upgrade
    # top and all observed markers and rehash. JSON-only validator cannot
    # authenticate those claims. Reverification must actually re-run parser.
    def forged(r):
        sheet=r['sheets'][0]
        for field,wanted in (('code','A101'),('revision','B')):
            e=sheet['evidence']['pdf'][field]
            e.pop('detail',None)
            e.update(status='observed',value=wanted,visibility=gate.STRICT_PDF_VISIBILITY)
        sheet['issues']=[];sheet['status']='metadata_verified'
        r['counts']['metadata_verified']=1;r['counts']['review_required']=0
        r['status']='document_metadata_verified'
    fake=repack(receipt,forged)
    assert receipt_inspector.inspect(fake)['declared_status']=='document_metadata_verified'
    c,_,_,_=fixture()
    assert ledger.build(c,fake,register,MAP)['manifest']['counts']['metadata_matched_links']==1
    with pytest.raises(ValueError,match='no reproduce exactamente'):
        proof.reverify(fake,register,files)
    from main import app
    client=TestClient(app)
    response=client.post('/api/v1/issue-gate/reverify',files=[
        ('receipt',('fake.json',fake)),('register',('register.csv',register)),*[('files',(n,d)) for n,d in files]])
    assert response.status_code==422,response.text


@pytest.mark.parametrize('mutation',['missing','extra','replaced','case','duplicate','path','register','binding','config','policy','digest','float','duplicate_keys','deep','overflow'])
def test_rejects_changed_missing_extra_spoofed_or_malformed_originals(mutation):
    receipt,register,files=inputs()
    if mutation=='missing':files=files[:1]
    elif mutation=='extra':files=files+[('extra.pdf',files[0][1])]
    elif mutation=='replaced':
        b=files[0][1];files[0]=('a.pdf',b[:-1]+(b'x' if b[-1:]!=b'x' else b'y'))
    elif mutation=='case':files[0]=('A.PDF',files[0][1])
    elif mutation=='duplicate':files=[*files,('A.pdf',files[0][1])]
    elif mutation=='path':files[0]=('../a.pdf',files[0][1])
    elif mutation=='register':register+=b'\n'
    elif mutation=='binding':receipt=repack(receipt,lambda r:r.update(bindings_source_base64='YQ=='))
    elif mutation=='config':receipt=repack(receipt,lambda r:r['config'].update(pdf_code_box=[.6,.79,.99,.90]))
    elif mutation=='policy':receipt=repack(receipt,lambda r:r.update(pdf_identity_policy='legacy'))
    elif mutation=='digest':receipt=receipt.replace(b'document_metadata_verified',b'document_metadata_review_required',1)
    elif mutation=='float':
        assert b'400.0' in receipt;receipt=receipt.replace(b'400.0',b'400',1)
    elif mutation=='duplicate_keys':receipt=receipt.replace(b'"status":',b'"status":"fake","status":',1)
    elif mutation=='deep':receipt=b'['*40+b'null'+b']'*40
    elif mutation=='overflow':receipt=receipt.replace(b'400.0',b'1e9999',1)
    with pytest.raises((ValueError,TypeError,UnicodeError,KeyError)):
        proof.reverify(receipt,register,files)


def test_exact_old_receipt_never_reverified_as_current():
    with pytest.raises(ValueError,match='Repite controles históricos'):
        proof.reverify((OLD/'gate.json').read_bytes(),(OLD/'register.csv').read_bytes(),
                       [('a.pdf',(OLD/'attack.pdf').read_bytes()),('a.dxf',dxf())])


def test_worker_and_package_budget_caps():
    m=1024*1024
    assert proof.valid_sizes([8*m,256*1024,15*m,15*m,11*m])
    assert not proof.valid_sizes([8*m,256*1024,15*m,15*m,12*m])
    assert not proof.valid_sizes([8*m+1,1,1])
    assert not proof.valid_sizes([1,256*1024+1,1])
    assert not proof.valid_sizes([1,1,15*m+1])
    assert not proof.valid_sizes([1,1]+[1]*13)
    assert not proof.valid_sizes([1,1,0])
    with pytest.raises(ValueError,match='fuera de límites'):
        cad_execution.run('issue_gate_reverify',{'names':['a.pdf']},[b'',b'x',b'y'])


def test_worker_timeout_bounded_stream_releases_slots_and_http_422(monkeypatch):
    import struct
    from app.core import ifc_runtime
    from main import app
    receipt,register,files=inputs()
    blobs=[receipt,register,*[d for _,d in files]]
    def timeout(command,request,wall,max_output):
        n=struct.unpack('>I',request[:4])[0];header=json.loads(request[4:4+n])
        assert header['action']=='issue_gate_reverify'
        assert header['options']=={'names':['a.pdf','a.dxf']}
        assert header['sizes']==list(map(len,blobs)) and request[4+n:]==b''.join(blobs)
        assert command[1:4]==['-E','-s','-B'] and wall==120 and max_output==proof.MAX_OUTPUT+1
        raise ifc_runtime.IFCWorkerError('worker timeout')
    monkeypatch.setattr(ifc_runtime,'_capture_worker',timeout)
    response=TestClient(app).post('/api/v1/issue-gate/reverify',files=[
        ('receipt',('r.json',receipt)),('register',('r.csv',register)),*[('files',(n,b)) for n,b in files]])
    assert response.status_code==422 and 'excedió límites' in response.json()['detail']
    assert cad_execution._WORKER_SLOTS.acquire(False)
    assert cad_execution._WORKER_SLOTS.acquire(False)
    cad_execution._WORKER_SLOTS.release();cad_execution._WORKER_SLOTS.release()
