"""Typed local native drafts from one exact IFC and explicit source views.

Reuses ordinary source geometry, native sheet writers and independent artifact
guards. Not a legacy native IFC reissue archive, design, alignment or approval.
"""
import io
import json
import os
from pathlib import Path
import struct
import sys
import zipfile

from app.core import declared_ifc_views as views, drawing_production_work_order as work, declared_ifc_tag_labels as tag_labels
from app.core import plan_compiler as compiler, office_sheet_composition as office
from app.core import native_reissue as legacy, native_model_evidence as model_evidence
from app.core import cad_execution
from app.core.cad_base import MAX_DXF
from app.core.cad_revision import proposal_id, sha
from app.core.sheet_profile import validate_profile
from app.core.ifc_runtime import _capture_worker,IFCWorkerError

RECIPE="declared-ifc-native-recipe/v1"
PLAN="declared-ifc-native-plan/v1"
ARCHIVE="declared-ifc-native-draft/v1"
RECEIPT="declared-ifc-native-receipt/v1"
TAG_PLAN="declared-ifc-native-literal-tags-plan/v1"
TAG_ARCHIVE="declared-ifc-native-literal-tags-draft/v1"
TAG_RECEIPT="declared-ifc-native-literal-tags-receipt/v1"
MAX_RECIPE=512*1024
MAX_PLAN=2*1024*1024
MAX_RECEIPT=128*1024
MAX_ARCHIVE=legacy.MAX_ARCHIVE
MAX_EXPANDED=legacy.MAX_EXPANDED
MAX_SEGMENTS=250000
LIMITATIONS=[
    "One exact source, separately declared view scopes and explicit presentation palette roles; no classification, duplicate source, discipline inference, or automatic context.",
    "Whole-source bounded extraction is filtered against independent original direct-storey identity inventory. Explicit section or clipped-band silhouettes are not whole-object coverage, installation design, engineering, alignment or quantities.",
    "Sheets of each storey use the same selected-geometry presentation extent and declared scale. Original coordinates remain SI with no source transforms. Context is explicitly declared and must share storey and reference plane.",
    "Independent actual DXF source-tagged endpoint/model, paper/titleblock/viewport and PDF endpoint/stationery proof; not CAD plot/pixel equivalence, raw writer byte reproduction, authorship or professional approval.",
    "Typed first draft only; not an ordinary native IFC package or supported historical reissue input. No submission, issue or original mutation."
]
require=work.require


