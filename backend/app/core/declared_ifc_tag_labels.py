"""Opt-in exact authored occurrence Tag annotations for typed mixed IFC drafts.

No label selected by name/class, no fabricated identifiers, no room labels or
system inference. Only literal ASCII Tag text at explicitly declared placement.
"""
from collections import Counter
import io
import json
import math
import re

from app.core import drawing_production_work_order as work, declared_ifc_views as views
from app.core import ifc_cross_guid, native_model_evidence as model, office_titleblock as tb
from app.core.ifc_product_scope import AUTHORED_PROFILE
from app.core.cad_revision import proposal_id,sha
from app.core.cad_base import read_document
from app.core.plan_compiler import PT

CATALOG="declared-ifc-occurrence-tag-catalog/v1"
LABELS="declared-ifc-literal-tag-labels/v1"
LAYER="IFC_AUTHORED_TAGS"
MAX_LABELS=100
MAX_CATALOG=2*1024*1024
LITERAL=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}\Z",re.ASCII)
LIMITATIONS=[
    "Only exact existing authored occurrence Tag attributes from the selected original IFC; not names, types, inferred equipment/system identifiers or new labels.",
    "Explicit operator anchor or emitted-bounding-box midpoint plus explicit offset, exact text height, neutral presentation layer. No source coordinate transformation or geometry modification.",
    "Conservative label-label footprint and viewport checks; not a guarantee of no overlap with drawing lines, physical objects, typography/plot equivalence, or label suitability."
]
require=work.require


def literal(tag):
    return isinstance(tag,str) and bool(LITERAL.fullmatch(tag))


def catalog(name,blob):
    source=views._source(name,blob)
    r,index=ifc_cross_guid._read(name,blob,AUTHORED_PROFILE)
    require(r["source_file"]==name and r["source_sha256"]==source["sha256"]
            and r["scope_profile"]==AUTHORED_PROFILE and r["register_sha256"]==proposal_id({k:v for k,v in r.items() if k!="register_sha256"}),
            "Authored Tag metadata register not bound to original source.")
    tags=index["tags"];rows=[];folds=Counter()
    for row in r["products"]:
        if literal(row["tag"]):folds[row["tag"].casefold()]+=1
    for row in r["products"]:
        tag=row["tag"];entry=tags.get(tag) if literal(tag) else None
        if not literal(tag):status="missing_or_unsupported_literal"
        elif row["identity_status"]!="unique":status="occurrence_identity_unverified"
        elif not isinstance(entry,dict) or entry.get("count")!=1 or folds[tag.casefold()]!=1:
            status="ambiguous_occurrence_tag"
        else:
            samples=entry.get("examples")
            if not (isinstance(samples,list) and len(samples)==1 and samples[0].get("step_id")==row["step_id"]
                    and samples[0].get("guid")==row["guid"] and samples[0].get("ifc_class")==row["ifc_class"]):
                status="tag_index_identity_mismatch"
            else:status="explicit_choice_required"
        rec={"step_id":row["step_id"],"guid":row["guid"],"type":row["ifc_class"],"status":status}
        if literal(tag):rec.update(tag=tag,tag_utf8_sha256=sha(tag.encode("utf-8")),global_exact_occurrences=entry.get("count",0) if isinstance(entry,dict) else 0)
        rows.append(rec)
    require(len({r["step_id"] for r in rows})==len(rows),"Duplicate authored Tag occurrence identity.")
    v={"schema":CATALOG,"status":"explicit_literal_tag_choices_required","source":source,"authored_register_sha256":r["register_sha256"],
       "global_exact_tag_index_sha256":proposal_id(index),"rows":rows,"selection_inferred":False,"professional_approval":False,
       "limitations":LIMITATIONS}
    v["catalog_sha256"]=proposal_id(v)
    raw=work.canonical(v);require(len(raw)<=MAX_CATALOG,"Tag catalog exceeds local cap.")
    return raw


def _pair(value,cap=1e7):
    require(isinstance(value,list) and len(value)==2 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=cap for x in value),
            "Explicit finite XY metre pair required.")
    return [float(x) for x in value]


def viewport_model(component):
    x1,y1,x2,y2=component["viewport_rect_mm"];cx,cy=component["view_center_m"];scale=component["scale"]
    w=(x2-x1)*scale/1000;h=(y2-y1)*scale/1000
    return [cx-w/2,cy-h/2,cx+w/2,cy+h/2]


