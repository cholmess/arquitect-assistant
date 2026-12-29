import io,json,zipfile,httpx,pytest
from app.core.project_reissue import inspect_project,compute,export
from app.core.issue_assembly import inspect
from test_issue_assembly import initial,unpack
from test_anchor_drafting import LEVELS
from main import app

def test_integrated_reissue_no_manual_recipe_or_delta(initial):
    a_src,b_src,a,_=initial
    summary=inspect_project(a)
    assert summary['revision']=='A' and summary['source_file']=='a.ifc' and len(summary['sheets'])==2
    report=compute(a,'a.ifc',a_src,'b.ifc',b_src,summary['config'],'B')
    assert report['counts']=={'retained':2,'regenerate':0,'new':0,'retired_review':0}
    with pytest.raises(ValueError,match='fuente original'):compute(a,'a.ifc',b_src,'b.ifc',b_src,LEVELS,'B')
    with pytest.raises(ValueError,match='Cambió'):export(a,'a.ifc',a_src,'b.ifc',b_src,LEVELS,'B','bad')
    full=export(a,'a.ifc',a_src,'b.ifc',b_src,LEVELS,'B',report['confirmation_sha256'])
    a_files=unpack(a);b_files=unpack(full)
    assert all(a_files[p]==b_files[p] for p in a_files if p.endswith(('.dxf','.pdf')))
    assert inspect(full)['contract']['revision']=='B'

@pytest.mark.asyncio
async def test_project_api(initial):
    a_src,b_src,a,_=initial
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        info=await c.post('/api/v1/project-reissue/inspect',files={'previous':('a.zip',a)})
        assert info.status_code==200,info.text
        files={'previous':('a.zip',a),'baseline':('a.ifc',a_src),'current':('b.ifc',b_src)}
        data={'config':json.dumps(LEVELS),'revision':'B'}
        p=await c.post('/api/v1/project-reissue/preview',files=files,data=data);assert p.status_code==200,p.text
        g=await c.post('/api/v1/project-reissue/export',files=files,data={**data,'confirmation_sha256':p.json()['confirmation_sha256']})
        assert g.status_code==200,g.text
        assert inspect(g.content)['contract']['revision']=='B'
