"""Pinned Aalseth pair: default vs opt-in named-element metadata profiles.

Only aggregate metadata counts; no original content is redistributed.
"""
import json,time,sys,hashlib
from collections import Counter
from pathlib import Path
import ifcopenshell
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.core.ifc_products import inspect
from app.core.ifc_product_delta import compare
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE
from benchmark_ifc_aalseth_holdout import PINS

def read(path,pin):
    data=Path(path).read_bytes();assert hashlib.sha256(data).hexdigest()==pin;return data
def native_counts(blob):
    model=ifcopenshell.file.from_string(blob.decode("utf-8-sig"))
    return dict(sorted(Counter(e.is_a() for e in model.by_type("IfcElement")).items()))
def profile(a,b,scope):
    t=time.perf_counter()
    x=inspect("A.ifc",a,scope);y=inspect("B.ifc",b,scope)
    elapsed=time.perf_counter()-t;t=time.perf_counter()
    r=compare("A.ifc",a,"B.ifc",b,False,scope);compare_s=time.perf_counter()-t
    changed_classes=Counter()
    changed_fields=Counter()
    only_before=Counter();only_after=Counter()
    for p in r["products"]:
        if p["status"]=="matched_changed":
            changed_classes[p["before"]["ifc_class"]]+=1
            for c in p["changes"]:changed_fields[c["kind"]+":"+c["field"]]+=1
        elif p["status"]=="observed_only_before":only_before[p["before"]["ifc_class"]]+=1
        elif p["status"]=="observed_only_after":only_after[p["after"]["ifc_class"]]+=1
    return {"A":{"register_sha256":x["register_sha256"],"coverage":x["coverage"],"scope_coverage":x.get("scope_coverage")},
            "B":{"register_sha256":y["register_sha256"],"coverage":y["coverage"],"scope_coverage":y.get("scope_coverage")},
            "compare":{"confirmation_sha256":r["confirmation_sha256"],"coverage":r["coverage"],"changed_facts":r["changed_facts"],
                       "unresolved_comparisons":r["unresolved_comparisons"],"unresolved_reasons":dict(Counter(u["reason"] for p in r["products"] for u in p["unresolved"])),"changed_classes":dict(changed_classes),
                       "changed_fields":dict(changed_fields),"observed_only_before_classes":dict(only_before),
                       "observed_only_after_classes":dict(only_after),"compare_seconds":round(compare_s,3)},
            "both_inspect_seconds":round(elapsed,3)}
def run(p,q):
    a,b=read(p,PINS[0]),read(q,PINS[1]);return {"A_native_element_classes":native_counts(a),"B_native_element_classes":native_counts(b),
        "default":profile(a,b,DEFAULT_PROFILE),"authored_metadata":profile(a,b,AUTHORED_PROFILE),
        "limitations":"No geometry, material takeoff, change ground truth, installation design or common coordinate-frame claim. Observed-only not creation/deletion."}
if __name__=="__main__":print(json.dumps(run(sys.argv[1],sys.argv[2]),indent=2,ensure_ascii=False))
