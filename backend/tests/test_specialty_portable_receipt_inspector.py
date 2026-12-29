import copy,json
import pytest
from fastapi.testclient import TestClient
from app.core import receipt_inspector as inspector,large_specialty_receipt as portable,large_specialty_compare as compare
from test_large_specialty_receipt import drafts

@pytest.fixture(scope='module')
def receipts(drafts):return [portable.portable_receipt(z) for z in drafts]

def reseal(r):
    r.pop('receipt_sha256');r['receipt_sha256']=compare.digest(r);return compare.canonical(r)

def test_actual_direct_and_expanded_receipts_json_only(receipts,monkeypatch):
    monkeypatch.setattr(compare,'inspect',lambda *_:pytest.fail('ZIP not supplied'))
    for receipt in receipts:
        raw=compare.canonical(receipt);r=inspector.inspect(raw)
        assert r['kind']=='large_specialty_portable' and r['declared_status']=='documentary_draft_review_required'
        assert r['file_sha256']==compare.sha(raw) and r['embedded_digest']['sha256']==receipt['receipt_sha256']
        assert not any(r[k] for k in ('source_artifact_bytes_reread','current_project_revision_verified','authorship_authenticated','professional_approval'))
        assert 'no se recibió ni reabrió ZIP' in r['scope'] and 'sin verificar unidad de fuente' in r['scope']

@pytest.mark.parametrize('mutate',[
 lambda r:r.update(status='approved'),lambda r:r['boundaries'].update(professional_approval=True),lambda r:r['boundaries'].update(pdf_vectors_reread=True),
 lambda r:r['boundaries'].update(original_ifc_bytes_reread=True),lambda r:r['boundaries'].update(source_geometry_verified=True),lambda r:r['boundaries'].update(current_project_revision_verified=True),
 lambda r:r['boundaries'].update(authorship_authenticated=True),lambda r:r['boundaries'].update(whole_level_coverage_verified=True),lambda r:r['boundaries'].update(design_inferred=True),
 lambda r:r['boundaries'].update(dxf_line_identity_segments_and_nominal_viewport_reread=False),lambda r:r['archive']['members'].update(extra={'bytes':1,'sha256':'0'*64}),
 lambda r:r['archive']['members'].pop('specialty.pdf'),lambda r:r['archive']['members']['specialty.pdf'].update(bytes=True),lambda r:r['archive']['members']['specialty.dxf'].update(sha256='bad'),
 lambda r:r['archive'].update(bytes=23),lambda r:r['source_reference'].update(filename='../bad.ifc'),lambda r:r['source_reference'].update(sha256='bad'),
 lambda r:r['counts'].update(selected_elements=0),lambda r:r['counts'].update(included_elements=True),lambda r:r['counts'].update(space_descendant_included=999),
 lambda r:r['counts'].update(model_ifc_elements_total=999),lambda r:r['counts'].update(projected_dxf_segments=0),lambda r:r['counts'].update(declared_mesh_triangles=0),
 lambda r:r['declared_config'].update(storey_step_id=True),lambda r:r['declared_config'].update(scale=1),lambda r:r.update(nominal_extent_m=[0,0,99999,99999]),
 lambda r:r.update(nominal_extent_m=[5,0,0,1]),lambda r:r.update(nominal_extent_m=[False,0,1,1]),lambda r:r.update(draft_schema='large-specialty-documentary-draft/v1'),
 lambda r:r.update(ifc_schema='other'),lambda r:r.update(ifc_schema='IFC9FAKE'),
 lambda r:r.update(nominal_extent_m=[1,2,1,2]),lambda r:r['archive']['members']['specialty.pdf'].update(bytes=4),lambda r:r['limitations'].__setitem__(0,'Approved'),
])
def test_rehashed_inconsistent_expanded_receipt_refused(receipts,mutate):
    r=copy.deepcopy(receipts[1]);mutate(r)
    with pytest.raises(ValueError):inspector.inspect(reseal(r))

def test_direct_schema_cannot_claim_descendants_and_coherent_forgery_only_declared(receipts):
    r=copy.deepcopy(receipts[0]);c=r['counts'];c['direct_selected']-=1;c['direct_included']-=1;c['space_descendant_selected']+=1;c['space_descendant_included']+=1
    with pytest.raises(ValueError):inspector.inspect(reseal(r))
    r=copy.deepcopy(receipts[0]);r['source_reference']['sha256']='a'*64
    assert inspector.inspect(reseal(r))['source_artifact_bytes_reread'] is False

def test_actual_isolated_inspector_worker(receipts,monkeypatch):
    from main import app
    monkeypatch.setattr(inspector,'inspect',lambda *_:pytest.fail('Parsed receipt in web process'))
    r=TestClient(app).post('/api/v1/receipt-inspect/inspect',files={'file':('specialty.json',compare.canonical(receipts[0]))});assert r.status_code==200,r.text[:200];assert r.json()['kind']=='large_specialty_portable'

def test_single_axis_extent_is_not_a_point_and_exact_raw_binding(receipts):
    r=copy.deepcopy(receipts[0]);r['nominal_extent_m']=[0,0,1,0]
    raw=reseal(r);spaced=json.dumps(r,indent=2).encode('utf-8')
    a,b=inspector.inspect(raw),inspector.inspect(spaced)
    assert a['embedded_digest']==b['embedded_digest'] and a['file_sha256']!=b['file_sha256']
    assert b['file_sha256']==compare.sha(spaced)
    assert b['source_artifact_bytes_reread'] is False

def test_source_digest_tamper_without_reseal_and_duplicate_key_refused(receipts):
    r=copy.deepcopy(receipts[0]);r['source_reference']['sha256']='e'*64
    with pytest.raises(ValueError):inspector.inspect(compare.canonical(r))
    raw=compare.canonical(receipts[0]);duplicate=b'{"schema":"wrong",'+raw[1:]
    with pytest.raises(ValueError):inspector.inspect(duplicate)