def recipe_inputs(name,blob,inventory_raw,declaration_raw,template,recipe_raw):
    require(isinstance(inventory_raw,bytes) and 0<len(inventory_raw)<=views.MAX_JSON
            and isinstance(declaration_raw,bytes) and 0<len(declaration_raw)<=views.MAX_DECLARATION,
            "Inventory/declaration byte cap exceeded.")
    c=work.decode(recipe_raw,MAX_RECIPE)
    keys={"schema","recipe_id","source","inventory_raw","declaration_raw","native_template",
          "paper","scale","native_titleblock","sheet_profile","view_bindings"}
    require(isinstance(c,dict) and set(c) in (keys,keys|{"literal_tag_labels"})
            and c["schema"]==RECIPE and work.token(c["recipe_id"]),"Explicit native source-view recipe required.")
    require(c["source"]==views._source(name,blob) and c["inventory_raw"]==work.ident(inventory_raw)
            and c["declaration_raw"]==work.ident(declaration_raw),"Recipe source/inventory/declaration changed.")
    t=work.source_identity(c["native_template"],".dxf",MAX_DXF)
    require(isinstance(template,bytes) and work.ident(template)=={"bytes":t["bytes"],"sha256":t["sha256"]},"Exact native template changed.")
    require(isinstance(c["paper"],str) and c["paper"] in compiler.PAPERS and type(c["scale"]) is int
            and c["scale"] in (20,25,50,75,100,150,200,250,500),"Explicit supported native paper and scale required.")
    spec=c["native_titleblock"]
    require(isinstance(spec,dict) and isinstance(spec.get("request"),dict) and spec["request"].get("source_sha256")==t["sha256"],
            "Exact titleblock recipe/source required.")
    d=work.decode(declaration_raw,views.MAX_DECLARATION)
    require(isinstance(d,dict) and d.get("schema")==views.DECLARATION and isinstance(d.get("views"),list)
            and 1<=len(d["views"])<=views.MAX_VIEWS,"Explicit view declaration required.")
    byid={}
    for v in d["views"]:
        key=v["view_id"]
        require(isinstance(key,str) and views.TOKEN.fullmatch(key) and key.casefold() not in {x.casefold() for x in byid},
                "Duplicate or invalid view ID.")
        byid[key]=v
    bindings=c["view_bindings"]
    require(isinstance(bindings,list) and len(bindings)==len(byid),"An explicit sheet/presentation binding per view is required.")
    roles={};sheetids=set()
    for b in bindings:
        require(work.exact(b,("view_id","palette_role","sheet_id","context_view_ids")) and isinstance(b["view_id"],str)
                and b["view_id"] in byid and b["view_id"] not in roles and isinstance(b["palette_role"],str)
                and b["palette_role"] in compiler.COLORS and b["palette_role"] not in roles.values()
                and isinstance(b["sheet_id"],str) and b["sheet_id"].casefold() not in sheetids,
                "Explicit unique primary view, presentation palette and sheet ID required.")
        roles[b["view_id"]]=b["palette_role"];sheetids.add(b["sheet_id"].casefold())
        ids=b["context_view_ids"]
        require(isinstance(ids,list) and len(ids)<len(byid) and all(isinstance(x,str) and x in byid and x!=b["view_id"] for x in ids)
                and len(set(ids))==len(ids),"Context views must be explicitly distinct declared source views.")
        v=byid[b["view_id"]]
        require(all(byid[x]["storey"]==v["storey"] and byid[x]["plane_z"]==v["plane_z"] for x in ids),
                "Context view must share exact storey and reference plane.")
    require(set(roles)==set(byid),"Incomplete view bindings.")
    for b in bindings:
        colors=[compiler.PDF_COLORS[roles[x]] for x in [b["view_id"],*b["context_view_ids"]]]
        require(all(any(abs(a-b)>=.002 for a,b in zip(c,other)) for i,c in enumerate(colors) for other in colors[i+1:]),
                "Ambiguous overlapping PDF palette roles within one explicitly declared sheet; choose distinguishable roles or separate sheets.")
    profile=c["sheet_profile"]
    require(isinstance(profile,dict) and isinstance(profile.get("sheets"),list) and len(profile["sheets"])==len(bindings),
            "An explicit sheet register row per view is required.")
    levels={s["level"] for s in profile["sheets"]}
    require(all(isinstance(x,str) and 1<=len(x)<=40 and x.isprintable() for x in levels),"Explicit short level alias required.")
    metas=validate_profile(profile,levels,set(roles.values()))
    from app.core.office_titleblock import APPROVAL
    require(all(not APPROVAL.search(value) for meta in metas.values() for value in meta.values() if isinstance(value,str)),
            "Approval/signature declarations are not admitted in a native draft sheet register.")
    bysheet={m["sheet_id"]:m for m in metas.values()}
    alias={};reverse={}
    for b in bindings:
        m=bysheet.get(b["sheet_id"]);require(m and m["discipline"]==b["palette_role"],"Sheet register does not reproduce explicit palette binding.")
        sid=byid[b["view_id"]]["storey"]["step_id"];label=m["level"]
        require(alias.get(sid,label)==label and reverse.get(label.casefold(),sid)==sid,"Sheet level aliases must consistently bind exact source storey IDs.")
        alias[sid]=label;reverse[label.casefold()]=sid
    return c,byid,roles,bysheet


def tagged_endpoint_hash(elements):
    """Source hash + GUID + STEP + class layer + endpoint multiset."""
    records=[]
    for e in elements:
        layer=e["discipline"]+"_"+e["type"].upper()
        for a,b in e["segments"]:
            records.append([layer,e["source_sha256"],e["guid"],e["step_id"],*sorted((model_evidence._point(a),model_evidence._point(b)))])
    require(0<len(records)<=MAX_SEGMENTS,"Native sheet segment limit or empty primary scope.")
    return proposal_id(sorted(records))


def sheet_paths(view_id,sheet_id):
    prefix=f"views/{view_id}/{sheet_id}"
    return [prefix+".dxf",prefix+".pdf"]


