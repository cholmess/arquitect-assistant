import asyncio
import hashlib
import threading

import httpx
import pytest

from app.core import large_ifc as core
from app.core.ifc_product_delta import compare
from app.core.ifc_products import inspect
from large_ifc_main import create_app
from test_ifc_products import fixture
from test_ifc_product_delta import edit

TOKEN = "a" * 42 + "A"  # synthetic only; production token generated randomly
DIGEST = hashlib.sha256(TOKEN.encode()).hexdigest()
INSPECT = "/api/v1/large-ifc/inspect"
DELTA = "/api/v1/large-ifc/delta-preview"


def headers(length, **kw):
    return {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/octet-stream",
            "Content-Length": str(length), "X-IFC-Name": "A.ifc", **kw}


def client(app, peer="127.0.0.1"):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(peer, 1234)), base_url="http://localhost")


@pytest.mark.asyncio
async def test_exact_legacy_register_and_delta():
    before = fixture()
    after = edit(before)
    async with client(create_app(DIGEST)) as c:
        r = await c.post(INSPECT, content=before, headers=headers(len(before)))
        assert r.status_code == 200 and r.json() == inspect("A.ifc", before)
        r = await c.post(DELTA, content=before+after, headers=headers(len(before)+len(after), **{
            "X-Baseline-Name": "A.ifc", "X-Current-Name": "B.ifc", "X-Baseline-Length": str(len(before)),
            "X-Current-Length": str(len(after)), "X-Confirm-Common-Coordinates": "true"}))
        assert r.status_code == 200 and r.json() == compare("A.ifc", before, "B.ifc", after, True)
        assert r.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_disabled_and_unauthorized_before_body(monkeypatch):
    async def never():
        pytest.fail("unauthorized or disabled body read")
        yield b""
    for app, peer, extra, status in [(create_app(), "127.0.0.1", {},404),
            (create_app(DIGEST), "203.0.113.1", {},403),
            (create_app(DIGEST), "127.0.0.1", {"Authorization":"Bearer invalid"},403),
            (create_app(DIGEST), "127.0.0.1", {"Origin":"https://unexpected.test"},403)]:
        async with client(app, peer) as c:
            r=await c.post(INSPECT, content=never(), headers=headers(10, **extra))
            assert r.status_code == status


@pytest.mark.asyncio
async def test_raw_framing_and_cap_before_worker(monkeypatch):
    calls=[]
    monkeypatch.setattr(core, "inspect_source", lambda *a:calls.append(a))
    async with client(create_app(DIGEST)) as c:
        r=await c.post(INSPECT, content=b"x",headers=headers(core.MAX_SOURCE+1))
        assert r.status_code==413
        for content, given, status in [(b"abc",2,400),(b"a",2,400)]:
            r=await c.post(INSPECT, content=content,headers=headers(given))
            assert r.status_code==status
        r=await c.post(INSPECT, content=b"x",headers=headers(1,**{"X-IFC-Name":"../x.ifc"}))
        assert r.status_code==400
        r=await c.post(DELTA, content=b"x",headers=headers(1,**{"X-Baseline-Name":"A.ifc","X-Current-Name":"B.ifc","X-Baseline-Length":"1","X-Current-Length":"1","X-Confirm-Common-Coordinates":"false"}))
        assert r.status_code==400
        assert not calls


@pytest.mark.asyncio
async def test_sequential_stream_and_exclusive_admission(monkeypatch):
    events=[]
    entered=threading.Event()
    leave=threading.Event()
    def extract(name,data):
        events.append((name,len(data)))
        if name=="A.ifc":
            entered.set()
            assert leave.wait(3)
        return {"source_file":name}
    monkeypatch.setattr(core,"inspect_source",extract)
    monkeypatch.setattr("large_ifc_main.compare_registers", lambda a,b,cc: {"pair":[a,b]})
    async def upload():
        yield b"a"
        assert leave.is_set()
        yield b"bc"
    async with client(create_app(DIGEST)) as c:
        p=asyncio.create_task(c.post(DELTA,content=upload(),headers=headers(3,**{"X-Baseline-Name":"A.ifc","X-Current-Name":"B.ifc","X-Baseline-Length":"1","X-Current-Length":"2","X-Confirm-Common-Coordinates":"false"})))
        await asyncio.to_thread(entered.wait,2)
        r=await c.post(INSPECT,content=b"z",headers=headers(1))
        assert r.status_code==429 and r.headers["retry-after"]=="10"
        leave.set()
        assert (await p).status_code==200
        assert events==[("A.ifc",1),("B.ifc",2)]
        assert (await c.post(INSPECT,content=b"z",headers=headers(1))).status_code==200


