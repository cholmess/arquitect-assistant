import io,json,zipfile
import ifcopenshell
import ifcopenshell.guid
import httpx
import pytest
from app.core.ifc_source import prepare_ifc,inspect_spaces
from app.core.cad_revision import sha
from app.core.schedule_revision import preview_schedule,apply_schedule
from test_schedule_revision import drawing,M
from main import app

G=[ifcopenshell.guid.compress(f'{i:032x}') for i in range(1,15)]

def model(rows):
    f=ifcopenshell.file(schema='IFC4')
    for guid,name,label in rows:
        f.create_entity('IfcSpace',GlobalId=guid,Name=name,LongName=label)
    return f.to_string().encode()

A=model([(G[0],'R-01','Bodega'),(G[1],'R-02','Sala'),(G[2],'R-03','Otro')])
B=model([(G[0],'R-01','Archivo'),(G[1],'R-02','Sala'),(G[3],'R-04','Nuevo')])

def test_ifc_source_and_hash_bound_edits():
    a,b,ctx=prepare_ifc(A,B)
    assert ctx['baseline_spaces']==3 and ctx['identities']['R-01']['guid']==G[0]
    files=[('ele.dxf',drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega')])),
           ('san.dxf',drawing('ROOM','KEY','TEXT',[('S1','Bodega')]))]
    config={'confirm_ifc_metadata':True,'mappings':{'ele.dxf':M,'san.dxf':{'block':'ROOM','id_tag':'KEY','label_tag':'TEXT','aliases':{'R-01':'S1'}}}}
    r=preview_schedule(a,b,files,config,ctx)
    assert len(r['proposals'])==2 and r['source_delta']['added_ids']==['R-04']
    for p in r['proposals']:
        assert p['source']['baseline_sha256']==sha(A)
        assert p['source']['ifc_identity']['guid']==G[0]
    approvals=[p['proposal_id'] for p in r['proposals']]
    z=zipfile.ZipFile(io.BytesIO(apply_schedule(a,b,files,{**config,'approved_ids':approvals},ctx)))
    for i,(_,blob) in enumerate(files,1):
        assert [(a,b) for a,b in zip(blob.splitlines(),z.read(f'copies/{i:02}.dxf').splitlines()) if a!=b]==[(b'Bodega',b'Archivo')]
    assert json.loads(z.read('review.json'))['source_delta']['current_sha256']==sha(B)
    with pytest.raises(ValueError,match='Confirma'):
        preview_schedule(a,b,files,dict(config,confirm_ifc_metadata=False),ctx)
    with pytest.raises(ValueError,match='obsoleta'):
        apply_schedule(a,b,files,{**config,'approved_ids':approvals},{**ctx,'current_sha256':'different'})

def test_reused_name_changed_id_duplicates_excluded():
    baseline=model([(G[0],'R1','A'),(G[1],'R2','B'),(G[2],'R3','C'),(G[3],'R4','D'),(G[4],'R5','E')])
    current=model([(G[0],'R1','X'),(G[6],'R2','Y'),(G[2],'NEW3','Z'),(G[3],'R4','Q'),(G[7],'R4','U'),(G[4],'R5',None)])
    a,b,ctx=prepare_ifc(baseline,current)
    assert a==b'id,label\nR1,A\n' and b==b'id,label\nR1,X\n'
    assert {'identity_not_stable','duplicate_room_name','invalid_metadata'}<={v['reason'] for v in ctx['excluded']}
    with pytest.raises(ValueError):
        inspect_spaces(b'bad')

@pytest.mark.asyncio
async def test_ifc_upload_workflow():
    f=[('baseline',('a.ifc',A,'application/octet-stream')),('current',('b.ifc',B,'application/octet-stream')),('files',('a.dxf',drawing('RECINTO','COD','NOMBRE',[('R-01','Bodega')]),'application/dxf'))]
    conf={'confirm_ifc_metadata':True,'mappings':{'a.dxf':M}}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        d=await c.post('/api/v1/cad-revision/schedule/discover',files=f)
        assert d.status_code==200,d.text
        r=await c.post('/api/v1/cad-revision/schedule/preview',files=f,data={'manifest':json.dumps(conf)})
        assert r.status_code==200,r.text
        p=r.json()['proposals'][0]
        r=await c.post('/api/v1/cad-revision/schedule/apply',files=f,data={'manifest':json.dumps({**conf,'approved_ids':[p['proposal_id']]})})
        assert r.status_code==200,r.text
        assert json.loads(zipfile.ZipFile(io.BytesIO(r.content)).read('review.json'))['source_delta']['baseline_sha256']==sha(A)