def prepare(name,blob,inventory_raw,declaration_raw,template,recipe_raw):
    c,byid,roles,bysheet=recipe_inputs(name,blob,inventory_raw,declaration_raw,template,recipe_raw)
    proof_raw,geometry=views.prepare(name,blob,inventory_raw,declaration_raw);proof=json.loads(proof_raw)
    per_view={v["view"]["view_id"]:v for v in proof["views"]}
    labelled="literal_tag_labels" in c
    label_evidence,byview=(tag_labels.selections(name,blob,c["literal_tag_labels"],geometry) if labelled else (None,{}))
    elems={k:[{**row,"discipline":roles[k],"source_sha256":c["source"]["sha256"]} for row in rows] for k,rows in geometry.items()}
    blockers=[{"view_id":k,"reason":"no_primary_selected_geometry_emitted"} for k,v in elems.items() if not v]
    plan_sheets=[];prepared_sheets=[];total=0
    if not blockers:
        validated=office.prepare_compiler_template(template,c["native_titleblock"],compiler.PAPERS[c["paper"]])
        # A consistent presentation extent for each original storey; this is
        # derived from explicitly selected occurrences, not a source transform.
        ext={}
        for k,rows in elems.items():
            sid=byid[k]["storey"]["step_id"];bbox=compiler.bounds(rows)
            if sid in ext:
                a=ext[sid];ext[sid]=[min(a[0],bbox[0]),min(a[1],bbox[1]),max(a[2],bbox[2]),max(a[3],bbox[3])]
            else:ext[sid]=bbox
        for b in c["view_bindings"]:
            k=b["view_id"];v=byid[k];m=bysheet[b["sheet_id"]];keys=[k,*b["context_view_ids"]]
            elements=[e for view_id in keys for e in elems[view_id]]
            extent=ext[v["storey"]["step_id"]];segments=sum(len(e["segments"]) for e in elements);total+=segments
            require(total<=MAX_SEGMENTS,"Combined native output segments exceed ordinary package limit.")
            native=office.compiler_sheet(c["native_titleblock"],validated,m,c["scale"])
            component=native["content_signature_component"];component["view_center_m"]=[(extent[0]+extent[2])/2,(extent[1]+extent[3])/2]
            rect=component["viewport_rect_mm"]
            require((extent[2]-extent[0])*1000/c["scale"]<=rect[2]-rect[0]-1 and
                    (extent[3]-extent[1])*1000/c["scale"]<=rect[3]-rect[1]-1,"Selected geometry does not fit declared scale/viewport.")
            plan_sheet={"view_id":k,"context_view_ids":b["context_view_ids"],"palette_role":b["palette_role"],"sheet_metadata":m,
                        "storey":v["storey"],"primary_view":v,"extent_m":extent,
                        "view_occurrence_evidence":[{"view_id":x,"palette_role":roles[x],"counts":per_view[x]["counts"],
                                                     "view_proof_sha256":proposal_id(per_view[x])} for x in keys],
                        "segments":segments,"element_occurrences":len(elements),"native_component":component,
                        "native_model_sha256":model_evidence.expected_model_sha256(elements,[]),
                        "source_tagged_endpoint_sha256":tagged_endpoint_hash(elements),"paths":sheet_paths(k,m["sheet_id"])}
            if labelled:plan_sheet["literal_tag_labels"]=tag_labels.validate_layout(byview.get(k,[]),component)
            plan_sheets.append(plan_sheet);prepared_sheets.append((plan_sheet,elements,native))
    p={"schema":TAG_PLAN if labelled else PLAN,"status":"blocked" if blockers else "ready_for_exact_native_draft_confirmation","recipe_id":c["recipe_id"],
       "recipe_raw":work.ident(recipe_raw),"source":c["source"],"inventory_raw":c["inventory_raw"],"declaration_raw":c["declaration_raw"],
       "native_template":c["native_template"],"paper":c["paper"],"scale":c["scale"],"native_titleblock":c["native_titleblock"],
       "geometry_proof":proof,"sheets":plan_sheets,"blockers":blockers,"professional_approval":False,
       "design_inferred":False,"alignment_verified":False,"drawing_written":False,"limitations":LIMITATIONS}
    if labelled:p["literal_tag_label_evidence"]=label_evidence
    p["confirmation_sha256"]=proposal_id(p)
    raw=work.canonical(p);require(len(raw)<=MAX_PLAN,"Native view plan exceeds local cap.")
    return raw,p,prepared_sheets


def plan(name,blob,inventory_raw,declaration_raw,template,recipe_raw):
    return prepare(name,blob,inventory_raw,declaration_raw,template,recipe_raw)[0]


