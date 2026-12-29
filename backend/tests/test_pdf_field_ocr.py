import io
import json
from pathlib import Path
import shutil

import fitz
import httpx
import pytest

from app.core import pdf_change_proof as native,pdf_field_ocr as ocr,release_closure
from test_pdf_change_proof import retail,binding,request,rendered,PDF_NAME,DEMO
from main import app

pytestmark=pytest.mark.skipif(shutil.which('tesseract',path='/usr/bin:/bin:/usr/local/bin') is None,
                              reason='local Tesseract unavailable')


def corroborate(retail,pdf,*,prefix='FX-LAV-01',box=None,lang='eng'):
    z,receipt=retail
    req=request(receipt,binding(pdf,box=box,prefix=prefix));files=[(PDF_NAME,pdf)]
    report=native.verify(z,files,req)
    opt={'schema':ocr.SCHEMA,'opt_in_local_ocr':True,'language':lang,'native_proof_sha256':report['proof_sha256'],
         'native_request':req,'binding_sha256s':[report['fields'][0]['binding']['binding_sha256']]}
    return report,ocr.verify(z,files,opt),files,opt


def test_native_new_old_exact_independent_raster_and_rotation(retail):
    for pdf,expected,box in [
        (rendered(),'native_new_ocr_corroborated',None),
        (rendered('FX-LAV-01 GR-100'),'native_old_ocr_corroborated',None),
        (rendered(rotation=90,crop=(20,30,380,280)),'native_new_ocr_corroborated',[98/250,10/360,125/250,170/360])
    ]:
        n,r,_,_=corroborate(retail,pdf,box=box)
        row=r['fields'][0]
        assert row['status']==expected,r
        assert row['ocr']['text']==n['fields'][0]['evidence']['text']
        assert row['ocr']['minimum_confidence']>=ocr.MIN_CONF
        assert row['ocr']['ink_in_word_boxes_fraction']>=ocr.MIN_WORD_COVERAGE
        assert row['ocr']['display_pixel_sha256'] and row['ocr']['reading_png_sha256'] and row['ocr']['ocr_tsv_sha256']
        assert r['native_proof_status']==n['status']
        assert not r['professional_approval'] and not r['native_policy_overridden'] and not r['whole_drawing_content_verified']
        assert r['ocr_evidence_sha256']==release_closure.digest({k:v for k,v in r.items() if k!='ocr_evidence_sha256'})


def masked(color):
    with fitz.open() as doc:
        p=doc.new_page(width=400,height=300)
        p.insert_text((38,174),'FX-LAV-01 GR-200',fontsize=11,color=color)
        mask=doc.get_new_xref()
        doc.update_object(mask,'<< /Type /XObject /Subtype /Form /BBox [0 0 400 300] /Group << /S /Transparency /CS /DeviceGray >> /Resources <<>> >>')
        doc.update_stream(mask,b'0 g 0 0 400 300 re f')
        gs=doc.get_new_xref()
        doc.update_object(gs,f'<< /Type /ExtGState /SMask << /S /Luminosity /G {mask} 0 R >> >>')
        typ,res=doc.xref_get_key(p.xref,'Resources');assert typ=='xref'
        doc.xref_set_key(int(res.split()[0]),'ExtGState',f'<< /HIDE {gs} 0 R >>')
        for xref in p.get_contents():
            doc.update_stream(xref,b'q /HIDE gs\n'+doc.xref_stream(xref)+b'\nQ')
        return doc.tobytes()


@pytest.mark.parametrize('color',[(0,0,0),(1,0,0)])
def test_softmask_empty_pixels_never_corroborates(retail,color):
    pdf=masked(color)
    with fitz.open(stream=pdf,filetype='pdf') as d:
        assert 'GR-200' in d[0].get_text() and min(d[0].get_pixmap().samples)==255
    n,r,_,_=corroborate(retail,pdf)
    row=r['fields'][0]
    assert row['native_status']=='visibility_unverified' and row['ocr']['status']=='ocr_insufficient_visible_ink'
    assert row['status']=='ocr_manual_review_required' and not r['native_policy_overridden']


