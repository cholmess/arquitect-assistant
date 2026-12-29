import json
import pytest
from app.core import large_specialty_compare as check
from app.core.large_specialty_receipt import portable_receipt,MAX_RECEIPT
from test_large_specialty_compare import emit,read,seal
from test_large_specialty import fixture
from test_large_specialty_spaces import specimens

@pytest.fixture(scope="module")
def drafts():
    source,cfg,_=fixture()
    raw,direct,expanded,*_=specimens()
    return emit(source,cfg),emit(raw,expanded)

@pytest.mark.parametrize("index",[0,1])
def test_real_synthetic_draft_receipt_exact_members_and_received_only(drafts,index):
    archive=drafts[index];r=portable_receipt(archive);parts=read(archive);m=json.loads(parts['manifest.json'])
    assert len(check.canonical(r))<=MAX_RECEIPT
    assert r['archive']=={'bytes':len(archive),'sha256':check.sha(archive),'members':{k:{'bytes':len(v),'sha256':check.sha(v)} for k,v in parts.items()}}
    assert r['manifest_sha256']==m['manifest_sha256'] and r['source_reference']==m['source'] and r['declared_config']==m['config']
    assert r['receipt_sha256']==check.digest({k:v for k,v in r.items() if k!='receipt_sha256'})
    c=r['counts'];assert c['direct_selected']+c['space_descendant_selected']==c['selected_elements']
    assert c['direct_included']+c['space_descendant_included']==c['included_elements']
    assert c['direct_omitted']+c['space_descendant_omitted']==c['selected_omitted']
    assert c['selected_elements']+c['unselected_elements']+c['excluded_opening_elements']==c['model_ifc_elements_total']
    assert r['status']=='documentary_draft_review_required'
    for k in ('original_ifc_bytes_reread','pdf_vectors_reread','source_geometry_verified','professional_approval','authorship_authenticated','whole_level_coverage_verified','current_project_revision_verified'):
        assert r['boundaries'][k] is False
    assert portable_receipt(archive)==r

@pytest.mark.parametrize('mutate',[
    lambda m:m.update(professional_approval=True),
    lambda m:m.update(whole_level_coverage_verified=True),
    lambda m:m['coverage'].update(selected_elements=99),
    lambda m:m['coverage'].update(space_descendant_included_elements=99),
    lambda m:m['source'].update(sha256='0'*64),
    lambda m:m.update(segment_content_sha256='0'*64),
    lambda m:m['pdf_emission'].update(pixel_visibility_verified=True),
])
def test_rehashed_contradictory_manifest_cannot_get_portable_receipt(drafts,mutate):
    with pytest.raises(ValueError):portable_receipt(seal(read(drafts[1]),mutate))

def test_pdf_hash_reseal_is_not_pdf_vector_proof(drafts):
    # This limitation is deliberate: archive consistency checks PDF header
    # and raw member hash, not actual PDF content or authored provenance.
    parts=read(drafts[0]);parts['specialty.pdf']=b'%PDF-fake'
    r=portable_receipt(seal(parts))
    assert r['boundaries']['pdf_vectors_reread'] is False and r['boundaries']['professional_approval'] is False

def test_local_cli_exact_receipt_no_overwrite(drafts,tmp_path):
    import subprocess,sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[2]
    p=tmp_path/'draft.zip';p.write_bytes(drafts[0]);out=tmp_path/'receipt.json'
    cmd=[sys.executable,str(root/'scripts/export_large_specialty_receipt.py'),str(p),'--output',str(out)]
    subprocess.run(cmd,check=True,timeout=90,capture_output=True)
    expected=check.canonical(portable_receipt(drafts[0]));assert out.read_bytes()==expected
    assert subprocess.run(cmd,timeout=90,capture_output=True).returncode!=0 and out.read_bytes()==expected
