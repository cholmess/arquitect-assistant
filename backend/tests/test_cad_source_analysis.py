import io,json,zipfile,ezdxf,pytest,httpx
from app.core.cad_source_analysis import preview
from app.core.cad_annotations import annotations,annotation_proposal,annotation_export
from app.core.cad_scale import lines,calibrate
from app.core.cad_base import read_document,parse_document
from app.core.cad_normalization import proposal
from app.core.cad_revision import sha
from main import app
from test_cad_annotations import rules

def fixture(hostile=False,broken_graphic=False):
    d=ezdxf.new('R2018');d.units=4;d.header['$INSBASE']=(10,20,0);d.layers.new('LABELS')
    a=d.modelspace().add_text('Source anchor',dxfattribs={'insert':(100,50),'height':2,'layer':'LABELS','extrusion':(0,0,-1)})
    h1=d.modelspace().add_line((0,0),(100,0)).dxf.handle
    h2=d.modelspace().add_line((0,0),(0,50)).dxf.handle
    buffer=d.objects.new_entity('IDBUFFER',dxfattribs={'owner':'0'})
    if hostile:
        d.appids.new('TEST');a.set_xdata('TEST',[(1005,buffer.dxf.handle)])
    if broken_graphic:
        a.dxf.linetype='MISSING_LINETYPE'
    f=io.StringIO();d.write(f);blob=f.getvalue().encode(d.output_encoding)
    req={'schema':'cad-scale/v1','source_sha256':sha(blob),'references':[{'handle':h1,'length_m':2.54,'source_ref':'Independent A'},{'handle':h2,'length_m':1.27,'source_ref':'Independent B'}]}
    return blob,req

CFG={'level':'N1','unit':'mm','tag_layer':'LABELS','confirm_units':True}
def cert(p):
    return {'source_sha256':p['source_sha256'],'confirmation_sha256':p['confirmation_sha256'],'confirm_analysis_only':True}

def test_explicit_original_source_calibration_and_annotation():
    b,req=fixture()
    p=preview('original.dxf',b);assert len(p['metadata_warnings'])==1
    with pytest.raises(ValueError,match='reparación'):annotations('original.dxf',b,CFG)
    with pytest.raises(ValueError,match='explícitamente'):annotations('original.dxf',b,{**CFG,'source_analysis':{**cert(p),'confirm_analysis_only':False}})
    with pytest.raises(ValueError,match='obsoleta'):annotations('original.dxf',b,{**CFG,'source_analysis':{**cert(p),'confirmation_sha256':'stale'}})
    with pytest.raises(ValueError,match='obsoleta'):annotations('renamed.dxf',b,{**CFG,'source_analysis':cert(p)})
    assert len(lines('original.dxf',b,'0',cert(p))['lines'])==2
    req['source_analysis']=cert(p);scale=calibrate('original.dxf',b,req)
    cfg={**CFG,'unit':'calibrated','source_analysis':cert(p),'calibration':{'request':req,'confirmation_sha256':scale['confirmation_sha256']}}
    c=annotations('original.dxf',b,cfg);assert c['anchors'][0]['at_m']==pytest.approx([-2.54,1.27])
    r=rules(c);r['rule']['offset_m']=[.254,0]
    q=annotation_proposal('original.dxf',b,cfg,r)
    assert q['source_analysis']==p
    with pytest.raises(ValueError,match='explícitamente'):annotation_export('original.dxf',b+b'\n',cfg,r,q['confirmation_sha256'])
    with pytest.raises(ValueError,match='cambió'):annotation_export('original.dxf',b,cfg,r,'stale')
    with zipfile.ZipFile(io.BytesIO(annotation_export('original.dxf',b,cfg,r,q['confirmation_sha256']))) as z:
        assert z.read('original/base.dxf')==b
        assert not any(n.startswith('normalizado/') for n in z.namelist())
        assert z.namelist()==['original/base.dxf','overlays/electricidad.dxf','overlay-contract.json','overlay-review.json']
        d=read_document(z.read('overlays/electricidad.dxf'));assert d.units==4
        assert tuple(d.header['$INSBASE'])==(10,20,0)
        assert tuple(d.modelspace().query('INSERT')[0].dxf.insert)[:2]==pytest.approx((-90,50))
        assert json.loads(z.read('overlay-review.json'))['proposal']['source_analysis']==p

def test_reference_dependency_abstention():
    b,_=fixture(hostile=True)
    with pytest.raises(ValueError,match='fuera de índice'):preview('original.dxf',b)
    with pytest.raises(ValueError,match='todavía referenciado'):proposal(b)

def test_unsupported_audit_fix_refused():
    b,_=fixture(broken_graphic=True)
    fixes=parse_document(b).audit().fixes
    assert any(int(f.code)!=202 or 'TEXT' in f.message for f in fixes),fixes
    with pytest.raises(ValueError):preview('original.dxf',b)

@pytest.mark.asyncio
async def test_original_analysis_api_isolated_and_strict_unchanged():
    b,req=fixture();f={'file':('original.dxf',b)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        p=await c.post('/api/v1/cad-base/analysis/preview',files=f);assert p.status_code==200,p.text
        certificate=cert(p.json())
        bad=await c.post('/api/v1/cad-base/inventory',files=f);assert bad.status_code==422
        a=await c.post('/api/v1/cad-base/calibration/lines',files=f,data={'layer':'0','source_analysis':json.dumps(certificate)});assert a.status_code==200,a.text
        req['source_analysis']=certificate
        scale=await c.post('/api/v1/cad-base/calibration/preview',files=f,data={'request':json.dumps(req)});assert scale.status_code==200,scale.text
        cfg={**CFG,'source_analysis':certificate,'unit':'calibrated','calibration':{'request':req,'confirmation_sha256':scale.json()['confirmation_sha256']}}
        a=await c.post('/api/v1/cad-base/annotation/catalog',files=f,data={'manifest':json.dumps(cfg)});assert a.status_code==200,a.text
        r=rules(a.json())
        q=await c.post('/api/v1/cad-base/annotation/propose',files=f,data={'manifest':json.dumps(cfg),'rules':json.dumps(r)});assert q.status_code==200,q.text
        e=await c.post('/api/v1/cad-base/annotation/export',files=f,data={'manifest':json.dumps(cfg),'rules':json.dumps(r),'confirmation_sha256':q.json()['confirmation_sha256']});assert e.status_code==200,e.text
        with zipfile.ZipFile(io.BytesIO(e.content)) as z:assert z.read('original/base.dxf')==b
