import copy
import io
import json
from pathlib import Path
import zipfile

import fitz
import httpx
import pytest

from app.core import pdf_change_proof as proof, release_closure as closure, release_ledger
from main import app

DEMO=Path(__file__).resolve().parents[2]/'frontend'/'public'/'examples'/'retail-mep-pilot'
CID='FX-LAV-01'
PDF_NAME='local-017-planos.pdf'
BOX=[30/400,155/300,190/400,182/300]


def close(files,c,m):
    p=closure.preview(files,c,m)
    assert not p['blockers'],p
    out=closure.export(files,c,m,{'preview_sha256':p['preview_sha256'],'approved_proposal_ids':[x['proposal_id'] for x in p['proposals']]})
    receipt,_=release_ledger.closure_contents(out)
    return out,receipt['receipt_sha256']


@pytest.fixture(scope='module')
def retail():
    config=json.loads((DEMO/'closure-config.json').read_bytes())
    files=[(n,(DEMO/n).read_bytes()) for n in config['mappings']]
    return close(files,config['contract'],config['mappings'])


def binding(data,*,name=PDF_NAME,page=1,box=None,prefix=CID,suffix='',cid=CID,field='modelo'):
    return {'canonical_id':cid,'field':field,'pdf_file':name,'pdf_sha256':closure.sha(data),'page':page,
            'box':box or BOX,'prefix':prefix,'unit_suffix':suffix}


def request(receipt,*bindings):
    return {'schema':proof.SCHEMA,'closure_receipt_sha256':receipt,'bindings':list(bindings)}


def rendered(text='FX-LAV-01 GR-200',mode=None,rotation=0,crop=None,extra=False):
    with fitz.open() as d:
        p=d.new_page(width=400,height=300)
        p.insert_text((38,174),text,fontsize=11,render_mode=3 if mode=='invisible' else 0,
                      fill_opacity=0 if mode=='transparent' else 1,color=(1,1,1) if mode=='white' else (0,0,0))
        if mode=='covered':p.draw_rect(fitz.Rect(30,155,190,182),color=(1,1,1),fill=(1,1,1),overlay=True)
        if mode=='stroke':p.draw_line((38,170),(160,170),color=(1,1,1),width=20,overlay=True)
        if mode=='duplicate':p.insert_text((38,174),text,fontsize=11)
        if mode=='multiple':p.insert_text((38,162),text,fontsize=9)
        if mode=='annotation':p.add_rect_annot(fitz.Rect(32,156,185,181))
        if mode=='elsewhere':p.insert_text((35,50),'FX-LAV-01 GR-200',fontsize=11)
        if mode=='widget':
            w=fitz.Widget();w.field_name='test';w.field_type=fitz.PDF_WIDGET_TYPE_TEXT;w.rect=fitz.Rect(30,155,190,182);w.field_value='GR-200';p.add_widget(w)
        if crop:p.set_cropbox(fitz.Rect(crop))
        if rotation:p.set_rotation(rotation)
        if extra:d.new_page(width=400,height=300)
        return d.tobytes()


def test_actual_retail_old_and_new_native_boxes(retail):
    z,receipt=retail;pdf=(DEMO/PDF_NAME).read_bytes()
    r=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf),binding(pdf,page=2)))
    assert r['status']=='pdf_fields_review_required'
    assert [row['status'] for row in r['fields']]==['visibility_unverified','visibility_unverified']
    assert all(row['evidence']['detail']=='background_stroke_unverified' for row in r['fields'])
    assert r['counts']=={'mapped_fields':2,'new_value_observed':0,'old_value_observed':0,'review_required':2,'unmapped_changes':0}
    assert all(x['evidence']['text'].startswith(CID) for x in r['fields'])
    # The original fixture has an actual line crossing both native labels;
    # preserve those bytes and test clean stale/current labels separately.
    with fitz.open() as doc:
        for text in ('FX-LAV-01 GR-100','FX-LAV-01 GR-200'):
            page=doc.new_page(width=400,height=300);page.insert_text((38,174),text,fontsize=11)
        clean=doc.tobytes()
    good=proof.verify(z,[(PDF_NAME,clean)],request(receipt,binding(clean),binding(clean,page=2)))
    assert [row['status'] for row in good['fields']]==['old_value_observed','new_value_observed']
    assert not r['professional_approval'] and not r['whole_drawing_content_verified']
    assert r['source_bindings']['closure_receipt_sha256']==receipt
    assert r['proof_sha256']==closure.digest({k:v for k,v in r.items() if k!='proof_sha256'})


