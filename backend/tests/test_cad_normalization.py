import io,json,zipfile,ezdxf,pytest,httpx,subprocess
from app.core.cad_base import read_document,parse_document,fingerprints
from app.core.cad_normalization import proposal,export
from app.core.cad_execution import run
from main import app

def orphan_drawing():
    d=ezdxf.new('R2018');d.units=4
    d.modelspace().add_line((0,0),(1000,0))
    d.objects.new_entity('IDBUFFER',dxfattribs={'owner':'0'})
    b=io.StringIO();d.write(b);return b.getvalue().encode(d.output_encoding)

def test_surgical_object_metadata_normalization_original_preserved():
    b=orphan_drawing()
    with pytest.raises(ValueError,match='reparación'):read_document(b)
    p,c=proposal(b)
    assert p['status']=='normalization_review_required' and len(p['changes'])==1
    assert p['changes'][0]['kind']=='remove_orphan_idbuffer' and p['original_graphical_entities_verified']==1
    assert fingerprints(parse_document(b))==fingerprints(read_document(c))
    # No change to any byte before or after the OBJECTS section.
    token=b'  2\nOBJECTS\n';assert token in b and token in c
    assert b.split(token)[0]==c.split(token)[0]
    assert b.split(token)[1].split(b'  0\nENDSEC\n')[-1]==c.split(token)[1].split(b'  0\nENDSEC\n')[-1]
    with pytest.raises(ValueError,match='cambió'):export(b,'stale')
    with zipfile.ZipFile(io.BytesIO(export(b,p['confirmation_sha256']))) as z:
        assert z.read('original/base.dxf')==b and z.read('normalizado/base.dxf')==c

def test_valid_drawing_remains_byte_identical():
    d=ezdxf.new('R2018');d.modelspace().add_circle((1,1),1)
    b=io.StringIO();d.write(b);raw=b.getvalue().encode(d.output_encoding)
    p,c=proposal(raw);assert p['status']=='already_strict' and raw==c

def test_process_fault_is_contained(monkeypatch):
    class Result:returncode=-11;stdout=b'';stderr=b''
    monkeypatch.setattr(subprocess,'run',lambda *args,**kwargs:Result())
    with pytest.raises(ValueError,match='aislado'):run('inventory',{},[b'not-valid'])

@pytest.mark.asyncio
async def test_normalization_api_optin():
    b=orphan_drawing();f={'file':('source.dxf',b)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        denied=await c.post('/api/v1/cad-base/inventory',files=f)
        assert denied.status_code==422
        p=await c.post('/api/v1/cad-base/normalize/preview',files=f);assert p.status_code==200,p.text
        g=await c.post('/api/v1/cad-base/normalize/export',files=f,data={'confirmation_sha256':p.json()['confirmation_sha256']})
        assert g.status_code==200,g.text
        with zipfile.ZipFile(io.BytesIO(g.content)) as z:assert z.read('original/base.dxf')==b


def test_invalid_owner_idbuffer_still_referenced_by_graphical_xdata_is_not_removed():
    doc = ezdxf.new('R2018')
    doc.units = 4
    doc.appids.new('TEST')
    line = doc.modelspace().add_line((0, 0), (1000, 0))
    meta = doc.objects.new_entity('IDBUFFER', dxfattribs={'owner': '0'})
    line.set_xdata('TEST', [(1005, meta.dxf.handle)])
    stream = io.StringIO()
    doc.write(stream)
    raw = stream.getvalue().encode(doc.output_encoding)
    # Native audit only flags the invalid owner, NOT retained XDATA reference.
    fixes = parse_document(raw).audit().fixes
    assert len(fixes) == 1 and int(fixes[0].code) == 202
    with pytest.raises(ValueError, match='todavía referenciado'):
        proposal(raw)
