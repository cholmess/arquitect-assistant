"""Actual licensed Aalseth A/B, direct native office sheet reissue with synthetic stationery.

No rewritten model, no room anchoring, no raw source/output redistribution.
"""
import argparse,collections,copy,hashlib,io,json,math,sys,time,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
sys.path.insert(0,str(ROOT/"backend"/"tests"))
import ezdxf,fitz,ifcopenshell
from ifcopenshell.util.placement import get_local_placement,get_axis2placement
from app.core.plan_compiler import compile_plans,PT,PDF_COLORS
from app.core.ifc_products_worker import project_unit
from app.core.native_reissue import inspect_package,preview_reissue,export_reissue
from app.core.cad_revision import sha
from test_native_ifc_compiler import template

SHA_A='25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b'
SHA_B='16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3'
LEVELS=[('BASEMENT',139,'0fnU52hGXBsOesFaOVJqr6'),('LR',151,'0fnU52hGXBsOesFaOVJbrh'),('2ND FLOOR',163,'0fnU52hGXBsOesFaOVNsnd')]
NAME="Aalseth.ifc"


def frame(blob):
    model=ifcopenshell.file.from_string(blob.decode("utf-8-sig"))
    _,unit=project_unit(model)
    assert unit["status"]=="explicit" and unit["metres_per_unit"]==.3048 and len(unit["conversion_chain"])==2
    projects=model.by_type("IfcProject");assert len(projects)==1
    p=projects[0]
    contexts=[{"type":c.ContextType,"dimension":c.CoordinateSpaceDimension,
               "wcs":get_axis2placement(c.WorldCoordinateSystem).tolist(),
               "north":list(c.TrueNorth.DirectionRatios) if c.TrueNorth else None} for c in p.RepresentationContexts]
    roots=collections.Counter(r.GlobalId for r in model.by_type("IfcRoot"))
    rows=[]
    for label,step,guid in LEVELS:
        s=model.by_id(step);assert s.is_a("IfcBuildingStorey") and (s.Name,s.GlobalId)==(label,guid) and roots[guid]==1
        matrix=get_local_placement(s.ObjectPlacement).tolist();z=matrix[2][3]*.3048
        assert abs(s.Elevation*.3048-z)<1e-8
        rows.append({"level":label,"step_id":step,"guid":guid,"raw_matrix":matrix,"origin_z_m":z})
    return model,{"project_guid":p.GlobalId,"unit":unit,"contexts":contexts,"levels":rows,"ifc_space_count":len(model.by_type("IfcSpace"))}


def config(frame):
    levels=[{"level":r["level"],"section_z":r["origin_z_m"]+1.2,"band_bottom":r["origin_z_m"],"band_top":r["origin_z_m"]+2.4} for r in frame["levels"]]
    native,spec=template()
    cfg={"levels":levels,"scale":200,"paper":"A3","disciplines":{NAME:"arquitectura"},"confirm_common_coordinates":True,"room_tags":False,
         "native_titleblock":spec,"sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"DEMO-AL","project_title":"Licensed holdout",
         "office":"Synthetic template","purpose":"Documentary review only","sheets":[{"level":l["level"],"discipline":"arquitectura","sheet_id":f"A{i+1:02}",
         "title":"Existing architecture","revision":"A","date":"2026-12-29","prepared_by":"Research operator"} for i,l in enumerate(levels)]}}
    return cfg,native


