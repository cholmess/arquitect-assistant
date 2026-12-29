"""Exact licensed source, full/selected scope and independently matched native paths."""
import argparse,collections,hashlib,io,json,time,zipfile,sys
from pathlib import Path
import ezdxf
import fitz
from benchmark_large_specialty_draft import verify_package,MODELS
from space_membership_worklist import read_regular_source
from app.core import large_specialty as draft, selected_space_draft as partial, space_membership_worklist as worklist


def extract(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        m=json.loads(z.read("manifest.json"))
        doc=ezdxf.read(io.StringIO(z.read("specialty.dxf").decode()))
        lines=collections.defaultdict(collections.Counter)
        for e in doc.modelspace().query("LINE"):
            key=e.get_xdata("ARQUITECT")[2].value
            path=tuple(sorted((tuple(e.dxf.start),tuple(e.dxf.end))))
            lines[key][path]+=1
        title=[e.dxf.text for e in doc.layouts.get("LAMINA").query("TEXT")]
        with fitz.open(stream=z.read("specialty.pdf"),filetype="pdf") as pdf:
            text=pdf[0].get_text()
    return m,lines,title,text


def main(source):
    meta=MODELS["electrical"];name=meta["filename"]
    raw=read_regular_source(source,draft.MAX_SOURCE);digest=hashlib.sha256(raw).hexdigest()
    assert digest==meta["sha256"] and len(raw)==meta["size"]
    t=time.monotonic();r=worklist.read(name,raw,digest);catalog=time.monotonic()-t
    g={"schema":draft.SPACE_SCHEMA,"storey_guid":meta["storey_guid"],"storey_step_id":meta["storey_step_id"],
       "level":meta["storey_name"],"discipline":"electricidad","mode":"projection","section_z":6.9,
       "band_bottom":4.57,"band_top":9.25,"scale":200,"paper":"A2",
       "confirm_explicit_storey_scope":True,"confirm_explicit_space_ancestry":True}
    row=max((x for x in r["spaces"] if x["ancestry"].get("storey",{}).get("step_id")==g["storey_step_id"]),
            key=lambda x:(x["direct_member_count"],-x["step_id"]))
    req={"schema":partial.SCHEMA,"worklist_sha256":r["worklist_sha256"],"spaces":[{"step_id":row["step_id"],"guid":row["guid"]}],
         "geometry_config":g,"confirm_partial_space_scope":True}
    start=time.monotonic();one=partial.run(name,raw,digest,req);t1=time.monotonic()-start
    start=time.monotonic();full=draft.run(name,raw,digest,g);t2=time.monotonic()-start
    a,pa,t,txt=extract(one);b,pb,_,_=extract(full)
    assert "PARTIAL SPACES STEP" in txt and "NO ROOM COVERAGE" in txt
    assert any("PARTIAL SPACES STEP" in x for x in t) and any("NO ROOM COVERAGE" in x for x in t)
    expected={x["step_id"] for x in row["source_direct_members"]}
    selected={x["step_id"] for x in a["included"]+a["selected_omitted"]}
    assert selected==expected and {x["containment_target"]["step_id"] for x in a["included"]}=={row["step_id"]}
    assert set(pa)==set(expected) and set(pa)<set(pb) and all(pa[k]==pb[k] for k in pa)
    oracle1=verify_package(one,raw,g);oracle2=verify_package(full,raw,g)
    return {"source_sha256":digest,"source_bytes":len(raw),"selection_policy":"largest explicitly populated space on declared storey, benchmark only",
            "catalog_seconds":catalog,"selected_generation_seconds":t1,"full_generation_seconds":t2,
            "selected":oracle1,"full":oracle2,"exact_same_element_segment_multisets":len(pa),
            "partial_scope_stamp_in_both":True,"no_design_or_room_coverage_claim":True}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path)
    print(json.dumps(main(p.parse_args().source),indent=2))
