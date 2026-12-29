"""Independent real old-receipt and actual rendered malicious PDF regression."""
import copy
import json
from pathlib import Path
import fitz
import pytest
from fastapi.testclient import TestClient

from app.core import issue_gate as gate,release_ledger as ledger,receipt_inspector as inspector
from tests.test_issue_gate import pdf,dxf,reg,BIND,CFG
from tests.test_release_ledger import fixture,MAP

OLD=Path(__file__).parent/'fixtures/legacy_identity_gate'

def _pack(value,key):
    body={k:v for k,v in value.items() if k!=key}
    return json.dumps({**body,key:ledger.digest(body)}).encode()

def _malicious():
    # Rendered code C201 and rev A remain EXACTLY unchanged; ToUnicode
    # maps the text extraction to the desired A101/B.
    with fitz.open(stream=pdf(code='C201',rev='A'),filetype='pdf') as doc:
        p=doc[0];before=p.get_pixmap().samples
        assert 'SHEET C201' in p.get_text() and 'REV A' in p.get_text()
        f=p.get_fonts()[0][0];ref=doc.get_new_xref();doc.update_object(ref,'<<>>')
        cmap=b'''/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Demo def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
3 beginbfchar
<43> <0041>
<32> <0031>
<41> <0042>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end'''
        doc.update_stream(ref,cmap);doc.xref_set_key(f,'ToUnicode',f'{ref} 0 R')
        attack=doc.tobytes()
    with fitz.open(stream=attack,filetype='pdf') as doc:
        p=doc[0];assert p.get_pixmap().samples==before
        assert 'SHEET A101' in p.get_text() and 'REV B' in p.get_text()
    return attack

def test_actual_rendered_malicious_pdf_across_workers_and_inspector():
    from main import app
    attack=_malicious();register=reg(sha_pdf=gate.sha(attack));c,_,_,_=fixture()
    client=TestClient(app)
    result=client.post('/api/v1/issue-gate/verify',files=[('register',('register.csv',register)),('bindings',('bindings.csv',BIND)),('files',('a.pdf',attack)),('files',('a.dxf',dxf()))],data={'config':json.dumps(CFG)})
    assert result.status_code==200,result.text
    raw=result.content;report=result.json()
    assert report['pdf_identity_policy']==gate.PDF_IDENTITY_POLICY and report['status']=='document_metadata_review_required'
    ev=report['sheets'][0]['evidence']['pdf']
    for f in ('code','revision'):
        assert ev[f]['status']=='visibility_unverified' and ev[f]['detail']=='font_encoding_unverified' and 'value' not in ev[f]
    built=client.post('/api/v1/release-ledger/build',files={'closure':('c.zip',c),'gate':('gate.json',raw),'register':('r.csv',register),'mapping':('map.csv',MAP)})
    assert built.status_code==200,built.text
    m=built.json()['manifest']
    assert m['status']=='blocked' and m['counts']['metadata_matched_links']==0 and not m['professional_approval']
    for content,status in [(raw,'document_metadata_review_required'),(built.json()['manifest_json'].encode(),'blocked')]:
        checked=client.post('/api/v1/receipt-inspect/inspect',files={'file':('receipt.json',content)})
        assert checked.status_code==200,checked.text
        assert checked.json()['declared_status']==status
        assert not checked.json()['source_artifact_bytes_reread'] and not checked.json()['professional_approval']

@pytest.mark.parametrize('name,digest_field,policy_field',[
    ('gate.json','report_sha256','pdf_identity_policy'),('ledger.json','manifest_sha256','gate_pdf_identity_policy')])
def test_exact_old_generated_receipts_historical_and_markers_not_sufficient(name,digest_field,policy_field):
    from main import app
    original=(OLD/name).read_bytes();value=json.loads(original)
    assert policy_field not in value
    if name=='gate.json':
        pdf_evidence=value['sheets'][0]['evidence']['pdf']
        assert pdf_evidence['file_sha256']==gate.sha((OLD/'attack.pdf').read_bytes())
    else:
        assert value['source_bindings']['gate_json_sha256']==gate.sha((OLD/'gate.json').read_bytes())
        assert value['source_bindings']['closure_archive_sha256']==gate.sha((OLD/'closure.zip').read_bytes())
    checked=TestClient(app).post('/api/v1/receipt-inspect/inspect',files={'file':(name,original)})
    assert checked.status_code==200,checked.text
    assert checked.json()['declared_status']=='historical_pdf_identity_policy_review_required'
    assert checked.json()['file_sha256']==gate.sha(original) and not checked.json()['professional_approval']
    assert checked.json()['embedded_digest']['sha256']==value[digest_field]
    for policy in ('unknown-policy',None,gate.PDF_IDENTITY_POLICY):
        forged=_pack({**value,policy_field:policy},digest_field)
        with pytest.raises(ValueError):inspector.inspect(forged)
    if name=='gate.json':
        c=(OLD/'closure.zip').read_bytes();register=(OLD/'register.csv').read_bytes()
        client=TestClient(app)
        for raw in (original,_pack({**value,policy_field:gate.PDF_IDENTITY_POLICY},digest_field)):
            response=client.post('/api/v1/release-ledger/build',files={'closure':('c.zip',c),'gate':('g.json',raw),'register':('r.csv',register),'mapping':('map.csv',MAP)})
            assert response.status_code==422,response.text

def test_complete_self_rehash_is_not_authorship_or_source_proof_positive_control():
    # An attacker can fabricate every policy field and digest on a JSON-only
    # receipt. The new marker is version provenance for honest exports, not
    # a digital signature or independent re-reading of the original PDF.
    old=json.loads((OLD/'gate.json').read_bytes())
    old['pdf_identity_policy']=gate.PDF_IDENTITY_POLICY
    for sheet in old['sheets']:
        for field in ('code','revision'):
            sheet['evidence']['pdf'][field]['visibility']=gate.STRICT_PDF_VISIBILITY
    raw=_pack(old,'report_sha256')
    c=(OLD/'closure.zip').read_bytes()
    observed=ledger.build(c,raw,(OLD/'register.csv').read_bytes(),MAP)['manifest']
    result=inspector.inspect(raw)
    assert observed['counts']['metadata_matched_links']==1
    assert not observed['verification_boundaries']['drawing_artifact_bytes_rechecked']
    assert not observed['professional_approval']
    assert not result['source_artifact_bytes_reread'] and not result['authorship_authenticated'] and not result['professional_approval']