def selections(name,blob,config,geometry_by_view):
    require(work.exact(config,("schema","tag_catalog_sha256","labels")) and config["schema"]==LABELS
            and isinstance(config["labels"],list) and 1<=len(config["labels"])<=MAX_LABELS,
            "Explicit literal Tag label selection required.")
    cat=json.loads(catalog(name,blob))
    require(config["tag_catalog_sha256"]==cat["catalog_sha256"],"Exact reviewed authored Tag catalogue changed.")
    bystep={r["step_id"]:r for r in cat["rows"]};seen=set();labels={}
    for row in config["labels"]:
        require(work.exact(row,("view_id","occurrence","tag","placement","height_m")) and isinstance(row["view_id"],str)
                and row["view_id"] in geometry_by_view and work.exact(row["occurrence"],views.IDENTITY)
                and type(row["occurrence"]["step_id"]) is int and literal(row["tag"]),"Malformed literal occurrence Tag selection.")
        step=row["occurrence"]["step_id"];key=(row["view_id"],step)
        require(key not in seen,"Duplicate occurrence label within view.");seen.add(key)
        rec=bystep.get(step)
        require(rec and rec["status"]=="explicit_choice_required" and {k:rec[k] for k in views.IDENTITY}==row["occurrence"]
                and rec["tag"]==row["tag"] and rec["tag_utf8_sha256"]==sha(row["tag"].encode("utf-8")),
                "Requested Tag is missing, nonliteral, ambiguous or differs from exact authored occurrence.")
        hits=[e for e in geometry_by_view[row["view_id"]] if views.ident(e)==row["occurrence"]]
        require(len(hits)==1,"Label occurrence must be explicitly selected and have emitted native geometry in its primary view.")
        e=hits[0];pts=[p for line in e["segments"] for p in line]
        bbox=[min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]
        midpoint=[(bbox[0]+bbox[2])/2,(bbox[1]+bbox[3])/2]
        placement=row["placement"]
        if work.exact(placement,("mode","anchor_m")) and placement["mode"]=="absolute_xy":
            anchor=_pair(placement["anchor_m"])
        elif work.exact(placement,("mode","offset_m")) and placement["mode"]=="bbox_center_offset":
            delta=_pair(placement["offset_m"],5)
            anchor=[midpoint[i]+delta[i] for i in range(2)]
        else:raise ValueError("Explicit model-space anchor or exact emitted bbox midpoint offset required.")
        require(all(abs(anchor[i]-midpoint[i])<=5 for i in range(2)),"Label anchor too far from selected occurrence; explicit local placement required.")
        height=row["height_m"]
        require(type(height) in (float,int) and math.isfinite(height) and 0<height<=1,"Explicit bounded text height in metres required.")
        # Keep canonical anchor at nine decimals, matching native point proof.
        anchor=[model._number(x) for x in anchor]
        labels.setdefault(row["view_id"],[]).append({"view_id":row["view_id"],"occurrence":row["occurrence"],"tag":row["tag"],
            "tag_utf8_sha256":rec["tag_utf8_sha256"],"source_sha256":cat["source"]["sha256"],"placement":placement,
            "emitted_bbox_m":bbox,"anchor_m":anchor,"height_m":model._number(height)})
    evidence={"schema":LABELS,"tag_catalog_sha256":cat["catalog_sha256"],"authored_register_sha256":cat["authored_register_sha256"],
              "global_exact_tag_index_sha256":cat["global_exact_tag_index_sha256"],"selected_labels":len(seen),"limitations":LIMITATIONS}
    return evidence,labels


def validate_layout(labels,component):
    boxes=[];tags=set();vp=viewport_model(component);scale=component["scale"]
    for r in labels:
        tag=r["tag"];h=r["height_m"];x,y=r["anchor_m"]
        # Conservative envelope for Helvetica and editable ordinary CAD text;
        # not a proof against overlaps with model lines or other objects.
        require(1.5<=h*1000/scale<=6.0 and tag.casefold() not in tags,"Label height on paper or repeated visible Tag not admitted.")
        tags.add(tag.casefold())
        box=[x-.1*h,y-.5*h,x+(len(tag)*1.5+.1)*h,y+1.5*h]
        require(vp[0]<=box[0] and vp[1]<=box[1] and box[2]<=vp[2] and box[3]<=vp[3],
                "Literal Tag footprint outside declared viewport.")
        require(all(box[2]<b[0] or b[2]<box[0] or box[3]<b[1] or b[3]<box[1] for b in boxes),
                "Declared literal Tag footprints collide; change explicit anchors.")
        boxes.append(box)
    return labels


def append_dxf(dxf,labels):
    if not labels:return dxf
    doc=read_document(dxf);require(not doc.layers.has_entry(LAYER),"Label layer already exists unexpectedly.")
    doc.layers.new(LAYER,dxfattribs={"color":7});msp=doc.modelspace()
    for row in labels:
        t=msp.add_text(row["tag"],dxfattribs={"insert":row["anchor_m"],"height":row["height_m"],"layer":LAYER})
        t.set_xdata("ARQUITECT",[(1000,row["source_sha256"]),(1000,row["occurrence"]["guid"]),(1071,row["occurrence"]["step_id"])])
    out=io.StringIO();doc.write(out)
    return out.getvalue().encode(doc.output_encoding)