def independent(package,model,digest):
    result=[]
    for sid,s in package["sheets"].items():
        dxf=package["files"][next(n for n in s["files"] if n.endswith(".dxf"))]
        pdf=package["files"][next(n for n in s["files"] if n.endswith(".pdf"))]
        doc=ezdxf.read(io.StringIO(dxf.decode()))
        assert doc.units==6 and all(e.dxftype()=="LINE" for e in doc.modelspace())
        ins=doc.layouts.get("LAMINA").query("INSERT")[0]
        names={a.dxf.tag:a.dxf.text for a in ins.attribs}
        assert names=={"ID":s["sheet_metadata"]["sheet_id"],"REV":s["sheet_metadata"]["revision"],"SCALE":"1:200"}
        lines=list(doc.modelspace().query("LINE"));assert len(lines)==s["segments"]
        # Actual source identity provenance for every line independently checked.
        steps=set()
        for line in lines:
            tags=line.get_xdata("ARQUITECT");assert tags[0].value==digest
            step=tags[2].value;e=model.by_id(step)
            assert e.GlobalId==tags[1].value and line.dxf.layer=="arquitectura_"+e.is_a().upper()
            steps.add(step)
        component=s["native_titleblock"]["content_signature_component"]
        rect=component["viewport_rect_mm"];cx,cy=component["view_center_m"]
        pw,ph=420,297;factor=1000*PT/200
        vx=(rect[0]+rect[2])/2*PT;vy=(ph-(rect[1]+rect[3])/2)*PT
        def p(v):return (vx+(v[0]-cx)*factor,vy-(v[1]-cy)*factor)
        def orient(a,b):return tuple(sorted((tuple(a),tuple(b))))
        exp=[orient(p(l.dxf.start),p(l.dxf.end)) for l in lines]
        actual=[]
        with fitz.open(stream=pdf,filetype="pdf") as f:
            page=f[0];text=page.get_text()
            assert s["sheet_metadata"]["sheet_id"] in text and s["sheet_metadata"]["revision"] in text and "1:200" in text and "BORRADOR DOCUMENTAL" in text
            for path in page.get_drawings():
                color=path.get("color")
                if color is None or any(abs(a-b)>.001 for a,b in zip(color,PDF_COLORS["arquitectura"])):continue
                for item in path["items"]:
                    if item[0]=="l":actual.append(orient(item[1],item[2]))
                    elif item[0]=="re":
                        r=item[1];q=[r.tl,r.tr,r.br,r.bl];actual.extend(orient(a,b) for a,b in zip(q,q[1:]+q[:1]))
                    else:raise ValueError("Unexpected native PDF path item.")
        # Match independent projected endpoint multisets, within 0.02 pt for
        # float serialization. Report mismatch rather than call it plot fidelity.
        bins=collections.defaultdict(list)
        for item in actual:bins[(round(item[0][0]*40),round(item[0][1]*40))].append(item)
        matches=0;errmax=0
        for item in exp:
            found=None
            # Independent 2D first-endpoint bins; test reversed endpoint
            # correspondence too, so float ordering ties cannot hide a match.
            for pair in (item,(item[1],item[0])):
                x,y=round(pair[0][0]*40),round(pair[0][1]*40)
                for dx in (-1,0,1):
                    for dy in (-1,0,1):
                        key=(x+dx,y+dy)
                        for i,c in enumerate(bins.get(key,[])):
                            err=max(abs(a-b) for p,q in zip(pair,c) for a,b in zip(p,q))
                            if err<=.02 and (found is None or err<found[0]):found=(err,key,i)
            if found:
                err,k,i=found;bins[k].pop(i);matches+=1;errmax=max(errmax,err)
        result.append({"level":sid[0],"source_elements_verified":len(steps),"dxf_line_occurrences":len(exp),
                       "pdf_line_occurrences":len(actual),"matched_pdf_endpoints":matches,
                       "unmatched_pdf_lines":sum(map(len,bins.values())),"max_matched_error_pt":errmax,
                       "exact_endpoint_multiset_within_tolerance":matches==len(exp)==len(actual),"native_pdf_emission":s.get("native_pdf_emission")})
    return result


def main(a,b):
    old=a.read_bytes();new=b.read_bytes();assert sha(old)==SHA_A and sha(new)==SHA_B and len(old)<=16*1024**2 and len(new)<=16*1024**2
    ma,fa=frame(old);mb,fb=frame(new);assert fa==fb and fa["ifc_space_count"]==0
    cfg,t=config(fa);current=copy.deepcopy(cfg)
    # Preliminary exact-content previews showed all three predeclared source
    # sheets changed; explicit research revision declaration for each.
    for sheet in current["sheet_profile"]["sheets"]:sheet["revision"]="B"
    files_a=[(NAME,old)];files_b=[(NAME,new)]
    result={"source_sha256":{"previous":SHA_A,"current":SHA_B},"source_bytes":{"previous":len(old),"current":len(new)},
            "declared_common_source_frame_exact":fa,"template":"synthetic explicit native office stationery",
            "levels":cfg["levels"],"professional_approval":False,"actual_source_revisions_not_modified":True}
    try:
        start=time.monotonic();prior=compile_plans(files_a,cfg,native_template_blob=t);result["initial_seconds"]=time.monotonic()-start
        old_package=inspect_package(prior);result["initial_oracle"]=independent(old_package,ma,SHA_A)
        start=time.monotonic();review=preview_reissue(prior,files_a,files_b,t,current);result["preview_seconds"]=time.monotonic()-start
        result["actions"]=[{"level":a["level"],"action":a["action"],"before":a.get("before_content_sha256"),"after":a.get("after_content_sha256")} for a in review["actions"]]
        start=time.monotonic();updated=export_reissue(prior,files_a,files_b,t,current,review["confirmation_sha256"]);result["export_seconds"]=time.monotonic()-start
        new_package=inspect_package(updated)
        result["reissued_oracle"]=independent(new_package,mb,SHA_B)
        copied=[a for a in review["actions"] if a["action"]=="copied_unchanged"]
        result["copied_exact_artifact_count"]=sum(len(a["before_files"]) for a in copied)
        assert all(old_package["files"][p]==new_package["files"][p] for a in copied for p in a["before_files"])
        result["native_package_bytes"]={"before":len(prior),"after":len(updated)}
        result["prior_and_current_source_bindings_exact"]=old_package["source_bindings"]=={NAME:SHA_A} and new_package["source_bindings"]=={NAME:SHA_B}
        result["independent_native_pdf_endpoint_proof_passed"]=all(x["exact_endpoint_multiset_within_tolerance"] for x in result["initial_oracle"]+result["reissued_oracle"])
        result["status"]="actual_reissue_completed_pdf_endpoint_proof_failed" if not result["independent_native_pdf_endpoint_proof_passed"] else ("actual_reissue_complete_no_unchanged_sheets" if not copied else "actual_selective_reissue_complete")
    except (ValueError,RuntimeError,AssertionError) as exc:
        result["status"]="abstained"
        result["refusal"]=str(exc)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("previous",type=Path);p.add_argument("current",type=Path);args=p.parse_args()
    print(json.dumps(main(args.previous,args.current),indent=2,allow_nan=False))
