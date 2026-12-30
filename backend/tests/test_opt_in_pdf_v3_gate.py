"""Manual/API opt-in only: real native title evidence, strict receipt dispatch."""
import copy,json
import fitz
import pytest
from app.core import issue_gate as gate,release_ledger as ledger,receipt_inspector,gate_source_reverification as replay,gate_binding_candidates as candidates,pdf_change_proof as proof
from tests.test_issue_gate import CFG,BIND,reg,dxf,pdf
from tests.test_per_sheet_gate_selector import raw,rehash
from test_experimental_pdf_first_outline import authored,BOX
from tests.test_release_ledger import fixture as ledger_fixture

V3={**CFG,gate.PDF_POLICY_FIELD:gate.OUTLINE_PDF_IDENTITY_POLICY}


def outlines_pdf():
    with fitz.open() as doc:
        page=doc.new_page(width=400,height=300)
        page.draw_rect(fitz.Rect(10,5,390,295),width=.5,color=(0,0,0))
        page.insert_text((280,260),'SHEET A101',fontsize=10)
        page.insert_text((280,282),'REV B',fontsize=10)
        doc.update_stream(page.get_contents()[0],b'q 10 5 380 290 re .5 w 0 0 0 RG S Q')
        return doc.tobytes()


def sample(cfg=V3):
    p=outlines_pdf();register=reg(sha_pdf=gate.sha(p));files=[('a.pdf',p),('a.dxf',dxf())]
    return gate.verify(register,BIND,files,copy.deepcopy(cfg)),register,files


def report_field(report,field='code'):
    return report['sheets'][0]['evidence']['pdf'][field]


def test_explicit_policy_is_only_new_path_and_existing_worker_replay():
    report,register,files=sample()
    assert report['pdf_identity_policy']==gate.OUTLINE_PDF_IDENTITY_POLICY
    assert report['status']=='document_metadata_verified'
    for f in ('code','revision'):
        item=report_field(report,f)
        assert item['visibility']==gate.OUTLINE_PDF_VISIBILITY
        assert item['outline_witness']['rendered_visibility_proven'] is False
    old=gate.verify(register,BIND,files,CFG)
    assert old['pdf_identity_policy']==gate.PDF_IDENTITY_POLICY
    assert old['counts']['metadata_verified']==0
    assert report_field(old)['detail']=='background_stroke_unverified'
    with fitz.open(stream=files[0][1],filetype='pdf') as doc:
        data,_=proof._page_data(doc,1)
        assert proof._read_field(data,CFG['pdf_code_box'],prefix='SHEET',value_validator=gate.token)['status']=='visibility_unverified'
    result=replay.reverify(raw(report),register,list(reversed(files)))
    assert result['pdf_identity_policy']==gate.OUTLINE_PDF_IDENTITY_POLICY
    assert result['source_bindings']['replayed_report_sha256']==report['report_sha256']
    assert not result['professional_approval'] and not result['whole_drawing_content_verified']
    assert receipt_inspector.inspect(raw(report))['kind']=='external_sheet_gate'
    assert receipt_inspector.inspect(raw(result))['kind']=='gate_source_reverification'
    from fastapi.testclient import TestClient
    from main import app
    client=TestClient(app)
    r=client.post('/api/v1/issue-gate/verify',data={'config':json.dumps(V3)},files=[
        ('register',('register.csv',register)),('bindings',('bindings.csv',BIND)),*[('files',x) for x in files]])
    assert r.status_code==200,r.text
    assert r.json()==report
    rr=client.post('/api/v1/issue-gate/reverify',files=[
        ('receipt',('gate.json',r.content)),('register',('register.csv',register)),*[('files',x) for x in files]])
    assert rr.status_code==200,rr.text
    assert rr.json()['source_bindings']['replayed_report_sha256']==report['report_sha256']


def test_v3_strict_clean_fields_have_no_outline_witness():
    p=pdf();register=reg(sha_pdf=gate.sha(p));files=[('a.pdf',p),('a.dxf',dxf())]
    r=gate.verify(register,BIND,files,V3)
    assert r['status']=='document_metadata_verified'
    assert all(report_field(r,f)['visibility']==gate.STRICT_PDF_VISIBILITY and 'outline_witness' not in report_field(r,f) for f in ('code','revision'))
    assert replay.reverify(raw(r),register,files)['gate_status']==r['status']


@pytest.mark.parametrize('policy',[None,'strict-native-literal/v2','strict-native-literal/v4',{},False])
def test_unknown_and_explicit_default_policy_refused(policy):
    with pytest.raises(ValueError):gate.validate({**CFG,gate.PDF_POLICY_FIELD:policy})