def test_forged_tounicode_reports_raster_old_native_new_disagreement(retail):
    with fitz.open(stream=rendered('GR-100'),filetype='pdf') as d:
        p=d[0];pixels=p.get_pixmap().samples;ref=d.get_new_xref();d.update_object(ref,'<<>>')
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
        d.update_stream(ref,cmap);d.xref_set_key(p.get_fonts()[0][0],'ToUnicode',f'{ref} 0 R')
        pdf=d.tobytes()
    with fitz.open(stream=pdf,filetype='pdf') as d:
        assert d[0].get_text().strip()=='GR-200' and d[0].get_pixmap().samples==pixels
    n,r,_,_=corroborate(retail,pdf,prefix='')
    row=r['fields'][0]
    assert n['fields'][0]['status']=='visibility_unverified'
    assert row['native_observed_text']=='GR-200' and row['ocr']['text']=='GR-100',r
    assert row['status']=='native_ocr_disagreement_review_required'


@pytest.mark.parametrize('transform',['tiny','horizontal'])
def test_degenerate_native_text_tiny_or_horizontal_never_promoted(retail,transform):
    with fitz.open(stream=rendered(),filetype='pdf') as d:
        for xref in d[0].get_contents():
            raw=d.xref_stream(xref)
            d.update_stream(xref,raw.replace(b'11 Tf',b'0.01 Tf' if transform=='tiny' else b'11 Tf 0.01 Tz'))
        pdf=d.tobytes()
    n,r,_,_=corroborate(retail,pdf)
    assert n['fields'][0]['status']!='new_value_observed'
    assert r['fields'][0]['status']=='ocr_manual_review_required'
    assert r['fields'][0]['ocr']['status']=='ocr_insufficient_visible_ink'


def test_legitimate_embedded_font_is_readable_but_native_manual(retail):
    font=Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if not font.is_file():pytest.skip('system DejaVu open-license font unavailable')
    for text,prefix in [('FX-LAV-01 GR-200','FX-LAV-01'),('GR-200','')]:
        with fitz.open() as d:
            p=d.new_page(width=400,height=300)
            p.insert_font(fontname='dv',fontfile=str(font))
            p.insert_text((38,174),text,fontsize=11,fontname='dv')
            pdf=d.tobytes(garbage=4,deflate=True)
        n,r,_,_=corroborate(retail,pdf,prefix=prefix)
        row=r['fields'][0]
        assert n['fields'][0]['status']=='visibility_unverified',n
        # OCR engine confidence may differ across installed versions; never
        # lower the guard or promote an unsupported native font.
        assert row['ocr']['text']==text
        if row['ocr']['status']=='ocr_readable_candidate':
            assert row['status']=='ocr_matches_expected_new_native_review_required'
        else:
            assert row['status']=='ocr_manual_review_required'
        assert not r['native_policy_overridden']


def test_source_hash_stale_opt_in_required_selected_binding_exact(retail):
    n,r,f,opt=corroborate(retail,rendered())
    z,_=retail
    with pytest.raises(ValueError,match='autorización'):ocr.verify(z,f,{**opt,'opt_in_local_ocr':False})
    with pytest.raises(ValueError,match='obsoleta'):ocr.verify(z,f,{**opt,'native_proof_sha256':'0'*64})
    with pytest.raises(ValueError,match='no pertenecen'):ocr.verify(z,f,{**opt,'binding_sha256s':['0'*64]})
    with pytest.raises(ValueError,match='obsoleta'):ocr.verify(z,[(PDF_NAME,rendered('FX-LAV-01 GR-100'))],opt)


def test_raster_budget_and_engine_missing_are_explicit(retail,monkeypatch):
    pdf=rendered()
    _,r,_,_=corroborate(retail,pdf,box=[0,0,1,1])
    assert r['fields'][0]['ocr']['status']=='raster_budget_exceeded'
    monkeypatch.setattr(ocr,'_engine',lambda language:(None,{'status':'ocr_language_unavailable','language':language}))
    _,r,_,_=corroborate(retail,pdf)
    assert r['fields'][0]['ocr']['status']=='ocr_language_unavailable'
    assert r['fields'][0]['status']=='ocr_manual_review_required'


@pytest.mark.asyncio
async def test_real_isolated_opt_in_ocr_api(retail):
    n,r,f,opt=corroborate(retail,rendered())
    z,_=retail
    files=[('closure',('closure.zip',z)),('files',f[0])]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        res=await client.post('/api/v1/issue-gate/change-fields/ocr-corroborate',files=files,data={'corroboration':json.dumps(opt)})
        assert res.status_code==200,res.text
        assert res.json()['fields'][0]['status']=='native_new_ocr_corroborated',res.text
        assert res.headers['Cache-Control']=='no-store'
