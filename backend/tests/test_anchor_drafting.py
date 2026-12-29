import io,json,zipfile,copy
import ifcopenshell,ifcopenshell.api,numpy as np,ezdxf,httpx,pytest
from app.core.anchor_drafting import catalog,make_overlay
from app.core.plan_compiler import compile_plans
from app.core.cad_revision import sha
from main import app
from test_plan_compiler import box_ifc

def room_source():
    f=ifcopenshell.file.from_string(box_ifc(width=5,length=8).decode())
    ctx=f.by_type('IfcGeometricRepresentationSubContext')[0]
    for i in range(2):
        room=ifcopenshell.api.run('root.create_entity',f,ifc_class='IfcSpace',name=f'R{i+1}')
        room.LongName='Room '+str(i+1)
        rep=ifcopenshell.api.run('geometry.add_wall_representation',f,context=ctx,length=4,height=3,thickness=4)
        ifcopenshell.api.run('geometry.assign_representation',f,product=room,representation=rep)
        matrix=np.eye(4);matrix[0,3]=4*i
        ifcopenshell.api.run('geometry.edit_object_placement',f,product=room,matrix=matrix,is_si=True)
    return f.to_string().encode()

LEVELS={'levels':[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':3}]}
def ruleset(c):
    return {'schema':'anchor-rules/v1','catalog_sha256':c['catalog_sha256'],'project':'Demo','revision':'A','scale':50,'paper':'A3',
            'symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},'rules':[
                {'id_prefix':'E','kind':'symbol','discipline':'electricidad','anchor_ids':[a['anchor_id'] for a in c['anchors']],
                'offset_m':[0,0],'rotation_deg':0,'symbol':'DEV','source_ref':'Explicit schedule'}]}

def test_catalog_rule_binding_and_output():
    blob=room_source();c=catalog('arq.ifc',blob,LEVELS)
    assert len(c['anchors'])==2 and c['source_sha256']==sha(blob)
    assert c['catalog_sha256']==catalog('arq.ifc',blob,LEVELS)['catalog_sha256']
    p=make_overlay(c,ruleset(c));assert p['proposed']==2 and p['requested']==2 and not p['blocked']
    spec=p['overlay_contract']
    assert spec['source_bindings']=={'arq.ifc':sha(blob)}
    cfg={**LEVELS,'scale':50,'paper':'A3','disciplines':{'arq.ifc':'arquitectura'},'confirm_common_coordinates':True}
    with zipfile.ZipFile(io.BytesIO(compile_plans([('arq.ifc',blob)],cfg,spec,p['overlay_spec_sha256']))) as z:
        d=ezdxf.read(io.StringIO(z.read('planos/electricidad.dxf').decode()))
        assert len(d.modelspace().query('INSERT'))==2
        assert {tuple(e.dxf.insert)[:2] for e in d.modelspace().query('INSERT')}=={tuple(a['position_m']) for a in c['anchors']}
    with pytest.raises(ValueError,match='versión IFC distinta'):
        compile_plans([('arq.ifc',blob+b'\n')],cfg,spec,p['overlay_spec_sha256'])

def test_outside_and_stale_rule_fail():
    c=catalog('arq.ifc',room_source(),LEVELS)
    r=ruleset(c);r['rules'][0]['offset_m']=[100,0]
    with pytest.raises(ValueError,match='Ninguna colocación'):make_overlay(c,r)
    r=ruleset(c);r['catalog_sha256']='bad'
    with pytest.raises(ValueError,match='obsoleto'):make_overlay(c,r)

@pytest.mark.asyncio
async def test_anchor_api_preview_and_export():
    blob=room_source();f={'model':('arq.ifc',blob,'application/octet-stream')}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        c=await client.post('/api/v1/plan-compiler/anchors/catalog',files=f,data={'manifest':json.dumps(LEVELS)})
        assert c.status_code==200,c.text
        r=ruleset(c.json())
        p=await client.post('/api/v1/plan-compiler/anchors/propose',files=f,data={'manifest':json.dumps(LEVELS),'rules':json.dumps(r)})
        assert p.status_code==200,p.text
        g=await client.post('/api/v1/plan-compiler/anchors/export',files=f,data={'manifest':json.dumps(LEVELS),'rules':json.dumps(r),'confirmation_sha256':p.json()['confirmation_sha256'],'build':'true'})
        assert g.status_code==200,g.text
        with zipfile.ZipFile(io.BytesIO(g.content)) as z:assert json.loads(z.read('anchor-review.json'))['proposed']==2

def test_label_template_uses_explicit_metadata():
    c=catalog('arq.ifc',room_source(),LEVELS)
    r=ruleset(c);r['rules']=[{'id_prefix':'L','kind':'label','discipline':'arquitectura','anchor_ids':[a['anchor_id'] for a in c['anchors']],
                             'offset_m':[0,0],'source_ref':'Labels explicit','template':'{name}: {label}'}]
    p=make_overlay(c,r)
    assert {o['text'] for o in p['overlay_contract']['operations']}=={'R1: Room 1','R2: Room 2'}
    r['rules'][0]['template']='{unknown}'
    with pytest.raises(ValueError,match='variables'):make_overlay(c,r)

def test_schedule_templates_batch_and_block_unmatched_rows():
    from app.core.anchor_drafting import schedule_to_rules
    c=catalog('arq.ifc',room_source(),LEVELS)
    rows=b'level,room,discipline,symbol,template,quantity,source_ref\nN1,R1,electricidad,DEV,TWO,2,Approved schedule\nN1,R2,electricidad,DEV,TWO,2,Approved schedule\nN1,UNKNOWN,electricidad,DEV,TWO,2,Approved schedule\n'
    t={'project':'Demo','revision':'A','scale':50,'paper':'A3','symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},
       'templates':{'TWO':[{'offset_m':[-.5,0],'rotation_deg':0},{'offset_m':[.5,0],'rotation_deg':0}]}}
    p=schedule_to_rules(c,rows,t)
    assert p['requested_placements']==6 and p['proposed']==4 and p['rules_count']==2
    assert p['schedule_blockers'][0]['reason']=='room_not_unique_or_missing'
    assert len(p['resolved_rows'])==2 and all(x['quantity']==2 for x in p['resolved_rows'])

@pytest.mark.asyncio
async def test_schedule_api_bound_export():
    blob=room_source()
    rows=b'level,room,discipline,symbol,template,quantity,source_ref\nN1,R1,electricidad,DEV,TWO,2,Approved list\n'
    t={'project':'Demo','revision':'A','scale':50,'paper':'A3','symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},
       'templates':{'TWO':[{'offset_m':[-.5,0],'rotation_deg':0},{'offset_m':[.5,0],'rotation_deg':0}]}}
    files={'model':('arq.ifc',blob,'application/octet-stream'),'schedule':('q.csv',rows,'text/csv'),'templates':('t.json',json.dumps(t).encode(),'application/json')}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        r=await client.post('/api/v1/plan-compiler/anchors/schedule/propose',files=files,data={'manifest':json.dumps(LEVELS)})
        assert r.status_code==200,r.text
        p=r.json()
        assert p['proposed']==2
        g=await client.post('/api/v1/plan-compiler/anchors/schedule/export',files=files,data={'manifest':json.dumps(LEVELS),'confirmation_sha256':p['confirmation_sha256']})
        assert g.status_code==200,g.text
        with zipfile.ZipFile(io.BytesIO(g.content)) as z:
            assert z.read('source-schedule.csv')==rows
            assert json.loads(z.read('schedule-review.json'))['proposed']==2