@pytest.mark.asyncio
async def test_cancellation_keeps_admission_until_worker_done(monkeypatch):
    entered=threading.Event();leave=threading.Event()
    def extract(name,data):
        entered.set();assert leave.wait(3);return {"ok":True}
    monkeypatch.setattr(core,"inspect_source",extract)
    async with client(create_app(DIGEST)) as c:
        p=asyncio.create_task(c.post(INSPECT,content=b"x",headers=headers(1)))
        assert await asyncio.to_thread(entered.wait,2)
        p.cancel()
        await asyncio.sleep(.01)
        assert (await c.post(INSPECT,content=b"z",headers=headers(1))).status_code==429
        leave.set()
        with pytest.raises(asyncio.CancelledError): await p
        assert (await c.post(INSPECT,content=b"z",headers=headers(1))).status_code==200


@pytest.mark.asyncio
async def test_worker_failure_deadline_output_and_release(monkeypatch):
    async with client(create_app(DIGEST)) as c:
        r=await c.post(INSPECT,content=b"not IFC",headers=headers(7))
        assert r.status_code==422
        monkeypatch.setattr(core,"WORKER_WALL",.001)
        r=await c.post(INSPECT,content=fixture(),headers=headers(len(fixture())))
        assert r.status_code==422
        monkeypatch.setattr(core,"WORKER_WALL",45)
        monkeypatch.setattr(core,"MAX_RESPONSE",10)
        r=await c.post(INSPECT,content=fixture(),headers=headers(len(fixture())))
        assert r.status_code==422
        monkeypatch.setattr(core,"MAX_RESPONSE",64*core.MIB)
        r=await c.post(INSPECT,content=fixture(),headers=headers(len(fixture())))
        assert r.status_code==200


def test_opt_in_and_capacity_fail_closed(monkeypatch):
    monkeypatch.delenv("ARCHITECT_LARGE_IFC_DEDICATED_HOST",raising=False)
    monkeypatch.setenv("ARCHITECT_LARGE_IFC_TOKEN_SHA256",DIGEST)
    assert core.load_token_digest() is None
    monkeypatch.setenv("ARCHITECT_LARGE_IFC_DEDICATED_HOST","8GiB-2CPU-single-worker")
    monkeypatch.setattr(core,"capacity_check",lambda:False)
    assert core.load_token_digest() is None
    monkeypatch.setattr(core,"capacity_check",lambda:True)
    assert core.load_token_digest()==DIGEST
    monkeypatch.setenv("ARCHITECT_LARGE_IFC_TOKEN_SHA256","invalid")
    assert core.load_token_digest() is None


@pytest.mark.asyncio
async def test_upload_deadline_and_ambiguous_headers(monkeypatch):
    monkeypatch.setattr(core,"UPLOAD_WALL",.02)
    monkeypatch.setattr(core,"inspect_source",lambda *_:pytest.fail("incomplete upload parsed"))
    async def slow():
        await asyncio.sleep(.5)
        yield b"x"
    async with client(create_app(DIGEST)) as c:
        r=await c.post(INSPECT,content=slow(),headers=headers(1))
        assert r.status_code==408
        ambiguous=list(headers(1).items())+[("Content-Length","1")]
        r=await c.post(INSPECT,content=b"x",headers=ambiguous)
        assert r.status_code==400


@pytest.mark.asyncio
async def test_normal_app_not_extended():
    from main import app as normal
    from app.core.ifc_products import MAX_BYTES
    assert MAX_BYTES==16*1024**2
    async with client(normal) as c:
        r=await c.post(INSPECT,content=b"x",headers=headers(1))
        assert r.status_code==404
    async with client(create_app(DIGEST)) as c:
        r=await c.post("/api/v1/ifc-products/inspect",content=b"x",headers=headers(1))
        assert r.status_code==404


