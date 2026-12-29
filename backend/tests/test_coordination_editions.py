import json
import fitz
import httpx
import pytest

from app.core.coordination import Document
from app.core.coordination_editions import compare_editions
from main import app


def pdf(pages):
    with fitz.open() as doc:
        for code, revision, refs, geometry in pages:
            p = doc.new_page(width=600, height=800)
            if code:
                p.insert_text((30,40),f'PLANO: {code}')
            if revision:
                p.insert_text((30,60),f'REV: {revision}')
            for i, ref in enumerate(refs):
                p.insert_text((30,90+20*i),f'VER PLANO {ref}')
            if geometry:
                p.draw_rect(fitz.Rect(100,200,geometry,400),color=(0,0,0),width=2)
        return doc.tobytes()


A = ('ARQ-101','A',[],300)
B = ('ELE-101','A',['ARQ-101'],360)
C = ('SAN-101','A',['ARQ-101'],400)
D = ('RES-101','A',['SAN-101'],450)
EXPECTED = ['arquitectura','electricidad','alcantarillado','residuos']

def doc(name, disc, *pages):
    return Document(name,disc,pdf(pages))


def test_sheet_matching_not_whole_file_hash_and_reference_queue():
    before = [doc('arq.pdf','arquitectura',A,('ARQ-102','A',[],400)),
              doc('ele.pdf','electricidad',B),doc('san.pdf','alcantarillado',C),doc('res.pdf','residuos',D)]
    after = [doc('arquitectura-nueva.pdf','arquitectura',('ARQ-102','A',[],400),('ARQ-101','A',[],320)),
             doc('ele-renamed.pdf','electricidad',B),doc('san.pdf','alcantarillado',C),doc('res.pdf','residuos',D)]
    out = compare_editions(before,after,EXPECTED)
    changes = {x['sheet_code']:x for x in out['changes']}
    assert changes['ARQ-101']['status']=='difference_detected'
    assert changes['ARQ-101']['signals']==['render_changed']
    assert changes['ARQ-102']['status']=='no_difference_detected_at_preview'
    assert changes['ARQ-102']['before'][0]['file_sha256'] != changes['ARQ-102']['after'][0]['file_sha256']
    assert changes['ARQ-102']['before'][0]['page']==2
    assert changes['ARQ-102']['after'][0]['page']==1
    assert {x['referencing_sheet']['effective_sheet_code'] for x in out['reference_review_queue']}=={'ELE-101','SAN-101'}
    assert all(x['evidence']['text']=='VER PLANO ARQ-101' and x['status']=='human_review_required' for x in out['reference_review_queue'])
    assert out['status']=='review_required'


def test_incomplete_ambiguous_and_revision_only():
    before=[doc('arq.pdf','arquitectura',A,('ARQ-102','A',[],420),('ARQ-103','A',[],320))]
    after=[doc('arq.pdf','arquitectura',('ARQ-101','B',[],300),('ARQ-102','A',[],420),('ARQ-102','B',[],420), (None,None,[],320))]
    out=compare_editions(before,after,['arquitectura'])
    changes={x['sheet_code']:x for x in out['changes']}
    assert 'revision_label_changed' in changes['ARQ-101']['signals']
    assert changes['ARQ-102']['status']=='ambiguous_identity'
    assert changes['ARQ-103']['status']=='not_located_in_current'
    assert len(out['current']['unknown_pages'])==1
    assert out['current']['unknown_pages'][0]['page']==4


def test_discipline_conflict_never_paired_and_manual_hash_required():
    before=[doc('arq.pdf','arquitectura',A)]
    after=[doc('ele.pdf','electricidad',A)]
    out=compare_editions(before,after,['arquitectura','electricidad'])
    assert out['changes'][0]['status']=='ambiguous_identity'
    with pytest.raises(ValueError,match='versión exacta'):
        compare_editions(before,after,['arquitectura'],current_corrections=[{'file':'ele.pdf','file_sha256':'bad','page':1,'sheet_code':'ARQ-101'}])


def test_render_failure_not_unchanged(monkeypatch):
    import app.core.coordination as c
    monkeypatch.setattr(c,'page_signatures',lambda p,l: None)
    docs=[doc('arq.pdf','arquitectura',A)]
    assert compare_editions(docs,docs,['arquitectura'])['changes'][0]['status']=='comparison_incomplete'


def test_edition_page_limit():
    docs=[doc('arq.pdf','arquitectura',*([A]*51))]
    with pytest.raises(ValueError,match='límite'):
        compare_editions(docs,[doc('arq.pdf','arquitectura',A)],['arquitectura'])


@pytest.mark.asyncio
async def test_real_multipart_api_and_invalid_manifest():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        files=[('baseline',('arq.pdf',pdf([A]),'application/pdf')),
               ('current',('arq.pdf',pdf([('ARQ-101','B',[],320)]),'application/pdf')),
               ('current',('ele.pdf',pdf([B]),'application/pdf'))]
        manifest={'expected':['arquitectura','electricidad'],'baseline_disciplines':['arquitectura'],'current_disciplines':['arquitectura','electricidad']}
        r=await client.post('/api/v1/coordination/editions/compare',data={'manifest':json.dumps(manifest)},files=files)
        assert r.status_code==200,r.text
        assert len(r.json()['reference_review_queue'])==1
        manifest['current_disciplines']=['electricidad']
        r=await client.post('/api/v1/coordination/editions/compare',data={'manifest':json.dumps(manifest)},files=files)
        assert r.status_code==422
