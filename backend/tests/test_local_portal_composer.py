"""Shared pure composer and explicitly confirmed local raw-byte portal."""
import asyncio,copy,json,threading,sys
from pathlib import Path
import pytest
from app import local_work_order_portal as portal
from app.core import documentary_work_order_composer as core,documentary_work_order as op
from test_documentary_work_order import lumen,negative_case
from test_local_work_order_portal import client,PORT,BASE,TOKEN,DIGEST,frame
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
import documentary_work_order_composer as cli


def declaration(raw,*,synthetic=True):
    order=json.loads(raw);c={'contract':order['contract'],'mappings':order['mappings']};g=order['gate_config']
    s={'schema':core.SELECTION_SCHEMA,'work_order_id':'DEMO-COMPOSE-1' if synthetic else 'CURRENT-COMPOSE-1','purpose':'synthetic' if synthetic else 'current','current_authorization':{'confirmed':True,'approved_by':order['contract']['approved_by'],'approval_ref':order['contract']['approval_ref']},'sources':{k:[e['name'] for e in v] if isinstance(v,list) else v['name'] for k,v in order['sources'].items()},'manual_obligations':[]}
    return [op.canonical(x) for x in (c,g,s)]


def compose_frame(parts,files,confirmation=None,pins=None):
    c,g,s=parts;_,_,_,items=core._declarations(c,g,s);pins=pins if pins is not None else [{'name':n,**op.ident(files[n])} for n,_ in items]
    pr=op.canonical(pins);body=c+g+s+pr+b''.join(files[p['name']] for p in pins if p['name'] in files)
    h={'authorization':'Bearer '+TOKEN,'origin':BASE,'content-type':'application/octet-stream','x-closure-config-length':str(len(c)),'x-gate-config-length':str(len(g)),'x-selection-length':str(len(s)),'x-pins-length':str(len(pr))}
    if confirmation is not None:h['x-confirmation-sha256']=confirmation
    return body,h


def test_pure_composer_matches_cli_exact_output_and_no_worker(tmp_path,monkeypatch):
    raw,files=lumen();parts=declaration(raw);src=tmp_path/'src';src.mkdir()
    for n,b in files.items():(src/n).write_bytes(b)
    monkeypatch.setattr(op,'_tool',lambda *a:pytest.fail('Composition must not call worker'))
    a,p=core.compose_candidate_bytes(*parts,files,max_total=portal.MAX_SOURCES);b,q=cli.compose_candidate(*parts,src)
    assert a==b and op.canonical(p)==op.canonical(q) and p['order_raw']==op.ident(a)
    assert all((src/n).read_bytes()==v for n,v in files.items()) and not p['native_sources_parsed'] and not p['worker_executed']

@pytest.mark.asyncio
async def test_real_lumen_separate_confirmed_composition_then_exact_plan_and_execute():
    raw,files=lumen();parts=declaration(raw);expected,p=core.compose_candidate_bytes(*parts,files,max_total=portal.MAX_SOURCES)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        b,h=compose_frame(parts,files);r=await c.post('/compose-preview',content=b,headers=h);assert r.status_code==200,r.text;assert r.content==op.canonical(p)
        b,h=compose_frame(parts,files,'f'*64);r=await c.post('/compose',content=b,headers=h);assert r.status_code==422
        # Fresh raw-declaration whitespace edit changes confirmation, same semantic config is not enough.
        changed=[parts[0]+b'\n',*parts[1:]];b,h=compose_frame(changed,files,p['confirmation_sha256']);r=await c.post('/compose',content=b,headers=h);assert r.status_code==422
        b,h=compose_frame(parts,files,p['confirmation_sha256']);r=await c.post('/compose',content=b,headers=h);assert r.status_code==200 and r.content==expected
        b,h=frame(r.content,files);plan=await c.post('/plan',content=b,headers=h);assert plan.status_code==200 and plan.json()['status']=='ready_for_exact_derivative_confirmation'
        b,h=frame(r.content,files,plan.content,plan.json()['confirmation_sha256']);out=await c.post('/execute',content=b,headers=h);assert out.status_code==200 and 'application/octet-stream' in out.headers['content-type']

@pytest.mark.asyncio
async def test_source_changed_same_name_and_rehashed_transport_rejects_old_composition():
    raw,files=lumen();parts=declaration(raw);expected,p=core.compose_candidate_bytes(*parts,files)
    # Source not a drawing register pin; changed source remains valid for a NEW
    # explicit composition, but cannot use previous human confirmation.
    changed=dict(files);changed['cotizacion-lumen.csv']+=b'\n'
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        b,h=compose_frame(parts,changed,p['confirmation_sha256']);r=await c.post('/compose',content=b,headers=h);assert r.status_code==422 and 'obsoleta' in r.json()['detail']
        b,h=compose_frame(parts,changed);r=await c.post('/compose-preview',content=b,headers=h);assert r.status_code==200 and r.json()['confirmation_sha256']!=p['confirmation_sha256']