def confirmed(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation):
    p=work.decode(plan_raw,MAX_PLAN)
    require(isinstance(p,dict) and p.get("schema") in (PLAN,TAG_PLAN) and p.get("recipe_raw")==work.ident(recipe_raw)
            and p.get("source")==views._source(name,blob) and p.get("inventory_raw")==work.ident(inventory_raw)
            and p.get("declaration_raw")==work.ident(declaration_raw) and p.get("native_template",{}).get("sha256")==sha(template),
            "Exact native draft plan inputs changed.")
    require(p.get("status")=="ready_for_exact_native_draft_confirmation" and work.digest(confirmation)
            and p.get("confirmation_sha256")==confirmation==proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"}),
            "Exact unblocked plan confirmation required.")
    raw,expected,prepared=prepare(name,blob,inventory_raw,declaration_raw,template,recipe_raw)
    require(raw==plan_raw,"Exact native source-view plan changed.")
    return expected,prepared


def manifest_header(p,plan_raw):
    header={"schema":TAG_ARCHIVE if p["schema"]==TAG_PLAN else ARCHIVE,"status":"received_documentary_review_required","recipe_raw":p["recipe_raw"],"plan_raw":work.ident(plan_raw),
            "confirmation_sha256":p["confirmation_sha256"],"source":p["source"],"inventory_raw":p["inventory_raw"],
            "declaration_raw":p["declaration_raw"],"native_template":p["native_template"],"geometry_proof_sha256":p["geometry_proof"]["proof_sha256"],
            "paper":p["paper"],"scale":p["scale"],"professional_approval":False,"design_inferred":False,
            "alignment_verified":False,"legacy_reissue_compatible":False,"limitations":LIMITATIONS}
    if p["schema"]==TAG_PLAN:header["literal_tag_label_evidence"]=p["literal_tag_label_evidence"]
    return header


def _render(p,prepared,plan_raw):
    from app.core.cad_base import read_document
    from app.core.native_pdf_vectors import verify as verify_vectors
    files={};sheets=[]
    for s,elements,native in prepared:
        m=s["sheet_metadata"];v=s["primary_view"];scale=p["scale"];paper=p["paper"]
        dxf=compiler.generate_dxf(elements,s["extent_m"],m["level"],s["palette_role"],scale,paper,
                                  sheet_meta=m,native=native)
        labels=s.get("literal_tag_labels",[])
        if labels:dxf=tag_labels.append_dxf(dxf,labels)
        dxf,audit=office.compose_generated_dxf(dxf,native)
        pdf=compiler.generate_pdf(elements,s["extent_m"],m["level"],s["palette_role"],scale,v["plane_z"],v["band_bottom"],v["band_top"],
                                  paper,sheet_meta=m,native=native,exact_native_vectors=True)
        if labels:pdf=tag_labels.append_pdf(pdf,labels,s["native_component"],compiler.PAPERS[paper])
        marker=verify_vectors(pdf,read_document(dxf),s["native_component"],compiler.PAPERS[paper],expected_palette_only=True)
        paths=s["paths"];files.update({paths[0]:dxf,paths[1]:pdf})
        sheets.append({**s,"files":{paths[0]:sha(dxf),paths[1]:sha(pdf)},"native_titleblock":audit,"native_pdf_emission":marker})
    manifest={**manifest_header(p,plan_raw),"sheets":sheets}
    files["manifest.json"]=work.canonical(manifest)
    require(len(files["manifest.json"])<=legacy.MAX_JSON and sum(map(len,files.values()))<=MAX_EXPANDED,"Native draft expanded cap exceeded.")
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,data)
    raw=stream.getvalue();require(len(raw)<=MAX_ARCHIVE,"Native draft archive cap exceeded.")
    return raw


