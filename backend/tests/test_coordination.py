import json
import fitz
import httpx
import pytest
from app.core.coordination import Document, review_package
from main import app


def pdf(*pages):
    with fitz.open() as doc:
        for lines in pages:
            page = doc.new_page()
            for i, text in enumerate(lines):
                page.insert_text((40, 50 + 25*i), text)
        return doc.tobytes()


def test_cross_discipline_preflight_and_evidence():
    result = review_package([
        Document('arq.pdf', 'arquitectura', pdf(['LAMINA: ARQ-101', 'REV: A', 'VER PLANO ELE-101', 'VER PLANO SAN-999'])),
        Document('ele.pdf', 'electricidad', pdf(['PLANO: ELE-101', 'REV: B'])),
        Document('ele-old.pdf', 'electricidad', pdf(['PLANO: ELE-101', 'REV: A'])),
    ], ['arquitectura', 'electricidad', 'alcantarillado'])
    kinds = [x['kind'] for x in result['findings']]
    assert sorted(kinds) == ['conflicting_revisions', 'discipline_missing', 'reference_not_located']
    missing = next(x for x in result['findings'] if x['kind'] == 'reference_not_located')
    assert missing['evidence'][0]['file'] == 'arq.pdf'
    assert missing['evidence'][0]['page'] == 1
    assert missing['evidence'][0]['text'] == 'VER PLANO SAN-999'
    assert len(missing['evidence'][0]['bbox_pt']) == 4
    assert result['status'] == 'review_required'


def test_blank_and_ambiguous_are_not_passed():
    result = review_package([Document('a.pdf', 'arquitectura', pdf([], ['LAMINA: A-100', 'LAMINA: B-100']))], ['arquitectura'])
    assert result['registered_pages'] == 0
    assert {f['kind'] for f in result['findings']} == {'unreadable_page', 'sheet_identity_unverified'}
    assert result['status'] == 'review_required'


def test_clean_package_never_approved():
    result = review_package([Document('a.pdf', 'arquitectura', pdf(['PLANO: A-100', 'REV: 1']))], ['arquitectura'])
    assert result['findings'] == []
    assert result['status'] == 'review_required'
    assert result['limitations']


@pytest.mark.asyncio
async def test_api_upload_and_bad_pdf():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        manifest = json.dumps({'disciplines': ['residuos'], 'expected': ['residuos', 'alcantarillado']})
        res = await client.post('/api/v1/coordination/review', data={'manifest':manifest}, files={'files':('res.pdf',pdf(['PLANO: RES-101','REV: 0']),'application/pdf')})
        assert res.status_code == 200, res.text
        assert res.json()['findings'][0]['discipline'] == 'alcantarillado'
        res = await client.post('/api/v1/coordination/review', data={'manifest':manifest}, files={'files':('bad.pdf',b'not a PDF','application/pdf')})
        assert res.status_code == 422
