"""Local-only native first draft from one exact dedicated selected IFC view.

No ordinary source/portal limits are changed. Separate typed plan, archive and
receipt; only exact selected geometry is supplied to the existing native
writer. Partial scope is visibly declared in the reviewed office stationery.
"""
import io
import os
from pathlib import Path
import struct
import sys
import zipfile

from app.core import large_selected_ifc_views as views
from app.core import drawing_production_work_order as work, plan_compiler as compiler
from app.core import declared_ifc_native as native, office_sheet_composition as office
from app.core import native_model_evidence as model_evidence, cad_execution
from app.core.cad_revision import proposal_id,sha
from app.core.cad_base import MAX_DXF
from app.core.sheet_profile import validate_profile
from app.core.ifc_runtime import IFCWorkerError,_capture_worker

RECIPE="large-selected-ifc-native-recipe/v1"
PLAN="large-selected-ifc-native-plan/v1"
ARCHIVE="large-selected-ifc-native-draft/v1"
RECEIPT="large-selected-ifc-native-receipt/v1"
PARTIAL_SCOPE="PARTIAL SELECTED OCCURRENCES"
MAX_SOURCE=views.MAX_SOURCE
MAX_INVENTORY=views.MAX_INVENTORY
MAX_DECLARATION=views.MAX_DECLARATION
MAX_RECIPE=512*1024
MAX_PLAN=2*1024**2
MAX_ARCHIVE=native.MAX_ARCHIVE
MAX_EXPANDED=native.MAX_EXPANDED
MAX_RECEIPT=128*1024
MAX_TOTAL_INPUT=166*1024**2
LIMITATIONS=[
 "Separate local experimental native first draft of one exact explicitly selected authored IFC view. Not whole-level, system, room coverage, or ordinary native reissue input.",
 "Original source, inventory, exact selection/frame declaration and plan are independently replayed for each execution and verification. Native kernel iterator is requested only for selected represented occurrences; internal dependencies may still be evaluated.",
 "Selected omissions and all nonselected identities are evidence, not geometry comparison or technical judgment. No automatic context, source transforms, installation design, quantities, safety, supervision or professional approval.",
 "Actual editable DXF source SHA/GUID/STEP/class and endpoint multiset, reviewed office template, paper and viewport, and actual PDF endpoint/stationery proof. Not CAD plot/pixel equivalence or writer byte reproduction.",
 "Partial scope visibly stated in the explicit purpose field. No source rewriting, authority, alignment, issue, submission, signature or historical reissue compatibility.",
]
require=work.require


def recipe_inputs(name,blob,inventory_raw,declaration_raw,template,recipe_raw):
    src=views.source(name,blob)
    require(all(isinstance(raw,bytes) and 0<len(raw)<=cap for raw,cap in
                [(inventory_raw,MAX_INVENTORY),(declaration_raw,MAX_DECLARATION),(template,MAX_DXF)]),
            "Exact bounded source inventory/declaration/template required.")
    c=work.decode(recipe_raw,MAX_RECIPE)
    require(work.exact(c,("schema","recipe_id","source","inventory_raw","declaration_raw","native_template",
                         "paper","scale","native_titleblock","sheet_profile","view_id")) and c["schema"]==RECIPE
            and work.token(c["recipe_id"]) and c["source"]==src and c["inventory_raw"]==work.ident(inventory_raw)
            and c["declaration_raw"]==work.ident(declaration_raw),"Exact explicit selected native recipe required.")
    ti=work.source_identity(c["native_template"],".dxf",MAX_DXF)
    require(work.ident(template)=={"bytes":ti["bytes"],"sha256":ti["sha256"]},"Exact selected native stationery changed.")
    require(isinstance(c["paper"],str) and c["paper"] in compiler.PAPERS and type(c["scale"]) is int
            and c["scale"] in (20,25,50,75,100,150,200,250,500),"Explicit supported native paper and scale required.")
    d=work.decode(declaration_raw,MAX_DECLARATION)
    require(d.get("schema")==views.DECLARATION and isinstance(d.get("view"),dict)
            and c["view_id"]==d["view"].get("view_id") and isinstance(c["view_id"],str)
            and views.TOKEN.fullmatch(c["view_id"]),"Exact single declared view binding required.")
    v=d["view"];role=v.get("palette_role")
    require(isinstance(role,str) and role in compiler.COLORS,"Explicit presentation palette required.")
    spec=c["native_titleblock"]
    require(isinstance(spec,dict) and isinstance(spec.get("request"),dict)
            and spec["request"].get("source_sha256")==ti["sha256"],"Exact reviewed native template specification required.")
    profile=c["sheet_profile"]
    require(isinstance(profile,dict) and isinstance(profile.get("sheets"),list) and len(profile["sheets"])==1
            and isinstance(profile["sheets"][0],dict) and profile.get("purpose")==PARTIAL_SCOPE,
            "One exact sheet register and explicitly visible partial scope required.")
    level=profile["sheets"][0].get("level")
    require(isinstance(level,str) and 1<=len(level)<=40 and level.isprintable(),"Explicit short level alias required.")
    metas=validate_profile(profile,{level},{role})
    require(len(metas)==1,"Exactly one explicit sheet metadata row required.")
    meta=next(iter(metas.values()))
    from app.core.office_titleblock import APPROVAL
    require(all(not APPROVAL.search(value) for value in meta.values() if isinstance(value,str)),
            "Approval/signature declarations are not admitted in a selected partial draft.")
    return c,meta


