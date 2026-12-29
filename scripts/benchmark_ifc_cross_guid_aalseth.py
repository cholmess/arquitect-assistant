"""Pinned licensed Aalseth pair: Tag candidate coverage only, no human declaration."""
import json,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.core.ifc_cross_guid import candidates
from app.core.ifc_product_delta import compare
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE
from benchmark_ifc_aalseth_scope import read,PINS


def run(a,b):
    a,b=read(a,PINS[0]),read(b,PINS[1]);result={}
    for scope in (DEFAULT_PROFILE,AUTHORED_PROFILE):
        start=time.perf_counter();r=compare("A.ifc",a,"B.ifc",b,False,scope);compare_seconds=time.perf_counter()-start
        start=time.perf_counter();q=candidates("A.ifc",a,"B.ifc",b,scope,False,r["baseline"]["register_sha256"],r["current"]["register_sha256"],r["confirmation_sha256"])
        result[scope]={"ledger_coverage":r["coverage"],"before_register_sha256":r["baseline"]["register_sha256"],"current_register_sha256":r["current"]["register_sha256"],
                       "comparison_sha256":r["confirmation_sha256"],"candidate_report_sha256":q["candidate_report_sha256"],
                       "candidate_coverage":q["coverage"],"candidate_classes":dict(Counter(c["before"]["ifc_class"] for c in q["candidates"])),
                       "before_global_elements_scanned":q["sources"]["baseline"]["ifc_elements_scanned"],"before_global_products_scanned":q["sources"]["baseline"]["ifc_products_scanned"],
                       "current_global_elements_scanned":q["sources"]["current"]["ifc_elements_scanned"],"current_global_products_scanned":q["sources"]["current"]["ifc_products_scanned"],
                       "comparison_seconds":round(compare_seconds,3),"candidate_reverification_seconds":round(time.perf_counter()-start,3),
                       "human_mappings_declared":0}
    return {"scope":"Exact unique Tag candidates, same exact class, unmatched scope only; global IfcProduct occurrence Tag count. No human equivalence, no stability or actual change ground truth.",**result}
if __name__=="__main__":print(json.dumps(run(sys.argv[1],sys.argv[2]),indent=2,ensure_ascii=False))
