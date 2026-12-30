"""Read-only single licensed IFC + synthetic titleblock inventory; aggregate only."""
import argparse,json,os,resource,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"));sys.path.insert(0,str(ROOT/"backend"/"tests"))
from app.core import drawing_order_composer as composer
from test_native_ifc_compiler import template

SHA="25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b"

def run(path):
    with path.open("rb") as f:raw=f.read(composer.compiler.MAX_FILE+1)
    assert len(raw)==16_368_508 and composer.sha(raw)==SHA
    dx,_=template()
    files={"Aalseth-A.ifc":raw,"synthetic-office.dxf":dx}
    t=time.monotonic();inventory=composer.inventory(["Aalseth-A.ifc"],"synthetic-office.dxf",files);seconds=time.monotonic()-t
    r=json.loads(inventory);s=r["sources"][0];c=r["template"]["catalog"]
    with path.open("rb") as f:after=f.read(composer.compiler.MAX_FILE+1)
    assert composer.sha(after)==SHA and len(after)==len(raw)
    return {"source_sha256":SHA,"source_bytes":len(raw),"source_sha256_after":composer.sha(after),
            "license":"CC BY-SA 4.0 OpeningDesign entire project team",
            "source_revision":"b39c36248d0c167eaf014ea25ca3af12ad074e17",
            "ifc_schema":s["ifc_schema"],"source_step_entities":s["source_step_entities"],
            "observed_storeys":len(s["storeys"]),"eligible_explicit_storey_identities":sum(i["selectable_identity"] for i in s["storeys"]),
            "template":"synthetic office titleblock","template_block_candidates":len(c["candidates"]),
            "eligible_template_blocks":sum(x["candidate_flat_block"] for x in c["candidates"]),
            "inventory_bytes":len(inventory),"inventory_seconds":seconds,"status":r["status"],"blockers":r["blockers"],
            "source_selection_inferred":False,"alignment_verified":False,"design_inferred":False,"professional_approval":False,
            "geometry_plan_or_generation_performed":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);a=p.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    print(json.dumps(run(a.source),indent=2,allow_nan=False))