def test_reprinted_pdf_exact_hash_and_no_search_outside_box(retail):
    z,receipt=retail;old=(DEMO/PDF_NAME).read_bytes()
    # New synthetic reprint (field proof, not graphical equivalence).
    pdf=rendered(extra=True)
    good=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf)))
    assert good['status']=='declared_pdf_fields_current',good
    assert good['fields'][0]['evidence']['value']=='FX-LAV-01 GR-200'
    assert good['input_files'][0]['unexamined_pages']==[2]
    stale=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(old)))
    assert stale['fields'][0]['status']=='source_hash_mismatch'
    assert 'value' not in stale['fields'][0]['evidence']
    wrong=rendered('FX-LAV-01 GR-100',mode='elsewhere')
    r=proof.verify(z,[(PDF_NAME,wrong)],request(receipt,binding(wrong)))
    assert r['fields'][0]['status']=='old_value_observed'


@pytest.mark.parametrize('mode,status',[
    ('invisible','visibility_unverified'),('transparent','visibility_unverified'),('covered','visibility_unverified'),
    ('stroke','visibility_unverified'),('white','visibility_unverified'),('annotation','visibility_unverified'),
    ('widget','ambiguous'),('duplicate','ambiguous'),('multiple','ambiguous'),
])
def test_hidden_covered_or_multiple_never_pass(retail,mode,status):
    z,receipt=retail;pdf=rendered(mode=mode)
    r=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf,box=[30/400,140/300,190/400,190/300])))
    actual=r['fields'][0]['status']
    assert actual not in ('new_value_observed','old_value_observed'),(mode,r)
    assert actual==status,r
    assert not r['professional_approval']


def test_partial_crop_rotated_display_box(retail):
    z,receipt=retail
    partial=rendered()
    bad=proof.verify(z,[(PDF_NAME,partial)],request(receipt,binding(partial,box=[.1,.51,.26,.61])))
    assert bad['fields'][0]['status']=='partial_evidence'
    # Physical original coordinates [30,155,190,182] after offset crop
    # (20,30,380,280): [10,125,170,152], then page rotation 90 degrees:
    # x'=250-y, y'=x, displayed width=250, height=360.
    cropped=rendered(rotation=90,crop=(20,30,380,280))
    rotated_box=[98/250,10/360,125/250,170/360]
    good=proof.verify(z,[(PDF_NAME,cropped)],request(receipt,binding(cropped,box=rotated_box)))
    assert good['fields'][0]['status']=='new_value_observed',good
    assert good['fields'][0]['evidence']['page_rotation']==90
    assert good['fields'][0]['evidence']['cropbox_pt']==[20,30,380,280]
    missing=rendered(crop=(200,30,400,280))
    report=proof.verify(z,[(PDF_NAME,missing)],request(receipt,binding(missing,box=[0,.4,.8,.7])))
    assert report['fields'][0]['status']=='missing_evidence'


def test_literal_prefix_unit_and_unmapped_contract_change():
    c={'approved':True,'approved_by':'DEMO','approval_ref':'CO1','changes':[
        {'id':'EQ1','field':'diam','old':'100','new':'200','unit':'mm','required_roles':['schedule']},
        {'id':'EQ1','field':'len','old':'1','new':'2','unit':'m','required_roles':['schedule']} ]}
    f=[('x.csv',b'ID,D,L\nEQ1,100,1\n')]
    m={'x.csv':{'role':'schedule','id_column':'ID','delimiter':',','aliases':{},'fields':{
        'diam':{'value_column':'D','fixed_unit':'mm'},'len':{'value_column':'L','fixed_unit':'m'}}}}
    z,receipt=close(f,c,m)
    pdf=rendered('DIAM 200 mm')
    b=binding(pdf,cid='EQ1',field='diam',prefix='DIAM',suffix='mm')
    r=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,b))
    assert r['fields'][0]['status']=='new_value_observed'
    assert r['unmapped_changes']==[{'canonical_id':'EQ1','field':'len'}]
    assert r['status']=='pdf_fields_review_required'
    with pytest.raises(ValueError,match='unidad'):proof.verify(z,[(PDF_NAME,pdf)],request(receipt,{**b,'unit_suffix':'cm'}))
    wrong=rendered('DIAM 200 cm')
    b['pdf_sha256']=closure.sha(wrong)
    assert proof.verify(z,[(PDF_NAME,wrong)],request(receipt,b))['fields'][0]['status']=='conflicting_value'


