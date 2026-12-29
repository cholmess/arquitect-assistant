import io,json,zipfile,pytest,httpx
from app.api.plan_compiler import anchor_export
from app.core.anchor_drafting import catalog,make_overlay
from app.core.anchor_revision import reconcile,reissue
from app.core.issue_assembly import preview,assemble,inspect
from app.core.cad_revision import sha
from test_anchor_drafting import room_source,ruleset,LEVELS
from test_anchor_revision import translated
from main import app

def unpack(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:return {n:z.read(n) for n in z.namelist()}
def pack(files):
    o=io.BytesIO()
    with zipfile.ZipFile(o,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
    return o.getvalue()
@pytest.fixture(scope='module')
def initial():
    blob=room_source();c=catalog('a.ifc',blob,LEVELS);r=ruleset(c);p=make_overlay(c,r)
    a=anchor_export('a.ifc',blob,LEVELS,r,p['confirmation_sha256'],True)
    recipe=json.loads(unpack(a)['reissue-recipe.json'])
    bsrc=blob+b'\n'
    p=reconcile('a.ifc',blob,'b.ifc',bsrc,recipe,LEVELS,'B')
    b=reissue('a.ifc',blob,'b.ifc',bsrc,recipe,LEVELS,'B',p['confirmation_sha256'])
    return blob,bsrc,a,b

def test_prior_files_byte_exact_and_provenance_chain(initial):
    old,bsrc,a,b=initial
    report=preview(a,b);assert report['active_sheets']==2
    assert all(x['action']=='copied_unchanged' for x in report['actions'])
    full=assemble(a,b,report['confirmation_sha256']);f=unpack(full);af=unpack(a)
    for path in af:
        if path.endswith(('.dxf','.pdf')):assert f[path]==af[path]
    m=inspect(full)
    assert all(s['artifact_origin']['source_sha256']==sha(old) and s['artifact_origin']['revision']=='A' for s in m['sheets'].values())
    nextsrc=translated(bsrc,.3);r=m['recipe']
    p=reconcile('b.ifc',bsrc,'c.ifc',nextsrc,r,LEVELS,'C')
    c=reissue('b.ifc',bsrc,'c.ifc',nextsrc,r,LEVELS,'C',p['confirmation_sha256'])
    report=preview(full,c);assert any(x['action']=='included_delta' for x in report['actions'])
    nextfull=assemble(full,c,report['confirmation_sha256'])
    latest=inspect(nextfull)
    assert latest['contract']['revision']=='C' and latest['sheets'][('N1','electricidad')]['artifact_origin']['revision']=='C'

def test_reject_tampered_archive_and_stale_confirmation(initial):
    _,_,a,b=initial;data=unpack(a);k=next(p for p in data if p.endswith('.pdf'));data[k]+=b'modified'
    with pytest.raises(ValueError,match='hash'):preview(pack(data),b)
    data=unpack(a);data['../escape']=b'malicious'
    with pytest.raises(ValueError,match='rutas'):preview(pack(data),b)
    with pytest.raises(ValueError,match='Cambió'):assemble(a,b,'fake')
    data=unpack(b);r=json.loads(data['reissue-review.json']);r['baseline_sha256']='0'*64;data['reissue-review.json']=json.dumps(r).encode()
    with pytest.raises(ValueError,match='Huella'):preview(a,pack(data))

@pytest.mark.asyncio
async def test_issue_api(initial):
    _,_,a,b=initial
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        files={'previous':('a.zip',a),'delta':('b.zip',b)}
        p=await client.post('/api/v1/issue-assembly/preview',files=files);assert p.status_code==200,p.text
        g=await client.post('/api/v1/issue-assembly/export',files=files,data={'confirmation_sha256':p.json()['confirmation_sha256']})
        assert g.status_code==200,g.text
        assert inspect(g.content)['contract']['revision']=='B'
