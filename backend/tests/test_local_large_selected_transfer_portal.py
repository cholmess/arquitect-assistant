import asyncio
import json
import os
from pathlib import Path

import pytest

from app import local_large_selected_portal as portal
from app.core import large_selected_ifc_selection_transfer as model
from app.core import large_selected_portal_transport as tr
from app.core import drawing_production_work_order as work
from app.core.cad_revision import proposal_id
from test_large_selected_ifc_selection_transfer import pair, request
from test_local_large_selected_portal import PORT,DIGEST,client,headers,scope_for
from test_local_mixed_revision_portal import children,no_pid


MODE="selection-transfer"


def parts_for(pair):
    a,d,b,storey,*_=pair
    return dict(prior_inventory=a,prior_declaration=d,current_inventory=b,request=request(a,d,b,storey))


def frame(parts):
    meta=work.canonical({"schema":tr.SCHEMA,"parts":{k:{"name":k+".json",**work.ident(parts[k])}
                                                       for k in tr.PARTS[MODE]}})
    return meta+b"".join(parts[k] for k in tr.PARTS[MODE]),headers(meta),meta


@pytest.mark.asyncio
async def test_actual_transfer_candidates_exact_no_source_or_selection(pair):
    parts=parts_for(pair);body,h,meta=frame(parts);app=portal.create_app(DIGEST,port=PORT)
    # Exact independent pure record oracle; requests execute actual bounded coordinator.
    expected=model.transfer(*(parts[k] for k in tr.PARTS[MODE]))
    async with client(app) as c:
        r=await c.post("/"+MODE,content=body,headers=h)
        assert r.status_code==200,r.text[:200]
        assert r.content==expected and r.headers["cache-control"]=="no-store"
        obj=r.json()
        assert obj["counts"]=={"candidate_requires_individual_review":1,"class_changed":1,"guid_not_observed":1}
        assert all(obj[k] is False for k in ("original_sources_reread","selection_created","geometry_compared",
                                              "alignment_verified","professional_approval"))
        assert all(x["individual_confirmation_required"] for x in obj["rows"])
        assert not any(k in obj for k in ("view","selected_occurrences","confirmation_sha256"))
        assert (await c.get("/"+MODE)).status_code==404
        # Report cannot be uploaded as a current declaration/plan.
        m,_=tr.pins(MODE,meta)
        for mutate in (
            lambda x:x.update(selection_created=True),
            lambda x:x["inputs"]["current_inventory"].update(sha256="0"*64),
            lambda x:x["counts"].update(candidate_requires_individual_review=True),
            lambda x:next(y for y in x["rows"] if y["current_candidate"])["current_candidate"].update(step_id=1),
            lambda x:x["rows"].reverse(),
            lambda x:(next(y for y in x["rows"] if y["status"]=="class_changed").update(status="guid_not_observed"),
                      x["counts"].update(class_changed=0,guid_not_observed=2)),
        ):
            forged=json.loads(expected);mutate(forged)
            forged["report_sha256"]=proposal_id({k:v for k,v in forged.items() if k!="report_sha256"})
            with pytest.raises(ValueError):tr.check_response(MODE,work.canonical(forged),m,parts)


@pytest.mark.asyncio
async def test_denied_peer_raw_pins_and_small_route_caps_before_worker(pair,monkeypatch):
    parts=parts_for(pair);body,h,meta=frame(parts);app=portal.create_app(DIGEST,port=PORT)
    def forbidden(*_a,**_kw):pytest.fail("invalid transfer reached coordinator")
    monkeypatch.setattr(tr,"_capture_worker",forbidden)
    async with client(app,peer="10.0.0.1") as c:
        assert (await c.post("/"+MODE,content=body,headers=h)).status_code==403
    async with client(portal.create_app(None,port=PORT)) as c:
        assert (await c.post("/"+MODE,content=body,headers=h)).status_code==404
    async with client(app) as c:
        for altered in ({"origin":"http://evil.invalid"},{"cookie":"ambient=1"},{"authorization":"Bearer "+"x"*43}):
            assert (await c.post("/"+MODE,content=body,headers={**h,**altered})).status_code==403
        assert (await c.post("/"+MODE,content=body[:-1]+b"x",headers=h)).status_code==422
        assert (await c.post("/"+MODE,content=b"x",headers={**h,"content-length":str(tr.TRANSFER_TOTAL+1)})).status_code==413
        for k,cap in (("prior_inventory",tr.op.MAX_INVENTORY),("current_inventory",tr.op.MAX_INVENTORY),
                      ("prior_declaration",tr.op.MAX_DECLARATION),("request",model.MAX_REQUEST)):
            obj=json.loads(meta);obj["parts"][k]["bytes"]=cap+1
            invalid=work.canonical(obj)
            assert (await c.post("/"+MODE,content=invalid+b"x",headers=headers(invalid))).status_code==413
        for field,value in (("confirm_candidate_review_only",False),("current_inventory",{"bytes":1,"sha256":"0"*64}),
                            ("prior_declaration",{"bytes":1,"sha256":"0"*64})):
            req=json.loads(parts["request"]);req[field]=value
            b,h2,_=frame({**parts,"request":work.canonical(req)})
            assert (await c.post("/"+MODE,content=b,headers=h2)).status_code==422
        assert tr.route_total("inventory")==tr.MAX_TOTAL and tr.route_total("plan")==tr.MAX_TOTAL


