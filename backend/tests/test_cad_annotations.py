import io,json,zipfile,ezdxf,httpx,pytest
from app.core.cad_annotations import annotations,annotation_proposal,annotation_export,standalone,standalone_export
from app.core.cad_base import read_document
from main import app

def drawing():
    d=ezdxf.new('R2018');d.units=4;d.header['$INSBASE']=(10,20,0);d.layers.new('LABELS')
    for x in (1000,2000):d.modelspace().add_text('Office',dxfattribs={'insert':(x,3000),'height':10,'layer':'LABELS'})
    d.modelspace().add_line((500,400),(800,400),dxfattribs={'layer':'0'})
    f=io.StringIO();d.write(f);return f.getvalue().encode(d.output_encoding)

CFG={'level':'N1','unit':'mm','tag_layer':'LABELS','confirm_units':True}
def rules(c):
    return {'schema':'cad-text-rule/v1','catalog_sha256':c['catalog_sha256'],'project':'Demo','revision':'A','paper':'A3','scale':50,
            'symbols':{'MARK':[{'kind':'circle','center':[0,0],'radius':.1}]},
            'rule':{'discipline':'electricidad','symbol':'MARK','rotation_deg':0,'offset_m':[.1,-.1],'source_ref':'Explicit fixture','anchor_ids':[a['anchor_id'] for a in c['anchors']]}}

def test_duplicate_text_anchors_and_standalone_native_units():
    b=drawing();c=annotations('base.dxf',b,CFG);assert len(c['anchors'])==2 and len({a['handle'] for a in c['anchors']})==2
    r=rules(c);p=annotation_proposal('base.dxf',b,CFG,r)
    assert p['proposed']==2 and p['status']=='unbounded_annotation_overlay_review_required'
    with zipfile.ZipFile(io.BytesIO(annotation_export('base.dxf',b,CFG,r,p['confirmation_sha256']))) as z:
        assert z.read('original/base.dxf')==b
        d=read_document(z.read('overlays/electricidad.dxf'))
        assert d.units==4 and tuple(d.header['$INSBASE'])==(10,20,0)
        assert {tuple(e.dxf.insert)[:2] for e in d.modelspace().query('INSERT')}=={(1100,2900),(2100,2900)}
        assert len(d.modelspace())==2 and not len(d.modelspace().query('LINE'))
    with pytest.raises(ValueError,match='obsoleto'):annotation_proposal('base.dxf',b+b'\n',CFG,r)
    with pytest.raises(ValueError,match='contradice'):annotations('base.dxf',b,{**CFG,'unit':'m'})

def test_standalone_contract_does_not_rewrite_source():
    b=drawing();spec={'schema':'draft-contract/v1','project':'Demo','revision':'A','units':'m','paper':'A3','scale':50,'levels':['N1'],'symbols':{},
          'operations':[{'id':'E1','level':'N1','discipline':'electricidad','kind':'route','points':[[1,2],[2,2]],'closed':False,'source_ref':'Explicit route'}]}
    p=standalone('base.dxf',b,'mm','N1',spec,True)
    with zipfile.ZipFile(io.BytesIO(standalone_export('base.dxf',b,'mm','N1',spec,True,p['confirmation_sha256']))) as z:
        assert z.read('original/base.dxf')==b
        d=read_document(z.read('overlays/electricidad.dxf'))
        assert len(d.modelspace())==1

@pytest.mark.asyncio
async def test_annotation_api():
    b=drawing();f={'file':('base.dxf',b)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        g=await c.post('/api/v1/cad-base/annotation/catalog',files=f,data={'manifest':json.dumps(CFG)})
        assert g.status_code==200,g.text
        q=rules(g.json());p=await c.post('/api/v1/cad-base/annotation/propose',files=f,data={'manifest':json.dumps(CFG),'rules':json.dumps(q)})
        assert p.status_code==200,p.text
        e=await c.post('/api/v1/cad-base/annotation/export',files=f,data={'manifest':json.dumps(CFG),'rules':json.dumps(q),'confirmation_sha256':p.json()['confirmation_sha256']})
        assert e.status_code==200,e.text
