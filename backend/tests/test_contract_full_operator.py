import copy,json,io,zipfile
import pytest
from app.core import contract_full_operator as op,contract_full_reissue as full,draft_contract as dc
from test_contract_full_reissue import initial,operation,artifacts,repack

@pytest.fixture(scope='module')
def step(initial):
    a,b,prior,delta=initial;raw=full.canonical(b);p=op.plan(prior,raw,delta);confirm=json.loads(p)['operator_confirmation_sha256'];out=op.assemble(prior,raw,delta,None,p,confirm)
    return prior,raw,delta,p,confirm,out

def test_exact_operator_receipt_and_retained_members(step):
    prior,raw,delta,p,confirm,out=step;r=json.loads(op.verify(prior,raw,delta,None,p,confirm,out))
    assert r['full_archive']==op.identity(out) and r['operator_plan_file']==op.identity(p) and r['inputs']['current_contract_raw']==op.identity(raw)
    assert r['counts']=={'active_sheets':20,'prior_sheets_preserved':18,'delta_sheets_included':2,'active_origin_contracts':2,'retired_sheets':0}
    assert r['full_archive_bytes_reproduced'] and r['active_origin_artifacts_replayed'] and r['prior_delta_member_bytes_compared']
    assert all(r[k] is False for k in ('professional_approval','authorship_authenticated','current_project_revision_verified','submission_performed','design_inferred','previous_archive_mutation_performed'))
    assert r['receipt_sha256']==full.proposal_id({k:v for k,v in r.items() if k!='receipt_sha256'})
    assert op.verify(prior,raw,delta,None,p,confirm,out)==full.canonical(r)

def test_stale_raw_contract_plan_and_explicit_retirement_bytes_refused(step):
    prior,raw,delta,p,confirm,out=step
    for args in [(prior,raw+b'\n',delta,None,p,confirm),(prior,raw,delta,b'[]',p,confirm),(prior,raw,delta,None,p+b'\n',confirm),(prior,raw,delta,None,p,'0'*64)]:
        with pytest.raises(ValueError):op.assemble(*args)
    r=json.loads(p);r['professional_approval']=True;r.pop('operator_confirmation_sha256');r['operator_confirmation_sha256']=full.proposal_id(r)
    with pytest.raises(ValueError):op.assemble(prior,raw,delta,None,full.canonical(r),r['operator_confirmation_sha256'])
    with pytest.raises(ValueError):op.verify(prior,raw,delta,None,p,confirm,out+b'x')
    with pytest.raises(ValueError):op.verify(prior,raw,delta,None,p,confirm,repack(out,lambda parts:None))

def test_retirement_requires_new_exact_plan(step):
    _,raw,_,_,_,previous=step;b=json.loads(raw);c=copy.deepcopy(b);c['revision']='C';c['operations']=[o for o in c['operations'] if not(o['level']=='L2' and o['discipline']=='otra')];delta=dc.regenerate_contract(b,c,dc.compare_contracts(b,c)['diff_sha256']);current=full.canonical(c)
    p=op.plan(previous,current,delta);assert not json.loads(p)['review']['can_export']
    with pytest.raises(ValueError):op.assemble(previous,current,delta,None,p,json.loads(p)['operator_confirmation_sha256'])
    retired=b'[["L2","otra"]]';p=op.plan(previous,current,delta,retired);confirm=json.loads(p)['operator_confirmation_sha256'];assert json.loads(p)['review']['can_export']
    with pytest.raises(ValueError):op.assemble(previous,current,delta,retired+b'\n',p,confirm)
    output=op.assemble(previous,current,delta,retired,p,confirm);r=json.loads(op.verify(previous,current,delta,retired,p,confirm,output));assert r['counts']['retired_sheets']==1 and r['explicit_retirement']==[['L2','otra']]

def test_cli_existing_output_never_overwritten(tmp_path):
    import subprocess,sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[2];out=tmp_path/'exists.json';out.write_bytes(b'keep')
    missing=tmp_path/'missing'
    r=subprocess.run([sys.executable,str(root/'scripts/contract_full_reissue_operator.py'),'plan',str(missing),str(missing),str(missing),'--output',str(out)],capture_output=True,timeout=120)
    assert r.returncode!=0 and b'Salida ya existe' in r.stderr and out.read_bytes()==b'keep'
    assert list(tmp_path.iterdir())==[out]


