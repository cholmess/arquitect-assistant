import io,json,zipfile
import pytest
from fastapi.testclient import TestClient
from app.core import release_review_archive as archive,release_review_package as package,release_ledger as ledger
from tests.test_release_review_package import inputs
@pytest.fixture(scope="module")
def raw():
    blobs,_=inputs();return package.build(*blobs)
def test_exact_replay(raw):
    r=archive.replay(raw)
    assert r["exact_archive_bytes_reproduced"] and len(r["members"])==7
    assert not any(r[k] for k in ("gate_originals_reread","professional_approval","authorship_authenticated","submission_performed"))
    ledger.checked_hash(r,"replay_sha256")
@pytest.mark.parametrize("kind",["trailing","prefix","duplicate","deflate","human","resealed","gap"])
def test_archive_fail_closed(raw,kind):
    if kind=="trailing":bad=raw+b"x"
    elif kind=="prefix":bad=b"x"+raw
    elif kind=="gap":bad=raw[:100]+b"x"+raw[100:]
    else:
        out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as old,zipfile.ZipFile(out,"w") as new:
            for i in old.infolist():
                b=old.read(i)
                if kind=="human" and i.filename==package.CHECKLIST_NAME:b+=b"APPROVED"
                if kind=="resealed" and i.filename==package.MANIFEST_NAME:
                    m=json.loads(b);m["professional_approval"]=True;m.pop("package_manifest_sha256");m["package_manifest_sha256"]=ledger.digest(m);b=json.dumps(m).encode()
                if kind=="deflate":i.compress_type=zipfile.ZIP_DEFLATED
                new.writestr(i,b)
            if kind=="duplicate":new.writestr(package.ALL_MEMBERS[0],b"x")
        bad=out.getvalue()
    with pytest.raises(ValueError):archive.replay(bad)
def test_worker_api(raw,monkeypatch):
    from main import app
    monkeypatch.setattr(archive,"replay",lambda *_:pytest.fail("web process replay"))
    c=TestClient(app);r=c.post("/api/v1/release-ledger/review-archive-replay",files={"archive":("package.zip",raw)})
    assert r.status_code==200,r.text
    assert r.json()["exact_archive_bytes_reproduced"] and r.headers["cache-control"]=="no-store"
    assert c.post("/api/v1/release-ledger/review-archive-replay",files=[("archive",("a.zip",raw)),("archive",("b.zip",raw))]).status_code==422
def test_coherent_rehash_human_decision_still_not_original(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as old: parts={n:old.read(n) for n in old.namelist()}
    from app.core.release_closure import sha
    parts[package.CHECKLIST_NAME]+=b"human decision approved\n"
    m=json.loads(parts[package.MANIFEST_NAME]);m.pop("package_manifest_sha256")
    for row in m["members"]:
        if row["name"]==package.CHECKLIST_NAME:row.update(bytes=len(parts[row["name"]]),sha256=sha(parts[row["name"]]))
    m["package_manifest_sha256"]=ledger.digest(m)
    parts[package.MANIFEST_NAME]=json.dumps(m,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED) as z:
        for name,data in parts.items():z.writestr(zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0)),data)
    with pytest.raises(ValueError,match="reproducción exacta"):archive.replay(out.getvalue())

def test_blocked_preserved():
    blobs,_=inputs()
    source=(*blobs[:3],blobs[3].replace(b"A101,B",b"A101,A"))
    result=ledger.build(*source)
    r=archive.replay(package.build(*source,result["manifest_json"].encode()))
    assert r["status"]=="review_archive_reproduced_blocked" and r["counts"]["blockers"]>0

def test_nested_hidden_local_record_rejected_even_outer_resealed(raw):
    import struct
    from app.core.release_closure import sha
    with zipfile.ZipFile(io.BytesIO(raw)) as old:parts={n:old.read(n) for n in old.namelist()}
    inner=parts[package.INPUT_MEMBERS[0]]
    end=len(inner)-22;offset=struct.unpack_from("<I",inner,end+16)[0]
    orphan=io.BytesIO()
    with zipfile.ZipFile(orphan,"w") as z:z.writestr("hidden.txt",b"hidden")
    hidden=orphan.getvalue();hidden=hidden[:struct.unpack_from("<I",hidden,len(hidden)-6)[0]]
    new=bytearray(inner[:offset]+hidden+inner[offset:])
    struct.pack_into("<I",new,len(new)-6,offset+len(hidden));parts[package.INPUT_MEMBERS[0]]=bytes(new)
    m=json.loads(parts[package.MANIFEST_NAME]);m.pop("package_manifest_sha256")
    for row in m["members"]:
        if row["name"]==package.INPUT_MEMBERS[0]:row.update(bytes=len(new),sha256=sha(new))
    m["package_manifest_sha256"]=ledger.digest(m)
    parts[package.MANIFEST_NAME]=json.dumps(m,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        for name,data in parts.items():z.writestr(zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0)),data)
    with pytest.raises(ValueError) as exc:archive.replay(out.getvalue())
    assert "reproducción exacta" not in str(exc.value) # nested guard, not merely final raw mismatch

@pytest.mark.parametrize("change",["register","mapping","ledger","member_type"])
def test_exact_outer_rebuild_rejects_resealed_changed_retained_inputs(raw,change):
    from app.core.release_closure import sha
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        parts={i.filename:z.read(i) for i in z.infolist()}
    name={"register":package.INPUT_MEMBERS[2],"mapping":package.INPUT_MEMBERS[3],"ledger":package.INPUT_MEMBERS[4]}.get(change)
    if name:
        # Even semantically inert whitespace changes a retained upstream source.
        parts[name]+=b"\n"
    m=json.loads(parts[package.MANIFEST_NAME]);m.pop("package_manifest_sha256")
    for row in m["members"]:
        if row["name"]==name:row.update(bytes=len(parts[name]),sha256=sha(parts[name]))
    m["package_manifest_sha256"]=ledger.digest(m)
    parts[package.MANIFEST_NAME]=json.dumps(m,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        for n,b in parts.items():
            info=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0))
            info.external_attr=(0o120777 if change=="member_type" and n==package.INPUT_MEMBERS[0] else 0o100644)<<16
            z.writestr(info,b)
    with pytest.raises(ValueError):archive.replay(out.getvalue())
