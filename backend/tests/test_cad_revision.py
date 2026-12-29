import io
import json
import zipfile
import ezdxf
import httpx
import pytest

from app.core.cad_revision import preview, apply, parse
from main import app


def drawing(rooms):
    doc=ezdxf.new('R2018')
    block=doc.blocks.new('ROOM')
    block.add_attdef('ROOM_ID',(0,0))
    block.add_attdef('ROOM_NAME',(0,1))
    block.add_line((0,0),(2,0))
    model=doc.modelspace()
    model.add_line((0,0),(20,20))
    for i,(rid,name) in enumerate(rooms):
        ref=model.add_blockref('ROOM',(i*10,0))
        ref.add_auto_attribs({'ROOM_ID':rid,'ROOM_NAME':name})
    buf=io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode('utf-8')


CONFIG={'block':'ROOM','id_tag':'ROOM_ID','label_tag':'ROOM_NAME','changes':[{'id':'R-01','before':'Bodega','after':'Archivo'}]}


def test_individual_approval_and_byte_preservation():
    a=drawing([('R-01','Bodega'),('R-02','Bodega')])
    b=drawing([('R-01','Bodega')])
    report=preview([('a.dxf',a),('b.dxf',b)],CONFIG)
    assert len(report['proposals'])==2,report
    p=report['proposals'][0]
    z=zipfile.ZipFile(io.BytesIO(apply([('a.dxf',a),('b.dxf',b)],dict(CONFIG,approved_ids=[p['proposal_id']]))))
    out=z.read('copies/01.dxf')
    assert z.namelist()==['copies/01.dxf','review.json']
    old=a.splitlines(keepends=True); new=out.splitlines(keepends=True)
    assert len(old)==len(new)
    assert [(x,y) for x,y in zip(old,new) if x!=y]==[(b'Bodega\n',b'Archivo\n')]
    d,_,_=parse(out)
    assert d.entitydb[p['attribute_handle']].dxf.text=='Archivo'
    assert json.loads(z.read('review.json'))['outputs'][0]['source_file']=='a.dxf'


def test_ambiguity_conflicts_and_missing():
    files=[('dupe.dxf',drawing([('R-01','Bodega'),('R-01','Bodega')])),
           ('conflict.dxf',drawing([('R-01','Sala')])),
           ('missing.dxf',drawing([('R-02','Bodega')])),
           ('already.dxf',drawing([('R-01','Archivo')])),
           ('binary.dxf',b'bad\x00')]
    report=preview(files,CONFIG)
    assert not report['proposals']
    assert {b['reason'] for b in report['blockers']}=={'duplicate_id','unexpected_value','not_located','already_current','unsupported_file'}


def test_stale_approval_and_changed_request():
    a=drawing([('R-01','Bodega')])
    p=preview([('a.dxf',a)],CONFIG)['proposals'][0]
    with pytest.raises(ValueError,match='obsoleta'):
        apply([('a.dxf',drawing([('R-01','Bodega'),('R-02','Other')]))],dict(CONFIG,approved_ids=[p['proposal_id']]))
    with pytest.raises(ValueError,match='obsoleta'):
        apply([('a.dxf',a)],dict(CONFIG,changes=[{'id':'R-01','before':'Bodega','after':'Otra'}],approved_ids=[p['proposal_id']]))
    with pytest.raises(ValueError):
        preview([('a.dxf',a)],dict(CONFIG,changes=[{'id':'R-01','before':'Bodega','after':'Injected\n0'}]))


@pytest.mark.asyncio
async def test_real_api_preview_apply():
    blob=drawing([('R-01','Bodega')])
    files=[('files',('a.dxf',blob,'application/dxf'))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        r=await client.post('/api/v1/cad-revision/preview',files=files,data={'manifest':json.dumps(CONFIG)})
        assert r.status_code==200,r.text
        p=r.json()['proposals'][0]
        r=await client.post('/api/v1/cad-revision/apply',files=files,data={'manifest':json.dumps(dict(CONFIG,approved_ids=[p['proposal_id']]))})
        assert r.status_code==200,r.text
        assert zipfile.ZipFile(io.BytesIO(r.content)).read('copies/01.dxf')
