import io,json,zipfile,pytest,httpx
from app.api.plan_compiler import anchor_export,schedule_export
from app.core.anchor_drafting import catalog,make_overlay,schedule_to_rules
from app.core.plan_compiler import compile_plans
from app.core.anchor_revision import reconcile,reissue
from app.core.issue_assembly import assemble,preview
from app.core.project_review import build,detail,artifact,sheet_preview,export
from app.core.cad_revision import sha
from test_anchor_drafting import room_source,ruleset,LEVELS
from test_issue_assembly import unpack,pack
from main import app

@pytest.fixture(scope='module')
def issue():
    model=room_source();c=catalog('a.ifc',model,LEVELS);r=ruleset(c);p=make_overlay(c,r)
    blob=anchor_export('a.ifc',model,LEVELS,r,p['confirmation_sha256'],True)
    return model,blob

def test_queue_for_actual_compiled_issue_and_generic(issue):
    model,blob=issue;s=build(blob)
    assert s['archive_sha256']==sha(blob) and s['sheets']==2
    sheet=next(v for v in s['items'] if v['category']=='sheet');d=detail(blob,s['queue_sha256'],sheet['id'])
    path=next(iter(d['records'][0]['files']));assert sha(artifact(blob,s['queue_sha256'],path))==d['records'][0]['files'][path]
    pdf=next(p for p in d['records'][0]['files'] if p.endswith('.pdf'));assert sheet_preview(blob,s['queue_sha256'],pdf).startswith(b'\x89PNG')
    generic=compile_plans([('a.ifc',model)],{**LEVELS,'scale':100,'paper':'A3','disciplines':{'a.ifc':'arquitectura'},'confirm_common_coordinates':True})
    assert build(generic)['sheets']==1
    decision={sheet['id']:{'state':'documentary_review_recorded','note':'Revisado PDF documental','assignee':''}}
    hand=unpack(export(blob,s['queue_sha256'],'Revisor declarado',decision));r=json.loads(hand['revision-documental.json'])
    assert r['professional_approval'] is False and r['handoff_status']=='pending_documentary_actions' and r['state_counts']['documentary_review_recorded']==1
    assert len(r['entries'])==s['item_count']
    assert len([x for x in r['entries'] if x['id']==sheet['id']][0]['evidence'])==1

def test_tamper_stale_unknown_and_csv_safe(issue):
    _,blob=issue;s=build(blob);f=unpack(blob);path=next(p for p in f if p.endswith('.pdf'));f[path]+=b'tamper'
    with pytest.raises(ValueError,match='hash'):build(pack(f))
    with pytest.raises(ValueError,match='cola cambió'):export(blob,'wrong','Reviewer',{})
    with pytest.raises(ValueError,match='tarea'):export(blob,s['queue_sha256'],'Reviewer',{'fake':{}})
    item=s['items'][0]
    with pytest.raises(ValueError,match='nota'):export(blob,s['queue_sha256'],'Reviewer',{item['id']:{'state':'correction_requested','note':'','assignee':'A'}})
    result=unpack(export(blob,s['queue_sha256'],'Reviewer',{item['id']:{'state':'correction_requested','note':'=1+2','assignee':'R'}}))
    assert b"'=1+2" in result['checklist-documental.csv']

def test_assembled_delta_provenance_and_missing_files(issue):
    model,blob=issue;recipe=json.loads(unpack(blob)['reissue-recipe.json']);new=model+b'\n';r=reconcile('a.ifc',model,'b.ifc',new,recipe,LEVELS,'B')
    delta=reissue('a.ifc',model,'b.ifc',new,recipe,LEVELS,'B',r['confirmation_sha256'])
    s=build(delta);assert s['package_type']=='delta' and all(not i['examples'][0]['files'] for i in s['items'] if i['category']=='sheet')
    full=assemble(blob,delta,preview(blob,delta)['confirmation_sha256']);s=build(full)
    assert s['package_type']=='assembled' and all(i['examples'][0]['file_origin']['revision']=='A' for i in s['items'] if i['category']=='sheet')

def test_actual_schedule_with_unresolved_rows_requires_no_recipe(issue):
    model,_=issue;c=catalog('a.ifc',model,LEVELS);r=ruleset(c);a=c['anchors'][0]
    rows=('level,room,discipline,symbol,template,quantity,source_ref\n'+a['level']+','+a['guid']+',electricidad,SYM,T,1,Explicit\n'+a['level']+',missing,electricidad,SYM,T,1,Explicit\n').encode()
    symbol=next(iter(r['symbols'].values()));t={'project':'QA','revision':'A','scale':100,'paper':'A3','symbols':{'SYM':symbol},'templates':{'T':[{'offset_m':[0,0],'rotation_deg':0}]}}
    p=schedule_to_rules(c,rows,t);b=schedule_export('a.ifc',model,LEVELS,rows,t,p['confirmation_sha256'])
    assert 'reissue-recipe.json' not in unpack(b)
    s=build(b);item=next(i for i in s['items'] if i['category']=='schedule_blocked')
    assert item['priority']=='corregir' and item['count']==1
    with pytest.raises(ValueError,match='bloqueos'):export(b,s['queue_sha256'],'Reviewer',{item['id']:{'state':'documentary_review_recorded','note':'not allowed','assignee':''}})

@pytest.mark.asyncio
async def test_review_endpoints(issue):
    _,b=issue
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        files={'package':('issue.zip',b,'application/zip')}
        p=await c.post('/api/v1/project-review/inspect',files=files);assert p.status_code==200,p.text
        r=p.json();item=r['items'][0]
        d=await c.post('/api/v1/project-review/detail',files=files,data={'queue_sha256':r['queue_sha256'],'item_id':item['id']});assert d.status_code==200,d.text
        e=await c.post('/api/v1/project-review/export',files=files,data={'queue_sha256':r['queue_sha256'],'reviewer':'QA','decisions':'{}'});assert e.status_code==200,e.text
        assert json.loads(unpack(e.content)['revision-documental.json'])['professional_approval'] is False