def prepare(name,blob,inventory_raw,declaration_raw,template,recipe_raw):
    c,meta=recipe_inputs(name,blob,inventory_raw,declaration_raw,template,recipe_raw)
    spec=c["native_titleblock"]
    template_checked=office.prepare_compiler_template(template,spec,compiler.PAPERS[c["paper"]])
    roles,preview=template_checked
    require("purpose" in roles,"Selected partial scope requires an actual editable purpose field in the template.")
    purpose=[e for e in preview["template"]["entities"] if e["kind"]=="ATTDEF" and e["role"]=="purpose"]
    require(len(purpose)==1 and purpose[0]["value"]==PARTIAL_SCOPE,
            "The reviewed original template sample must explicitly contain the partial scope purpose value.")
    proof_raw,elements=views.prepare(name,blob,inventory_raw,declaration_raw)
    proof=work.decode(proof_raw,views.MAX_PLAN)
    require(proof["schema"]==views.PLAN and proof["source"]==c["source"] and proof["view"]["view_id"]==c["view_id"]
            and proof["inventory_raw"]==c["inventory_raw"] and proof["declaration_raw"]==c["declaration_raw"],
            "Selected source preparation did not reproduce exact recipe inputs.")
    sheets=[];prepared=[];blockers=[]
    if not elements:
        blockers.append({"view_id":c["view_id"],"reason":"no_selected_geometry_emitted"})
    else:
        require(proof["status"]=="ready_for_selected_native_preparation","Source geometry preparation blocked.")
        v=proof["view"];extent=compiler.bounds(elements);segments=sum(len(e["segments"]) for e in elements)
        require(0<segments==proof["counts"]["segments"]<=views.MAX_SEGMENTS,"Selected native segment count changed.")
        sheet_native=office.compiler_sheet(spec,template_checked,meta,c["scale"])
        component=sheet_native["content_signature_component"]
        component["view_center_m"]=[(extent[0]+extent[2])/2,(extent[1]+extent[3])/2]
        rect=component["viewport_rect_mm"]
        require((extent[2]-extent[0])*1000/c["scale"]<=rect[2]-rect[0]-1
                and (extent[3]-extent[1])*1000/c["scale"]<=rect[3]-rect[1]-1,
                "Selected partial geometry does not fit declared scale/viewport.")
        s={"view_id":v["view_id"],"palette_role":v["palette_role"],"sheet_metadata":meta,"storey":v["storey"],
           "primary_view":v,"extent_m":extent,"segments":segments,"element_occurrences":len(elements),
           "native_component":component,"native_model_sha256":model_evidence.expected_model_sha256(elements,[]),
           "source_tagged_endpoint_sha256":native.tagged_endpoint_hash(elements),
           "paths":native.sheet_paths(v["view_id"],meta["sheet_id"])}
        sheets.append(s);prepared.append((s,elements,sheet_native))
    p={"schema":PLAN,"status":"blocked" if blockers else "ready_for_exact_selected_native_confirmation",
       "recipe_id":c["recipe_id"],"recipe_raw":work.ident(recipe_raw),"source":c["source"],
       "inventory_raw":c["inventory_raw"],"declaration_raw":c["declaration_raw"],"native_template":c["native_template"],
       "paper":c["paper"],"scale":c["scale"],"native_titleblock":spec,"geometry_proof":proof,
       "geometry_proof_raw":work.ident(proof_raw),"sheets":sheets,"blockers":blockers,
       "professional_approval":False,"design_inferred":False,"alignment_verified":False,"drawing_written":False,
       "limitations":LIMITATIONS}
    p["confirmation_sha256"]=proposal_id(p)
    raw=work.canonical(p);require(len(raw)<=MAX_PLAN,"Selected native layout plan exceeds local cap.")
    return raw,p,prepared


