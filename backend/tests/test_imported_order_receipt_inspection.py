import copy,json,hashlib,base64,gzip,struct
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from main import app
from app.core import receipt_inspector
from app.core.local_agent_jsonrpc import canonical

ROOT=Path(__file__).resolve().parents[2]
FIX=json.loads((ROOT/'frontend/src/components/__fixtures__/imported-order-delta-receipt.json').read_text())
RAW=FIX['raw'].encode();P=json.loads(RAW)

def reseal(p):
    p.pop('receipt_sha256',None);p['receipt_sha256']=hashlib.sha256(canonical(p)).hexdigest();return canonical(p)

def test_actual_worker_receipt_exact_producer_and_received_only_api(monkeypatch):
    f=json.loads((ROOT/'frontend/src/components/fixtures/importedOrderExport.json').read_text());frame=gzip.decompress(base64.b64decode(f['synthetic_frame_gzip_b64']));n=struct.unpack('>I',frame[:4])[0];assert frame[4:4+n]==RAW
    from app.core import imported_change_order,contract_full_reissue
    monkeypatch.setattr(imported_change_order,'export',lambda *a:pytest.fail('unexpected native generation'))
    monkeypatch.setattr(contract_full_reissue,'read_zip',lambda *a,**k:pytest.fail('unexpected ZIP read'))
    assert receipt_inspector.inspect(RAW)==FIX['inspection']
    r=FIX['inspection'];assert all(r[k] is False for k in ('source_artifact_bytes_reread','current_project_revision_verified','authorship_authenticated','professional_approval'))
    with TestClient(app) as c:
        q=c.post('/api/v1/receipt-inspect/inspect',files={'file':('receipt.json',RAW,'application/json')});assert q.status_code==200 and q.json()==r

@pytest.mark.parametrize('kind',['complete','prior','approval','replay','extra','size','member','unknown','duplicate','new','count','false_limit','bool','wrong_cap','order'])
def test_coherent_resealed_false_receipt_rejected(kind):
    p=copy.deepcopy(P)
    if kind=='complete':p['complete_issue']=True
    if kind=='prior':p['prior_sheet_bytes_verified']=True
    if kind=='approval':p['professional_approval']=True
    if kind=='replay':p['native_delta_replayed']=False
    if kind=='extra':p['project_revision']='B'
    if kind=='size':p['archive']['bytes']+=1
    if kind=='member':p['members'].pop(next(n for n in p['members'] if n.endswith('.pdf')))
    if kind=='unknown':p['members']['opaque.zip']={'bytes':1,'sha256':'a'*64};p['archive']['bytes']+=77+2*len('opaque.zip')
    if kind=='duplicate':p['sheet_actions'].append(copy.deepcopy(p['sheet_actions'][0]))
    if kind=='new':p['sheet_actions'][0]['status']='new_sheet'
    if kind=='count':p['sheet_actions'][0]['status']='retain_previous_sheet'
    if kind=='false_limit':p['limitations']=['Full issue approved']
    if kind=='bool':p['baseline_raw']['bytes']=True
    if kind=='wrong_cap':p['order_raw']['bytes']=256*1024+1
    if kind=='order':p['sheet_actions'].reverse()
    with pytest.raises(ValueError):receipt_inspector.inspect(reseal(p))

@pytest.mark.parametrize('raw',[RAW+b'\n',b'\xef\xbb\xbf'+RAW,RAW.replace(b'"complete_issue":false',b'"complete_issue":true,"complete_issue":false'),RAW.replace(b'"bytes":',b'"bytes":0e0,"bytes":',1)])
def test_noncanonical_or_duplicate_raw_refused(raw):
    with pytest.raises(ValueError):receipt_inspector.inspect(raw)