@pytest.mark.asyncio
async def test_large_only_source_above_original_limit():
    source=fixture()+b" "*(17*1024**2)
    with pytest.raises(ValueError,match="16 MB"):
        inspect("A.ifc",source)
    async with client(create_app(DIGEST)) as c:
        r=await c.post(INSPECT,content=source,headers=headers(len(source)))
        assert r.status_code==200
        assert r.json()["source_sha256"]==hashlib.sha256(source).hexdigest()
        assert r.json()["coverage"]["products"]==2


@pytest.mark.asyncio
async def test_host_forwarded_and_token_canonical_before_body():
    async def never():
        pytest.fail("rejected request body read")
        yield b""
    for extra in ({"Host":"example.org"}, {"Host":"127.0.0.1:0"},
                  {"Host":"127.0.0.1:65536"},{"Host":"localhost@evil.org"},
                  {"X-Forwarded-For":"127.0.0.1"},{"Forwarded":"for=127.0.0.1"},
                  {"X-Forwarded-Host":"localhost"},{"X-Real-IP":"127.0.0.1"},{"Via":"1.1 proxy"}):
        async with client(create_app(DIGEST)) as c:
            assert (await c.post(INSPECT,content=never(),headers=headers(1,**extra))).status_code==403
    async with client(create_app(DIGEST)) as c:
        duplicate=list(headers(1).items())+[("Host","localhost"),("Host","127.0.0.1")]
        assert (await c.post(INSPECT,content=never(),headers=duplicate)).status_code==403
    invalid="a"*43
    async with client(create_app(hashlib.sha256(invalid.encode()).hexdigest())) as c:
        assert (await c.post(INSPECT,content=never(),headers=headers(1,Authorization="Bearer "+invalid))).status_code==403


@pytest.mark.asyncio
async def test_public_server_address_and_runtime_capacity_before_body(monkeypatch):
    async def never():
        pytest.fail("rejected body read")
        yield b""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(DIGEST),client=("127.0.0.1",1234)),
                                 base_url="http://0.0.0.0") as c:
        assert (await c.post(INSPECT,content=never(),headers=headers(1,Host="localhost"))).status_code==403
    monkeypatch.setattr(core,"capacity_check",lambda:False)
    async with client(create_app(DIGEST,recheck_capacity=True)) as c:
        assert (await c.post(INSPECT,content=never(),headers=headers(1))).status_code==503


def test_nested_visible_cgroup_ancestor_limits(monkeypatch,tmp_path):
    from pathlib import Path
    mount=tmp_path/"cgroups";child=mount/"a"/"b";child.mkdir(parents=True)
    (mount/"memory.max").write_text("max")
    (mount/"a"/"memory.max").write_text(str(4*1024**3))
    (child/"memory.max").write_text("max")
    (mount/"cpu.max").write_text("max 100000")
    (mount/"a"/"cpu.max").write_text("400000 100000")
    (child/"cpu.max").write_text("max 100000")
    original=Path.read_text
    def fake(self,*args,**kwargs):
        if str(self)=="/proc/self/cgroup":return "0::/a/b\n"
        if str(self)=="/proc/self/mountinfo":return f"1 2 0:3 / {mount} rw - cgroup2 cgroup rw\n"
        if str(self)=="/proc/meminfo":return "MemTotal: 33554432 kB\n"
        return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,"read_text",fake)
    monkeypatch.setattr(core.os,"sched_getaffinity",lambda _:set(range(8)))
    assert child in core._visible_cgroup_paths()["memory"]
    assert not core.capacity_check()
    (mount/"a"/"memory.max").write_text(str(8*1024**3))
    (mount/"a"/"cpu.max").write_text("100000 100000")
    assert not core.capacity_check()
    (mount/"a"/"cpu.max").write_text("200000 100000")
    assert core.capacity_check()
    (mount/"a"/"cpu.max").write_text("malformed")
    assert not core.capacity_check()