def plan(*args):
    return prepare(*args)[0]


def confirmed(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation):
    p=work.decode(plan_raw,MAX_PLAN)
    require(isinstance(p,dict) and p.get("schema")==PLAN and p.get("status")=="ready_for_exact_selected_native_confirmation"
            and work.canonical(p)==plan_raw and p.get("recipe_raw")==work.ident(recipe_raw) and p.get("source")==views.source(name,blob)
            and p.get("inventory_raw")==work.ident(inventory_raw) and p.get("declaration_raw")==work.ident(declaration_raw)
            and p.get("native_template",{}).get("sha256")==sha(template)
            and work.digest(confirmation) and p.get("confirmation_sha256")==confirmation==proposal_id(
                {k:v for k,v in p.items() if k!="confirmation_sha256"}),
            "Exact unblocked selected native plan and confirmation required; inputs changed.")
    raw,expected,prepared=prepare(name,blob,inventory_raw,declaration_raw,template,recipe_raw)
    require(raw==plan_raw,"Exact selected native source plan changed during original replay.")
    return expected,prepared


def manifest_header(p,plan_raw):
    return {"schema":ARCHIVE,"status":"received_documentary_review_required","recipe_raw":p["recipe_raw"],
            "plan_raw":work.ident(plan_raw),"confirmation_sha256":p["confirmation_sha256"],"source":p["source"],
            "inventory_raw":p["inventory_raw"],"declaration_raw":p["declaration_raw"],"native_template":p["native_template"],
            "geometry_proof":p["geometry_proof"],"geometry_proof_raw":p["geometry_proof_raw"],
            "paper":p["paper"],"scale":p["scale"],"partial_scope":PARTIAL_SCOPE,
            "professional_approval":False,"design_inferred":False,"alignment_verified":False,
            "legacy_reissue_compatible":False,"limitations":LIMITATIONS}


def _render(p,prepared,plan_raw):
    from app.core.cad_base import read_document
    from app.core.native_pdf_vectors import verify as verify_vectors
    require(len(prepared)==1,"Exactly one selected native sheet required.")
    s,elems,layout=prepared[0];m=s["sheet_metadata"];v=s["primary_view"]
    dxf=compiler.generate_dxf(elems,s["extent_m"],m["level"],s["palette_role"],p["scale"],p["paper"],
                              sheet_meta=m,native=layout)
    dxf,audit=office.compose_generated_dxf(dxf,layout)
    pdf=compiler.generate_pdf(elems,s["extent_m"],m["level"],s["palette_role"],p["scale"],v["plane_z"],
                              v["band_bottom"],v["band_top"],p["paper"],sheet_meta=m,native=layout,exact_native_vectors=True)
    marker=verify_vectors(pdf,read_document(dxf),s["native_component"],compiler.PAPERS[p["paper"]],expected_palette_only=True)
    paths=s["paths"];files={paths[0]:dxf,paths[1]:pdf}
    manifest={**manifest_header(p,plan_raw),"sheets":[{**s,"files":{n:sha(b) for n,b in files.items()},
                                                      "native_titleblock":audit,"native_pdf_emission":marker}]}
    files["manifest.json"]=work.canonical(manifest)
    require(len(files["manifest.json"])<=native.legacy.MAX_JSON and sum(map(len,files.values()))<=MAX_EXPANDED,
            "Selected native archive expanded limit exceeded.")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
    raw=out.getvalue();require(len(raw)<=MAX_ARCHIVE,"Selected native archive limit exceeded.")
    return raw


