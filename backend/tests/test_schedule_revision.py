import io,json,zipfile
import ezdxf
import httpx
import pytest

from app.core.schedule_revision import delta,discover,preview_schedule,apply_schedule
from main import app


def drawing(block,idtag,labeltag,rooms):
    doc=ezdxf.new('R2018')
    definition=doc.blocks.new(block)
    definition.add_attdef(idtag,(0,0));definition.add_attdef(labeltag,(0,1))
    definition.add_line((0,0),(2,0))
    for i,(rid,name) in enumerate(rooms):
        doc.modelspace().add_blockref(block,(10*i,0)).add_auto_attribs({idtag:rid,labeltag:name})
    buf=io.StringIO();doc.write(buf);return buf.getvalue().encode()


A=b'id,label\nR-01,Bodega\nR-02,Sala\nR-03,Otro\n'
B=b'id,label\nR-01,Archivo\nR-02,Sala\nR-04,Nuevo\n'
M={'block':'RECINTO','id_tag':'COD','label_tag':'NOMBRE'}


def test_delta_and_discovery_no_authorization():
    d=delta(A,B)
    assert len(d['changes'])==1 and d['added_ids']==['R-04'] and d['removed_ids']==['R-03']
    files=[('a.dxf',drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega'),('R-02','Sala')]))]
    result=discover(A,B,files)
    assert result['files'][0]['candidates']==[{**M,'matching_pairs':2}]
    assert 'proposals' not in result
    with pytest.raises(ValueError):
        preview_schedule(A,B,files,{'mappings':{}})


def test_heterogeneous_mappings_exact_source_and_aliases():
    files=[('ele.dxf',drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega'),('R-02','Sala')])),
           ('san.dxf',drawing('ROOM','KEY','TEXT',[('S1','Bodega'),('S2','Sala')]))]
    config={'mappings':{'ele.dxf':M,'san.dxf':{'block':'ROOM','id_tag':'KEY','label_tag':'TEXT','aliases':{'R-01':'S1','R-02':'S2'}}}}
    r=preview_schedule(A,B,files,config)
    assert len(r['proposals'])==2 and not r['blockers'],r
    p=next(p for p in r['proposals'] if p['file']=='san.dxf')
    assert p['canonical_id']=='R-01' and p['local_id']=='S1' and p['source']['before_row']==2
    data=apply_schedule(A,B,files,dict(config,approved_ids=[p['proposal_id']]))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        out=z.read('copies/01.dxf')
        diff=[(a,b) for a,b in zip(files[1][1].splitlines(),out.splitlines()) if a!=b]
        assert diff==[(b'Bodega',b'Archivo')]
        manifest=json.loads(z.read('review.json'))
        assert manifest['source_delta']['current_sha256']==p['source']['current_sha256']
    with pytest.raises(ValueError,match='obsoleta'):
        apply_schedule(A,B+b'R-05,Otro\n',files,dict(config,approved_ids=[p['proposal_id']]))


def test_alias_collision_and_bad_csv():
    files=[('a.dxf',drawing('RECINTO','COD','NOMBRE',[('R-02','Bodega')]))]
    r=preview_schedule(A,B,files,{'mappings':{'a.dxf':{**M,'aliases':{'R-01':'R-02'}}}})
    assert not r['proposals'] and r['blockers'][0]['reason']=='alias_collision'
    with pytest.raises(ValueError,match='duplicado'):
        delta(A,A+b'R-01,Otra\n')
    with pytest.raises(ValueError):
        delta(A,b'id,label,extra\nR-01,Bodega,x\n')


@pytest.mark.asyncio
async def test_schedule_api():
    dxf=drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega')])
    files=[('baseline',('old.csv',A,'text/csv')),('current',('new.csv',B,'text/csv')),('files',('a.dxf',dxf,'application/dxf'))]
    config={'mappings':{'a.dxf':M}}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        r=await client.post('/api/v1/cad-revision/schedule/discover',files=files)
        assert r.status_code==200,r.text
        r=await client.post('/api/v1/cad-revision/schedule/preview',files=files,data={'manifest':json.dumps(config)})
        assert r.status_code==200,r.text
        p=r.json()['proposals'][0]
        r=await client.post('/api/v1/cad-revision/schedule/apply',files=files,data={'manifest':json.dumps(dict(config,approved_ids=[p['proposal_id']]))})
        assert r.status_code==200,r.text
        assert zipfile.ZipFile(io.BytesIO(r.content)).read('copies/01.dxf')

def test_explicit_prefix_rule_reusable_and_collision_guard():
    files=[('san.dxf',drawing('RECINTO','COD','NOMBRE',[('SAN-01','Bodega'),('SAN-02','Sala')]))]
    config={'mappings':{'san.dxf':{**M,'prefix':{'from':'R-','to':'SAN-'}}}}
    r=preview_schedule(A,B,files,config)
    assert len(r['proposals'])==1 and r['proposals'][0]['local_id']=='SAN-01'
    assert r['proposals'][0]['canonical_id']=='R-01'
    # An unchanged source room already claims the transformed ID: cannot edit.
    r=preview_schedule(A+b'SAN-01,Bodega\n',B+b'SAN-01,Bodega\n',files,config)
    assert not r['proposals'] and r['blockers'][0]['reason']=='alias_collision'
