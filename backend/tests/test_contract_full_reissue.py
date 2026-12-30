import copy,json,io,zipfile
import pytest
from app.core import contract_full_reissue as full,draft_contract as dc
from app.core.cad_revision import sha,proposal_id
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from benchmark_all_discipline_contract import spec,operation,artifacts,LEGACY_DISCIPLINES

@pytest.fixture(scope="module")
def initial():
    a=spec(LEGACY_DISCIPLINES)
    raw=dc.generate_spec(a,dc.preview_spec(a)["spec_sha256"])
    b=copy.deepcopy(a);b["revision"]="B";operation(b,"L1","electricidad","polyline")["points"][1][1]+=.2;operation(b,"L2","residuos","label")["text"]="DOC NEW L2"
    delta=dc.regenerate_contract(a,b,dc.compare_contracts(a,b)["diff_sha256"])
    return a,b,raw,delta

def test_actual_full_reissue_and_repeat_with_exact_origin_bytes(initial):
    a,b,prior,delta=initial
    p=full.preview(prior,b,delta,[]);assert p["can_export"]
    out=full.export(prior,b,delta,[],p["confirmation_sha256"])
    parts,current,origins,active=full.inspect_prior(out)
    assert current==b and len(active)==20 and len(origins)==2
    old=artifacts(full.read_zip(prior));new=artifacts(parts);changed=artifacts(full.read_zip(delta))
    assert new=={**old,**changed} and sum(new[k]==old[k] for k in old)==36
    c=copy.deepcopy(b);c["revision"]="C";operation(c,"L1","arquitectura","polyline")["points"][1][1]=.2
    dc_delta=dc.regenerate_contract(b,c,dc.compare_contracts(b,c)["diff_sha256"])
    p2=full.preview(out,c,dc_delta,[]);out2=full.export(out,c,dc_delta,[],p2["confirmation_sha256"])
    parts2,current2,origins2,active2=full.inspect_prior(out2)
    assert current2==c and len(active2)==20 and len(origins2)==3
    assert artifacts(parts2)=={**new,**artifacts(full.read_zip(dc_delta))}
    assert all(parts2[k]==parts[k] for k in new if k.startswith("planos/L2/"))
    removed=copy.deepcopy(c);removed["revision"]="D";removed["operations"]=[o for o in removed["operations"] if not(o["level"]=="L2" and o["discipline"]=="otra")]
    d=dc.regenerate_contract(c,removed,dc.compare_contracts(c,removed)["diff_sha256"])
    p3=full.preview(out2,removed,d,[]);assert not p3["can_export"]
    with pytest.raises(ValueError,match="Confirm"):full.export(out2,removed,d,[],p3["confirmation_sha256"])
    p4=full.preview(out2,removed,d,[["L2","otra"]]);o4=full.export(out2,removed,d,[["L2","otra"]],p4["confirmation_sha256"])
    f4,_,_,a4=full.inspect_prior(o4)
    assert len(a4)==19 and ("L2","otra") not in a4
    assert all(f4[k]==parts2[k] for k in artifacts(f4))
    assert full.read_zip(out2)==parts2 # no prior artifact changed/deleted

def repack(raw,mutate):
    parts=full.read_zip(raw);mutate(parts)
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for name,b in parts.items():z.writestr(name,b)
    return out.getvalue()

def test_rehashed_modified_prior_native_artifact_rejected(initial):
    _,b,prior,delta=initial
    def mutate(parts):
        n="planos/L1/electricidad.dxf";old=parts[n];parts[n]=old.replace(b"BASE L1",b"FAKE L1")
        assert parts[n]!=old
        report=json.loads(parts["review.json"])
        for s in report["sheets"]:
            if n in s["files"]:s["files"][n]=sha(parts[n])
        parts["review.json"]=json.dumps(report).encode()
    with pytest.raises(ValueError,match="exact compiler replay"):full.preview(repack(prior,mutate),b,delta,[])

def test_stale_confirmation_invalid_removed_or_scope_and_zip(initial):
    _,b,prior,delta=initial
    with pytest.raises(ValueError,match="Confirm"):full.export(prior,b,delta,[],"0"*64)
    with pytest.raises(ValueError,match="retirement"):full.preview(prior,b,delta,[["L2","otra"]])
    stale=copy.deepcopy(b);stale["scale"]=75
    with pytest.raises(ValueError):full.preview(prior,stale,delta,[])
    with pytest.raises(ValueError):full.preview(prior+b"trailing",b,delta,[])

