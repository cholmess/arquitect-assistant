import asyncio, json, threading
import pytest
from app.core import office_source_readiness as readiness, documentary_work_order as op
from app.local_work_order_portal import create_app
from test_local_work_order_portal import client, DIGEST, TOKEN, BASE, PORT
from test_office_source_readiness import entry,packet
from office_source_readiness import report as cli_report


def frame(entries,files,pins=None):
    raw=packet(entries)
    pins=([{"name":e["name"],**op.ident(files[e["name"]])} for e in entries if e["name"] in files] if pins is None else pins)
    p=op.canonical(pins)
    h={"authorization":"Bearer "+TOKEN,"origin":BASE,"content-type":"application/octet-stream",
       "x-readiness-manifest-length":str(len(raw)),"x-readiness-pins-length":str(len(p))}
    return raw+p+b"".join(files.values()),h,raw,p


@pytest.mark.asyncio
async def test_actual_route_exact_cli_parity_and_no_denied_bytes(tmp_path):
    entries=[entry("ok.csv",locator={"delimiter":";"}),entry("denied.csv",permission=False),entry("missing.csv")]
    files={"ok.csv":b"ID;VAL\nPRIVATE;1\n"}; b,h,raw,p=frame(entries,files)
    (tmp_path/"ok.csv").write_bytes(files["ok.csv"]);(tmp_path/"denied.csv").write_bytes(b"PRIVATE-DENIED")
    async with client(create_app(DIGEST,port=PORT)) as c:
        result=await c.post("/source-readiness",content=b,headers=h)
        assert result.status_code==200,result.text
        assert result.content==cli_report(raw,tmp_path,op)
        assert b"PRIVATE" not in result.content and result.json()["exact_source_hashes_observed"]==1
        # No selected file at all is a legitimate explicit pending-only census.
        b0,h0,raw0,p0=frame(entries,{})
        pending=await c.post("/source-readiness",content=b0,headers=h0)
        assert pending.status_code==200 and pending.json()["exact_source_hashes_observed"]==0
        assert pending.json()["status_counts"]=={"missing_source":2,"permission_pending":1}
    async with client(create_app(None,port=PORT)) as c:
        assert (await c.post("/source-readiness",content=b,headers=h)).status_code==404


@pytest.mark.asyncio
async def test_bad_frames_never_invoke_inventory(monkeypatch):
    entries=[entry("ok.csv"),entry("denied.csv",permission=False)]
    files={"ok.csv":b"id,val\nX,1\n"};b,h,raw,p=frame(entries,files)
    monkeypatch.setattr(readiness,"browser_report",lambda *a:pytest.fail("Invalid input reached report"))
    async with client(create_app(DIGEST,port=PORT)) as c:
        for data,hdr,code in [
            (b,{**h,"authorization":"Bearer "+"B"*43},403),(b,{**h,"origin":"http://invalid"},403),
            (b,{**h,"x-forwarded-for":"127.0.0.1"},403),(b,{**h,"x-plan-length":"1"},400),
            (b,{**h,"x-readiness-pins-length":"01"},400),(b+b"x",h,400),
            (b[:-1],{**h,"content-length":str(len(b))},400),(b,{**h,"content-encoding":"gzip"},400),
            (b[:-1]+b"x",h,422)]:
            resp=await c.post("/source-readiness",content=data,headers=hdr);assert resp.status_code==code,resp.text
        denied={"denied.csv":b"PRIVATE"}
        d,dh,*_=frame(entries,denied)
        assert (await c.post("/source-readiness",content=d,headers=dh)).status_code==422
        d,dh,*_=frame(entries,files,[{"name":"unknown.csv",**op.ident(files["ok.csv"])}])
        assert (await c.post("/source-readiness",content=d,headers=dh)).status_code==422
        # Cross-route readiness frame rejected before any operation.
        assert (await c.post("/plan",content=b,headers=h)).status_code==400
        assert (await c.post("/mixed-drawing-plan",content=b,headers=h)).status_code==400


@pytest.mark.asyncio
async def test_admission_shared_and_cancelled_report_keeps_gate(monkeypatch):
    entries=[entry("missing.csv")];b,h,*_=frame(entries,{})
    started,release=threading.Event(),threading.Event()
    original=readiness.browser_report
    def held(*args):started.set();assert release.wait(10);return original(*args)
    monkeypatch.setattr(readiness,"browser_report",held)
    async with client(create_app(DIGEST,port=PORT)) as c:
        task=asyncio.create_task(c.post("/source-readiness",content=b,headers=h))
        try:
            for _ in range(200):
                if started.is_set():break
                await asyncio.sleep(.01)
            assert started.is_set();task.cancel();await asyncio.sleep(.03)
            assert (await c.post("/source-readiness",content=b,headers=h)).status_code==429
            assert not task.done()
        finally:release.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert (await c.post("/source-readiness",content=b,headers=h)).status_code==200


@pytest.mark.asyncio
async def test_all_mixed_headers_caps_and_duplicate_readiness_frames_block_before_worker(monkeypatch):
    from app.local_mixed_portal import MIXED_HEADERS
    from app.local_readiness_portal import READINESS_HEADERS
    entries=[entry("a.csv"),entry("b.pdf","pdf_issue")]
    b,h,*_=frame(entries,{})
    monkeypatch.setattr(readiness,"browser_report",lambda *a:pytest.fail("Invalid transport reached readiness worker"))
    async with client(create_app(DIGEST,port=PORT)) as c:
        for name in ("x-order-length","x-plan-length","x-confirmation-sha256","x-closure-config-length",
                     "x-gate-config-length","x-selection-length","x-pins-length","x-drawing-spec-length",
                     "x-drawing-inventory-length","x-drawing-choices-length",*MIXED_HEADERS):
            assert (await c.post("/source-readiness",content=b,headers={**h,name:"1"})).status_code==400
        for name in READINESS_HEADERS:
            assert (await c.post("/source-readiness",content=b,headers=[*h.items(),(name,h[name])])).status_code==400
        for name,cap in (("content-length",readiness.MAX_TOTAL+readiness.MAX_MANIFEST+16*1024),
                         (READINESS_HEADERS[0],readiness.MAX_MANIFEST),(READINESS_HEADERS[1],16*1024)):
            assert (await c.post("/source-readiness",content=b,headers={**h,name:str(cap+1)})).status_code==413
        # Declaring a source pin over its specific cap or aggregate cap should
        # fail before consuming the nonexistent source payload or invoking inventory.
        for es,pins in [
            (entries,[{"name":"a.csv","bytes":1024*1024+1,"sha256":"0"*64}]),
            ([entry(f"{i}.ifc","ifc_model") for i in range(3)],
             [{"name":f"{i}.ifc","bytes":12*1024*1024,"sha256":"0"*64} for i in range(3)]),
        ]:
            body,headers,*_=frame(es,{},pins)
            assert (await c.post("/source-readiness",content=body,headers=headers)).status_code==422
