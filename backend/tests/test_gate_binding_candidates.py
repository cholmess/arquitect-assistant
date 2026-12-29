import io
import json
from pathlib import Path
import fitz
import ezdxf
import httpx
import pytest
from app.core.gate_binding_candidates import discover
from app.core.issue_gate import verify
from main import app
from tests.test_issue_gate import CFG, pdf, dxf, reg, BIND

FIXTURE = Path(__file__).resolve().parents[2] / 'frontend/public/examples/retail-mep-pilot'


def merge_pdfs(*blobs):
    main = fitz.open()
    for blob in blobs:
        with fitz.open(stream=blob, filetype='pdf') as doc:
            main.insert_pdf(doc)
    return main.tobytes()


def test_two_sheet_template_unique_exact_pairs_without_gate_approval():
    files = [(n, (FIXTURE / n).read_bytes()) for n in ('local-017-planos.pdf', 'local-017-planos.dxf')]
    result = discover((FIXTURE / 'sheet-register.csv').read_bytes(), files,
                      json.loads((FIXTURE / 'gate-config.json').read_text()))
    assert result['coverage'] == {'pdf': True, 'dxf': True}
    assert result['unique_pairs'] == 2 and not result['gate_verification_performed']
    assert result['human_confirmation_required']
    assert [(r['expected']['sheet_id'], r['candidate']['pdf']['page'], r['candidate']['dxf']['layout'])
            for r in result['rows']] == [('SAN-101', 1, 'PLANTA'), ('SAN-601', 2, 'DETALLE')]
    assert not any(r['warnings'] for r in result['rows'])


def test_duplicate_code_and_case_mismatch_do_not_suggest():
    r = discover(reg(), [('a.pdf', merge_pdfs(pdf(), pdf())), ('a.dxf', dxf())], CFG)
    assert r['coverage']['pdf'] and r['rows'][0]['counts']['pdf'] == 2
    assert not r['unique_pairs'] and r['rows'][0]['reason'] == 'duplicate_literal_code'
    r = discover(reg(), [('a.pdf', pdf(code='a101')), ('a.dxf', dxf())], CFG)
    assert r['unregistered_observations'] == 1 and not r['unique_pairs']
    assert r['rows'][0]['reason'] == 'missing_literal_code'


def test_unobserved_pdf_code_blocks_global_uniqueness_and_unsupported_dxf_blocks_pair():
    with fitz.open(stream=pdf(), filetype='pdf') as doc:
        doc[0].draw_rect(fitz.Rect(270, 244, 397, 269), color=(1, 1, 1), fill=(1, 1, 1), overlay=True)
        hidden = doc.tobytes()
    r = discover(reg(), [('a.pdf', merge_pdfs(pdf(), hidden)), ('a.dxf', dxf())], CFG)
    assert r['rows'][0]['counts']['pdf'] == 1 and not r['coverage']['pdf']
    assert r['rows'][0]['reason'] == 'incomplete_global_scan' and r['unique_pairs'] == 0
    r = discover(reg(), [('a.pdf', pdf()), ('a.dxf', dxf()), ('unreadable.dxf', b'invalid-dxf')], CFG)
    assert not r['coverage']['dxf'] and not r['unique_pairs']


def test_hidden_and_duplicate_dxf_titles_block_candidate():
    with io.StringIO(dxf().decode()) as f:
        doc = ezdxf.read(f)
    doc.layers.new('HIDDEN').off()
    doc.layouts.get('SHEET').query('INSERT')[0].dxf.layer = 'HIDDEN'
    out = io.StringIO();doc.write(out)
    hidden = out.getvalue().encode(doc.output_encoding)
    for source in (hidden, dxf(duplicate=True)):
        r = discover(reg(), [('a.pdf', pdf()), ('a.dxf', source)], CFG)
        assert not r['coverage']['dxf'] and not r['unique_pairs']


def test_stale_revision_and_expected_digest_warn_but_still_require_gate():
    sources = [('a.pdf', pdf(rev='A')), ('a.dxf', dxf(rev='A'))]
    register = reg(sha_pdf='a'*64)
    r = discover(register, sources, CFG)
    row = r['rows'][0]
    assert r['unique_pairs'] == 1 and row['candidate']['pdf']['revision'] == 'A'
    assert {w['reason'] for w in row['warnings']} == {'revision_mismatch', 'file_hash_mismatch'}
    assert verify(register, BIND, sources, CFG)['status'] == 'document_metadata_review_required'


def test_scan_cap_and_ambiguous_filename_fail_closed():
    doc = fitz.open()
    for _ in range(81):
        doc.new_page()
    with pytest.raises(ValueError, match='limitado a 80'):
        discover(reg(), [('a.pdf', doc.tobytes())], CFG)
    with pytest.raises(ValueError, match='fuera de límites'):
        discover(reg(), [('a.pdf', pdf()), ('A.PDF', pdf())], CFG)


@pytest.mark.asyncio
async def test_actual_worker_api():
    files = [('register', ('register.csv', reg())), ('files', ('a.pdf', pdf())), ('files', ('a.dxf', dxf()))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as c:
        r = await c.post('/api/v1/issue-gate/binding-candidates', files=files, data={'config': json.dumps(CFG)})
        assert r.status_code == 200, r.text
        assert r.json()['unique_pairs'] == 1 and r.json()['rows'][0]['candidate']['pdf']['page'] == 1
