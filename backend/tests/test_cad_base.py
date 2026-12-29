import io,json,zipfile,ezdxf,httpx,pytest
from app.core.cad_base import inventory,cad_catalog,export_cad_package,read_document,fingerprints
from app.core.anchor_drafting import make_overlay
from main import app

def base_drawing(loop=False):
    d=ezdxf.new('R2000');d.units=4
    for name in ('ROOMS','LABELS','WALLS'):d.layers.new(name)
    m=d.modelspace()
    for i in range(2):
        pts=[(4000*i,0),(4000*i+3500,0),(4000*i+3500,3000),(4000*i,3000)]
        if loop:
            for a,b in zip(pts,pts[1:]+pts[:1]):m.add_line(a,b,dxfattribs={'layer':'ROOMS'})
        else:m.add_lwpolyline(pts,close=True,dxfattribs={'layer':'ROOMS'})
        m.add_text(f'R{i+1}',dxfattribs={'insert':(4000*i+1000,1000),'height':120,'layer':'LABELS'})
    m.add_line((0,0),(8000,0),dxfattribs={'layer':'WALLS'})
    d.layouts.new('SHEET').add_text('Original layout',dxfattribs={'insert':(0,0),'height':3})
    buf=io.StringIO();d.write(buf);return buf.getvalue().encode(d.output_encoding)

def config(loop=False):
    return {'level':'N1','unit':'mm','confirm_units':True,'boundary_layer':'ROOMS','boundary_mode':'line_loops' if loop else 'closed_polylines','tag_mode':'text','tag_layer':'LABELS'}

def rule(c):
    return {'schema':'anchor-rules/v1','catalog_sha256':c['catalog_sha256'],'project':'Demo','revision':'A','paper':'A3','scale':50,
            'symbols':{'X':[{'kind':'circle','center':[0,0],'radius':.1}]},'rules':[{'id_prefix':'E','kind':'symbol','discipline':'electricidad','anchor_ids':[a['anchor_id'] for a in c['anchors']],'offset_m':[0,0],'rotation_deg':0,'symbol':'X','source_ref':'Documented fixture'}]}

@pytest.mark.parametrize('loop',[False,True])
def test_native_copy_and_room_catalog(loop):
    data=base_drawing(loop)
    i=inventory(data);assert i['insunits']==4 and i['dxf_version']=='AC1015'
    c=cad_catalog('base.dxf',data,config(loop));assert len(c['anchors'])==2,c
    r=rule(c);p=make_overlay(c,r)
    with zipfile.ZipFile(io.BytesIO(export_cad_package('base.dxf',data,config(loop),r,p['confirmation_sha256']))) as z:
        m=json.loads(z.read('review.json'));assert m['outputs'][0]['added_modelspace_entities']==2
        assert z.read('original/base.dxf')==data
        d=read_document(z.read('planos/electricidad.dxf'));assert d.units==4
        assert all(fingerprints(d).get(k)==v for k,v in fingerprints(read_document(data)).items())
        assert {tuple(e.dxf.insert)[:2] for e in d.modelspace().query('INSERT')}=={(1750,1500),(5750,1500)}
        assert 'SHEET' in [l.name for l in d.layouts]

def test_units_and_identity_fail_closed():
    d=base_drawing()
    with pytest.raises(ValueError,match='contradice'):cad_catalog('base.dxf',d,{**config(),'unit':'m'})
    with pytest.raises(ValueError,match='no existe'):cad_catalog('base.dxf',d,{**config(),'boundary_layer':'wrong'})

@pytest.mark.asyncio
async def test_cad_api_proposal_export():
    blob=base_drawing();files={'file':('base.dxf',blob,'application/dxf')}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        c=await client.post('/api/v1/cad-base/catalog',files=files,data={'manifest':json.dumps(config())})
        assert c.status_code==200,c.text
        r=rule(c.json())
        p=await client.post('/api/v1/cad-base/propose',files=files,data={'manifest':json.dumps(config()),'rules':json.dumps(r)})
        assert p.status_code==200,p.text
        g=await client.post('/api/v1/cad-base/export',files=files,data={'manifest':json.dumps(config()),'rules':json.dumps(r),'confirmation_sha256':p.json()['confirmation_sha256']})
        assert g.status_code==200,g.text

def test_open_boundary_not_guessed_and_duplicate_label():
    doc=read_document(base_drawing(True));m=doc.modelspace()
    m.delete_entity(next(e for e in m.query('LINE') if e.dxf.layer=='ROOMS'))
    m.add_text('R3',dxfattribs={'insert':(5000,2000),'height':120,'layer':'LABELS'})
    out=io.StringIO();doc.write(out)
    c=cad_catalog('base.dxf',out.getvalue().encode(doc.output_encoding),config(True))
    assert not c['anchors']
    assert {x['reason'] for x in c['omitted']} & {'dangling_line','unclosed_cut'}
    assert any(x['reason']=='no_unique_room_tag' for x in c['omitted'])

def test_direct_contract_adds_route_dimension_and_symbols():
    from app.core.cad_base import cad_overlay_preview,cad_overlay_export
    original=base_drawing()
    spec={'schema':'draft-contract/v1','project':'CAD existing','revision':'A','units':'m','paper':'A3','scale':50,'levels':['N1'],'symbols':{'X':[{'kind':'circle','center':[0,0],'radius':.1}]},
          'operations':[{'id':'E1','level':'N1','discipline':'electricidad','kind':'symbol','symbol':'X','at':[1,1],'rotation_deg':0,'source_ref':'explicit'},
                        {'id':'E2','level':'N1','discipline':'electricidad','kind':'route','points':[[1,1],[2,1]],'closed':False,'source_ref':'explicit'},
                        {'id':'E3','level':'N1','discipline':'electricidad','kind':'dimension','start':[1,1],'end':[2,1],'offset':.2,'source_ref':'explicit'}]}
    p=cad_overlay_preview('base.dxf',original,'mm','N1',spec,True)
    with zipfile.ZipFile(io.BytesIO(cad_overlay_export('base.dxf',original,'mm','N1',spec,True,p['confirmation_sha256']))) as z:
        d=read_document(z.read('planos/electricidad.dxf'))
        assert len(d.modelspace().query('INSERT'))==1
        line=next(e for e in d.modelspace().query('LWPOLYLINE') if e.has_xdata('ARQUITECT_DRAFT'))
        assert list(line.get_points('xy'))==[(1000.,1000.),(2000.,1000.)]
        dim=next(e for e in d.modelspace().query('DIMENSION') if e.has_xdata('ARQUITECT_DRAFT'))
        assert abs(dim.get_measurement()-1000)<1e-6
    with pytest.raises(ValueError,match='cambiaron'):
        cad_overlay_export('base.dxf',original,'mm','N1',spec,True,'bad')