def test_mixed_dxf_receipt_checked_and_exact_multiword_values():
    from tests.test_release_dxf import mixed_inputs
    f,c,m=mixed_inputs();z,receipt=close(f,c,m)
    pdf=rendered('MODEL HDPE "A"')
    b=binding(pdf,cid='P-01',field='material',prefix='MODEL')
    r=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,b))
    assert r['fields'][0]['status']=='new_value_observed',r
    # Original and output native DXF source/copy must still be verified.
    with zipfile.ZipFile(io.BytesIO(z)) as archive:
        parts={n:archive.read(n) for n in archive.namelist() if not n.startswith('sources/')}
    bad=io.BytesIO()
    with zipfile.ZipFile(bad,'w',zipfile.ZIP_DEFLATED) as archive:
        for n,data in parts.items():archive.writestr(n,data)
    with pytest.raises(ValueError,match='fuente original'):proof.verify(bad.getvalue(),[(PDF_NAME,pdf)],request(receipt,b))


def test_invalid_exact_bindings_hard_fail(retail):
    z,receipt=retail;pdf=rendered();b=binding(pdf)
    for req,pattern in [
        (request('0'*64,b),'huella exacta'),
        (request(receipt,{**b,'canonical_id':'unknown'}),'no corresponde'),
        (request(receipt,b,{**b,'box':[.1,.52,.4,.6]}),'solapar'),
        (request(receipt,{**b,'prefix':'=1+1'}),'Prefijo'),
    ]:
        with pytest.raises(ValueError,match=pattern):proof.verify(z,[(PDF_NAME,pdf)],req)
    with pytest.raises(ValueError,match='No incluyas'):proof.verify(z,[(PDF_NAME,pdf),('unused.pdf',pdf+b'\n')],request(receipt,b))