@pytest.mark.parametrize("kind",["thick","crossing","inner","filled","cm","dash","cap","join","curve","clip","group","rotation",
                                 "duplicate_stream","later_crossing","prior_crossing","crop","userunit"])
def test_gate_v3_never_promotes_outline_adversarial_native_fields(kind):
    config={**V3,'pdf_code_box':BOX,'pdf_revision_box':[.1,.75,.4,.8],'pdf_code_prefix':'FX-LAV-01'}
    gate.validate(config)
    with fitz.open(stream=authored(kind),filetype='pdf') as doc:
        ev=gate.pdf_evidence(doc,1,config);before=ev.get('code',ev)
        assert before['status']!='observed' and 'outline_witness' not in before


@pytest.mark.parametrize("key,value",[("F","(external-stream.bin)"),("FFilter","/FlateDecode"),("FDecodeParms","<< /Predictor 12 >>"),
                                      ("OC","<< /Type /OCG /Name (Hidden) >>"),("DecodeParms","<< /Predictor 1 >>"),("Filter","[/FlateDecode]")])
def test_gate_v3_rejects_untrusted_later_stream_dictionary(key,value,monkeypatch):
    with fitz.open(stream=outlines_pdf(),filetype='pdf') as doc:
        doc.xref_set_key(doc[0].get_contents()[1],key,value)
        contents=doc.tobytes()
    # Prove the admission refusal precedes all native text/trace/paint reads.
    def no_extraction(*args,**kwargs):
        pytest.fail("unsupported content storage reached native extraction")
    with monkeypatch.context() as m:
        m.setattr(proof,'_page_data',no_extraction)
        with fitz.open(stream=contents,filetype='pdf') as doc:
            assert gate.pdf_evidence(doc,1,V3)=={'status':'unverified_pdf_content_stream_storage','page':1}
    # The existing bounded native-worker route must reproduce that refusal.
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:
        response=client.post('/api/v1/issue-gate/verify',data={'config':json.dumps(V3)},files=[
            ('register',('register.csv',reg())),('bindings',('bindings.csv',BIND)),
            ('files',('a.pdf',contents)),('files',('a.dxf',dxf()))])
    assert response.status_code==200,response.text
    r=response.json()
    assert r['status']=='document_metadata_review_required'
    assert r['sheets'][0]['evidence']['pdf']['status']=='unverified_pdf_content_stream_storage'


def test_v3_retail_crossing_negative_unchanged():
    from pathlib import Path
    path=Path(__file__).resolve().parents[2]/'frontend/public/examples/retail-mep-pilot/local-017-planos.pdf'
    config={**V3,'pdf_code_box':[30/400,155/300,190/400,182/300],'pdf_revision_box':[.1,.75,.4,.8],'pdf_code_prefix':'FX-LAV-01'}
    # Raw standalone negative continues to abstain; gate v3 likewise cannot
    # promote either page's crossing-stroke region.
    with fitz.open(path) as doc:
        for page in (1,2):
            ev=gate.pdf_evidence(doc,page,config)
            assert ev.get('code',ev)['status']!='observed'


@pytest.mark.parametrize('mutate',[
    lambda r:r.update(pdf_identity_policy=gate.PDF_IDENTITY_POLICY),
    lambda r:r['config'].pop(gate.PDF_POLICY_FIELD),
    lambda r:r.pop('pdf_identity_policy'),
    lambda r:r.update(pdf_identity_policy='unknown'),
    lambda r:report_field(r)['outline_witness'].update(rendered_visibility_proven=True),
    lambda r:report_field(r)['outline_witness'].update(stroke_seqno=False),
    lambda r:report_field(r)['outline_witness'].update(required_clearance_pt=0),
    lambda r:report_field(r)['outline_witness'].update(minimum_edge_clearance_pt=999),
    lambda r:report_field(r)['outline_witness'].update(width_pt=0),
    lambda r:report_field(r)['outline_witness'].update(whole_glyph_envelope_pt=[0,0,1,1]),
    lambda r:report_field(r)['outline_witness'].update(rectangle_pt=[-1,0,400,300]),
    lambda r:report_field(r).update(visibility=gate.STRICT_PDF_VISIBILITY),
    lambda r:report_field(r).pop('outline_witness')
])
def test_rehashed_policy_and_claimed_witness_tampering_refused(mutate):
    r,register,files=sample();mutate(r);tampered=rehash(r)
    with pytest.raises(ValueError):receipt_inspector.inspect(tampered)
    with pytest.raises(ValueError):replay.reverify(tampered,register,files)


