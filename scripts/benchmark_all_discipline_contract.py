"""Synthetic two-level all-specialty declared documentary contract via actual APIs."""
import argparse,asyncio,collections,copy,hashlib,io,json,math,sys,time,zipfile
from pathlib import Path
import ezdxf,fitz,httpx
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.core.plan_compiler import DISCIPLINES,PAPERS,PT,PDF_COLORS
from app.core.cad_revision import proposal_id
from main import app

LEVELS=("L1","L2")
# The historical A→B→C→D fixture and aggregate are a fixed scope, not an
# alias for every role a future production compiler might admit.
LEGACY_DISCIPLINES=frozenset({"arquitectura","estructura","electricidad","alcantarillado","agua_potable","hvac","residuos","aguas_lluvias","incendios","otra"})
EXPANDED_DISCIPLINES=LEGACY_DISCIPLINES|{"calefaccion","ventilacion","gas","telecomunicaciones"}
FIXTURE_EXPECTATIONS={
    LEGACY_DISCIPLINES:{"sheets":20,"artifacts":40,"entities":76,"paths":116,"labels":38,"retained":36,"L1_sheets":10,"L2_artifacts":20},
    EXPANDED_DISCIPLINES:{"sheets":28,"artifacts":56,"entities":108,"paths":164,"labels":54,"retained":52,"L1_sheets":14,"L2_artifacts":28},
}
def sha(blob):return hashlib.sha256(blob).hexdigest()
def spec(disciplines=LEGACY_DISCIPLINES):
    assert disciplines in FIXTURE_EXPECTATIONS and disciplines <= DISCIPLINES
    special=sorted(disciplines-{"arquitectura"})
    ops=[]
    for level in LEVELS:
        ops.extend([{"id":level+"-BASE","level":level,"discipline":"arquitectura","kind":"polyline","points":[[0,0],[10,0],[10,8],[0,8]],"closed":True,"source_ref":"Synthetic explicit base geometry only"},
                    {"id":level+"-BASE-TEXT","level":level,"discipline":"arquitectura","kind":"label","at":[5,7],"text":"BASE "+level,"source_ref":"Synthetic declared label"}])
        for i,disc in enumerate(special):
            code=level+"-S"+str(i)
            y=1+i*.5
            ops.extend([{"id":code+"-P","level":level,"discipline":disc,"kind":"polyline","points":[[1,y],[2,y+.1],[3,y]],"closed":False,"source_ref":"Synthetic authored polyline; no system design"},
                        {"id":code+"-T","level":level,"discipline":disc,"kind":"label","at":[6,y],"text":"DOC "+str(i)+" "+level,"source_ref":"Synthetic authored label"}])
    return {"schema":"draft-contract/v1","project":"SYNTH TWO LEVELS","revision":"A","units":"m","paper":"A3","scale":50,"levels":list(LEVELS),"symbols":{},"operations":ops}