def test_rehashed_delta_changed_artifact_refused(initial):
    _,b,prior,delta=initial
    def mutate(parts):
        n="planos/L1/electricidad.dxf";old=parts[n];parts[n]=old.replace(b"BASE L1",b"FAKE L1")
        assert parts[n]!=old
        r=json.loads(parts["revision-review.json"])
        for s in r["sheets"]:
            if n in s.get("files",{}):s["files"][n]=sha(parts[n])
        parts["revision-review.json"]=json.dumps(r).encode()
    with pytest.raises(ValueError,match="exact compiler replay"):full.preview(prior,b,repack(delta,mutate),[])

def test_rehashed_pdf_trailer_tamper_and_orphan_member(initial):
    _,b,prior,delta=initial
    def mutate(parts):
        n="planos/L1/electricidad.pdf";old=parts[n];parts[n]=old.replace(b"/Root 1 0 R",b"/Root 2 0 R")
        assert parts[n]!=old
        r=json.loads(parts["review.json"])
        for s in r["sheets"]:
            if n in s["files"]:s["files"][n]=sha(parts[n])
        parts["review.json"]=json.dumps(r).encode()
    with pytest.raises(ValueError,match="exact compiler replay"):full.preview(repack(prior,mutate),b,delta,[])
    with pytest.raises(ValueError):full.preview(repack(prior,lambda p:p.update({"planos/L1/other.dxf":b"x"})),b,delta,[])

def test_cli_exclusive_output_with_confirmed_exact_delta(initial,tmp_path):
    import subprocess
    a,b,prior,delta=initial
    cli=Path(__file__).resolve().parents[2]/"scripts"/"contract_full_reissue.py"
    prev=tmp_path/"prior.zip";cur=tmp_path/"current.json";diff=tmp_path/"delta.zip";preview=tmp_path/"preview.json";out=tmp_path/"current.zip"
    prev.write_bytes(prior);cur.write_text(json.dumps(b));diff.write_bytes(delta)
    cmd=[sys.executable,str(cli)]
    r=subprocess.run(cmd+["preview",str(prev),str(cur),str(diff),"--output",str(preview)],capture_output=True,timeout=30);assert r.returncode==0,r.stderr
    token=json.loads(preview.read_bytes())["confirmation_sha256"]
    args=cmd+["export",str(prev),str(cur),str(diff),"--confirm",token,"--output",str(out)]
    r=subprocess.run(args,capture_output=True,timeout=30);assert r.returncode==0,r.stderr
    exact=out.read_bytes()
    assert artifacts(full.read_zip(exact))=={**artifacts(full.read_zip(prior)),**artifacts(full.read_zip(delta))}
    assert subprocess.run(args,capture_output=True,timeout=30).returncode!=0 and out.read_bytes()==exact
    assert out.stat().st_mode&0o077==0 and prev.read_bytes()==prior and diff.read_bytes()==delta and json.loads(cur.read_bytes())==b

def test_full_prior_rehashed_false_approval_or_origin_revision_refused(initial):
    _,b,prior,delta=initial
    report=full.preview(prior,b,delta,[]);assembled=full.export(prior,b,delta,[],report["confirmation_sha256"])
    for key,value in (("approval_inferred",True),("current_revision","FORGED")):
        def mutate(parts):
            m=json.loads(parts[full.MANIFEST]);m[key]=value;m.pop("manifest_sha256");m["manifest_sha256"]=proposal_id(m);parts[full.MANIFEST]=json.dumps(m).encode()
        with pytest.raises(ValueError):full.inspect_prior(repack(assembled,mutate))

@pytest.fixture(scope="module")
def assembled(initial):
    _,b,prior,delta=initial
    preview=full.preview(prior,b,delta,[])
    return full.export(prior,b,delta,[],preview["confirmation_sha256"])


def reseal_history(parts,mutate):
    review=json.loads(parts[full.REVIEW]);manifest=json.loads(parts[full.MANIFEST])
    mutate(review,manifest)
    review.pop("confirmation_sha256");review["confirmation_sha256"]=proposal_id(review)
    manifest["confirmation_sha256"]=review["confirmation_sha256"]
    manifest.pop("manifest_sha256");manifest["manifest_sha256"]=proposal_id(manifest)
    parts[full.REVIEW]=full.canonical(review);parts[full.MANIFEST]=full.canonical(manifest)


