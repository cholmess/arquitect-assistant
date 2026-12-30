"""Exact source-only neutral starter static/download/build contract, no CRA needed."""
import io,json,runpy,shutil,sys,zipfile,subprocess
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
import pytest
ROOT=Path(__file__).resolve().parents[2];PUBLIC=ROOT/'frontend/public'
SCRIPT=ROOT/'scripts/check_neutral_stationery_download.py';c=runpy.run_path(str(SCRIPT))


def test_actual_original_and_public_exact_download(tmp_path):
    raw=(PUBLIC/c['RELATIVE']/c['NAME']).read_bytes();assert c['verify_directory'](PUBLIC)==c['verify'](raw)
    assert c['deterministic_zip'](c['read_sources']())==raw
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==list(c['PINS']) and len(z.namelist())==6
        m=json.loads(z.read('manifest.json'));assert m['source_only'] and not m['operator_confirmation_performed']
        assert {x['compatible_route'] for x in m['templates']}=={'block_only','combined_native_paper'}
    out=tmp_path/'fresh.zip';command=[sys.executable,str(SCRIPT),'--generate',str(out)]
    assert subprocess.run(command,capture_output=True,timeout=15).returncode==0 and out.read_bytes()==raw
    assert subprocess.run(command,capture_output=True,timeout=15).returncode!=0 and out.read_bytes()==raw


def test_refuses_tamper_extra_changed_original_and_missing_download(tmp_path):
    original=PUBLIC/c['RELATIVE'];dest=tmp_path/c['RELATIVE'];shutil.copytree(original,dest)
    p=dest/c['NAME'];raw=p.read_bytes();p.write_bytes(raw+b'x')
    with pytest.raises(ValueError):c['verify_directory'](tmp_path)
    p.write_bytes(raw);extra=dest/'not-original.dxf';extra.write_text('unexpected')
    with pytest.raises(ValueError):c['verify_directory'](tmp_path)
    extra.unlink();p.unlink()
    with pytest.raises(ValueError):c['verify_directory'](tmp_path)
    # Even a correctly named source copy cannot replace reviewed original bytes.
    shutil.rmtree(dest);shutil.copytree(ROOT/c['RELATIVE'],dest);p=dest/'manifest.json';m=json.loads(p.read_bytes());m['professional_approval']=True;p.write_text(json.dumps(m))
    with pytest.raises(ValueError):c['read_sources'](tmp_path)


def test_existing_selected_build_guard_checks_new_asset(tmp_path,monkeypatch):
    spec=spec_from_file_location('pilot_smoke_neutral',ROOT/'scripts/smoke_pilot_packaging.py');smoke=module_from_spec(spec);spec.loader.exec_module(smoke)
    build=tmp_path/'frontend/build';build.mkdir(parents=True)
    (build/'index.html').write_text('<html><script src="/app.js"></script></html>');(build/'app.js').write_text('/* fixture */')
    for rel in ('examples/release-office-demo','examples/native-training',str(c['RELATIVE'])):shutil.copytree(PUBLIC/rel,build/rel)
    (tmp_path/'scripts').mkdir()
    for name in ('check_native_training_downloads.py',SCRIPT.name):shutil.copy2(ROOT/'scripts'/name,tmp_path/'scripts'/name)
    monkeypatch.setattr(smoke,'ROOT',tmp_path);monkeypatch.setattr(smoke,'PUBLIC',PUBLIC)
    assert smoke.built_spa()['neutral_stationery_download']==c['verify_directory'](PUBLIC)
    p=build/c['RELATIVE']/c['NAME'];p.write_bytes(p.read_bytes()+b'x')
    with pytest.raises(ValueError):smoke.built_spa()
    p.unlink()
    with pytest.raises(ValueError):smoke.built_spa()
