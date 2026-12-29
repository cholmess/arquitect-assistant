import io,json,zipfile
import fitz,httpx,pytest
from app.core.cad_revision import preview,apply
from app.core.reissue import inspect_archive,verify_reissue,package_reissue
from test_schedule_revision import drawing
from main import app

def archive():
    docs=[('ele.dxf',drawing('ROOM','ID','LABEL',[('R1','Bodega'),('R2','Sala')])),
          ('san.dxf',drawing('ROOM','ID','LABEL',[('R1','Bodega'),('R2','Sala')]))]
    config={'block':'ROOM','id_tag':'ID','label_tag':'LABEL','changes':[{'id':'R1','before':'Bodega','after':'Archivo'},{'id':'R2','before':'Sala','after':'Oficina'}]}
    r=preview(docs,config)
    return apply(docs,{**config,'approved_ids':[p['proposal_id'] for p in r['proposals']]})

def pdf(*lines):
    with fitz.open() as doc:
        p=doc.new_page()
        for i,line in enumerate(lines):
            p.insert_text((30,30+i*20),line)
        return doc.tobytes()

def test_reissue_exact_pairs_and_real_package():
    z=archive();e=pdf('R1: Archivo','R2 Sala','R2 Oficina');s=pdf('R1 Bodega','R2','Oficina')
    docs=[('ele.pdf',e),('san.pdf',s)];m={'ele.dxf':'ele.pdf','san.dxf':'san.pdf'}
    a=inspect_archive(z);assert len(a['outputs'])==2
    r=verify_reissue(z,docs,m)
    assert r['summary']=={'mixed_pairs':1,'new_pair_found':1,'old_pair_found':1,'pair_not_located':1}
    assert r['status']=='human_review_required'
    with zipfile.ZipFile(io.BytesIO(package_reissue(z,docs,m))) as f:
        assert f.read('cad/revision.zip')==z and f.read('pdf/01.pdf')==e
        q=json.loads(f.read('reissue-review.json'))
        assert q['summary']==r['summary'] and q['pdfs'][0]['package_path']=='pdf/01.pdf'

def test_missing_pdf_and_duplicates_not_success():
    r=verify_reissue(archive(),[('a.pdf',pdf('R1 Archivo','R1 Archivo','R2 Oficina'))],{'ele.dxf':'a.pdf'})
    assert r['summary']=={'ambiguous_pairs':1,'new_pair_found':1,'pdf_not_assigned':2}
    with pytest.raises(ValueError):
        verify_reissue(archive(),[('a.pdf',pdf('x'))],{'ele.dxf':'a.pdf','san.dxf':'a.pdf'})

@pytest.mark.parametrize('variant',['extra','changed_dxf','tampered_proposal'])
def test_rejects_tampered_archive(variant):
    buf=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive())) as old,zipfile.ZipFile(buf,'w') as z:
        for name in old.namelist():
            data=old.read(name)
            if variant=='changed_dxf' and name=='copies/01.dxf':data+=b'\n'
            if variant=='tampered_proposal' and name=='review.json':
                r=json.loads(data);r['proposals'][0]['after']='Other';data=json.dumps(r).encode()
            z.writestr(name,data)
        if variant=='extra':z.writestr('../other','x')
    with pytest.raises(ValueError):inspect_archive(buf.getvalue())

@pytest.mark.asyncio
async def test_reissue_api():
    z=archive();f=[('archive',('r.zip',z,'application/zip')),('files',('a.pdf',pdf('R1 Archivo','R2 Oficina'),'application/pdf'))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        i=await c.post('/api/v1/cad-revision/reissue/inspect',files=f[:1])
        assert i.status_code==200,i.text
        r=await c.post('/api/v1/cad-revision/reissue/verify',files=f,data={'manifest':json.dumps({'ele.dxf':'a.pdf'})})
        assert r.status_code==200,r.text
        assert r.json()['summary']=={'new_pair_found':2,'pdf_not_assigned':2}
        r=await c.post('/api/v1/cad-revision/reissue/package',files=f,data={'manifest':json.dumps({'ele.dxf':'a.pdf'})})
        assert r.status_code==200,r.text
        assert zipfile.is_zipfile(io.BytesIO(r.content))