@pytest.mark.parametrize("alter",["baseline_is_current","invent_retirement","changed_action","swap_baseline_bytes"])
def test_rehashed_prior_history_cannot_invent_retirement_or_actions(assembled,alter):
    def mutate(parts):
        def edited(r,m):
            if alter=="baseline_is_current":
                r["baseline_contract_sha256"]=m["current_contract_sha256"];m["baseline_contract_sha256"]=r["baseline_contract_sha256"]
            elif alter=="invent_retirement":
                r["retirement_required"]=r["explicit_retirement"]=[["Invented","otra"]]
                r["actions"].append({"level":"Invented","discipline":"otra","action":"retired_review_required"})
                m["retired_sheets"]=r["explicit_retirement"]
            elif alter=="changed_action":
                next(a for a in r["actions"] if a["action"]=="preserve_exact_prior_bytes")["action"]="include_verified_delta"
            else:
                baseline=json.loads(parts[full.BASELINE]);operation(baseline,"L2","residuos","label")["text"]="FORGED BASELINE"
                parts[full.BASELINE]=full.canonical(baseline)
                r["baseline_contract_sha256"]=m["baseline_contract_sha256"]=proposal_id(baseline)
        reseal_history(parts,edited)
    with pytest.raises(ValueError):full.inspect_prior(repack(assembled,mutate))


def test_prior_declared_archive_hashes_still_not_authenticated(assembled):
    # No original predecessor/delta archives are embedded. Coherent hashes
    # can be redeclared; actual artifact/origin and baseline diff replay is
    # not authentication or proof these were the historical ZIP bytes.
    def mutate(parts):
        def edited(r,m):
            for i,k in enumerate(("previous_archive_sha256","delta_archive_sha256"),1):r[k]=m[k]=str(i)*64
        reseal_history(parts,edited)
    parts,_,_,_=full.inspect_prior(repack(assembled,mutate))
    assert json.loads(parts[full.MANIFEST])["approval_inferred"] is False


def test_known_revision_reuse_and_legacy_full_archive_refused(initial,assembled):
    a,b,_,_=initial
    old_label_delta=dc.regenerate_contract(b,a,dc.compare_contracts(b,a)["diff_sha256"])
    with pytest.raises(ValueError,match="known previous revision"):
        full.preview(assembled,a,old_label_delta,[])
    old_full=repack(assembled,lambda p:p.pop(full.BASELINE))
    with pytest.raises(ValueError,match="metadata missing"):
        full.inspect_prior(old_full)


@pytest.mark.parametrize("change",["constant_tdu","stamp_version","invalid_stamp_date","invalid_guid"])
def test_rehashed_changes_outside_actual_volatile_fields_refused(initial,change):
    import re
    _,b,prior,delta=initial
    def mutate(parts):
        n="planos/L2/arquitectura.dxf";raw=parts[n]
        if change=="constant_tdu":
            edited=re.sub(rb"(\$TDUCREATE\n 40\n)[^\n]+",rb"\g<1>2460000.5",raw,count=1)
        elif change=="stamp_version":
            edited=re.sub(rb"\d+\.\d+\.\d+ @ ",b"99.99.99 @ ",raw,count=1)
        elif change=="invalid_stamp_date":
            edited=re.sub(rb"(\d+\.\d+\.\d+ @ )\d{4}-\d{2}-\d{2}",rb"\g<1>2026-99-99",raw,count=1)
        else:
            edited=re.sub(rb"(\$FINGERPRINTGUID\n  2\n)\{[^\n]+\}",rb"\g<1>{00000000-0000-0000-0000-000000000000}",raw,count=1)
        assert edited!=raw;parts[n]=edited
        r=json.loads(parts["review.json"])
        for row in r["sheets"]:
            if n in row["files"]:row["files"][n]=sha(edited)
        parts["review.json"]=full.canonical(r)
    with pytest.raises(ValueError):full.preview(repack(prior,mutate),b,delta,[])


