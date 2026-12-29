import copy,json
import pytest
from fastapi.testclient import TestClient
from app.core import receipt_inspector as inspect,document_review_declarations as core,release_review_package as package,release_ledger as ledger
from tests.test_release_review_package import inputs
from tests.test_document_review_archive import completed
from tests.test_document_review_declarations import declared

@pytest.fixture(scope='module')
def proofs():
    blobs,_=inputs();archive=package.build(*blobs)
    return [core.archive_build(archive,completed(archive)),json.loads(core.build(*blobs,declarations_raw=core.canonical(declared(blobs))))]

def test_actual_receipts_self_declared_only(proofs,monkeypatch):
    monkeypatch.setattr(core,'archive_build',lambda *a:pytest.fail('Original archive not supplied'))
    monkeypatch.setattr(core,'build',lambda *a,**k:pytest.fail('Original inputs not supplied'))
    for r in proofs:
        raw=core.canonical(r);result=inspect.inspect(raw)
        assert result['kind']=='document_review_declarations' and result['declared_status']=='received_only_human_declarations'
        assert not any(result[k] for k in ('source_artifact_bytes_reread','current_project_revision_verified','authorship_authenticated','professional_approval'))
        assert result['file_sha256']==ledger.closure.sha(raw) and 'no se comprueba que la persona revisó' in result['scope']

def reseal(r,rows=False):
    if rows:
        for row in r['rows']:
            row['row_id']=ledger.digest({'baseline':r['baseline'],'sheet':{k:row[k] for k in ('sheet_id','revision','discipline','source_locators','affected_changes')}})
        r['rows'].sort(key=lambda x:x['row_id'])
    r.pop('receipt_sha256');r['receipt_sha256']=ledger.digest(r);return core.canonical(r)

@pytest.mark.parametrize('mutate',[
 lambda r:r.update(professional_approval=True),lambda r:r.update(submission_performed=True),lambda r:r.update(reviewer_identity_authenticated=True),
 lambda r:r.update(gate_original_source_bytes_reread=True),lambda r:r.update(drawing_content_independently_verified=True),lambda r:r.update(project_review_status_changed=True),
 lambda r:r.update(current_project_revision_verified=True),lambda r:r.update(status='approved'),lambda r:r['counts'].update(pending=True),lambda r:r['counts'].update(pending=2),
 lambda r:r['rows'].append(copy.deepcopy(r['rows'][0])),lambda r:r['rows'][0].update(decision='approved'),lambda r:r['rows'][0].update(date_declared='2026-02-30'),
 lambda r:r['rows'][0].update(reviewer_declared=''),lambda r:r['rows'][0].update(note=''),lambda r:r['rows'][0].update(evidence_ref_declared=''),
 lambda r:r['rows'][0]['evidence_locators_declared'][0].update(page=99),lambda r:r['rows'][0]['evidence_locators_declared'][0].update(page=True),
 lambda r:r['rows'][0]['source_locators'].append(copy.deepcopy(r['rows'][0]['source_locators'][0])),
 lambda r:r['rows'][0]['source_locators'][0].update(page=True),lambda r:r['rows'][0]['source_locators'][0].update(filename='../a.pdf'),
 lambda r:r['rows'][0]['affected_changes'].append(copy.deepcopy(r['rows'][0]['affected_changes'][0])),
 lambda r:r['baseline']['review_archive'].update(archive_bytes=True),lambda r:r['baseline']['ledger_source_bindings'].update(gate_json_sha256='bad'),
])
def test_rehashed_inconsistent_receipt_refused(proofs,mutate):
    r=copy.deepcopy(proofs[0]);mutate(r)
    with pytest.raises(ValueError):inspect.inspect(reseal(r,rows=True))

def test_row_digest_contradiction_and_consistent_self_declaration_boundary(proofs):
    r=copy.deepcopy(proofs[0]);r['rows'][0]['revision']='C'
    with pytest.raises(ValueError):inspect.inspect(reseal(r))
    # Fully coherent alteration can only be called self-declared consistency;
    # originals not supplied, no authentic review claim is made.
    assert inspect.inspect(reseal(r,rows=True))['professional_approval'] is False

def test_actual_isolated_worker(proofs,monkeypatch):
    from main import app
    monkeypatch.setattr(inspect,'inspect',lambda *a:pytest.fail('Parsed in web process'))
    r=TestClient(app).post('/api/v1/receipt-inspect/inspect',files={'file':('human-review.json',core.canonical(proofs[0]))})
    assert r.status_code==200,r.text[:200];assert r.json()['kind']=='document_review_declarations'

def test_cross_sheet_conflicting_changed_value_or_locator_is_rejected(proofs):
    r=copy.deepcopy(proofs[0]);row=copy.deepcopy(r['rows'][0]);row['sheet_id']='X102';row['source_locators'][0]['page']=2;row['source_locators'][1]['layout']='OTHER';row['evidence_locators_declared']=row['source_locators'][:1]
    r['rows'].append(row);r['counts']['pending']=2
    # Coherent self-declaration still cannot establish that this sheet exists.
    assert inspect.inspect(reseal(r,rows=True))['source_artifact_bytes_reread'] is False
    broken=copy.deepcopy(r);broken['rows'][0]['affected_changes'][0]['new']='Inconsistent'
    with pytest.raises(ValueError):inspect.inspect(reseal(broken,rows=True))
    broken=copy.deepcopy(r);broken['rows'][0]['source_locators'][0]=copy.deepcopy(broken['rows'][1]['source_locators'][0]);broken['rows'][0]['evidence_locators_declared']=broken['rows'][0]['source_locators'][:1]
    with pytest.raises(ValueError):inspect.inspect(reseal(broken,rows=True))

def test_rehashed_impossible_archive_byte_population(proofs):
    r=copy.deepcopy(proofs[0]);r["baseline"]["review_archive"]["archive_bytes"]=23
    # Even seven empty local/central entries cannot fit in this count, and
    # producer additionally requires every member nonempty.
    with pytest.raises(ValueError):inspect.inspect(reseal(r,rows=True))
