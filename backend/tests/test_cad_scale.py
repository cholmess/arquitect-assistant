import io,json,zipfile,ezdxf,pytest,httpx
from app.core.cad_scale import lines,calibrate
from app.core.cad_annotations import annotations,annotation_proposal,annotation_export
from app.core.cad_base import read_document
from app.core.cad_revision import sha
from main import app
from test_cad_annotations import rules

def example():
    d=ezdxf.new('R2018');d.units=4;d.layers.new('REF');d.layers.new('LABELS')
    h1=d.modelspace().add_line((0,0),(100,0),dxfattribs={'layer':'REF'}).dxf.handle
    h2=d.modelspace().add_line((0,0),(0,50),dxfattribs={'layer':'REF'}).dxf.handle
    h3=d.modelspace().add_line((0,5),(100,5),dxfattribs={'layer':'REF'}).dxf.handle
    d.modelspace().add_text('Device anchor',dxfattribs={'insert':(100,50),'height':2,'layer':'LABELS'})
    buf=io.StringIO();d.write(buf);b=buf.getvalue().encode(d.output_encoding)
    r={'schema':'cad-scale/v1','source_sha256':sha(b),'references':[{'handle':h1,'length_m':2.54,'source_ref':'Measured wall A'},{'handle':h2,'length_m':1.27,'source_ref':'Independent measured wall B'}]}
    return b,r,h3

def test_two_reference_calibration_and_native_raw_coords():
    b,r,_=example();inventory=lines('base.dxf',b,'REF');assert inventory['total_lines']==3
    p=calibrate('base.dxf',b,r)
    assert p['header_disagrees'] and p['m_per_raw_unit']==pytest.approx(.0254) and p['factor_to_header_ratio']==pytest.approx(25.4)
    cfg={'level':'N1','unit':'calibrated','tag_layer':'LABELS','confirm_units':True,'calibration':{'request':r,'confirmation_sha256':p['confirmation_sha256']}}
    c=annotations('base.dxf',b,cfg);assert c['anchors'][0]['at_m']==pytest.approx([2.54,1.27])
    req=rules(c);req['rule']['offset_m']=[.254,0];req['symbols']['MARK'][0]['radius']=.254
    q=annotation_proposal('base.dxf',b,cfg,req)
    with zipfile.ZipFile(io.BytesIO(annotation_export('base.dxf',b,cfg,req,q['confirmation_sha256']))) as a:
        assert a.read('original/base.dxf')==b
        d=read_document(a.read('overlays/electricidad.dxf'));assert d.units==4
        ent=d.modelspace().query('INSERT')[0];assert tuple(ent.dxf.insert)[:2]==pytest.approx((110,50))
        assert d.blocks[ent.dxf.name].query('CIRCLE')[0].dxf.radius==pytest.approx(10)

def test_disagreement_parallel_stale_fail_closed():
    b,r,h3=example()
    bad={**r,'references':[r['references'][0],{**r['references'][1],'length_m':1.5}]}
    with pytest.raises(ValueError,match='discordantes'):calibrate('base.dxf',b,bad)
    bad={**r,'references':[r['references'][0],{'handle':h3,'length_m':2.54,'source_ref':'parallel'}]}
    with pytest.raises(ValueError,match='paralelas'):calibrate('base.dxf',b,bad)
    with pytest.raises(ValueError,match='coincide'):calibrate('base.dxf',b+b'\n',r)

@pytest.mark.asyncio
async def test_calibration_api():
    b,r,_=example();f={'file':('base.dxf',b)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        a=await c.post('/api/v1/cad-base/calibration/lines',files=f,data={'layer':'REF'});assert a.status_code==200,a.text
        p=await c.post('/api/v1/cad-base/calibration/preview',files=f,data={'request':json.dumps(r)});assert p.status_code==200,p.text
        cfg={'level':'N1','unit':'calibrated','tag_layer':'LABELS','confirm_units':True,'calibration':{'request':r,'confirmation_sha256':p.json()['confirmation_sha256']}}
        a=await c.post('/api/v1/cad-base/annotation/catalog',files=f,data={'manifest':json.dumps(cfg)});assert a.status_code==200,a.text
        assert a.json()['anchors'][0]['at_m']==pytest.approx([2.54,1.27])