@pytest.mark.asyncio
async def test_pair_framing_cross_chunk_and_truncated_or_extra_current(monkeypatch):
    seen=[]
    def extract(n,b):
        seen.append((n,bytes(b)));return {"source":n}
    monkeypatch.setattr(core,"inspect_source",extract)
    monkeypatch.setattr("large_ifc_main.compare_registers",lambda a,b,cc:{"a":a,"b":b})
    cfg={"X-Baseline-Name":"A.ifc","X-Current-Name":"B.ifc","X-Baseline-Length":"3",
         "X-Current-Length":"4","X-Confirm-Common-Coordinates":"false"}
    async def chunks(*parts):
        for p in parts:yield p
    async with client(create_app(DIGEST)) as c:
        assert (await c.post(DELTA,content=chunks(b"ab",b"cde",b"fg"),headers=headers(7,**cfg))).status_code==200
        assert seen==[("A.ifc",b"abc"),("B.ifc",b"defg")]
        for parts in [(b"abc",b"de"),(b"abc",b"defgh")]:
            seen.clear()
            assert (await c.post(DELTA,content=chunks(*parts),headers=headers(7,**cfg))).status_code==400
            assert seen==[("A.ifc",b"abc")]
        assert (await c.post(DELTA,content=chunks(b"abcdefg"),headers=headers(7,**cfg))).status_code==200


def test_actual_loopback_socket_proxy_headers_and_host(monkeypatch):
    import socket,time,uvicorn
    calls=[]
    monkeypatch.setattr(core,"inspect_source",lambda name,blob:(calls.append((name,bytes(blob))) or {"ok":True}))
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    # Even if a mistaken operator starts Uvicorn with trusted forwarded headers,
    # the dedicated ASGI service rejects those headers before body parsing.
    server=uvicorn.Server(uvicorn.Config(create_app(DIGEST),proxy_headers=True,forwarded_allow_ips="127.0.0.1",log_level="warning"))
    worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);worker.start()
    try:
        deadline=time.monotonic()+5
        while not server.started and time.monotonic()<deadline:time.sleep(.01)
        assert server.started
        with httpx.Client(base_url=f"http://127.0.0.1:{port}",trust_env=False) as c:
            assert c.post(INSPECT,content=b"x",headers=headers(1)).status_code==200
            for extra in ({"Host":"external.test"},{"X-Forwarded-For":"127.0.0.1"},{"Forwarded":"for=127.0.0.1"},
                          {"X-Forwarded-Proto":"https"}):
                assert c.post(INSPECT,content=b"x",headers=headers(1,**extra)).status_code==403
        assert calls==[("A.ifc",b"x")]
    finally:
        server.should_exit=True;worker.join(timeout=5)
        assert not worker.is_alive()


def test_actual_worker_marker_cap_stdout_cap_cleanup_no_staging(monkeypatch,tmp_path):
    from app.core import ifc_runtime
    processes=[]
    original=ifc_runtime.subprocess.Popen
    def tracked(*a,**kw):
        proc=original(*a,**kw);processes.append(proc);return proc
    monkeypatch.setattr(ifc_runtime.subprocess,"Popen",tracked)
    monkeypatch.chdir(tmp_path)
    # >12M markers in a STEP comment, not exact graph complexity; must reject
    # before native parser. The test source is synthetic and never disk-staged.
    source=fixture().replace(b"DATA;",b"DATA;\n/*"+b"#"*12_000_001+b"*/",1)
    with pytest.raises(ValueError,match="referencias"):core.inspect_source("A.ifc",source)
    monkeypatch.setattr(core,"MAX_WORKER_OUTPUT",16)
    with pytest.raises(ValueError,match="límites IFC grandes"):core.inspect_source("A.ifc",fixture())
    monkeypatch.setattr(core,"MAX_WORKER_OUTPUT",40*core.MIB)
    monkeypatch.setattr(core,"WORKER_WALL",.001)
    with pytest.raises(ValueError,match="límites IFC grandes"):core.inspect_source("A.ifc",fixture())
    monkeypatch.setattr(core,"WORKER_WALL",45)
    assert core.inspect_source("A.ifc",fixture())["coverage"]["products"]==2
    assert len(processes)==4 and all(p.poll() is not None for p in processes)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("bound,limit,detail",[
    ("MAX_ROOTS",1,"Modelo demasiado complejo"),
    ("MAX_PRODUCTS",1,"Máximo 3000 productos"),
    ("MAX_EDGES",1,"Límite de relaciones"),
    ("MAX_FACTS",1,"Límite de hechos dimensionales")
])
def test_shared_extractor_limits_on_actual_model(monkeypatch,bound,limit,detail):
    import ifcopenshell
    from app.core import ifc_products_worker as worker
    monkeypatch.setattr(worker,bound,limit)
    with pytest.raises(worker.ProductInputError,match=detail):
        worker.extract(ifcopenshell.file.from_string(fixture().decode()))