def test_actual_valid_volatile_pdf_id_dxf_clock_preserved_without_rewriting(initial):
    import re
    _,b,prior,delta=initial
    def mutate(parts):
        d="planos/L2/arquitectura.dxf";pdf="planos/L2/arquitectura.pdf"
        old=parts[d];parts[d]=re.sub(rb"(\$TDCREATE\n 40\n)[^\n]+",rb"\g<1>2460000.5",old,count=1)
        assert parts[d]!=old
        m=full.PDF_TRAILER.search(parts[pdf]);assert m
        parts[pdf]=parts[pdf][:m.start()]+m[1]+b"<"+b"12"*16+b"><"+b"34"*16+b">"+m[4]
        r=json.loads(parts["review.json"])
        for row in r["sheets"]:
            for n in (d,pdf):
                if n in row["files"]:row["files"][n]=sha(parts[n])
        parts["review.json"]=full.canonical(r)
    modified=repack(prior,mutate)
    p=full.preview(modified,b,delta,[])
    result=full.read_zip(full.export(modified,b,delta,[],p["confirmation_sha256"]))
    original=full.read_zip(modified)
    for n in ("planos/L2/arquitectura.dxf","planos/L2/arquitectura.pdf"):
        assert result[n]==original[n]


@pytest.mark.parametrize("kind",["short_id","octal_overflow","xref","extra_field"])
def test_rehashed_pdf_nonvolatile_or_malformed_trailer_changes_refused(initial,kind):
    _,b,prior,delta=initial
    def mutate(parts):
        n="planos/L2/arquitectura.pdf";raw=parts[n];m=full.PDF_TRAILER.search(raw);assert m
        if kind=="short_id":edited=raw[:m.start()]+m[1]+b"<00>"+m[3]+m[4]
        elif kind=="octal_overflow":edited=raw[:m.start()]+m[1]+b"(\\777"+b"a"*15+b")"+m[3]+m[4]
        elif kind=="xref":edited=raw[:m.start()]+m[1]+m[2]+m[3]+m[4].replace(b"startxref\n",b"startxref\n1")
        else:edited=raw[:m.start()]+m[1]+m[2]+m[3]+m[4].replace(b"]>>",b"]/Info 1 0 R>>")
        assert raw!=edited;parts[n]=edited
        r=json.loads(parts["review.json"])
        for row in r["sheets"]:
            if n in row["files"]:row["files"][n]=sha(edited)
        parts["review.json"]=full.canonical(r)
    with pytest.raises(ValueError):full.preview(repack(prior,mutate),b,delta,[])


def test_orphan_local_zip_record_and_padded_contract_refused(initial,assembled):
    import struct
    _,b,raw,delta=initial
    end=len(raw)-22;offset=struct.unpack_from("<I",raw,end+16)[0]
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:z.writestr("undeclared.txt",b"hidden")
    orphan=out.getvalue();hidden=orphan[:struct.unpack_from("<I",orphan,len(orphan)-6)[0]]
    forged=bytearray(raw[:offset]+hidden+raw[offset:]);struct.pack_into("<I",forged,len(forged)-6,offset+len(hidden))
    with pytest.raises(ValueError):full.preview(bytes(forged),b,delta,[])
    with pytest.raises(ValueError,match="Raw contract"):
        full.inspect_prior(repack(assembled,lambda p:p.update({full.BASELINE:p[full.BASELINE]+b" "*full.MAX_CONTRACT})))
    with pytest.raises(ValueError):full.read_zip(repack(raw,lambda p:p.update({"../source.pdf":b"unsafe"})))


def test_local_cli_fifo_rejected_without_blocking(tmp_path):
    import os,subprocess
    cli=Path(__file__).resolve().parents[2]/"scripts"/"contract_full_reissue.py"
    source=tmp_path/"fifo.zip";os.mkfifo(source);out=tmp_path/"output.json"
    command=[sys.executable,str(cli),"preview",str(source),str(tmp_path/"cur.json"),str(tmp_path/"delta.zip"),"--output",str(out)]
    r=subprocess.run(command,capture_output=True,timeout=5)
    assert r.returncode!=0 and b"Bounded regular file required" in r.stderr and not out.exists()


def test_identical_declared_predecessor_and_delta_hashes_impossible(assembled):
    def mutate(parts):
        def edited(r,m):
            r["delta_archive_sha256"]=m["delta_archive_sha256"]=m["previous_archive_sha256"]
        reseal_history(parts,edited)
    with pytest.raises(ValueError):full.inspect_prior(repack(assembled,mutate))