def _receipt_header(p,plan_raw,archive):
    return {"schema":RECEIPT,"status":"received_documentary_review_required","source":p["source"],
            "native_template":p["native_template"],"recipe_raw":p["recipe_raw"],"inventory_raw":p["inventory_raw"],
            "declaration_raw":p["declaration_raw"],"plan_raw":work.ident(plan_raw),"archive":work.ident(archive),
            "confirmation_sha256":p["confirmation_sha256"],"geometry_proof_raw":p["geometry_proof_raw"],
            "geometry_proof_sha256":p["geometry_proof"]["proof_sha256"],"partial_scope":PARTIAL_SCOPE,
            "source_tagged_endpoints_rechecked":True,"native_artifacts_semantically_rechecked":True,
            "source_plan_reproduced":False,"pre_titleblock_source_dxf_hash_reproduced":False,
            "archive_bytes_reproduced":False,"professional_approval":False,"authorship_authenticated":False,
            "alignment_verified":False,"design_inferred":False,"legacy_reissue_compatible":False,
            "submission_performed":False,"limitations":LIMITATIONS}


def verify_isolated(archive,template,p,plan_raw):
    require(isinstance(archive,bytes) and 22<len(archive)<=MAX_ARCHIVE and isinstance(template,bytes)
            and 0<len(template)<=MAX_DXF,"Bounded selected native archive/template required.")
    frame=work.canonical({"plan":p,"plan_raw":work.ident(plan_raw),"sizes":[len(template),len(archive)]})
    require(len(frame)<=MAX_PLAN+1024,"Selected native verifier header exceeds cap.")
    require(cad_execution._WORKER_SLOTS.acquire(blocking=False),"Native document verifier busy.")
    try:
        cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("large_selected_ifc_native_verify_worker.py")),str(os.getpid())]
        reply=_capture_worker(cmd,struct.pack("!I",len(frame))+frame+template+archive,120,MAX_RECEIPT+1)
    except IFCWorkerError as exc:
        raise ValueError("Bounded selected native artifact verification failed.") from exc
    finally:cad_execution._WORKER_SLOTS.release()
    require(bool(reply),"Selected native verifier returned no proof.")
    r=work.decode(bytes(reply[1:]),MAX_RECEIPT)
    if reply[:1]==b"E":raise ValueError(r.get("error","Native artifact verification failed."))
    header=_receipt_header(p,plan_raw,archive);s=p["sheets"][0]
    require(reply[:1]==b"J" and work.exact(r,(*header,"manifest_sha256","sheet","counts","receipt_sha256"))
            and work.canonical({k:r[k] for k in header})==work.canonical(header)
            and r["receipt_sha256"]==proposal_id({k:v for k,v in r.items() if k!="receipt_sha256"})
            and work.digest(r["manifest_sha256"]) and work.exact(r["sheet"],("view_id","sheet_id","segments",
            "source_tagged_endpoint_sha256","files","native_pdf_emission")),"Unexpected selected native verification receipt.")
    checked=r["sheet"]
    from app.core.native_pdf_vectors import valid_marker
    require(checked["view_id"]==s["view_id"] and checked["sheet_id"]==s["sheet_metadata"]["sheet_id"]
            and type(checked["segments"]) is int and checked["segments"]==s["segments"]
            and checked["source_tagged_endpoint_sha256"]==s["source_tagged_endpoint_sha256"]
            and isinstance(checked["files"],dict) and set(checked["files"])==set(s["paths"])
            and all(work.digest(x) for x in checked["files"].values())
            and valid_marker(checked["native_pdf_emission"],s["segments"])
            and work.canonical(r["counts"])==work.canonical({"verified_sheets":1,"verified_artifacts":2,
            "source_tagged_segments":s["segments"]}),"Selected native receipt sheet/counts contradict exact plan.")
    return bytes(reply[1:])


def _source_replayed_receipt(raw):
    r=work.decode(raw,MAX_RECEIPT);r["source_plan_reproduced"]=True
    r["receipt_sha256"]=proposal_id({k:v for k,v in r.items() if k!="receipt_sha256"})
    return work.canonical(r)


def execute_with_receipt(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation):
    p,prepared=confirmed(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation)
    archive=_render(p,prepared,plan_raw)
    return archive,_source_replayed_receipt(verify_isolated(archive,template,p,plan_raw))


def execute(*args):
    return execute_with_receipt(*args)[0]


def verify(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation,archive):
    p,_=confirmed(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation)
    return _source_replayed_receipt(verify_isolated(archive,template,p,plan_raw))