def test_coherent_rehashed_witness_does_not_authenticate_exact_source_replay():
    r,register,files=sample();w=report_field(r)['outline_witness'];rect=w['rectangle_pt'];env=w['whole_glyph_envelope_pt']
    rect[0]+=.01 # geometrically possible alternate outline; actual bytes unchanged
    w['minimum_edge_clearance_pt']=min(env[0]-rect[0],env[1]-rect[1],rect[2]-env[2],rect[3]-env[3])
    tampered=rehash(r)
    assert receipt_inspector.inspect(tampered)['source_artifact_bytes_reread'] is False
    with pytest.raises(ValueError,match='no reproduce'):replay.reverify(tampered,register,files)


def test_ledger_v3_scope_matches_explicit_policy_and_inspector_checks_witness():
    r,register,_=sample()
    closure,_,_,mapping=ledger_fixture()
    m=ledger.build(closure,raw(r),register,mapping)['manifest']
    assert m['gate_pdf_identity_policy']==gate.OUTLINE_PDF_IDENTITY_POLICY
    assert m['scope']['drawing_metadata'].startswith(gate.OUTLINE_PDF_IDENTITY_POLICY)
    assert m['status']=='human_drawing_review_required' and m['professional_approval'] is False
    assert receipt_inspector.inspect(raw(m))['kind']=='release_ledger'
    ev=m['cases'][0]['sheet_links'][0]['evidence']['pdf']['code']['outline_witness']
    ev['rendered_visibility_proven']=True
    m.pop('manifest_sha256');m['manifest_sha256']=ledger.digest(m)
    with pytest.raises(ValueError):receipt_inspector.inspect(raw(m))


def test_candidate_discovery_refuses_opt_in():
    _,register,files=sample()
    with pytest.raises(ValueError,match='v2 original'):candidates.discover(register,files,V3)


def test_v3_ledger_scope_policy_mixing_refused_even_when_baseline_fields_are_clean():
    p=pdf();register=reg(sha_pdf=gate.sha(p));files=[('a.pdf',p),('a.dxf',dxf())]
    r=gate.verify(register,BIND,files,V3)
    closure,_,_,mapping=ledger_fixture()
    m=ledger.build(closure,raw(r),register,mapping)['manifest']
    for altered in ({**m,'gate_pdf_identity_policy':gate.PDF_IDENTITY_POLICY},
                    {**m,'scope':{**m['scope'],'drawing_metadata':ledger.drawing_metadata_scope(gate.PDF_IDENTITY_POLICY)}}):
        altered.pop('manifest_sha256');altered['manifest_sha256']=ledger.digest(altered)
        with pytest.raises(ValueError,match='Alcance de expediente PDF v3'):receipt_inspector.inspect(raw(altered))


def test_manual_documentary_order_keeps_v3_scope_without_claiming_drawing_review():
    from tests.test_documentary_work_order import lumen,op
    original,files=lumen();order=json.loads(original)
    order['gate_config'][gate.PDF_POLICY_FIELD]=gate.OUTLINE_PDF_IDENTITY_POLICY
    plan=json.loads(op.plan(op.canonical(order),files))
    assert plan['status']=='ready_for_exact_derivative_confirmation'
    report=plan['steps']['drawing_metadata']['report']
    assert report['pdf_identity_policy']==gate.OUTLINE_PDF_IDENTITY_POLICY
    assert report['counts']['metadata_verified']==2
    assert plan['steps']['human_drawing_content_review']['state']=='manual_required'


def test_default_v2_plaintext_mislabeled_filter_array_worker_fails_closed():
    # This input also destabilizes the pre-existing v2 native parser on
    # process shutdown. Never send it through the web process directly.
    with fitz.open(stream=outlines_pdf(),filetype='pdf') as doc:
        later=doc[0].get_contents()[1]
        assert doc.xref_get_key(later,'Filter')==('null','null')
        doc.xref_set_key(later,'Filter','[/FlateDecode]')
        contents=doc.tobytes()
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:
        response=client.post('/api/v1/issue-gate/verify',data={'config':json.dumps(CFG)},files=[
            ('register',('register.csv',reg())),('bindings',('bindings.csv',BIND)),
            ('files',('a.pdf',contents)),('files',('a.dxf',dxf()))])
    if response.status_code==422:
        assert response.json()['detail']=='Motor CAD aislado no pudo procesar este archivo de forma verificable.'
    else:
        assert response.status_code==200,response.text
        assert response.json()['status']=='document_metadata_review_required'
