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


def test_ocr_scanned_pdf_and_manual_provenance():
    from app.core.coordination_ocr import available_language
    try:
        language = available_language()
    except Exception:
        language = None
    if not language:
        pytest.skip('Tesseract local no disponible')
    with fitz.open(stream=pdf(['PLANO: ELE-101', 'REV: A', 'VER PLANO ARQ-101']), filetype='pdf') as source:
        pix = source[0].get_pixmap(matrix=fitz.Matrix(3, 3))
        with fitz.open() as scan:
            page = scan.new_page()
            page.insert_image(page.rect, pixmap=pix)
            scanned = scan.tobytes()
    files = [Document('ele.pdf', 'electricidad', scanned), Document('arq.pdf', 'arquitectura', pdf(['PLANO: ARQ-101', 'REV: B']))]
    result = review_package(files, ['arquitectura', 'electricidad'], ocr=True)
    p = result['pages'][0]
    assert p['text_source'] == 'ocr'
    assert p['effective_sheet_code'] is None
    assert any(x['value'] == 'ELE-101' and x['evidence']['source'] == 'ocr' for x in p['sheet_codes'])
    correction = {'file': p['file'], 'file_sha256': p['file_sha256'], 'page': p['page'], 'sheet_code': 'ELE-101', 'revision': 'A'}
    reviewed = review_package(files, ['arquitectura','electricidad'], ocr=True, corrections=[correction])
    assert reviewed['registered_pages'] == 2
    assert reviewed['pages'][0]['sheet_code_source'] == 'manual'
    assert reviewed['pages'][0]['sheet_codes'][0]['evidence']['source'] == 'ocr'
    assert reviewed['status'] == 'review_required'
    with pytest.raises(ValueError, match='versión exacta'):
        review_package(files, ['arquitectura'], corrections=[dict(correction,file_sha256='stale')])


def test_manual_unknown_preserves_native_evidence_and_does_not_pass():
    files = [Document('a.pdf','arquitectura',pdf(['PLANO: A-101','REV: B']))]
    initial = review_package(files,['arquitectura'])['pages'][0]
    corrected = review_package(files,['arquitectura'],corrections=[{'file':'a.pdf','file_sha256':initial['file_sha256'],'page':1,'sheet_code':None}])
    assert corrected['registered_pages'] == 0
    assert corrected['pages'][0]['sheet_codes'][0]['value'] == 'A-101'
    assert corrected['pages'][0]['sheet_code_source'] == 'manual_unknown'
    assert corrected['findings'][0]['evidence'][0]['source'] == 'manual'


def test_ocr_budget_does_not_misrepresent_unread_pages(monkeypatch):
    import app.core.coordination as module
    monkeypatch.setattr(module,'available_language',lambda: 'eng')
    monkeypatch.setattr(module,'extract_ocr_lines',lambda page,language: [])
    result = review_package([Document('a.pdf','arquitectura',pdf(*([[]]*10)))], ['arquitectura'], ocr=True)
    assert result['ocr_attempted_pages'] == 8
    assert [p['ocr_status'] for p in result['pages']][-2:] == ['budget_exhausted','budget_exhausted']
    assert result['registered_pages'] == 0