def unpack(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist();assert len(names)==len(set(names));return {n:z.read(n) for n in names}
def artifacts(parts):return {k:v for k,v in parts.items() if k.endswith((".dxf",".pdf"))}
def names(level,disc):return [f"planos/{level}/{disc}.{ext}" for ext in ("dxf","pdf")]
def operation(spec,level,disc,kind):return next(x for x in spec["operations"] if x["level"]==level and x["discipline"]==disc and x["kind"]==kind)
def audit(spec,parts,sheets):
    total={"sheets":0,"dxf_entities":0,"pdf_path_occurrences":0,"pdf_labels":0,"max_endpoint_error_pt":0.}
    pw,ph=PAPERS[spec["paper"]];factor=PT*1000/spec["scale"];digest=proposal_id(spec)
    for l,d in sorted(sheets):
        ops=[o for o in spec["operations"] if o["level"]==l and o["discipline"] in {"arquitectura",d}]
        expected={o["id"]:o for o in ops}
        doc=ezdxf.read(io.StringIO(parts[names(l,d)[0]].decode()));assert doc.units==6 and len(doc.modelspace())==len(expected)
        seen=set()
        for e in doc.modelspace():
            tags=e.get_xdata("ARQUITECT_DRAFT");op=expected[tags[1].value]
            assert tags[0].value==digest and tags[2].value==proposal_id(op) and tags[3].value==op["source_ref"] and op["id"] not in seen
            seen.add(op["id"]);assert e.dxf.layer=="DRAFT_"+op["discipline"].upper()+"_"+op["kind"].upper()
            if op["kind"]=="polyline":
                assert e.dxftype()=="LWPOLYLINE" and bool(e.closed)==op["closed"] and list(e.get_points("xy"))==[tuple(v) for v in op["points"]]
            else:assert e.dxftype()=="TEXT" and e.dxf.text==op["text"]
        # Known synthetic frame: labels and paths lie within authored base
        # rectangle, so exact bounds stay [0,0,10,8] throughout the exercise.
        ox=15*PT+((pw-30)*PT-10*factor)/2;oy=42*PT+((ph-75)*PT-8*factor)/2
        def point(v):return (ox+v[0]*factor,oy+(8-v[1])*factor)
        def linekey(a,b):return tuple(sorted((tuple(a),tuple(b))))
        expected_paths=[]
        for o in ops:
            if o["kind"]!="polyline":continue
            pts=[point(p) for p in o["points"]]
            if o["closed"]:pts.append(pts[0])
            expected_paths.extend(linekey(a,b) for a,b in zip(pts,pts[1:]))
        actual=[]
        with fitz.open(stream=parts[names(l,d)[1]],filetype="pdf") as pdf:
            assert len(pdf)==1;page=pdf[0];txt=page.get_text()
            assert "BORRADOR DOCUMENTAL" in txt and f"Rev {spec['revision']}" in txt
            for o in ops:
                if o["kind"]=="label":assert o["text"] in txt;total["pdf_labels"]+=1
            for path in page.get_drawings():
                color=path.get("color")
                if color is None or not any(all(abs(a-b)<.001 for a,b in zip(color,PDF_COLORS[k])) for k in {"arquitectura",d}):continue
                for item in path["items"]:
                    if item[0]=="l":actual.append(linekey(item[1],item[2]))
                    elif item[0]=="re":
                        r=item[1];p=[r.tl,r.tr,r.br,r.bl];actual.extend(linekey(a,b) for a,b in zip(p,p[1:]+p[:1]))
                    elif item[0]=="qu":
                        q=item[1];p=[q.ul,q.ur,q.lr,q.ll];actual.extend(linekey(a,b) for a,b in zip(p,p[1:]+p[:1]))
                    else:raise AssertionError("Unexpected path primitive")
            assert len(actual)==len(expected_paths),(l,d,len(actual),len(expected_paths))
            for target in expected_paths:
                distances=[max(abs(a-b) for q,p in zip(target,x) for a,b in zip(q,p)) for x in actual]
                best=min(distances);assert best<.02,(l,d,best)
                total["max_endpoint_error_pt"]=max(total["max_endpoint_error_pt"],best);actual.pop(distances.index(best))
        total["sheets"]+=1;total["dxf_entities"]+=len(expected);total["pdf_path_occurrences"]+=len(expected_paths)
    return total

async def run(disciplines=LEGACY_DISCIPLINES):
    expected_counts=FIXTURE_EXPECTATIONS[disciplines]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        def upload(name,obj):return (name,json.dumps(obj).encode(),"application/json")
        async def post(path,files,data=None,status=200):
            response=await c.post("/api/v1/plan-compiler/contract/"+path,files=files,data=data)
            assert response.status_code==status,response.text[:300];return response
        initial=spec(disciplines);start=time.perf_counter()
        preview=(await post("preview",{"spec":upload("a.json",initial)})).json()
        assert len(preview["sheets"])==expected_counts["sheets"] and all(s["bounds_m"]==[0,0,10,8] for s in preview["sheets"])
        raw=(await post("generate",{"spec":upload("a.json",initial)},{"confirmed_sha256":preview["spec_sha256"]})).content
        prior=unpack(raw);afile=artifacts(prior);assert len(afile)==expected_counts["artifacts"]
        for sheet in json.loads(prior["review.json"])["sheets"]:
            assert all(sha(prior[n])==h for n,h in sheet["files"].items())
        initial_stats=audit(initial,prior,[(l,d) for l in LEVELS for d in disciplines])
        assert initial_stats["sheets"]==expected_counts["sheets"] and initial_stats["dxf_entities"]==expected_counts["entities"]
        assert initial_stats["pdf_path_occurrences"]==expected_counts["paths"] and initial_stats["pdf_labels"]==expected_counts["labels"]
        baseline_sha=sha(raw)
        async def delta(before,after,expected,removed=set()):
            files={"baseline":upload("before.json",before),"current":upload("after.json",after)}
            review=(await post("compare",files)).json()
            actions={(s["level"],s["discipline"]):s["status"] for s in review["sheets"]}
            assert {k for k,v in actions.items() if v in ("regenerate","new_sheet")}==expected
            assert {k for k,v in actions.items() if v=="removed_sheet_review"}==removed
            assert all(v=="retain_previous_sheet" for k,v in actions.items() if k not in expected|removed)
            out=unpack((await post("regenerate",files,{"confirmed_diff_sha256":review["diff_sha256"]})).content)
            assert set(artifacts(out))=={n for l,d in expected for n in names(l,d)}
            manifest=json.loads(out["revision-review.json"])
            for s in manifest["sheets"]:
                if (s["level"],s["discipline"]) in expected:assert all(sha(out[n])==h for n,h in s["files"].items())
            assert json.loads(out["current-contract.json"])==after
            projected=copy.deepcopy(manifest)
            for sheet in projected["sheets"]:sheet.pop("files",None)
            assert projected==review and projected["diff_sha256"]==proposal_id({k:v for k,v in projected.items() if k!="diff_sha256"})
            return review,out,audit(after,out,expected)
        b=copy.deepcopy(initial);b["revision"]="B"
        operation(b,"L1","electricidad","polyline")["points"][1][1]+=.2
        operation(b,"L2","residuos","label")["text"]="DOC NEW L2"
        # Label may change width, but remains inside explicit base frame.
        changed={("L1","electricidad"),("L2","residuos")}
        b_review,b_parts,b_stats=await delta(initial,b,changed)
        assert len(b_review["operation_changes"])==2 and all(o["status"]=="changed" for o in b_review["operation_changes"])
        # Delta-only product: test overlay references original bytes, not a
        # new product assembly or an implicit issue/carry-forward action.
        overlay={**afile,**artifacts(b_parts)}
        retained=len([k for k in afile if k not in artifacts(b_parts) and overlay[k]==afile[k]])
        assert retained==expected_counts["retained"] and sha(raw)==baseline_sha
        c_spec=copy.deepcopy(b);c_spec["revision"]="C"
        operation(c_spec,"L1","arquitectura","polyline")["points"][1][1]=.2
        c_review,c_parts,c_stats=await delta(b,c_spec,{("L1",d) for d in disciplines})
        assert len(c_review["operation_changes"])==1 and c_review["operation_changes"][0]["id"]=="L1-BASE"
        allc={**overlay,**artifacts(c_parts)}
        assert sum(allc[k]==overlay[k] for k in overlay if k.startswith("planos/L2/"))==expected_counts["L2_artifacts"]
        removed=copy.deepcopy(c_spec);removed["revision"]="D";removed["operations"]=[o for o in removed["operations"] if not(o["level"]=="L2" and o["discipline"]=="otra")]
        rm_review,rm_parts,rm_stats=await delta(c_spec,removed,set(),{("L2","otra")})
        assert not artifacts(rm_parts) and all(n in allc for n in names("L2","otra"))
        assert len(rm_review["operation_changes"])==2 and all(o["status"]=="removed" for o in rm_review["operation_changes"])
        frame=copy.deepcopy(b);frame["scale"]=75
        r=(await post("compare",{"baseline":upload("a.json",initial),"current":upload("frame.json",frame)})).json()
        assert all(s["status"]=="regenerate" for s in r["sheets"])
        await post("regenerate",{"baseline":upload("a.json",initial),"current":upload("frame.json",frame)},{"confirmed_diff_sha256":b_review["diff_sha256"]},status=422)
        print(json.dumps({"synthetic_only":True,"supported_disciplines":sorted(disciplines),"initial":initial_stats,
             "specialty_only_delta":{**b_stats,"expected_changed_sheets":sorted(changed),"unchanged_prior_artifact_bytes":retained},
             "architecture_L1_delta":{**c_stats,"changed_sheets_L1":expected_counts["L1_sheets"],"unchanged_L2_artifact_bytes":expected_counts["L2_artifacts"]},
             "removed_scope":{"retired_review_flag":True,"no_artifact_deleted":True,"delta_artifacts":len(artifacts(rm_parts))},
             "changed_frame_requires_all_sheets":True,"stale_confirmation_rejected":True,"duration_seconds":time.perf_counter()-start,
             "actual_api_generate_and_regenerate":True,"contract_delta_only_no_integrated_assembly":True,"professional_approval":False},indent=2))
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expanded-14",action="store_true",help="Run the separate explicit 14-role synthetic scope; default reproduces the historical 10-role fixture.")
    asyncio.run(run(EXPANDED_DISCIPLINES if parser.parse_args().expanded_14 else LEGACY_DISCIPLINES))
