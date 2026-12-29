import io,json,zipfile
import ifcopenshell,ifcopenshell.api,numpy as np,pytest,httpx
from test_anchor_drafting import room_source,ruleset,LEVELS
from test_cad_base import base_drawing,config,rule
from app.core.anchor_drafting import catalog,make_overlay
from app.core.anchor_revision import baseline_recipe,reconcile,reissue
from app.core.cad_base import cad_catalog,read_document
from app.core.cad_revision import sha
from main import app

def recipe(blob,name='arq.ifc'):
    c=catalog(name,blob,LEVELS)
    return baseline_recipe(c,LEVELS,make_overlay(c,ruleset(c)))

def translated(blob,dx):
    f=ifcopenshell.file.from_string(blob.decode());room=f.by_type('IfcSpace')[0]
    m=np.eye(4);m[0,3]=dx
    ifcopenshell.api.run('geometry.edit_object_placement',f,product=room,matrix=m,is_si=True)
    return f.to_string().encode()

def test_same_geometry_different_hash_does_not_reissue():
    blob=room_source();r=recipe(blob);new=blob+b'\n'
    p=reconcile('arq.ifc',blob,'new.ifc',new,r,LEVELS,'B')
    assert p['can_export'] and p['baseline_sha256']!=p['current_sha256']
    assert all(d['status']=='keep_prior' for d in p['sheet_delta']),p['sheet_delta']
    with zipfile.ZipFile(io.BytesIO(reissue('arq.ifc',blob,'new.ifc',new,r,LEVELS,'B',p['confirmation_sha256']))) as z:
        assert not any(n.endswith('.dxf') for n in z.namelist())
        assert json.loads(z.read('reissue-recipe.json'))['source_sha256']==sha(new)

def test_move_room_stable_operations_and_binding():
    blob=room_source();r=recipe(blob);new=translated(blob,.3)
    p=reconcile('arq.ifc',blob,'rev-b.ifc',new,r,LEVELS,'B')
    assert p['can_export'] and sum(c['status']=='changed' for c in p['changes'])==1
    before=make_overlay(catalog('arq.ifc',blob,LEVELS),r['rules'])
    after=p['current_proposal']
    assert {x['id'] for x in before['overlay_contract']['operations']}=={x['id'] for x in after['overlay_contract']['operations']}
    assert after['overlay_contract']['source_bindings']=={'rev-b.ifc':sha(new)}
    assert any(s['status']=='regenerate' and s['discipline']=='electricidad' for s in p['sheet_delta'])
    with pytest.raises(ValueError,match='cambió'):
        reissue('arq.ifc',blob,'rev-b.ifc',new,r,LEVELS,'B','stale')
    with zipfile.ZipFile(io.BytesIO(reissue('arq.ifc',blob,'rev-b.ifc',new,r,LEVELS,'B',p['confirmation_sha256']))) as z:
        assert 'planos/electricidad.dxf' in z.namelist()

def test_missing_room_is_not_silently_removed():
    blob=room_source();r=recipe(blob)
    f=ifcopenshell.file.from_string(blob.decode());room=f.by_type('IfcSpace')[0]
    # Original room identity no longer exists (simulates republished GUID).
    room.GlobalId=ifcopenshell.guid.new()
    new=f.to_string().encode()
    p=reconcile('arq.ifc',blob,'rev.ifc',new,r,LEVELS,'B')
    assert not p['can_export'] and len(p['unresolved_selections'])==1
    assert {'missing_or_unresolved','new_unselected'}<={c['status'] for c in p['changes']}
    with pytest.raises(ValueError,match='no resueltas'):
        reissue('arq.ifc',blob,'rev.ifc',new,r,LEVELS,'B',p['confirmation_sha256'])

def test_cad_identity_is_room_id_not_handle():
    old=base_drawing();c=cad_catalog('base.dxf',old,config());p=make_overlay(c,rule(c));r=baseline_recipe(c,config(),p)
    doc=read_document(old);m=doc.modelspace();e=next(x for x in m if x.dxftype()=='LWPOLYLINE')
    pts=list(e.get_points('xy'));old_handle=e.dxf.handle;m.delete_entity(e)
    new_e=m.add_lwpolyline([(x+100,y) for x,y in pts],close=True,dxfattribs={'layer':'ROOMS'})
    assert new_e.dxf.handle!=old_handle
    buf=io.StringIO();doc.write(buf);new=buf.getvalue().encode(doc.output_encoding)
    p=reconcile('base.dxf',old,'new.dxf',new,r,config(),'B')
    assert p['can_export'] and len(p['unresolved_selections'])==0
    assert sum(c['status']=='changed' for c in p['changes'])==1
    with zipfile.ZipFile(io.BytesIO(reissue('base.dxf',old,'new.dxf',new,r,config(),'B',p['confirmation_sha256']))) as z:
        assert z.read('original/base.dxf')==new

@pytest.mark.asyncio
async def test_recipe_from_actual_export_and_reissue_api():
    blob=room_source();c=catalog('arq.ifc',blob,LEVELS);rules=ruleset(c);p=make_overlay(c,rules)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        first=await client.post('/api/v1/plan-compiler/anchors/export',files={'model':('arq.ifc',blob)},data={'manifest':json.dumps(LEVELS),'rules':json.dumps(rules),'confirmation_sha256':p['confirmation_sha256'],'build':'true'})
        assert first.status_code==200,first.text
        with zipfile.ZipFile(io.BytesIO(first.content)) as z:r=z.read('reissue-recipe.json')
        files={'baseline':('arq.ifc',blob),'current':('new.ifc',blob+b'\n'),'recipe':('recipe.json',r)}
        data={'config':json.dumps(LEVELS),'revision':'B'}
        preview=await client.post('/api/v1/anchor-revision/preview',files=files,data=data)
        assert preview.status_code==200,preview.text
        export=await client.post('/api/v1/anchor-revision/export',files=files,data={**data,'confirmation_sha256':preview.json()['confirmation_sha256']})
        assert export.status_code==200,export.text
