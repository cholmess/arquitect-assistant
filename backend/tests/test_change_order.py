import copy,io,json,zipfile
import httpx,pytest
from app.core.change_order import make_controlled_order,apply_order,export_order,parse_controlled_language
from app.core.draft_contract import preview_spec
from app.core.cad_revision import proposal_id
from test_draft_contract import SPEC
from main import app

def test_controlled_language_to_verified_delta():
    before=copy.deepcopy(SPEC)
    order=make_controlled_order(before,'B','Decision explicita de ejemplo','MOVER ELE-002 DX -0.3 DY 0.2\nRUTA ELE-003 (2,2); (2,3.8); (7.7,3.8); (7.7,2.2)')
    r=apply_order(before,order)
    assert before==SPEC
    assert r['evidence'][0]['after']['at']==[7.7,2.2]
    assert len(r['delta']['operation_changes'])==2
    assert {s['discipline'] for s in r['delta']['sheets'] if s['status']=='regenerate'}=={'electricidad'}
    with zipfile.ZipFile(io.BytesIO(export_order(before,order,r['confirmation_sha256']))) as z:
        assert 'planos/N1/electricidad.dxf' in z.namelist() and 'planos/N1/arquitectura.dxf' not in z.namelist()
        assert json.loads(z.read('change-order-review.json'))['confirmation_sha256']==r['confirmation_sha256']

def test_fail_closed_for_ambiguous_stale_or_duplicate_intent():
    with pytest.raises(ValueError,match='Línea 1'):parse_controlled_language('Mueve todos los enchufes cerca de la cocina')
    o=make_controlled_order(SPEC,'B','Fuente','MOVER ELE-002 DX 1 DY 0')
    r=apply_order(SPEC,o)
    o['actions'][0]['dx']=2
    with pytest.raises(ValueError,match='cambiada'):export_order(SPEC,o,r['confirmation_sha256'])
    o['actions'][0]['expected_operation_sha256']='bad'
    with pytest.raises(ValueError,match='obsoleta'):apply_order(SPEC,o)
    duplicate=make_controlled_order(SPEC,'B','Fuente','MOVER ELE-002 DX 1 DY 0\nROTACION ELE-002 90')
    with pytest.raises(ValueError,match='Una acción por ID'):apply_order(SPEC,duplicate)

def test_structured_agent_add_and_architecture_change():
    base=SPEC['operations'][0]
    o={'schema':'draft-change-order/v1','baseline_sha256':preview_spec(SPEC)['spec_sha256'],'revision':'B','actions':[
        {'action':'set_thickness','id':base['id'],'thickness':.25,'expected_operation_sha256':proposal_id(base),'source_ref':'Dato aprobado'},
        {'action':'add','id':'ELE-004','source_ref':'Posicion definida','operation':{'id':'ELE-004','level':'N1','discipline':'electricidad','kind':'symbol','source_ref':'Dato','symbol':'TERMINAL_EJEMPLO','at':[4,2],'rotation_deg':0}}]}
    r=apply_order(SPEC,o)
    assert all(s['status']=='regenerate' for s in r['delta']['sheets'])
    assert len(r['proposed_contract']['operations'])==len(SPEC['operations'])+1

@pytest.mark.asyncio
async def test_order_api():
    f={'baseline':('a.json',json.dumps(SPEC).encode(),'application/json')}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        p=await c.post('/api/v1/plan-compiler/order/preview',files=f,data={'commands':'ETIQUETA RES-002 "Zona nueva"','revision':'B','source_ref':'Ejemplo'})
        assert p.status_code==200,p.text
        r=p.json()
        g=await c.post('/api/v1/plan-compiler/order/export',files=f,data={'order':json.dumps(r['order']),'confirmation_sha256':r['confirmation_sha256']})
        assert g.status_code==200,g.text

def test_integral_values_roundtrip_browser_json():
    from app.core.change_order import canonical_numbers
    order=make_controlled_order(SPEC,'B','Fuente','RUTA ELE-003 (2,2); (2,3.8); (8,3.8); (8,2)')
    p=apply_order(SPEC,order)
    with zipfile.ZipFile(io.BytesIO(export_order(SPEC,canonical_numbers(p['order']),p['confirmation_sha256']))) as z:
        assert 'planos/N1/electricidad.dxf' in z.namelist()
