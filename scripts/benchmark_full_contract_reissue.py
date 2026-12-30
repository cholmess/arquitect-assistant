"""Actual full current synthetic documentary reissue, all 10 disciplines."""
import copy,json,time
from benchmark_all_discipline_contract import spec,operation,artifacts,audit,LEGACY_DISCIPLINES
from app.core import draft_contract as dc,contract_full_reissue as full
from app.core.cad_revision import sha

def run():
    a=spec(LEGACY_DISCIPLINES);previous=dc.generate_spec(a,dc.preview_spec(a)["spec_sha256"])
    before=previous;current=a;results=[]
    def step(new,retired):
        nonlocal before,current
        d=dc.regenerate_contract(current,new,dc.compare_contracts(current,new)["diff_sha256"])
        old_art=artifacts(full.read_zip(before));new_art=artifacts(full.read_zip(d))
        start=time.perf_counter();r=full.preview(before,new,d,retired);preview_duration=time.perf_counter()-start
        start=time.perf_counter();out=full.export(before,new,d,retired,r["confirmation_sha256"]);export_duration=time.perf_counter()-start
        p,s,origins,active=full.inspect_prior(out)
        expected={**old_art,**new_art}
        for l,disc in retired:
            for ext in ("dxf","pdf"):expected.pop(f"planos/{l}/{disc}.{ext}")
        assert artifacts(p)==expected and s==new
        audits=[]
        for h,origin in origins.items():
            sheets=[k for k,m in active.items() if m["origin_contract_sha256"]==h]
            audits.append({"origin_revision":origin["revision"],**audit(origin,p,sheets)})
        results.append({"revision":new["revision"],"full_archive_sha256":sha(out),"archive_bytes":len(out),"sheets":len(active),
                        "preserved_artifact_bytes":len([k for k in expected if k not in new_art and expected[k]==old_art[k]]),
                        "exact_delta_artifact_bytes":len(new_art),"origin_contracts":len(origins),"retired":retired,
                        "preview_seconds":preview_duration,"export_seconds":export_duration,"independent_artifact_audits":audits})
        before,current=out,new
    b=copy.deepcopy(a);b["revision"]="B";operation(b,"L1","electricidad","polyline")["points"][1][1]+=.2;operation(b,"L2","residuos","label")["text"]="DOC NEW L2";step(b,[])
    c=copy.deepcopy(b);c["revision"]="C";operation(c,"L1","arquitectura","polyline")["points"][1][1]=.2;step(c,[])
    d=copy.deepcopy(c);d["revision"]="D";d["operations"]=[o for o in d["operations"] if not(o["level"]=="L2" and o["discipline"]=="otra")];step(d,[["L2","otra"]])
    assert len(results)==3 and results[0]["preserved_artifact_bytes"]==36 and results[1]["preserved_artifact_bytes"]==20 and results[2]["preserved_artifact_bytes"]==38
    print(json.dumps({"synthetic_only":True,"full_archive_schema":"documentary-contract-full-reissue/v2","all_10_disciplines_two_levels":True,"full_actual_archives":results,"original_prior_untouched":True,"automatic_approval":False},indent=2))
if __name__=="__main__":run()
