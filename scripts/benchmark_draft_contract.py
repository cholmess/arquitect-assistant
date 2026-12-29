"""Synthetic repeated-document workload, benchmark full vs selective reissue."""
import copy,io,json,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.core.draft_contract import preview_spec,generate_spec,compare_contracts,regenerate_contract

def run():
    prototype=json.loads((ROOT/'examples'/'document_contract.json').read_text())
    spec={**prototype,'project':'Synthetic repeated building','paper':'A1','scale':250,'levels':[f'L{i+1}' for i in range(4)],'operations':[]}
    for level in spec['levels']:
        for i in range(10):
            for old in prototype['operations']:
                op=copy.deepcopy(old);op['id']=f'{level}-Z{i}-{old["id"]}';op['level']=level
                dx,dy=(i%5)*12,(i//5)*10
                def shift(p):return [p[0]+dx,p[1]+dy]
                for k in ('start','end','at','center'):
                    if k in op:op[k]=shift(op[k])
                for k in ('points','polygon'):
                    if k in op:op[k]=[shift(p) for p in op[k]]
                spec['operations'].append(op)
    r=preview_spec(spec);t=time.perf_counter();a=generate_spec(spec,r['spec_sha256']);full=time.perf_counter()-t
    after=copy.deepcopy(spec);after['revision']='B'
    changed=next(o for o in after['operations'] if o['id']=='L2-Z4-ELE-003')
    changed['points'][1][1]+=.4
    diff=compare_contracts(spec,after);t=time.perf_counter();b=regenerate_contract(spec,after,diff['diff_sha256']);delta=time.perf_counter()-t
    with zipfile.ZipFile(io.BytesIO(a)) as full_zip,zipfile.ZipFile(io.BytesIO(b)) as delta_zip:
        pairs=sum(n.endswith('.dxf') for n in full_zip.namelist());delta_pairs=sum(n.endswith('.dxf') for n in delta_zip.namelist())
        assert pairs==16 and delta_pairs==1 and 'planos/L2/electricidad.dxf' in delta_zip.namelist()
        assert len(diff['operation_changes'])==1 and sum(s['status']=='retain_previous_sheet' for s in diff['sheets'])==15
    print(json.dumps({'explicit_operations':len(spec['operations']),'levels':4,'full_sheets':pairs,'full_seconds':round(full,3),
                      'changed_operation_count':1,'regenerated_sheets':delta_pairs,'retained_sheets':15,'delta_seconds':round(delta,3),
                      'scope':'Synthetic repeated design contract, CPU engine time only; no CAD operator or engineering productivity comparison.'},indent=2))
if __name__=='__main__':run()