def append_pdf(pdf,labels,component,paper_mm):
    if not labels:return pdf
    import fitz
    rect=component["viewport_rect_mm"];cx,cy=component["view_center_m"];factor=1000*PT/component["scale"]
    vx=(rect[0]+rect[2])/2*PT;vy=(paper_mm[1]-(rect[1]+rect[3])/2)*PT
    with fitz.open(stream=pdf,filetype="pdf") as doc:
        page=doc[0]
        for r in labels:
            x,y=r["anchor_m"]
            page.insert_text((vx+(x-cx)*factor,vy-(y-cy)*factor),r["tag"],fontsize=r["height_m"]*factor,fontname="helv",color=(.12,.12,.12))
        return doc.tobytes()


def verify_dxf(doc,labels,source):
    """Validate labelled TEXT exactly, and return existing line-only semantic model hash."""
    require(doc.units==6,"Native labeled model must be metres.")
    expected={(r["occurrence"]["guid"],r["occurrence"]["step_id"]):r for r in labels}
    require(len(expected)==len(labels),"Duplicate expected Tag occurrence.")
    seen=set();lines=[]
    if labels:
        layer=doc.layers.get(LAYER)
        require(layer.dxf.flags==0 and not layer.is_off() and not layer.is_frozen() and layer.dxf.plot and layer.transparency==0
                and layer.dxf.color==7 and layer.dxf.linetype.casefold()=="continuous" and layer.dxf.lineweight==-3
                and not layer.dxf.hasattr("true_color"),"Native Tag label layer appearance changed.")
    for e in doc.modelspace():
        kind=e.dxftype()
        if kind=="LINE":
            guid=model._actual_source(e,{source["name"]:source["sha256"]});model._appearance(doc,e,kind)
            lines.append(model._line(e.dxf.layer,guid,e.dxf.start,e.dxf.end));continue
        require(kind=="TEXT" and e.dxf.layer==LAYER and e.has_xdata("ARQUITECT") and set(e.xdata.data)=={"ARQUITECT"},
                "Unexpected native model label or foreign entity.")
        tags=list(e.get_xdata("ARQUITECT"))
        require([t.code for t in tags]==[1000,1000,1071] and tags[0].value==source["sha256"],"Native literal Tag source binding changed.")
        k=(tags[1].value,tags[2].value);row=expected.get(k)
        require(row and k not in seen,"Native literal Tag occurrence changed, duplicated or absent.")
        tb._no_extras(e,allow_source_xdata=True);d=e.dxf
        style=doc.styles.get(d.style).dxf
        require(d.text==row["tag"] and sha(d.text.encode("utf-8"))==row["tag_utf8_sha256"]
                and model._point(d.insert)==row["anchor_m"] and model._number(d.height)==row["height_m"]
                and d.style.casefold()=="standard" and str(style.font).casefold() in ("txt","txt.shx","")
                and not style.bigfont and not style.height and not style.flags and not style.generation_flags and not style.oblique and style.width==1
                and d.halign==0 and d.valign==0 and d.rotation==0 and d.oblique==0 and d.width==1 and not d.get("text_generation_flag",0)
                and d.get("color",256)==256 and not d.hasattr("true_color") and d.get("linetype","BYLAYER").casefold()=="bylayer"
                and d.get("lineweight",-1)==-1 and d.get("ltscale",1)==1,
                "Native literal Tag text, placement or style changed.")
        seen.add(k)
    require(seen==set(expected),"Native Tag label inventory incomplete.")
    return model._hash(lines)


def verify_pdf(pdf,frame,labels,component,paper_mm,segments):
    """Reuse exact plain-stream/resource oracle with explicit text suffix."""
    import fitz
    from app.core import native_first_source_evidence as first
    oracle=append_pdf(frame,labels,component,paper_mm)
    rect=component["viewport_rect_mm"];ph=paper_mm[1]
    left,top,right,bottom=(rect[0]*PT,(ph-rect[3])*PT,rect[2]*PT,(ph-rect[1])*PT)
    cx,cy=component["view_center_m"];factor=1000*PT/component["scale"]
    vx=(left+right)/2;vy=(top+bottom)/2
    with fitz.open(stream=pdf,filetype="pdf") as actual,fitz.open(stream=oracle,filetype="pdf") as expected,fitz.open(stream=frame,filetype="pdf") as base:
        first._assert_combined_pdf_streams(actual,expected,base,{"segments":segments})
        page=actual[0];trace=page.get_texttrace()
        for row in labels:
            x,y=row["anchor_m"];origin=(vx+(x-cx)*factor,vy-(y-cy)*factor);size=row["height_m"]*factor
            hits=[]
            for span in trace:
                chars=span["chars"]
                if not chars or "".join(chr(c[0]) for c in chars)!=row["tag"]:continue
                if math.dist(chars[0][2],origin)>.05:continue
                b=span["bbox"]
                require(span["type"]==0 and span["opacity"]==1 and abs(span["size"]-size)<.01 and
                        left<=b[0] and top<=b[1] and b[2]<=right and b[3]<=bottom,"Literal PDF Tag is hidden, clipped or outside viewport.")
                hits.append(span)
            require(len(hits)==1,"Exact literal PDF Tag not visibly re-read once at declared anchor.")
