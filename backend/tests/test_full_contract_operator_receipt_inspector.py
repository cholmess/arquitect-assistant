import copy,json
import pytest
from fastapi.testclient import TestClient
from app.core import receipt_inspector as inspector,contract_full_operator as op,contract_full_reissue as full,draft_contract as dc
from test_contract_full_operator import step
from test_contract_full_reissue import initial

@pytest.fixture(scope='module')
def receipts(step):
    prior,raw,delta,p,confirm,out=step
    first=json.loads(op.verify(prior,raw,delta,None,p,confirm,out));b=json.loads(raw);c=copy.deepcopy(b);c['revision']='C';c['operations']=[o for o in c['operations'] if not(o['level']=='L2' and o['discipline']=='otra')]
    current=full.canonical(c);d=dc.regenerate_contract(b,c,dc.compare_contracts(b,c)['diff_sha256']);retired=b'[["L2","otra"]]'
    p=op.plan(out,current,d,retired);conf=json.loads(p)['operator_confirmation_sha256'];o=op.assemble(out,current,d,retired,p,conf)
    second=json.loads(op.verify(out,current,d,retired,p,conf,o));return first,second

def reseal(r):r.pop('receipt_sha256');r['receipt_sha256']=full.proposal_id(r);return full.canonical(r)

def test_actual_receipts_json_only_no_archives(receipts,monkeypatch):
    monkeypatch.setattr(op,'verify',lambda *_:pytest.fail('Original archives absent'))
    monkeypatch.setattr(full,'read_zip',lambda *_:pytest.fail('Archive not supplied'))
    for receipt in receipts:
        raw=full.canonical(receipt);r=inspector.inspect(raw)
        assert r['kind']=='full_contract_operator' and r['declared_status']=='documentary_review_required'
        assert r['file_sha256']==full.sha(raw) and r['embedded_digest']['sha256']==receipt['receipt_sha256']
        assert not any(r[k] for k in ('source_artifact_bytes_reread','current_project_revision_verified','authorship_authenticated','professional_approval'))
        assert 'No se recibió ni reprodujo el ZIP completo' in r['scope']
    assert 'L2 / otra' in inspector.inspect(full.canonical(receipts[1]))['scope']

@pytest.mark.parametrize('mutate',[
 lambda r:r.update(status='approved'),lambda r:r.update(professional_approval=True),lambda r:r.update(authorship_authenticated=True),lambda r:r.update(current_project_revision_verified=True),lambda r:r.update(submission_performed=True),lambda r:r.update(design_inferred=True),lambda r:r.update(previous_archive_mutation_performed=True),
 lambda r:r.update(full_archive_bytes_reproduced=False),lambda r:r.update(active_origin_artifacts_replayed=False),lambda r:r.update(prior_delta_member_bytes_compared=False),
 lambda r:r['counts'].update(active_sheets=True),lambda r:r['counts'].update(active_sheets=0),lambda r:r['counts'].update(delta_sheets_included=99),lambda r:r['counts'].update(active_origin_contracts=9),lambda r:r['counts'].update(active_origin_contracts=0),
 lambda r:r['counts'].update(retired_sheets=0),lambda r:r['explicit_retirement'].append(['L2','otra']),lambda r:r['explicit_retirement'][0].__setitem__(0,'../bad'),lambda r:r['inputs'].update(retirement_declaration_raw=None),
 lambda r:r['inputs']['delta_zip'].update(bytes=1),lambda r:r['inputs']['previous_zip'].update(sha256='bad'),lambda r:r['inputs']['retirement_declaration_raw'].update(bytes=True),
 lambda r:r['full_archive'].update(bytes=23),lambda r:r.update(current_revision=r['baseline_revision']),lambda r:r.update(baseline_revision='bad revision!'),lambda r:r.update(current_contract_sha256='bad'),
 lambda r:r.update(operator_confirmation_sha256='bad'),lambda r:r['limitations'].__setitem__(0,'Authenticated issuance'),lambda r:r.update(unknown='approved'),
])
def test_rehashed_contradictions_refused(receipts,mutate):
    r=copy.deepcopy(receipts[1]);mutate(r)
    with pytest.raises(ValueError):inspector.inspect(reseal(r))

def test_mixed_origin_count_one_rejected_and_coherent_forgery_stays_declared(receipts):
    r=copy.deepcopy(receipts[0]);r['counts']['active_origin_contracts']=1
    with pytest.raises(ValueError):inspector.inspect(reseal(r))
    r=copy.deepcopy(receipts[0]);r['inputs']['current_contract_raw']['sha256']='a'*64
    assert inspector.inspect(reseal(r))['source_artifact_bytes_reread'] is False

def test_actual_isolated_worker(receipts,monkeypatch):
    from main import app
    monkeypatch.setattr(inspector,'inspect',lambda *_:pytest.fail('Raw receipt parsed in web process'))
    r=TestClient(app).post('/api/v1/receipt-inspect/inspect',files={'file':('full.json',full.canonical(receipts[1]))});assert r.status_code==200,r.text[:200];assert r.json()['kind']=='full_contract_operator'


@pytest.mark.parametrize('mutate',[
 lambda r:r['inputs']['previous_zip'].update(bytes=23),
 lambda r:r['inputs']['delta_zip'].update(bytes=23),
 lambda r:r['inputs']['retirement_declaration_raw'].update(bytes=1),
 lambda r:r['inputs']['current_contract_raw'].update(bytes=1),
 lambda r:r['operator_plan_file'].update(bytes=1),
 lambda r:r['explicit_retirement'][0].__setitem__(0,'L.2'),
 lambda r:r['full_archive'].update(bytes=22+79*(2*r['counts']['active_sheets']+r['counts']['active_origin_contracts']+4)),
])
def test_impossible_member_names_and_lower_bound_rejected(receipts,mutate):
    r=copy.deepcopy(receipts[1]);mutate(r)
    with pytest.raises(ValueError):inspector.inspect(reseal(r))


@pytest.mark.parametrize('levels',[['L'+str(i) for i in range(9)],['L1','l1']])
def test_retirements_impossible_on_more_than_eight_or_casefold_duplicate_levels(receipts,levels):
    r=copy.deepcopy(receipts[1]);r['explicit_retirement']=[[level,'otra'] for level in levels]
    r['counts']['retired_sheets']=len(levels);r['inputs']['retirement_declaration_raw']['bytes']=1024
    with pytest.raises(ValueError,match='Niveles de retiro'):inspector.inspect(reseal(r))
