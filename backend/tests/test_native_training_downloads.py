"""Static public source-only ZIPs pinned and reproducible from public generators."""
import copy,io,json,runpy,shutil,subprocess,sys,zipfile
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/"scripts/check_native_training_downloads.py"
c=runpy.run_path(str(SCRIPT))
PUBLIC=ROOT/"frontend/public"


def test_exact_committed_source_downloads_and_readonly_index():
    report=c["verify_directory"](PUBLIC)
    assert set(report)==set(c["NAMES"]) and all(x["members"]==4 for x in report.values())
    for n,expected in c["NAMES"].items():
        raw=(PUBLIC/c["RELATIVE"]/n).read_bytes()
        files=c["verify"](n,raw)
        assert tuple(files)==expected and c["deterministic_zip"](files)==raw
        assert not any(x.endswith((".pdf",".zip")) or "plan" in x.lower() or "recipe" in x.lower() or "receipt" in x.lower() or "choices" in x.lower() for x in files)
        assert all(x.endswith((".ifc",".dxf",".md")) or x=="SOURCE-INDEX.json" for x in files)
    raw=(PUBLIC/c["RELATIVE"]/c["MIXED"]).read_bytes();files=c["verify"](c["MIXED"],raw)
    index=json.loads(files["SOURCE-INDEX.json"]);assert not index["professional_approval"]
    for path in (("template_request_choices","confirm_blank_stationery"),("template_request_choices","confirm_paper_mm"),("placement_choices","confirm_reserved_area")):
        mutated=copy.deepcopy(index);mutated[path[0]][path[1]]=True
        with pytest.raises(ValueError):c["inspect_source_index"]({**files,"SOURCE-INDEX.json":json.dumps(mutated).encode()})
    bad=copy.deepcopy(index);bad["template_request_choices"]["fields"][0]["value"]="pretend approved"
    with pytest.raises(ValueError):c["inspect_source_index"]({**files,"SOURCE-INDEX.json":json.dumps(bad).encode()})


def test_regenerate_from_default_public_generators_in_fresh_process(tmp_path):
    out=tmp_path/"zips"
    run=subprocess.run([sys.executable,"-I","-B",str(SCRIPT),"--generate",str(out)],capture_output=True,timeout=60)
    assert run.returncode==0,run.stderr
    assert set(p.name for p in out.iterdir())==set(c["NAMES"])
    assert out.stat().st_mode&0o777==0o700
    for name in c["NAMES"]:
        assert (out/name).stat().st_mode&0o777==0o600
        assert (out/name).read_bytes()==(PUBLIC/c["RELATIVE"]/name).read_bytes()
    assert subprocess.run(run.args,capture_output=True,timeout=15).returncode!=0


def test_raw_tamper_extra_missing_file_and_member_never_admitted(tmp_path):
    dest=tmp_path/c["RELATIVE"];shutil.copytree(PUBLIC/c["RELATIVE"],dest)
    assert c["verify_directory"](tmp_path)==c["verify_directory"](PUBLIC)
    p=dest/c["ORDINARY"];raw=p.read_bytes();members=c["verify"](p.name,raw)
    for bad in (raw+b"x",c["deterministic_zip"]({**members,"plan.json":b"{}"})):
        with pytest.raises(ValueError):c["verify"](p.name,bad)
    p.write_bytes(raw+b"x")
    with pytest.raises(ValueError):c["verify_directory"](tmp_path)
    p.write_bytes(raw);extra=dest/"unreviewed.ifc";extra.write_bytes(b"synthetic")
    with pytest.raises(ValueError):c["verify_directory"](tmp_path)
    extra.unlink();p.unlink()
    with pytest.raises(ValueError):c["verify_directory"](tmp_path)


def test_selected_build_asset_integrity_check_rejects_missing_or_altered_zip(tmp_path,monkeypatch):
    # A minimal built-tree fixture for the integrity guard; real CRA and Docker
    # builds are checked separately by selected build/loopback smoke.
    from importlib.util import spec_from_file_location,module_from_spec
    spec=spec_from_file_location("pilot_smoke_training",ROOT/"scripts/smoke_pilot_packaging.py");smoke=module_from_spec(spec);spec.loader.exec_module(smoke)
    build=tmp_path/"frontend/build";build.mkdir(parents=True)
    (build/"index.html").write_text('<html><script src="/app.js"></script></html>')
    (build/"app.js").write_text("/* test fixture */")
    shutil.copytree(PUBLIC/"examples/release-office-demo",build/"examples/release-office-demo")
    shutil.copytree(PUBLIC/c["RELATIVE"],build/c["RELATIVE"])
    shutil.copytree(PUBLIC/"examples/neutral-stationery",build/"examples/neutral-stationery")
    # Checker executable is repository source, only build tree mocked.
    (tmp_path/"scripts").mkdir();shutil.copy2(SCRIPT,tmp_path/"scripts"/SCRIPT.name)
    shutil.copy2(ROOT/"scripts/check_neutral_stationery_download.py",tmp_path/"scripts/check_neutral_stationery_download.py")
    monkeypatch.setattr(smoke,"ROOT",tmp_path);monkeypatch.setattr(smoke,"PUBLIC",PUBLIC)
    assert smoke.built_spa()["native_training_downloads"]==c["verify_directory"](PUBLIC)
    p=build/c["RELATIVE"]/c["MIXED"];p.write_bytes(p.read_bytes()+b"x")
    with pytest.raises(ValueError):smoke.built_spa()
    p.unlink()
    with pytest.raises(ValueError):smoke.built_spa()
