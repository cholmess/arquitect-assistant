"""Local licensed Aalseth first-issue drawing work order, aggregate-only proof."""
import argparse,json,os,resource,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"));sys.path.insert(0,str(ROOT/"backend"/"tests"))
from app.core import drawing_production_work_order as op
from test_native_ifc_compiler import template

SHA="25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b"
def run(source):
    with source.open("rb") as f:raw=f.read(op.compiler.MAX_FILE+1)
    assert op.sha(raw)==SHA and len(raw)==16_368_508
    native,spec=template();name="Aalseth-A.ifc";files={name:raw,"synthetic-office.dxf":native}
    z=-7.61458333332914*.3048
    cfg={"levels":[{"level":"BASEMENT","section_z":z+1.2,"band_bottom":z,"band_top":z+2.4}],
         "scale":200,"paper":"A3","disciplines":{name:"arquitectura"},"confirm_common_coordinates":True,"room_tags":False,
         "native_titleblock":spec,"sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"DEMO-AL",
         "project_title":"Licensed source holdout","office":"Synthetic stationery","purpose":"Documentary review only",
         "sheets":[{"level":"BASEMENT","discipline":"arquitectura","sheet_id":"A01","title":"Existing architecture",
                    "revision":"A","date":"2026-12-29","prepared_by":"Research operator"}]}}
    order={"schema":op.SCHEMA,"work_order_id":"LICENSED-FIRST-ISSUE-HOLDOUT",
           "frame_declaration":{"reference":"Research operator declared single exact source world frame; no other model alignment","confirm_common_project_coordinates":True},
           "sources":[{"identity":{"name":name,**op.ident(raw)},"discipline":"arquitectura",
             "level_bindings":[{"level":"BASEMENT","storey_guid":"0fnU52hGXBsOesFaOVJqr6","storey_step_id":139}]}],
           "native_template":{"name":"synthetic-office.dxf",**op.ident(native)},"compiler_manifest":cfg}
    order_raw=op.canonical(order)
    start=time.monotonic();plan=op.plan(order_raw,files);plan_seconds=time.monotonic()-start
    p=json.loads(plan)
    result={"source_sha256":SHA,"source_bytes":len(raw),"license":"CC BY-SA 4.0 OpeningDesign entire project team",
            "source_revision":"b39c36248d0c167eaf014ea25ca3af12ad074e17","plan_seconds":plan_seconds,
            "status":p["status"],"blockers":p["blockers"],"plan_bytes":len(plan),"professional_approval":False}
    if p["status"]!="ready_for_exact_drawing_confirmation":return result
    start=time.monotonic();out=op.execute(order_raw,files,plan,p["confirmation_sha256"]);result["execute_seconds"]=time.monotonic()-start
    start=time.monotonic();receipt=op.verify(order_raw,files,plan,p["confirmation_sha256"],out);result["verify_seconds"]=time.monotonic()-start
    r=json.loads(receipt)
    result.update(status=r["status"],archive_bytes=len(out),receipt_bytes=len(receipt),counts=r["counts"],
                  exact_source_tags_rechecked=r["exact_emitted_source_tags_rechecked"],
                  pdf_emission=r["sheets"][0]["pdf_emission"],archive_bytes_reproduced=r["archive_bytes_reproduced"],
                  source_plan_reproduced=r["source_plan_reproduced"],source_level_evidence=p["source_level_evidence"],
                  omissions=p["projection"]["levels"][0]["source_models"][0]["omissions"])
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);a=p.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    print(json.dumps(run(a.source),indent=2,allow_nan=False))