@pytest.mark.asyncio
async def test_structurally_forged_inventory_rejected_in_worker(pair):
    parts=parts_for(pair);i=json.loads(parts["current_inventory"])
    i["counts"]["nonopening_elements"]+=1
    i["inventory_sha256"]=proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
    bad=work.canonical(i);req=json.loads(parts["request"]);req["current_inventory"]=work.ident(bad)
    body,h,_=frame({**parts,"current_inventory":bad,"request":work.canonical(req)})
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        assert (await c.post("/"+MODE,content=body,headers=h)).status_code==422


@pytest.mark.asyncio
async def test_actual_transfer_response_holds_shared_gate(pair):
    parts=parts_for(pair);body,h,_=frame(parts);app=portal.create_app(DIGEST,port=PORT)
    entered=asyncio.Event();release=asyncio.Event();read=False
    async def receive():
        nonlocal read
        if not read:read=True;return {"type":"http.request","body":body,"more_body":False}
        await asyncio.Future()
    async def send(m):
        if m["type"]=="http.response.body":entered.set();await release.wait()
    task=asyncio.create_task(app(scope_for(MODE,body,h),receive,send))
    try:
        await asyncio.wait_for(entered.wait(),8)
        async with client(app) as c:
            assert (await c.post("/"+MODE,content=body,headers=h)).status_code==429
            assert (await c.post("/inventory",content=body,headers=h)).status_code==429
        release.set();await asyncio.wait_for(task,8)
        async with client(app) as c:
            assert (await c.post("/"+MODE,content=body,headers=h)).status_code==200
    finally:
        release.set()
        if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)


@pytest.mark.asyncio
async def test_actual_transfer_disconnect_reaps_coordinator_and_releases_gate(pair):
    parts=parts_for(pair);body,h,_=frame(parts);app=portal.create_app(DIGEST,port=PORT)
    disconnected=asyncio.Event();sent=[];read=False
    async def receive():
        nonlocal read
        if not read:read=True;return {"type":"http.request","body":body,"more_body":False}
        await disconnected.wait();return {"type":"http.disconnect"}
    async def send(m):sent.append(m)
    task=asyncio.create_task(app(scope_for(MODE,body,h),receive,send))
    try:
        parent=None
        for _ in range(500):
            for pid in children(os.getpid()):
                try:cmd=(Path("/proc")/str(pid)/"cmdline").read_bytes()
                except FileNotFoundError:continue
                if b"large_selected_portal_worker.py" in cmd and b"selection-transfer" in cmd:
                    parent=pid;break
            if parent:break
            await asyncio.sleep(.005)
        assert parent
        disconnected.set();await asyncio.wait_for(task,8)
        assert sent[0]["status"]==400
        no_pid(parent)
        async with client(app) as c:
            assert (await c.post("/"+MODE,content=body,headers=h)).status_code==200
    finally:
        disconnected.set()
        if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)


@pytest.mark.asyncio
async def test_actual_ancestry_abstention_replay_rejects_resealed_witness_and_legacy():
    import copy
    import ifcopenshell
    from test_large_selected_ifc_selection_transfer import _authored_hierarchy
    from app.core import large_selected_ifc_views as views
    m,a,d,f,*_=_authored_hierarchy()
    chain=next(x for x in json.loads(a)["storeys"] if x["guid"]==f["guid"])["terminal_storey_guard"]["aggregation_chain"]
    for h in chain:
        for k in ("parent","aggregation_relationship"):
            m.by_id(h[k]["step_id"]).GlobalId=ifcopenshell.guid.new()
    b=views.inventory("current.ifc",m.to_string().encode())
    parts=dict(prior_inventory=a,prior_declaration=d,current_inventory=b,request=request(a,d,b,f))
    body,h,meta=frame(parts)
    async with client(portal.create_app(DIGEST,port=PORT)) as c:
        out=await c.post("/"+MODE,content=body,headers=h)
        assert out.status_code==200,out.text[:200]
    r=out.json();assert r["counts"]=={"authored_storey_ancestry_changed":2}
    assert r["storey_ancestry_abstention"]["prior_chain"]==chain
    meta_p,_=tr.pins(MODE,meta)
    for mutation in (
        lambda x:x.update(storey_ancestry_abstention=None),
        lambda x:x["storey_ancestry_abstention"]["differences"][0]["categories"].pop(),
        lambda x:x["storey_ancestry_abstention"]["differences"][0].update(hop_index=True),
        lambda x:x["storey_ancestry_abstention"]["current_chain"][0]["parent"].update(guid="0"*22),
        lambda x:(x.update(schema="large-selected-ifc-selection-transfer-worklist/v1"),x.pop("storey_ancestry_abstention")),
    ):
        forged=copy.deepcopy(r);mutation(forged)
        forged["report_sha256"]=proposal_id({k:v for k,v in forged.items() if k!="report_sha256"})
        with pytest.raises(ValueError):tr.check_response(MODE,work.canonical(forged),meta_p,parts)
