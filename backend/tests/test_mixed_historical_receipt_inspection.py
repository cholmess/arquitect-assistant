import copy,json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from main import app
from app.core import mixed_historical_current_review as review,receipt_inspector

FIX=json.loads((Path(__file__).resolve().parents[2]/'frontend/src/components/__fixtures__/mixed-historical-current-review-receipt.json').read_text())
RAW=FIX['raw'].encode();P=json.loads(RAW)

def reseal(p):
    p.pop('receipt_sha256',None);p['receipt_sha256']=review.proof_id(p);return review.work.canonical(p)


def test_actual_synthetic_cli_review_receipt_no_replay_and_worker_api(monkeypatch):
    # Receipt only from actual independently verified public synthetic CLI run.
    monkeypatch.setattr(review,'verify_review',lambda *a:pytest.fail('unexpected source/ZIP replay'))
    monkeypatch.setattr(review.native,'verify',lambda *a:pytest.fail('unexpected native source replay'))
    assert receipt_inspector.inspect(RAW)==FIX['inspection']
    r=FIX['inspection'];assert r['kind']=='mixed_historical_current_review' and all(r[k] is False for k in ('source_artifact_bytes_reread','current_project_revision_verified','professional_approval','authorship_authenticated'))
    assert [x['value'] for x in r['metrics']]==[3,1,2,6]
    with TestClient(app) as c:
        response=c.post('/api/v1/receipt-inspect/inspect',files={'file':('review-receipt.json',RAW,'application/json')});assert response.status_code==200 and response.json()==r


@pytest.mark.parametrize('change',['approval','issue','historical_current','reissue','replay','limit','extra','count','blocked','origin','pin','bundle_pin','path','pair','duplicate','size','bool','cap','reorder','receipt_hash'])
def test_resealed_declared_scope_or_origin_contradiction_refused(change):
    p=copy.deepcopy(P);m=p['members'];b=p['origin_bundles']
    if change=='approval':p['professional_approval']=True
    if change=='issue':p['current_issue']=True
    if change=='historical_current':p['historical_bytes_are_current_source']=True
    if change=='reissue':p['native_reissue_supported']=True
    if change=='replay':p['both_original_bundles_reverified']=False
    if change=='limit':p['limitations']=['Whole current issue verified']
    if change=='extra':p['current_project_revision']='C'
    if change=='count':p['counts']['requested_current']+=1
    if change=='blocked':p['counts']['blocked_historical_choices']=1
    if change=='origin':m[0]['origin']='CURRENT' if m[0]['origin']=='HISTORICAL' else 'HISTORICAL'
    if change=='pin':m[0]['source']['sha256']='0'*64
    if change=='bundle_pin':b[m[0]['origin']]['plan_raw']['sha256']='0'*64
    if change=='path':m[0]['name']='current/'+m[0]['original_member_path'] if m[0]['origin']=='HISTORICAL' else 'historical/'+m[0]['original_member_path']
    if change=='pair':m[1]['original_member_path']=m[1]['original_member_path'].replace('.pdf','.dxf')
    if change=='duplicate':m[2:4]=copy.deepcopy(m[0:2])
    if change=='size':p['archive_raw']['bytes']+=1
    if change=='bool':p['counts']['planned_members']=True
    if change=='cap':b['CURRENT']['source']['bytes']=16*1024**2+1
    if change=='reorder':m[0],m[1]=m[1],m[0]
    if change=='receipt_hash':m[0]['receipt_sha256']='0'*64
    with pytest.raises(ValueError):receipt_inspector.inspect(reseal(p))


@pytest.mark.parametrize('raw',[RAW+b'\n',b'\xef\xbb\xbf'+RAW,RAW.replace(b'"current_issue":false',b'"current_issue":true,"current_issue":false'),RAW.replace(b'"view_pairs":3',b'"view_pairs":3.0')])
def test_noncanonical_or_duplicate_receipt_refused(raw):
    with pytest.raises(ValueError):receipt_inspector.inspect(raw)
