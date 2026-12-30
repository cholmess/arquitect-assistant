"""Actual precomputed synthetic partial-native witness, no live service."""
import importlib.util,json,shutil
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('static_native_demo_witness',ROOT/'scripts/static_native_demo_witness.py');w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)


def test_static_witness_actual_source_manifest_and_independent_original_replay():
    report=w.check(w.DEST,replay=True)
    assert report['replayed'] and report['manifest']['sha256']==w.MANIFEST_PIN[1]
    assert sum(r['bytes'] for r in report['files'].values())<2*1024*1024
    m=json.loads((w.DEST/'manifest.json').read_bytes());assert m['precomputed'] and m['synthetic'] and not m['professional_approval'] and not m['live_execution']
    assert m['counts']=={'selected':2,'emitted':1,'selected_omitted':1,'unselected':1,'segments':8}
    assert m['visualization']['full_page'] and not m['visualization']['native_artifact']


def test_refuse_static_bytes_or_manifest_tamper(tmp_path):
    path=tmp_path/'native';shutil.copytree(w.DEST,path)
    p=path/'P-A01.png';p.write_bytes(p.read_bytes()+b'x')
    with pytest.raises(ValueError):w.check(path)
    shutil.copy2(w.DEST/'P-A01.png',p);m=path/'manifest.json';v=json.loads(m.read_bytes());v['live_execution']=True;m.write_text(json.dumps(v))
    with pytest.raises(ValueError):w.check(path)