def test_impossible_active_origin_plan_refused_before_confirmation(step,monkeypatch):
    _,raw,_,_,_,prior=step
    b=json.loads(raw);c=copy.deepcopy(b);c['revision']='C'
    operation(c,'L1','hvac','label')['text']='Third active origin'
    delta=dc.regenerate_contract(b,c,dc.compare_contracts(b,c)['diff_sha256'])
    # Current prior has exactly two active origins; lower test cap exercises
    # the real production guard without constructing eight full revisions.
    assert len(full.inspect_prior(prior)[2])==2
    monkeypatch.setattr(full,'MAX_ORIGINS',2)
    assert full.preview(prior,c,delta,[])['can_export'] is True
    with pytest.raises(ValueError,match='orígenes históricos activos'):
        op.plan(prior,full.canonical(c),delta)

def test_cli_fifo_dangling_symlink_hardlink_outputs_no_stage(step,tmp_path):
    import os,subprocess,sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[2];cli=[sys.executable,str(root/'scripts/contract_full_reissue_operator.py')]
    prior,raw,delta,p,confirm,_=step
    paths=[tmp_path/n for n in ('prior.zip','contract.json','delta.zip')]
    for path,data in zip(paths,(prior,raw,delta)):path.write_bytes(data)
    fifo=tmp_path/'fifo';os.mkfifo(fifo)
    output=tmp_path/'output'
    r=subprocess.run(cli+['plan',str(fifo),str(paths[1]),str(paths[2]),'--output',str(output)],capture_output=True,timeout=15)
    assert r.returncode!=0 and b'archivo regular' in r.stderr and not output.exists()
    output.symlink_to(tmp_path/'missing')
    r=subprocess.run(cli+['plan',*map(str,paths),'--output',str(output)],capture_output=True,timeout=15)
    assert r.returncode!=0 and b'Salida ya existe' in r.stderr and output.is_symlink() and not (tmp_path/'missing').exists()
    output.unlink();os.link(paths[0],output)
    r=subprocess.run(cli+['plan',*map(str,paths),'--output',str(output)],capture_output=True,timeout=15)
    assert r.returncode!=0 and b'Salida ya existe' in r.stderr and output.read_bytes()==prior
    assert paths[0].read_bytes()==prior and paths[1].read_bytes()==raw and paths[2].read_bytes()==delta
    assert not list(tmp_path.glob('.contract-output-*'))


def test_raw_regular_read_detects_in_place_equal_size_edit(tmp_path,monkeypatch):
    import os
    import contract_full_reissue_operator as cli
    path=tmp_path/'source.json';path.write_bytes(b'abcd')
    actual=os.fdopen
    class MutatingReader:
        def __init__(self,fd,mode):self.handle=actual(fd,mode)
        def __enter__(self):return self
        def __exit__(self,*_):self.handle.close()
        def fileno(self):return self.handle.fileno()
        def read(self,n):
            before=self.handle.read(n)
            path.write_bytes(b'wxyz')
            return before
    monkeypatch.setattr(cli.os,'fdopen',MutatingReader)
    with pytest.raises(ValueError,match='Archivo cambió'):
        cli.read_regular(path,32,full.require)

def test_two_real_processes_publish_only_one_complete_output(step,tmp_path):
    import subprocess,sys
    from pathlib import Path
    prior,raw,delta,p,confirm,_=step
    paths=[tmp_path/n for n in ('prior.zip','contract.json','delta.zip')]
    for path,data in zip(paths,(prior,raw,delta)):path.write_bytes(data)
    cli=Path(__file__).resolve().parents[2]/'scripts/contract_full_reissue_operator.py';out=tmp_path/'plan.json'
    cmd=[sys.executable,str(cli),'plan',*map(str,paths),'--output',str(out)]
    p1=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE);p2=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        p1.communicate(timeout=60);p2.communicate(timeout=60)
    finally:
        for proc in (p1,p2):
            if proc.poll() is None:proc.kill();proc.communicate()
    assert sorted([p1.returncode,p2.returncode])==[0,1]
    assert out.read_bytes()==p and out.stat().st_mode&0o777==0o600
    assert not list(tmp_path.glob('.contract-output-*'))
