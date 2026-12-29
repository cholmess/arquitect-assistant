import copy,io,json,zipfile
from pathlib import Path
import ezdxf,fitz,httpx,pytest
from app.core.draft_contract import preview_spec,generate_spec
from main import app

SPEC=json.loads((Path(__file__).resolve().parents[2]/'examples'/'document_contract.json').read_text())

def test_native_entities_and_pdf_generation():
    r=preview_spec(SPEC)
    assert len(r['sheets'])==4
    with zipfile.ZipFile(io.BytesIO(generate_spec(SPEC,r['spec_sha256']))) as z:
        for s in r['sheets']:
            with fitz.open(stream=z.read(f'planos/{s["level"]}/{s["discipline"]}.pdf'),filetype='pdf') as p:
                assert 'BORRADOR DOCUMENTAL' in p[0].get_text()
            d=ezdxf.read(io.StringIO(z.read(f'planos/{s["level"]}/{s["discipline"]}.dxf').decode()))
            assert d.units==6 and all(e.has_xdata('ARQUITECT_DRAFT') for e in d.modelspace())
            assert {'LWPOLYLINE','TEXT','DIMENSION'}<={e.dxftype() for e in d.modelspace()}
            if s['discipline']=='electricidad':
                assert len(d.modelspace().query('INSERT'))==2
                assert 'SYM_TERMINAL_EJEMPLO' in d.blocks
        m=json.loads(z.read('review.json'))
        assert m['status']=='draft_contract_review_required'
        assert json.loads(z.read('design-contract.json'))==SPEC

def test_approval_hash_and_invalid_spec():
    r=preview_spec(SPEC)
    altered=copy.deepcopy(SPEC);altered['operations'][0]['end']=[12,0]
    with pytest.raises(ValueError,match='cambiado'):generate_spec(altered,r['spec_sha256'])
    dup=copy.deepcopy(SPEC);dup['operations'][1]['id']=dup['operations'][0]['id']
    with pytest.raises(ValueError):preview_spec(dup)
    bad=copy.deepcopy(SPEC);bad['operations'][0].pop('thickness')
    with pytest.raises(ValueError):preview_spec(bad)

@pytest.mark.asyncio
async def test_contract_api_preview_and_apply():
    files={'spec':('contract.json',json.dumps(SPEC).encode(),'application/json')}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        p=await c.post('/api/v1/plan-compiler/contract/preview',files=files)
        assert p.status_code==200,p.text
        g=await c.post('/api/v1/plan-compiler/contract/generate',files=files,data={'confirmed_sha256':p.json()['spec_sha256']})
        assert g.status_code==200,g.text
        assert zipfile.is_zipfile(io.BytesIO(g.content))

def test_selective_reissue_affects_architecture_dependencies_and_old_revisions():
    from app.core.draft_contract import compare_contracts,regenerate_contract
    changed=copy.deepcopy(SPEC);changed['revision']='B'
    changed['operations'][-1]['text']='Nueva etiqueta'
    r=compare_contracts(SPEC,changed)
    statuses={s['discipline']:s['status'] for s in r['sheets']}
    assert statuses['residuos']=='regenerate' and all(s=='retain_previous_sheet' for k,s in statuses.items() if k!='residuos')
    with zipfile.ZipFile(io.BytesIO(regenerate_contract(SPEC,changed,r['diff_sha256']))) as z:
        assert 'planos/N1/residuos.dxf' in z.namelist() and 'planos/N1/arquitectura.dxf' not in z.namelist()
    changed['operations'][0]['thickness']=.25
    updated=compare_contracts(SPEC,changed)
    assert all(s['status']=='regenerate' for s in updated['sheets'])
    with pytest.raises(ValueError,match='obsoleta'):regenerate_contract(SPEC,changed,r['diff_sha256'])

def test_symbol_library_changes_and_preview_png():
    from app.core.draft_contract import compare_contracts,preview_sheet
    changed=copy.deepcopy(SPEC);changed['revision']='B'
    changed['symbols']['TERMINAL_EJEMPLO'][0]['radius']=.2
    r=compare_contracts(SPEC,changed)
    assert {s['discipline'] for s in r['sheets'] if s['status']=='regenerate'}=={'electricidad'}
    p=preview_spec(SPEC)
    image=preview_sheet(SPEC,'N1','electricidad',p['spec_sha256'])
    assert image.startswith(b'\x89PNG')

def test_shared_level_frame_and_path_safety():
    r=preview_spec(SPEC)
    assert len({tuple(s['bounds_m']) for s in r['sheets']})==1
    invalid=copy.deepcopy(SPEC);invalid['levels']=['..']
    for o in invalid['operations']:o['level']='..'
    with pytest.raises(ValueError):preview_spec(invalid)
    changed=copy.deepcopy(SPEC);changed['revision']='B'
    changed['operations'][-1]['at']=[14,9]
    from app.core.draft_contract import compare_contracts
    d=compare_contracts(SPEC,changed)
    assert all(s['status']=='regenerate' for s in d['sheets'])