@pytest.mark.asyncio
async def test_actual_bounded_api_worker(retail):
    z,receipt=retail;pdf=rendered();req=request(receipt,binding(pdf))
    files=[('closure',('closure.zip',z)),('files',(PDF_NAME,pdf))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        r=await client.post('/api/v1/issue-gate/change-fields/verify',files=files,data={'bindings':json.dumps(req)})
        assert r.status_code==200,r.text
        assert r.json()['status']=='declared_pdf_fields_current',r.text
        assert r.headers['Cache-Control']=='no-store'
        duplicate=await client.post('/api/v1/issue-gate/change-fields/verify',files=files,data={'bindings':'{"schema":"x","schema":"y"}'})
        assert duplicate.status_code==422


def test_clipped_native_text_and_same_colored_background_never_pass(retail):
    z,receipt=retail
    with fitz.open(stream=rendered(),filetype="pdf") as d:
        for xref in d[0].get_contents():
            raw=d.xref_stream(xref)
            # Actual text still extracts in words and native trace, but PDF
            # graphics clip prevents it from rendering.
            d.update_stream(xref,b"q 0 0 1 1 re W n\n"+raw+b"\nQ")
        clipped=d.tobytes()
    with fitz.open(stream=clipped,filetype="pdf") as d:
        assert "GR-200" in d[0].get_text()
    row=proof.verify(z,[(PDF_NAME,clipped)],request(receipt,binding(clipped)))["fields"][0]
    assert row["status"]=="visibility_unverified" and row["evidence"]["detail"]=="clip_scope_unverified"
    with fitz.open() as d:
        page=d.new_page(width=400,height=300)
        page.draw_rect(fitz.Rect(30,155,190,182),fill=(0,0,0),color=(0,0,0))
        page.insert_text((38,174),"FX-LAV-01 GR-200",fontsize=11,color=(0,0,0))
        hidden=d.tobytes()
    row=proof.verify(z,[(PDF_NAME,hidden)],request(receipt,binding(hidden)))["fields"][0]
    assert row["status"]=="visibility_unverified" and row["evidence"]["detail"]=="background_text_contrast_unverified"


@pytest.mark.asyncio
async def test_inspect_closure_for_selector_rechecks_actual_archive(retail):
    z,receipt=retail
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        r=await client.post('/api/v1/issue-gate/change-fields/inspect',files={'closure':('closure.zip',z)})
        assert r.status_code==200,r.text
        body=r.json();assert body['closure_receipt_sha256']==receipt
        assert body['changes']==[{'canonical_id':CID,'field':'modelo','old':'GR-100','new':'GR-200','unit':'texto','pdf_literal_supported':True}]
        assert not body['professional_approval']
        bad=await client.post('/api/v1/issue-gate/change-fields/inspect',files={'closure':('fake.zip',b'not zip')})
        assert bad.status_code==422


@pytest.mark.parametrize('color',[(0,0,0),(1,0,0)])
def test_luminosity_softmask_can_hide_extractable_native_text(retail,color):
    z,receipt=retail
    with fitz.open() as d:
        p=d.new_page(width=400,height=300)
        p.insert_text((38,174),"FX-LAV-01 GR-200",fontsize=11,color=color)
        mask=d.get_new_xref()
        d.update_object(mask,"<< /Type /XObject /Subtype /Form /BBox [0 0 400 300] /Group << /S /Transparency /CS /DeviceGray >> /Resources <<>> >>")
        d.update_stream(mask,b"0 g 0 0 400 300 re f")
        gs=d.get_new_xref()
        d.update_object(gs,f"<< /Type /ExtGState /SMask << /S /Luminosity /G {mask} 0 R >> >>")
        typ,res=d.xref_get_key(p.xref,"Resources")
        assert typ=="xref"
        d.xref_set_key(int(res.split()[0]),"ExtGState",f"<< /HIDE {gs} 0 R >>")
        for xref in p.get_contents():
            d.update_stream(xref,b"q /HIDE gs\n"+d.xref_stream(xref)+b"\nQ")
        pdf=d.tobytes()
    with fitz.open(stream=pdf,filetype="pdf") as d:
        assert "GR-200" in d[0].get_text() and min(d[0].get_pixmap().samples)==255
    row=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf)))["fields"][0]
    assert row["status"]=="visibility_unverified" and row["evidence"]["detail"]=="transparency_group_unverified"


def test_prior_black_stroke_hides_actual_text(retail):
    z,receipt=retail
    with fitz.open() as doc:
        p=doc.new_page(width=400,height=300)
        p.draw_line((20,170),(210,170),color=(0,0,0),width=30)
        before=p.get_pixmap().samples
        p.insert_text((38,174),'FX-LAV-01 GR-200',fontsize=11,color=(0,0,0))
        assert p.get_pixmap().samples==before # actual pixels unchanged
        pdf=doc.tobytes()
    row=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf)))['fields'][0]
    assert row['status']=='visibility_unverified'
    assert row['evidence']['detail']=='background_stroke_unverified'
    assert 'value' not in row['evidence']


@pytest.mark.parametrize("transform",["tiny","horizontal"])
def test_degenerate_native_text_render_blank(retail,transform):
    z,receipt=retail
    with fitz.open(stream=rendered(),filetype='pdf') as doc:
        for xref in doc[0].get_contents():
            raw=doc.xref_stream(xref)
            doc.update_stream(xref,raw.replace(b'11 Tf',b'0.01 Tf' if transform=='tiny' else b'11 Tf 0.01 Tz'))
        pdf=doc.tobytes()
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        assert "GR-200" in doc[0].get_text()
        assert min(doc[0].get_pixmap().samples)==255
    row=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf)))['fields'][0]
    assert row['status']=='ambiguous_native_glyphs'


def test_unicode_mapping_forges_extracted_new_text_without_changing_actual_old_pixels(retail):
    z,receipt=retail
    with fitz.open(stream=rendered('GR-100'),filetype='pdf') as doc:
        page=doc[0]
        before=page.get_pixmap().samples
        ref=doc.get_new_xref();doc.update_object(ref,'<<>>')
        cmap=b'''/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Demo def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<31> <0032>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end'''
        doc.update_stream(ref,cmap)
        doc.xref_set_key(page.get_fonts()[0][0],'ToUnicode',f'{ref} 0 R')
        pdf=doc.tobytes()
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        page=doc[0]
        assert page.get_text().strip()=='GR-200'
        assert ''.join(chr(x[0]) for x in page.get_texttrace()[0]['chars'])=='GR-200'
        assert page.get_pixmap().samples==before
    row=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf,prefix='')))['fields'][0]
    assert row['status']=='visibility_unverified'
    assert row['evidence']['detail']=='font_encoding_unverified'


