import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('run_backend_shard',ROOT/'scripts/run_backend_shard.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


def test_whole_module_complement_and_order_independent_full_collection_digest():
    nodeids=['tests/test_anchor.py::test_a[a]', 'tests/test_issue_archive_safety.py::test_b',
             'tests/test_office.py::test_c', 'tests/test_office.py::test_c[1]', 'future/test_any.py::test_new',
             'tests/test_native_reissue.py::test_a', 'tests/test_native_reissue.py::test_b[1]',
             'tests/test_specialty_candidate_bridge.py::test_a', 'tests/test_specialty_candidate_bridge.py::test_b[1]',
             'tests/test_drawing_order_composer.py::test_a', 'tests/test_drawing_order_composer.py::test_b[1]']
    digest,groups=runner.partition(nodeids)
    assert len(digest)==64 and len(groups)==runner.SHARD_COUNT==3
    assert all(groups)
    assert all(set(g).isdisjoint(h) for i,g in enumerate(groups) for h in groups[i+1:])
    assert set().union(*map(set,groups))==set(nodeids)
    owner={m.split('::')[0]:i for i,group in enumerate(groups) for m in group}
    assert all(owner[m.split('::')[0]]==i for i,group in enumerate(groups) for m in group)
    reordered=runner.partition(list(reversed(nodeids)))
    assert reordered[0]==digest
    assert [set(g) for g in reordered[1]]==[set(g) for g in groups]
    assert runner.partition_digest(reordered[1])==runner.partition_digest(groups)
    assert runner.partition_digest([groups[1],groups[0],groups[2]])!=runner.partition_digest(groups)
    with pytest.raises(ValueError):runner.partition(nodeids+[nodeids[0]])
    with pytest.raises(ValueError):runner.partition([])


def fixture_shard():
    shard=runner.CompleteShard(0)
    shard.selected=['tests/test_anchor.py::test_a','tests/test_anchor.py::test_b']
    shard.all_count=3;shard.digest='a'*64;shard.partition_digest='b'*64
    return shard


def report(nodeid,**overrides):
    return SimpleNamespace(**{'nodeid':nodeid,'when':'call','skipped':False,'passed':True,**overrides})


@pytest.mark.parametrize('failure',['missing','duplicate','skip','xfail','collection_skip','early_deselect','bad_call'])
def test_no_manifest_for_incomplete_duplicate_or_skipped_execution(failure):
    shard=fixture_shard();a,b=shard.selected
    shard.pytest_runtest_logreport(report(a))
    if failure!='missing':shard.pytest_runtest_logreport(report(b))
    if failure=='duplicate':shard.pytest_runtest_logreport(report(a))
    if failure=='skip':shard.pytest_runtest_logreport(report(b,when='setup',skipped=True))
    if failure=='xfail':shard.pytest_runtest_logreport(report(b,when='teardown',wasxfail='synthetic'))
    if failure=='collection_skip':shard.pytest_collectreport(SimpleNamespace(skipped=True))
    if failure=='early_deselect':shard.pytest_deselected([object()])
    if failure=='bad_call':shard.pytest_runtest_logreport(report(b,passed=False))
    with pytest.raises(ValueError,match='every selected test exactly once'):shard.complete()


def test_completed_shard_proof():
    shard=fixture_shard()
    for nodeid in shard.selected:shard.pytest_runtest_logreport(report(nodeid))
    assert shard.complete()=={'shard':'0','collection_sha256':'a'*64,'partition_sha256':'b'*64,'shard_count':'3','collected':'3','selected':'2','executed':'2'}


def test_actual_miniature_full_collection_runs_three_complementary_shards(tmp_path):
    import os,subprocess,sys,json
    for i in range(7):
        (tmp_path/f"test_module_{i}.py").write_text("def test_a(): pass\ndef test_b(): pass\n")
    proofs=[]
    env={**os.environ,"PYTEST_ADDOPTS":"","GITHUB_OUTPUT":""}
    for i in range(3):
        r=subprocess.run([sys.executable,str(ROOT/'scripts/run_backend_shard.py'),'--shard',str(i)],
                         cwd=tmp_path,env=env,capture_output=True,text=True,timeout=20)
        assert r.returncode==0,r.stdout+r.stderr
        line=next(l for l in r.stdout.splitlines() if l.startswith('Backend full-collection proof: '))
        proofs.append(json.loads(line.split(': ',1)[1]))
    assert [p['shard'] for p in proofs]==['0','1','2']
    assert len({p['collection_sha256'] for p in proofs})==len({p['partition_sha256'] for p in proofs})==1
    assert all(p['collected']=='14' and p['shard_count']=='3' and p['selected']==p['executed'] for p in proofs)
    assert sum(int(p['executed']) for p in proofs)==14