@pytest.mark.asyncio
async def test_manual_obligation_retained_and_plan_blocked(negative_case):
    raw,files,name,alternate,mapping,reference=negative_case
    parts=declaration(raw,synthetic=True);c,g,s=map(json.loads,parts);native=s['sources']['closure'][0]
    files[name]=alternate;s['sources']['closure'][0]=name;c['mappings'].pop(native);c['mappings'][name]=mapping
    s['manual_obligations']=[{'role':'schedule','source':native,'declaration_reference':reference,'reason':'Original nativo pendiente.'}];parts=[op.canonical(x) for x in (c,g,s)]
    async with client(portal.create_app(DIGEST,port=PORT)) as client_:
        b,h=compose_frame(parts,files);r=await client_.post('/compose-preview',content=b,headers=h);assert r.status_code==200,r.text;assert r.json()['order']['manual_obligations'][0]['source']=={'name':native,**op.ident(files[native])}
        b,h=compose_frame(parts,files,r.json()['confirmation_sha256']);out=await client_.post('/compose',content=b,headers=h);assert out.status_code==200
        b,h=frame(out.content,files);p=await client_.post('/plan',content=b,headers=h);assert p.status_code==200 and p.json()['status']=='blocked_manual_review_required' and p.json()['steps']['literal_closure']['state']=='ready_for_exact_derivative_confirmation' and p.json()['steps']['manual_native_obligations']['state']=='blocked'
        b,h=frame(out.content,files,p.content,p.json()['confirmation_sha256']);r=await client_.post('/execute',content=b,headers=h);assert r.status_code==422

@pytest.mark.asyncio
async def test_composition_auth_exact_framing_and_source_pins(monkeypatch):
    raw,files=lumen();parts=declaration(raw);b,h=compose_frame(parts,files)
    monkeypatch.setattr(portal,'_compose',lambda *a:pytest.fail('Invalid request started composition'))
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        for data,headers,code in [(b,{**h,'authorization':'Bearer '+'B'*43},403),(b,{**h,'origin':'http://evil.invalid'},403),(b+b'x',{**h,'content-length':str(len(b))},400),(b[:-1],{**h,'content-length':str(len(b))},400),(b,{**h,'x-order-length':'12'},400),(b,{**h,'x-confirmation-sha256':'f'*64},400),(b,{**h,'x-selection-length':'999999'},413),(b,{**h,'content-encoding':'gzip'},400)]:
            r=await c.post('/compose-preview',content=data,headers=headers);assert r.status_code==code,(r.status_code,r.text)
        _,_,_,items=core._declarations(*parts);pins=[{'name':n,**op.ident(files[n])} for n,_ in items];pins[0]['sha256']='f'*64
        bad,hb=compose_frame(parts,files,pins=pins);r=await c.post('/compose-preview',content=bad,headers=hb);assert r.status_code==422
        pins[0]['sha256']=op.ident(files[pins[0]['name']])['sha256'];pins.reverse();bad,hb=compose_frame(parts,files,pins=pins);r=await c.post('/compose-preview',content=bad,headers=hb);assert r.status_code==422
        huge=copy.deepcopy(list(reversed(pins)));source_names=json.loads(parts[2])['sources'];
        for e in huge:
            if e['name'] in source_names['sheets']:e['bytes']=15*1024*1024
            if e['name'] in source_names['closure']:e['bytes']=1024*1024
        bad,hb=compose_frame(parts,files,pins=huge);r=await c.post('/compose-preview',content=bad,headers=hb);assert r.status_code==413
        # Invalid current actor/reference is rejected as a declaration, not inherited.
        c0,g0,s0=map(json.loads,parts);s0['current_authorization']['approved_by']='Otro';bad_parts=[op.canonical(x) for x in (c0,g0,s0)]
        # Construct malformed frame using actual pins without calling core.
        pr=op.canonical(list(reversed(pins)));bad=b''.join(bad_parts)+pr+b''.join(files[x['name']] for x in reversed(pins));hb={**h,'x-selection-length':str(len(bad_parts[2])),'x-pins-length':str(len(pr))};r=await c.post('/compose-preview',content=bad,headers=hb);assert r.status_code==422

@pytest.mark.asyncio
async def test_shared_admission_between_compose_and_plan_until_worker_finishes(monkeypatch):
    raw,files=lumen();parts=declaration(raw);b,h=compose_frame(parts,files);pb,ph=frame(raw,files);start=threading.Event();release=threading.Event()
    def held(*_):start.set();assert release.wait(10);return b'{}','application/json'
    monkeypatch.setattr(portal,'_compose',held)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post('/compose-preview',content=b,headers=h))
        try:
            for _ in range(200):
                if start.is_set():break
                await asyncio.sleep(.01)
            assert start.is_set();assert (await c.post('/plan',content=pb,headers=ph)).status_code==429;task.cancel();await asyncio.sleep(.05);assert not task.done();assert (await c.post('/plan',content=pb,headers=ph)).status_code==429
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert (await c.post('/plan',content=pb,headers=ph)).status_code==200