def verify_isolated(archive,template,p,plan_raw):
    require(isinstance(archive,bytes) and 22<len(archive)<=MAX_ARCHIVE and isinstance(template,bytes) and 0<len(template)<=MAX_DXF,
            "Native draft/template outside verification cap.")
    expected=work.canonical({"plan":p,"plan_raw":work.ident(plan_raw),"sizes":[len(template),len(archive)]})
    require(len(expected)<=MAX_PLAN+1024,"Native verification framing cap exceeded.")
    require(cad_execution._WORKER_SLOTS.acquire(blocking=False),"Native document verifier busy.")
    try:
        cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("declared_ifc_native_verify_worker.py")),str(os.getpid())]
        reply=_capture_worker(cmd,struct.pack("!I",len(expected))+expected+template+archive,120,MAX_RECEIPT+1)
    except IFCWorkerError as exc:
        raise ValueError("Bounded native view artifact verification failed.") from exc
    finally:cad_execution._WORKER_SLOTS.release()
    require(bool(reply),"Native view verifier returned no proof.")
    data=work.decode(bytes(reply[1:]),MAX_RECEIPT)
    if reply[:1]==b"E":raise ValueError(data.get("error","Native view artifact verification failed."))
    require(reply[:1]==b"J" and isinstance(data,dict) and data.get("schema")== (TAG_RECEIPT if p["schema"]==TAG_PLAN else RECEIPT) and data.get("status")=="received_documentary_review_required"
            and data.get("archive")==work.ident(archive) and data.get("plan_raw")==work.ident(plan_raw)
            and data.get("receipt_sha256")==proposal_id({k:v for k,v in data.items() if k!="receipt_sha256"})
            and all(data.get(k)==p[k] for k in ("source","native_template","recipe_raw","inventory_raw","declaration_raw","confirmation_sha256"))
            and data.get("geometry_proof_sha256")==p["geometry_proof"]["proof_sha256"] and work.digest(data.get("manifest_sha256"))
            and all(data.get(k) is True for k in ("source_tagged_endpoints_rechecked","native_artifacts_semantically_rechecked"))
            and all(data.get(k) is False for k in ("pre_titleblock_source_dxf_hash_reproduced","archive_bytes_reproduced","professional_approval",
                    "authorship_authenticated","alignment_verified","design_inferred","legacy_reissue_compatible","submission_performed","source_plan_reproduced"))
            and data.get("limitations")==LIMITATIONS and isinstance(data.get("sheets"),list) and len(data["sheets"])==len(p["sheets"]),
            "Invalid native view verification receipt.")
    for s,expected in zip(data["sheets"],p["sheets"]):
        require(s["view_id"]==expected["view_id"] and s["context_view_ids"]==expected["context_view_ids"]
                and s["sheet_id"]==expected["sheet_metadata"]["sheet_id"] and s["source_tagged_endpoint_sha256"]==expected["source_tagged_endpoint_sha256"]
                and s["segments"]==expected["segments"] and set(s["files"])==set(expected["paths"]) and all(work.digest(v) for v in s["files"].values()),
                "Native view receipt sheet inventory contradicts plan.")
    counts={"verified_sheets":len(p["sheets"]),"verified_artifacts":2*len(p["sheets"]),
            "source_tagged_segments":sum(s["segments"] for s in p["sheets"])}
    if p["schema"]==TAG_PLAN:
        require(data.get("literal_tag_label_evidence")==p["literal_tag_label_evidence"]
                and data.get("literal_tags_rechecked") is True
                and all(s.get("literal_tag_labels")==expected["literal_tag_labels"] for s,expected in zip(data["sheets"],p["sheets"])),
                "Native literal Tag receipt differs from exact label plan.")
        counts["verified_literal_tag_labels"]=sum(len(s["literal_tag_labels"]) for s in p["sheets"])
    require(data.get("counts")==counts,"Native view receipt counts contradict plan.")
    return bytes(reply[1:])


def _source_replayed_receipt(raw):
    # Only the source-bound coordinator calls this after exact confirmed().
    verified=work.decode(raw,MAX_RECEIPT)
    verified["source_plan_reproduced"]=True
    verified["receipt_sha256"]=proposal_id({k:v for k,v in verified.items() if k!="receipt_sha256"})
    return work.canonical(verified)


def execute_with_receipt(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation):
    p,prepared=confirmed(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation)
    archive=_render(p,prepared,plan_raw)
    # No duplicate native worker replay. The same isolated verification
    # used by execute produces the exact source-bound coordinator receipt.
    return archive,_source_replayed_receipt(verify_isolated(archive,template,p,plan_raw))


def execute(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation):
    return execute_with_receipt(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation)[0]


def verify(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation,archive):
    p,_=confirmed(name,blob,inventory_raw,declaration_raw,template,recipe_raw,plan_raw,confirmation)
    # Isolated worker only sees an independently supplied plan, not original
    # IFC bytes; it must never itself claim source replay. This public local
    # coordinator has just reproduced that exact plan from the original.
    return _source_replayed_receipt(verify_isolated(archive,template,p,plan_raw))
