"""Actual native draft QA for the built-in fictional Patio Norte fixture only.

No arbitrary source input or generic confirmation shortcut. The two exact
review confirmations are exercised on known synthetic declarations solely
to test the output path; no professional approval or submission.
"""
import argparse
import collections
import io
import json
import math
import os
from pathlib import Path
import resource
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"backend")]
from drawing_production_work_order import destination
from generate_mixed_native_training import write_new_private_dir
import generate_office_floor_demo as demo
from app.core import declared_ifc_native as native
from app.core import drawing_production_work_order as work
from app.core.cad_revision import sha


def qa_inputs(files):
    """Build exact fixture-specific declaration and review current template."""
    source=files[demo.MODEL];template=files[demo.TEMPLATE];index=json.loads(files["SOURCE-INDEX.json"])
    assert index["synthetic"] is True and index["professional_approval"] is False
    assert index["source"]=={"name":demo.MODEL,**work.ident(source)} and index["template"]=={"name":demo.TEMPLATE,**work.ident(template)}
    inv=native.views.inventory(demo.MODEL,source);i=json.loads(inv)
    tag_raw=native.tag_labels.catalog(demo.MODEL,source);tags=json.loads(tag_raw)
    assert index["frame_declaration"]["confirm_project_si_coordinates_no_transform"] is False
    # Explicit fixture-only choices, never infer roles or source matching.
    views=[];bindings=[];sheets=[];labels=[]
    for v in index["views"]:
        views.append({k:v[k] for k in ("view_id","declared_role","storey","mode","plane_z","band_bottom","band_top","selected_occurrences")})
        bindings.append({k:v[k] for k in ("view_id","palette_role","context_view_ids")}|{"sheet_id":v["sheet"]["sheet_id"]})
        sheets.append(v["sheet"])
        for label in v["literal_tag_labels"]:labels.append({"view_id":v["view_id"],**label})
    declaration=work.canonical({"schema":native.views.DECLARATION,"source":i["source"],"inventory_sha256":i["inventory_sha256"],
                                "frame_declaration":{"reference":demo.FRAME,"confirm_project_si_coordinates_no_transform":True},"views":views})
    selected=index["template_request_choices"]
    assert selected["confirm_blank_stationery"] is selected["confirm_paper_mm"] is False
    vals={**demo.PROJECT,**sheets[0],"scale":"1:50","paper":"A3"}
    req={**selected,"source_sha256":sha(template),"declared_paper":"A3",
         "confirm_blank_stationery":True,"confirm_paper_mm":True,
         "fields":[{**f,"value":vals[f["role"]]} for f in selected["fields"]]}
    preview=native.cad_execution.run("office_titleblock_preview",{"request":req},[template])
    assert index["placement_choices"]["confirm_reserved_area"] is False
    recipe={"schema":native.RECIPE,"recipe_id":"DEMO-PATIO-QA-B" if index.get("synthetic_revision")=="B" else "DEMO-PATIO-QA","source":i["source"],"inventory_raw":work.ident(inv),
            "declaration_raw":work.ident(declaration),"native_template":{"name":demo.TEMPLATE,**work.ident(template)},
            "paper":"A3","scale":50,"native_titleblock":{"schema":"ifc-office-template/v1","request":req,
                "confirmation_sha256":preview["confirmation_sha256"],"placement":{**index["placement_choices"],"confirm_reserved_area":True}},
            "sheet_profile":{"schema":"office-sheet-profile/v1",**demo.PROJECT,"sheets":sheets},"view_bindings":bindings,
            "literal_tag_labels":{"schema":native.tag_labels.LABELS,"tag_catalog_sha256":tags["catalog_sha256"],"labels":labels}}
    return (demo.MODEL,source,inv,declaration,template,work.canonical(recipe)),index


