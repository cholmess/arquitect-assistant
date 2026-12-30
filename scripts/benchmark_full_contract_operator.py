"""Actual isolated local CLI A→B→C→D; aggregate only, synthetic bytes temporary."""
import copy,json,os,re,subprocess,sys,tempfile,time
from pathlib import Path
from benchmark_all_discipline_contract import spec,operation,artifacts,LEGACY_DISCIPLINES
from app.core import draft_contract as dc,contract_full_reissue as core,contract_full_operator as op
ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'scripts/contract_full_reissue_operator.py'

def run():
    a=spec(LEGACY_DISCIPLINES);raw=dc.generate_spec(a,dc.preview_spec(a)['spec_sha256']);results=[]
    with tempfile.TemporaryDirectory(prefix='full-contract-operator-') as folder:
        d=Path(folder);prior=d/'A.zip';prior.write_bytes(raw);current=a
        def cmd(args,ok=True):
            started=time.monotonic();p=subprocess.run([sys.executable,str(CLI),*map(str,args)],capture_output=True,text=True,timeout=120)
            if ok:
                assert p.returncode==0,p.stderr
                stats=re.search(r'CPU s: ([0-9.]+); peak RSS KiB: (\d+)',p.stdout);assert stats
                return {'wall_s':round(time.monotonic()-started,3),'cpu_s':float(stats[1]),'rss_kib':int(stats[2])}
            assert p.returncode!=0;return None
        def step(new,retired=None):
            nonlocal prior,current
            rev=new['revision'];prev=prior.read_bytes();raw_delta=dc.regenerate_contract(current,new,dc.compare_contracts(current,new)['diff_sha256']);delta=d/(rev+'-delta.zip');delta.write_bytes(raw_delta)
            contract=d/(rev+'-contract.json');contract.write_bytes(core.canonical(new)+b'\n');plan=d/(rev+'-plan.json');out=d/(rev+'-full.zip');receipt=d/(rev+'-receipt.json');args=[prior,contract,delta];retire=None
            if retired:
                # Removal cannot silently pass; generate unconfirmed plan first.
                blocked=d/(rev+'-blocked.json');cmd(['plan',*args,'--output',blocked]);bp=json.loads(blocked.read_bytes());assert not bp['review']['can_export']
                cmd(['assemble',*args,'--plan',blocked,'--confirm',bp['operator_confirmation_sha256'],'--output',out],ok=False);assert not out.exists()
                retire=d/(rev+'-retired.json');retire.write_bytes(core.canonical(retired));args+=['--retire',retire]
            report={'revision':rev,'input_bytes':sum(p.stat().st_size for p in (prior,contract,delta))+(retire.stat().st_size if retire else 0),
                    'expanded_prior_bytes':sum(map(len,core.read_zip(prev).values())),'expanded_delta_bytes':sum(map(len,core.read_zip(raw_delta).values()))}
            report['plan']=cmd(['plan',*args,'--output',plan]);p=json.loads(plan.read_bytes());confirm=p['operator_confirmation_sha256']
            # Same canonical contract but different raw bytes requires new plan.
            exact=contract.read_bytes();contract.write_bytes(exact+b' ');cmd(['assemble',*args,'--plan',plan,'--confirm',confirm,'--output',out],ok=False);assert not out.exists();contract.write_bytes(exact)
            report['assemble']=cmd(['assemble',*args,'--plan',plan,'--confirm',confirm,'--output',out]);assert out.stat().st_mode&0o777==0o600
            report['verify']=cmd(['verify',*args,'--plan',plan,'--confirm',confirm,'--full',out,'--output',receipt]);r=json.loads(receipt.read_bytes());full=out.read_bytes()
            old_art=artifacts(core.read_zip(prev));new_art=artifacts(core.read_zip(raw_delta));expected={**old_art,**new_art}
            for l,disc in retired or []:
                for ext in ('dxf','pdf'):expected.pop(f'planos/{l}/{disc}.{ext}')
            assert artifacts(core.read_zip(full))==expected and prior.read_bytes()==prev and delta.read_bytes()==raw_delta and contract.read_bytes()==exact
            assert r['full_archive']==op.identity(full) and r['professional_approval'] is False
            report.update(archive_bytes=len(full),receipt_bytes=receipt.stat().st_size,counts=r['counts'],retired=r['explicit_retirement']);results.append(report);prior=out;current=new
        b=copy.deepcopy(a);b['revision']='B';operation(b,'L1','electricidad','polyline')['points'][1][1]+=.2;operation(b,'L2','residuos','label')['text']='DOC NEW L2';step(b)
        c=copy.deepcopy(b);c['revision']='C';operation(c,'L1','arquitectura','polyline')['points'][1][1]=.2;step(c)
        e=copy.deepcopy(c);e['revision']='D';e['operations']=[o for o in e['operations'] if not(o['level']=='L2' and o['discipline']=='otra')];step(e,[['L2','otra']])
    print(json.dumps({'synthetic_only':True,'local_operator_no_network':True,'stale_raw_contract_refused':True,'unconfirmed_retirement_refused':True,'previous_bytes_unchanged':True,'results':results},indent=2))
if __name__=='__main__':run()