def test_optional_content_and_blend_mode_block_in_actual_render(retail):
    z,receipt=retail
    for mode in ('ocg','blend'):
        with fitz.open(stream=rendered(),filetype='pdf') as doc:
            p=doc[0]
            resources=int(doc.xref_get_key(p.xref,'Resources')[1].split()[0])
            if mode=='ocg':
                ref=doc.add_ocg('viewer-dependent',on=False)
                doc.xref_set_key(resources,'Properties',f'<< /BAD {ref} 0 R >>')
                before,after=b'/OC /BAD BDC\n',b'\nEMC'
            else:
                p.draw_rect(p.rect,fill=(1,1,1),color=None,overlay=False)
                ref=doc.get_new_xref();doc.update_object(ref,'<< /Type /ExtGState /BM /Difference >>')
                doc.xref_set_key(resources,'ExtGState',f'<< /BAD {ref} 0 R >>')
                before,after=b'q /BAD gs\n',b'\nQ'
            for x in p.get_contents():
                if b'BT' in doc.xref_stream(x):doc.update_stream(x,before+doc.xref_stream(x)+after)
            pdf=doc.tobytes()
        with fitz.open(stream=pdf,filetype='pdf') as doc:
            assert min(doc[0].get_pixmap().samples)==255
        row=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf)))['fields'][0]
        assert row['status']==('optional_content_unverified' if mode=='ocg' else 'visibility_unverified')


def test_rehashed_contract_receipt_cannot_change_actual_output_value(retail):
    z,_=retail
    with zipfile.ZipFile(io.BytesIO(z)) as archive:
        parts={n:archive.read(n) for n in archive.namelist()}
    receipt=json.loads(parts['closure-evidence.json'])
    receipt['contract']['changes'][0]['new']='GR-300'
    for key in ('preview','verification'):
        report=receipt[key]
        report['contract_sha256']=closure.digest(receipt['contract'])
        report['preview_sha256']=closure.digest({k:v for k,v in report.items() if k!='preview_sha256'})
    receipt['confirmation']['preview_sha256']=receipt['preview']['preview_sha256']
    receipt['receipt_sha256']=closure.digest({k:v for k,v in receipt.items() if k!='receipt_sha256'})
    parts['closure-evidence.json']=json.dumps(receipt).encode()
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,data in parts.items():archive.writestr(name,data)
    pdf=rendered('FX-LAV-01 GR-300')
    with pytest.raises(ValueError):
        proof.verify(buffer.getvalue(),[(PDF_NAME,pdf)],request(receipt['receipt_sha256'],binding(pdf)))


def test_link_appearance_is_not_enumerated_by_native_annotation_iterator(retail):
    z,receipt=retail
    with fitz.open(stream=rendered(),filetype='pdf') as doc:
        p=doc[0]
        # Internal link; no network. PDF viewers can display its /AP differently.
        p.insert_link({'kind':fitz.LINK_GOTO,'from':fitz.Rect(30,155,190,182),'page':0,'to':fitz.Point(0,0)})
        p=doc.reload_page(p)
        link=p.get_links()[0]['xref']
        assert not list(p.annots() or ()) and not list(p.widgets() or ())
        appearance=doc.get_new_xref()
        doc.update_object(appearance,'<< /Type /XObject /Subtype /Form /BBox [0 0 160 27] /Resources <<>> >>')
        doc.update_stream(appearance,b'1 g 0 0 160 27 re f')
        doc.xref_set_key(link,'AP',f'<< /N {appearance} 0 R >>')
        pdf=doc.tobytes()
    row=proof.verify(z,[(PDF_NAME,pdf)],request(receipt,binding(pdf)))['fields'][0]
    assert row['status']=='visibility_unverified'
    assert row['evidence']['detail']=='annotation_appearance_unverified'
