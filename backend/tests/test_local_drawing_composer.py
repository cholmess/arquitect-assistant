"""Actual ordinary drawing catalog/composer via the separate local listener."""
import asyncio,copy,threading
import pytest
from app import local_work_order_portal as portal
from app.core import drawing_order_composer as core,drawing_production_work_order as drawing
from test_drawing_production_work_order import scenario
from test_drawing_order_composer import choices_from_order
from test_local_work_order_portal import client,DIGEST,PORT,BASE,TOKEN,frame as doc_frame
from test_documentary_work_order import lumen
H={'authorization':'Bearer '+TOKEN,'origin':BASE,'content-type':'application/octet-stream'}

def inv_frame(files,spec=None,pins=None):
    spec=spec or {'models':['arq.ifc','san.ifc'],'template':'office.dxf','flat_selection':None,'combined_selection':None}
    names=[*spec['models'],spec['template']];pins=pins if pins is not None else [{'name':n,**drawing.ident(files[n])} for n in names]
    a,b=map(drawing.canonical,(spec,pins));return a+b+b''.join(files[n] for n in names),{**H,'x-drawing-spec-length':str(len(a)),'x-pins-length':str(len(b))}

def comp_frame(inv,choice,files,confirmation=None):
    _,ids,_=core.inventory_inputs(inv);h={**H,'x-drawing-inventory-length':str(len(inv)),'x-drawing-choices-length':str(len(choice))}
    if confirmation is not None:h['x-confirmation-sha256']=confirmation
    return inv+choice+b''.join(files[x['name']] for x in ids),h

@pytest.mark.asyncio
async def test_real_inventory_missing_choices_preview_confirm_order_no_drawing_plan(monkeypatch):
    order,files=scenario();original=files.copy();expected=drawing.canonical(order);inv=core.inventory(['arq.ifc','san.ifc'],'office.dxf',files);choice=drawing.canonical(choices_from_order(order,inv));p=core.compose(inv,choice,files);confirmation=drawing.decode(p,core.MAX_DIAGNOSTIC)['required_template_confirmation_sha256']
    monkeypatch.setattr(drawing,'plan',lambda *a:pytest.fail('Composer attempted drawing plan'))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        b,h=inv_frame(files);r=await c.post('/drawing-inventory',content=b,headers=h);assert r.status_code==200,r.text;assert r.content==inv
        sparse=drawing.canonical({'schema':core.CHOICES,'inventory_sha256':r.json()['inventory_sha256']});b,h=comp_frame(inv,sparse,files);r=await c.post('/drawing-compose-preview',content=b,headers=h);assert r.status_code==200 and r.json()['status']=='choices_required' and 'levels' in r.json()['missing_choices']
        b,h=comp_frame(inv,choice,files);r=await c.post('/drawing-compose-preview',content=b,headers=h);assert r.status_code==200,r.text;assert r.content==p
        b,h=comp_frame(inv,choice+b'\n',files,confirmation);r=await c.post('/drawing-compose',content=b,headers=h);assert r.status_code==422
        b,h=comp_frame(inv,choice,files,'f'*64);assert (await c.post('/drawing-compose',content=b,headers=h)).status_code==422
        b,h=comp_frame(inv,choice,files,confirmation);r=await c.post('/drawing-compose',content=b,headers=h);assert r.status_code==200 and r.content==expected
    assert files==original