def oracle(archive,plan,receipt,index):
    """Separate actual native file read: geometric perimeter, role, IDs, labels."""
    import ezdxf
    import fitz
    r=json.loads(receipt);source=index["source"]["sha256"]
    assert r["counts"]["verified_sheets"]==3 and r["counts"]["verified_artifacts"]==6
    assert r["counts"]["verified_literal_tag_labels"]==12
    assert r["source_plan_reproduced"] and r["literal_tags_rechecked"] and r["native_artifacts_semantically_rechecked"]
    assert not any(r[k] for k in ("professional_approval","submission_performed","legacy_reissue_compatible"))
    byview={v["view_id"]:v for v in index["views"]}
    expected_files={"manifest.json",*(q for s in plan["sheets"] for q in s["paths"])}
    summary=[]
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert len(z.namelist())==len(expected_files) and set(z.namelist())==expected_files
        for s in plan["sheets"]:
            vid=s["view_id"];choices=byview[vid]
            expected={}
            for rowid in [vid,*choices["context_view_ids"]]:
                palette=byview[rowid]["palette_role"]
                for a in index["authored_shapes"][rowid]:
                    step=a["occurrence"]["step_id"]
                    expected[step]={**a,"layer":palette+"_"+a["occurrence"]["type"].upper(),"view_id":rowid}
            labels={v["occurrence"]["step_id"]:v for v in choices["literal_tag_labels"]}
            dp,pp=s["paths"];doc=ezdxf.read(io.StringIO(z.read(dp).decode()));assert doc.units==6
            counts=collections.Counter();lengths=collections.defaultdict(float);seen_labels={};points=collections.defaultdict(list)
            for entity in doc.modelspace():
                tags=[x.value for x in entity.get_xdata("ARQUITECT")]
                assert len(tags)==3 and tags[0]==source and tags[2] in expected
                step=tags[2];item=expected[step]
                assert tags[1]==item["occurrence"]["guid"]
                if entity.dxftype()=="LINE":
                    assert entity.dxf.layer==item["layer"]
                    a,b=tuple(entity.dxf.start)[:2],tuple(entity.dxf.end)[:2]
                    x0,y0,x1,y1=item["authored_bbox_m"]
                    eps=1e-7
                    # This is independent literal shape truth from fixture,
                    # not merely the same plan endpoint digest replay.
                    for x,y in (a,b):
                        assert x0-eps<=x<=x1+eps and y0-eps<=y<=y1+eps
                        assert any(abs(q-v)<=eps for q,v in ((x,x0),(x,x1),(y,y0),(y,y1)))
                    assert abs(a[0]-b[0])<=eps or abs(a[1]-b[1])<=eps
                    assert ((abs(a[0]-b[0])<=eps and min(abs(a[0]-x0),abs(a[0]-x1))<=eps)
                           or (abs(a[1]-b[1])<=eps and min(abs(a[1]-y0),abs(a[1]-y1))<=eps))
                    counts[step]+=1;lengths[step]+=math.dist(a,b);points[step].extend([a,b])
                elif entity.dxftype()=="TEXT":
                    assert step in labels and step not in seen_labels and entity.dxf.text==labels[step]["tag"]
                    seen_labels[step]=entity.dxf.text
                else:raise AssertionError("Nondeclared model entity")
            assert set(counts)==set(expected) and set(seen_labels)==set(labels)
            for step,a in expected.items():
                x0,y0,x1,y1=a["authored_bbox_m"];xy=points[step]
                actual=[min(p[0] for p in xy),min(p[1] for p in xy),max(p[0] for p in xy),max(p[1] for p in xy)]
                assert all(abs(x-y)<1e-7 for x,y in zip(actual,a["authored_bbox_m"]))
                assert math.isclose(lengths[step],2*((x1-x0)+(y1-y0)),rel_tol=1e-7,abs_tol=1e-7)
            assert sum(counts.values())==s["segments"]
            ins,=doc.layouts.get("LAMINA").query("INSERT")
            attrs={a.dxf.tag:a.dxf.text for a in ins.attribs}
            assert attrs["TITLE"]==choices["sheet"]["title"] and attrs["SHEET"]==choices["sheet"]["sheet_id"]
            assert attrs["PURPOSE"]==demo.PROJECT["purpose"] and attrs["SCALE"]=="1:50" and attrs["REV"]==choices["sheet"]["revision"]
            with fitz.open(stream=z.read(pp),filetype="pdf") as pdf:
                assert len(pdf)==1
                page=pdf[0];text=page.get_text()
                for value in [choices["sheet"]["title"],choices["sheet"]["sheet_id"],"FICTICIO / NO CONSTRUIR","BORRADOR DOCUMENTAL","1:50",choices["sheet"]["revision"],*seen_labels.values()]:
                    assert value in text
                # Check actual visible tag text doesn't overlap other tag
                # text or the sheet title/header; not printer/pixel proof.
                tag_boxes=[]
                for literal in seen_labels.values():
                    found=page.search_for(literal)
                    assert len(found)==1 and not found[0].is_empty and page.rect.contains(found[0])
                    assert all(not found[0].intersects(b) for b in tag_boxes)
                    tag_boxes.append(found[0])
            summary.append({"view":vid,"primary_occurrences":len(choices["selected_occurrences"]),
                            "context_occurrences":len(expected)-len(choices["selected_occurrences"]),
                            "native_line_count":sum(counts.values()),"literal_tags":len(seen_labels),
                            "literal_source_perimeters_rechecked":len(expected)})
    return summary


def verify_fixture(files):
    started=time.monotonic();args,index=qa_inputs(files)
    plan_raw=native.plan(*args);plan=json.loads(plan_raw)
    assert plan["status"]=="ready_for_exact_native_draft_confirmation" and plan["schema"]==native.TAG_PLAN
    assert plan["scale"]==50 and plan["paper"]=="A3"
    assert len(plan["sheets"])==3 and all(s["extent_m"]==[0.,0.,16.,9.] for s in plan["sheets"])
    assert all(v["counts"]["omitted_occurrences"]==0 for v in plan["geometry_proof"]["views"])
    # Confirm the exact synthetic QA plan, not a real operator or professional decision.
    archive,receipt=native.execute_with_receipt(*args,plan_raw,plan["confirmation_sha256"])
    independently=native.verify(*args,plan_raw,plan["confirmation_sha256"],archive)
    assert independently==receipt
    sheets=oracle(archive,plan,receipt,index)
    assert sha(args[1])==index["source"]["sha256"] and sha(args[4])==index["template"]["sha256"]
    return {"native-demo.zip":archive,"native-demo-receipt.json":receipt,
            "qa-aggregate.json":work.canonical({"synthetic_only":True,"source_unchanged":True,"template_unchanged":True,
              "independent_receipt_equal":True,"native_artifacts":6,"sheets":sheets,"archive_bytes":len(archive),
              "wall_seconds":round(time.monotonic()-started,2),"professional_approval":False})}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    try:
        check=destination(a.out,work.require);os.close(check)
        available=int(next(x.split()[1] for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))//1024
        if available<3072:raise ValueError("Insufficient local RAM; defer synthetic QA.")
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,)*2);resource.setrlimit(resource.RLIMIT_CPU,(90,90))
        originals=demo.files();results=verify_fixture(originals)
        write_new_private_dir(a.out,originals|results)
        print(results["qa-aggregate.json"].decode())
    except (ValueError,OSError,TypeError,KeyError,AssertionError) as exc:p.exit(1,"Synthetic native QA refused: "+str(exc)[:240]+"\n")


if __name__=="__main__":main()