@pytest.mark.asyncio
async def test_guard_and_framing_before_catalog_worker(monkeypatch):
    _,files=scenario();b,h=inv_frame(files);monkeypatch.setattr(portal,'_drawing_inventory',lambda *a:pytest.fail('Invalid request entered catalog'))
    async with client(portal.create_app(None,port=PORT)) as c:assert (await c.post('/drawing-inventory',content=b,headers=h)).status_code==404
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for hdr in ({**h,'origin':'http://evil.invalid'},{**h,'authorization':'Bearer '+'B'*43},{**h,'host':'evil.invalid'},{**h,'x-forwarded-for':'127.0.0.1'}):assert (await c.post('/drawing-inventory',content=b,headers=hdr)).status_code==403
        for hdr,code in (({**h,'x-confirmation-sha256':'f'*64},400),({**h,'x-order-length':'1'},400),({**h,'x-drawing-inventory-length':'1'},400),({**h,'x-drawing-spec-length':'0'},400),({**h,'content-encoding':'gzip'},400),({**h,'content-length':str(portal.MAX_SOURCES+portal.DRAWING_SPEC_MAX+portal.DRAWING_PINS_MAX+1)},413)):
            assert (await c.post('/drawing-inventory',content=b,headers=hdr)).status_code==code
        assert (await c.post('/drawing-inventory',content=b[:-1],headers={**h,'content-length':str(len(b))})).status_code==400
        assert (await c.post('/drawing-inventory',content=b+b'x',headers={**h,'content-length':str(len(b))})).status_code==400
        tamper=b[:-1]+bytes([b[-1]^1]);assert (await c.post('/drawing-inventory',content=tamper,headers=h)).status_code==422
        pins=[{'name':n,**drawing.ident(files[n])} for n in ['arq.ifc','san.ifc','office.dxf']];pins[0]['bytes']=16*1024*1024;pins[1]['bytes']=16*1024*1024;b,h=inv_frame(files,pins=pins);assert (await c.post('/drawing-inventory',content=b,headers=h)).status_code==413

@pytest.mark.asyncio
async def test_shared_admission_until_cancelled_inventory_worker_released(monkeypatch):
    _,files=scenario();b,h=inv_frame(files);raw,ds=lumen();db,dh=doc_frame(raw,ds);enter=threading.Event();release=threading.Event()
    def held(*a):enter.set();assert release.wait(10);return b'{}'
    monkeypatch.setattr(portal,'_drawing_inventory',held)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post('/drawing-inventory',content=b,headers=h))
        try:
            for _ in range(200):
                if enter.is_set():break
                await asyncio.sleep(.01)
            assert enter.is_set();assert (await c.post('/plan',content=db,headers=dh)).status_code==429;task.cancel();await asyncio.sleep(.05);assert not task.done();assert (await c.post('/drawing-inventory',content=b,headers=h)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert (await c.post('/drawing-inventory',content=b,headers=h)).status_code==200

def test_new_drawing_routes_not_mounted_in_main():
    from main import app
    # FastAPI now retains included routers lazily. Test the exposed HTTP
    # boundary rather than relying on private router objects having .path.
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        for path in ('/drawing-inventory','/drawing-compose-preview','/drawing-compose'):
            assert path not in app.openapi()["paths"]
            assert client.get(path).status_code == 404
            assert client.post(path).status_code == 404

@pytest.mark.asyncio
async def test_combined_paper_explicit_layer_inventory_and_exclusion_via_local_only_routes():
    from test_combined_native_stationery import combined_template
    order,files=scenario();blob,req,place=combined_template();files['office.dxf']=blob
    spec={'models':['arq.ifc','san.ifc'],'template':'office.dxf','flat_selection':None,'combined_selection':{'layout':'PAPER','layers':['0','GUIDE']}}
    inv=core.inventory(spec['models'],spec['template'],files,combined_selection=spec['combined_selection']);choices=choices_from_order(order,inv);r=copy.deepcopy(req);r.pop('source_sha256');r.pop('declared_paper');r['fields']=[{k:v for k,v in f.items() if k!='value'} for f in r['fields']];choices['template_selection']['request']=r;choices['template_selection']['placement']=place;raw=drawing.canonical(choices)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        b,h=inv_frame(files,spec);resp=await c.post('/drawing-inventory',content=b,headers=h);assert resp.status_code==200 and resp.content==inv
        b,h=comp_frame(inv,raw,files);p=await c.post('/drawing-compose-preview',content=b,headers=h);assert p.status_code==200,p.text;assert p.content==core.compose(inv,raw,files)
        token=p.json()['required_template_confirmation_sha256'];b,h=comp_frame(inv,raw,files,token);resp=await c.post('/drawing-compose',content=b,headers=h);assert resp.status_code==200 and resp.content==core.compose(inv,raw,files,token)
        choices['template_selection']['request']['excluded_paper_handles']=[];b,h=comp_frame(inv,drawing.canonical(choices),files,token);assert (await c.post('/drawing-compose',content=b,headers=h)).status_code==422
