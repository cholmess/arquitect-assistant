"""Offline read-only comparison of two dedicated documentary draft ZIPs.

Exact emitted modelspace LINE multisets only; original IFC and PDF vector
mapping are not replayed by this inspector. No automatic carry-forward.
"""
from collections import Counter, defaultdict
from decimal import Decimal, localcontext, InvalidOperation
import hashlib
import io
import json
import math
import re
import stat
import struct
import zipfile
import zlib

MAX_PACKAGE=48*1024**2
MAX_ELEMENTS=10000
MAX_SEGMENTS=50000
GUID=re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")
HASH=re.compile(r"[a-f0-9]{64}\Z")
TYPE=re.compile(r"Ifc[A-Za-z0-9]{1,100}\Z")
DIRECT="large-specialty-documentary-draft/v1"
EXPANDED="large-specialty-space-documentary-draft/v1"

def require(ok,message):
    if not ok:raise ValueError(message)

def sha(data):return hashlib.sha256(data).hexdigest()
def canonical(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
def digest(v):return sha(canonical(v))
def hash_ok(v):return isinstance(v,str) and HASH.fullmatch(v) is not None
def guid_ok(v):return isinstance(v,str) and GUID.fullmatch(v) is not None
def step_ok(v):return type(v) is int and 0<v<=2**31-1
def count_ok(v,max_value):return type(v) is int and 0<=v<=max_value
def number(v):return type(v) in (int,float) and abs(v)<=1e30 and math.isfinite(v)
def unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out,"Duplicate manifest key")
        out[k]=v
    return out

def zip_members(raw):
    require(isinstance(raw,bytes) and 22<=len(raw)<=MAX_PACKAGE,"Draft ZIP exceeds bounded size")
    # Only the simple exact archive form emitted by the dedicated writer.
    # Central-directory counts alone do not exclude orphan local records,
    # gaps or concealed trailing compressed data.
    end=raw.rfind(b"PK\x05\x06",max(0,len(raw)-65557))
    require(end>=0 and len(raw)==end+22 and raw.startswith(b"PK\x03\x04"),"Unexpected draft ZIP envelope")
    disk,first,n,total,size,offset,comment=struct.unpack_from("<4H2LH",raw,end+4)
    require(disk==first==comment==0 and n==total==3 and size<=4096 and offset+size==end,"Unexpected draft ZIP directory")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist();expected={"manifest.json","specialty.dxf","specialty.pdf"}
            require(len(infos)==3 and {i.filename for i in infos}==expected and sum(i.file_size for i in infos)<=MAX_PACKAGE,"Unexpected draft ZIP members")
            require(all(0<i.file_size<=MAX_PACKAGE and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                        and i.flag_bits==0 and i.orig_filename==i.filename and not i.extra and not i.comment and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in infos),"Unsupported archive entries")
            out={};cursor=0
            for i in sorted(infos,key=lambda entry:entry.header_offset):
                require(i.header_offset==cursor and cursor+30<=offset and raw[cursor:cursor+4]==b"PK\x03\x04",
                        "Unexpected or hidden local ZIP record")
                _,flags,method,_,_,crc,compressed,uncompressed,name_len,extra_len=struct.unpack_from("<5H3L2H",raw,cursor+4)
                name_start=cursor+30;data_start=name_start+name_len+extra_len;data_end=data_start+compressed
                require(flags==0 and method==i.compress_type and crc==i.CRC and compressed==i.compress_size
                        and uncompressed==i.file_size and extra_len==0 and data_end<=offset
                        and raw[name_start:name_start+name_len]==i.filename.encode("ascii"),"Contradictory local ZIP record")
                encoded=memoryview(raw)[data_start:data_end]
                if method==zipfile.ZIP_STORED:
                    require(compressed==uncompressed,"Invalid stored ZIP size")
                    value=bytes(encoded)
                else:
                    decoder=zlib.decompressobj(-15)
                    value=decoder.decompress(encoded,uncompressed+1)
                    require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
                            "Invalid or concealed DEFLATE data")
                require(len(value)==uncompressed and zlib.crc32(value)==crc,"ZIP member size or CRC mismatch")
                out[i.filename]=value;cursor=data_end
            require(cursor==offset,"Unexpected hidden local ZIP data")
            return out
    except (zipfile.BadZipFile,RuntimeError,zlib.error) as e:raise ValueError("Invalid draft ZIP members") from e

def unit_scope(u):
    require(isinstance(u,dict) and u.get("status")=="explicit" and number(u.get("metres_per_unit")) and u["metres_per_unit"]>0
            and step_ok(u.get("assignment_step_id")) and step_ok(u.get("unit_step_id")),"Explicit source units required")
    from app.core.ifc_products_worker import SI_PREFIX,CONVERSION_FACTOR_TYPES
    base={"status","assignment_step_id","unit_step_id","ifc_class","name","prefix","metres_per_unit"}
    def decimal(v):
        require(isinstance(v,str) and len(v)<=100 and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?",v),"Invalid exact unit decimal")
        try:d=Decimal(v)
        except InvalidOperation as e:raise ValueError("Invalid exact unit decimal") from e
        require(d.is_finite() and Decimal("1e-18")<=d<=Decimal("1e18"),"Unit factor out of bounds")
        return d
    if u.get("ifc_class")=="IfcSIUnit":
        require(set(u)==base and u["name"]=="METRE" and u["prefix"] in SI_PREFIX
                and u["metres_per_unit"]==SI_PREFIX[u["prefix"]] and u["assignment_step_id"]!=u["unit_step_id"],"Contradictory declared SI unit")
    elif u.get("ifc_class")=="IfcConversionBasedUnit":
        require(set(u)==base|{"conversion_chain","metres_per_unit_decimal"} and u["prefix"] is None
                and isinstance(u["name"],str) and 0<len(u["name"])<=512 and isinstance(u["conversion_chain"],list)
                and len(u["conversion_chain"])==2,"Only explicit single conversion to SI admitted")
        cv,si=u["conversion_chain"]
        cv_keys={"unit_step_id","ifc_class","unit_type","name","dimensions_step_id","dimension_exponents",
                 "conversion_factor_step_id","factor_ifc_type","factor_raw_numeric_repr","component_unit_step_id","metres_per_unit_decimal"}
        si_keys={"unit_step_id","ifc_class","unit_type","name","prefix","metres_per_unit_decimal"}
        require(isinstance(cv,dict) and set(cv)==cv_keys and isinstance(si,dict) and set(si)==si_keys
                and cv["ifc_class"]=="IfcConversionBasedUnit" and cv["unit_type"]=="LENGTHUNIT"
                and cv["name"]==u["name"] and cv["unit_step_id"]==u["unit_step_id"]
                and cv["dimension_exponents"]==[1,0,0,0,0,0,0] and all(type(x) is int for x in cv["dimension_exponents"])
                and all(step_ok(cv[k]) for k in ("dimensions_step_id","conversion_factor_step_id","component_unit_step_id"))
                and si["unit_step_id"]==cv["component_unit_step_id"] and si["ifc_class"]=="IfcSIUnit"
                and si["unit_type"]=="LENGTHUNIT" and si["name"]=="METRE" and si["prefix"] in SI_PREFIX
                and cv["factor_ifc_type"] in CONVERSION_FACTOR_TYPES
                and len({u["assignment_step_id"],u["unit_step_id"],cv["dimensions_step_id"],cv["conversion_factor_step_id"],cv["component_unit_step_id"]})==5,
                "Contradictory declared conversion evidence")
        with localcontext() as ctx:
            ctx.prec=256
            factor=decimal(cv["factor_raw_numeric_repr"])*decimal(si["metres_per_unit_decimal"])
        require(decimal(si["metres_per_unit_decimal"])==Decimal(str(SI_PREFIX[si["prefix"]]))
                and factor==decimal(cv["metres_per_unit_decimal"])==decimal(u["metres_per_unit_decimal"])
                and float(factor)==u["metres_per_unit"],"Contradictory declared conversion factor")
    else:raise ValueError("Unsupported explicit length unit")
    # STEP numbers are revision-local. Keep every other declared field
    # (including exact conversion factor representation) for strict equality.
    ignored={"assignment_step_id","unit_step_id","conversion_factor_step_id","component_unit_step_id","dimensions_step_id"}
    def strip(v):
        if isinstance(v,list):return [strip(x) for x in v]
        if isinstance(v,dict):return {k:strip(x) for k,x in v.items() if k not in ignored}
        return v
    return strip(u)

def point_number(v):return number(v) and abs(v)<=1e7

def identity_ref(r,typ=None):
    require(isinstance(r,dict) and set(r)=={"step_id","guid","type"} and step_ok(r["step_id"]) and guid_ok(r["guid"])
            and isinstance(r["type"],str) and TYPE.fullmatch(r["type"]) and (typ is None or r["type"]==typ),
            "Invalid declared scope identity")
    return r

class DeclaredIdentities:
    """Internal consistency only. A coherent invented chain is not verified against IFC."""
    def __init__(self,ifc_schema):
        import ifcopenshell
        require(isinstance(ifc_schema,str) and 0<len(ifc_schema)<40,"Missing IFC schema")
        try:self.schema=ifcopenshell.schema_by_name(ifc_schema)
        except RuntimeError as e:raise ValueError("Unsupported declared IFC schema") from e
        self.steps={};self.guids=defaultdict(set);self.unique=set();self.parents={};self.types={}
    def ancestors(self,typ):
        if typ not in self.types:
            try:
                d=self.schema.declaration_by_name(typ)
                require(d.name()==typ and hasattr(d,"supertype"),"Not a declared IFC entity type")
                ancestors=set()
                while d is not None:
                    require(d.name() not in ancestors and len(ancestors)<64,"Invalid IFC schema ancestry")
                    ancestors.add(d.name());d=d.supertype()
                self.types[typ]=ancestors
            except RuntimeError as e:raise ValueError("Unknown declared IFC entity type") from e
        return self.types[typ]
    def add(self,r,verified=True):
        if verified:identity_ref(r)
        step,g,typ=r["step_id"],r["guid"],r["type"]
        require(step not in self.steps or self.steps[step]==(g,typ),"Contradictory declared STEP identity")
        self.steps[step]=(g,typ)
        if guid_ok(g):self.guids[g].add(step)
        if verified:self.unique.add(g)
    def relate(self,rel,parent):
        self.add(rel);self.add(parent)
        key=rel["step_id"];target=parent["step_id"]
        require(key not in self.parents or self.parents[key]==target,"Contradictory declared relation target")
        self.parents[key]=target
    def chain(self,chain,start,end=None,*,terminal=False):
        require(isinstance(chain,list) and len(chain)<=31 and (terminal or bool(chain)),"Invalid declared aggregation chain length")
        current=start;seen={start["step_id"]}
        for hop in chain:
            require(isinstance(hop,dict) and set(hop)=={"child","aggregation_relationship","parent"},"Invalid declared aggregation hop")
            child=identity_ref(hop["child"]);rel=identity_ref(hop["aggregation_relationship"],"IfcRelAggregates");parent=identity_ref(hop["parent"])
            require(child==current and parent["step_id"] not in seen,"Discontinuous or cyclic declared aggregation chain")
            if not terminal:
                require(child["type"]=="IfcSpace" and parent["type"] in ("IfcSpace","IfcBuildingStorey"),"Unsupported declared space parent")
            else:
                ancestors=self.ancestors(parent["type"])
                require(not ancestors&{"IfcSpace","IfcSpatialZone"} and bool(ancestors&{"IfcProject","IfcSpatialStructureElement","IfcSpatialElement"}),
                        "Unsupported declared terminal ancestry parent")
            self.relate(rel,parent);self.add(child);seen.add(parent["step_id"]);current=parent
        if end is not None:require(current==end,"Declared aggregation chain does not end at selected storey")
    def finish(self,source_count,unit):
        require(all(len(self.guids[g])==1 for g in self.unique),"Contradictory declared GUID identity")
        unit_ids={unit["assignment_step_id"],unit["unit_step_id"]}
        if unit["ifc_class"]=="IfcConversionBasedUnit":
            cv=unit["conversion_chain"][0]
            unit_ids.update(cv[k] for k in ("dimensions_step_id","conversion_factor_step_id","component_unit_step_id"))
        require(not (unit_ids & self.steps.keys()) and len(self.steps)+len(unit_ids)<=source_count,
                "Declared unit or source STEP population contradicts inventory")

def counts_for_classes(value,total):
    require(isinstance(value,dict) and all(isinstance(k,str) and TYPE.fullmatch(k) and count_ok(v,MAX_ELEMENTS) and v>0 for k,v in value.items())
            and sum(value.values())==total,"Declared storey class population mismatch")
    return value

def recheck_nominal_viewport(doc,cfg,extent):
    """Recheck nominal generated layout metadata, not print/render equivalence."""
    from app.core.plan_compiler import PAPERS
    pw,ph=PAPERS[cfg["paper"]]
    require("LAMINA" in doc.layout_names(),"Missing declared draft layout")
    layout=doc.layouts.get("LAMINA");ld=layout.dxf_layout.dxf
    def equal(x,y):return math.isclose(x,y,rel_tol=0,abs_tol=1e-8)
    def vec(x,y):return len(x)==len(y) and all(equal(a,b) for a,b in zip(x,y))
    require(equal(ld.paper_width,pw) and equal(ld.paper_height,ph) and ld.plot_paper_units==1 and ld.plot_rotation==0
            and equal(ld.scale_numerator,1) and equal(ld.scale_denominator,1)
            and ld.plot_layout_flags==672 and ld.plot_type==5 and ld.standard_scale_type==16
            and all(equal(getattr(ld,k),5) for k in ("left_margin","right_margin","top_margin","bottom_margin"))
            and all(equal(getattr(ld,k),0) for k in ("plot_origin_x_offset","plot_origin_y_offset")),
            "DXF nominal paper setup contradicts declared scope")
    vps=[v for v in layout.query("VIEWPORT") if v.dxf.id>1]
    require(len(vps)==1,"Missing or ambiguous nominal draft viewport")
    vp=vps[0];v=vp.dxf
    x0,y0,x1,y1=extent
    require(v.status==2 and v.flags==16384 and not vp.frozen_layers and v.render_mode==0
            and vec(tuple(v.center),(pw/2,(ph-12)/2,0)) and equal(v.width,pw-30) and equal(v.height,ph-72)
            and vec(tuple(v.view_center_point),((x0+x1)/2,(y0+y1)/2,0))
            and equal(v.view_height,(ph-72)*cfg["scale"]/1000)
            and vec(tuple(v.view_direction_vector),(0,0,1)) and vec(tuple(v.view_target_point),(0,0,0))
            and equal(v.view_twist_angle,0),"DXF nominal viewport contradicts declared scope")

def inspect(raw):
    from app.core.large_specialty import validate_request,SCHEMA,SPACE_SCHEMA
    from app.core.plan_compiler import PAPERS
    import ezdxf
    parts=zip_members(raw)
    try:
        m=json.loads(parts["manifest.json"].decode("utf-8"),object_pairs_hook=unique,
                     parse_constant=lambda v: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    except (UnicodeError,RecursionError) as e:raise ValueError("Invalid draft manifest") from e
    base_fields={"source","ifc_schema","unit_evidence","model_scope","professional_approval","design_inferred","whole_level_coverage_verified",
                 "source_step_identity_inventory_verified","source_step_entities","geometry_unit_policy","schema","status","config","storey",
                 "operator_level_alias","displayed_ifc_level","extent_m","coverage","included","selected_omitted","unselected","artifacts",
                 "pdf_emission","segment_content_sha256","limitations","manifest_sha256"}
    require(isinstance(m,dict) and m.get("schema") in (DIRECT,EXPANDED)
        and set(m)==base_fields|({"space_ancestry_inventory"} if m["schema"]==EXPANDED else set())
        and m.get("status")=="documentary_draft_review_required"
        and all(m.get(k) is False for k in ("professional_approval","design_inferred","whole_level_coverage_verified"))
        and m.get("source_step_identity_inventory_verified") is True,"Not an admitted documentary draft receipt")
    require(hash_ok(m.get("manifest_sha256")) and digest({k:v for k,v in m.items() if k!="manifest_sha256"})==m["manifest_sha256"],"Manifest digest mismatch")
    source=m.get("source")
    require(isinstance(source,dict) and set(source)=={"filename","sha256"} and isinstance(source["filename"],str)
            and re.fullmatch(r"[A-Za-z0-9 .()_-]{1,120}\.ifc",source["filename"],re.I) and hash_ok(source["sha256"]),"Invalid source reference")
    require(m.get("artifacts")=={name:sha(parts[name]) for name in ("specialty.pdf","specialty.dxf")},"Member digest mismatch")
    require(parts["specialty.pdf"].startswith(b"%PDF-"),"Invalid PDF member header")
    config=validate_request(m.get("config"))
    require(m["schema"]==(DIRECT if config["schema"]==SCHEMA else EXPANDED),"Mixed direct/expanded scope")
    s=m.get("storey")
    require(isinstance(s,dict) and s.get("guid_unique") is True and s.get("guid")==config["storey_guid"] and s.get("step_id")==config["storey_step_id"],"Selected storey evidence mismatch")
    from app.core.large_specialty import LEVEL
    selected_storey={"step_id":s["step_id"],"guid":s["guid"],"type":"IfcBuildingStorey"}
    identities=DeclaredIdentities(m.get("ifc_schema"));identities.add(selected_storey)
    require(step_ok(m.get("source_step_entities")) and m["source_step_entities"]<=2000000,"Invalid declared source STEP population")
    name=s.get("name")
    require(name is None or isinstance(name,str) and len(name)<=120 and name.isprintable(),"Invalid declared IFC storey name")
    displayed=name if isinstance(name,str) and LEVEL.fullmatch(name) else f"IFC STEP {s['step_id']}"
    require(m.get("operator_level_alias")==config["level"] and m.get("displayed_ifc_level")==displayed,"Operator level evidence mismatch")
    if m["schema"]==EXPANDED:
        require(isinstance(s.get("terminal_storey_guard"),dict) and s["terminal_storey_guard"].get("status")=="unique_terminal_storey_boundary"
                and set(s["terminal_storey_guard"])=={"status","aggregation_chain"}
                and isinstance(m.get("space_ancestry_inventory"),dict) and m["space_ancestry_inventory"].get("policy")=="unique_ifcspace_aggregation_to_storey_only","Declared expanded storey boundary mismatch")
        identities.chain(s["terminal_storey_guard"]["aggregation_chain"],selected_storey,terminal=True)
    require(m.get("geometry_unit_policy")=="explicit_si_or_single_conversion_to_si","Unknown geometry unit policy")
    units=unit_scope(m.get("unit_evidence"))
    scope={"draft_schema":m["schema"],"ifc_schema":m.get("ifc_schema"),"config":{k:v for k,v in config.items() if k!="storey_step_id"},
           "declared_units":units,"geometry_unit_policy":m["geometry_unit_policy"],"displayed_ifc_level":m["displayed_ifc_level"]}
    require(isinstance(scope["ifc_schema"],str) and 0<len(scope["ifc_schema"])<40,"Missing IFC schema")
    c=m.get("coverage");model=m.get("model_scope")
    require(isinstance(c,dict) and isinstance(model,dict) and count_ok(model.get("model_elements"),MAX_ELEMENTS)
        and all(count_ok(c.get(k),MAX_ELEMENTS) for k in ("included_elements","selected_omitted","unselected_elements","selected_elements"))
        and count_ok(c.get("segments"),MAX_SEGMENTS) and c["segments"]>0 and c["included_elements"]>0
        and c["included_elements"]+c["selected_omitted"]==c["selected_elements"]<=3500
        and c["selected_elements"]+c["unselected_elements"]==model["model_elements"],"Invalid declared population")
    require(set(model)=={"model_elements","model_ifc_elements_total","excluded_opening_elements","model_roots","relation_edges",
                        "uncontained","ambiguous_containment","direct_other_spatial_target"} and
            all(count_ok(model.get(k),MAX_ELEMENTS) for k in ("model_ifc_elements_total","excluded_opening_elements","uncontained","ambiguous_containment","direct_other_spatial_target"))
            and model["model_elements"]+model["excluded_opening_elements"]==model["model_ifc_elements_total"]
            and model["uncontained"]+model["ambiguous_containment"]+model["direct_other_spatial_target"]<=model["model_elements"]
            and count_ok(model["model_roots"],250000) and model["model_ifc_elements_total"]<=model["model_roots"]<=m["source_step_entities"]
            and count_ok(model["relation_edges"],400000) and count_ok(c.get("triangles"),500000),"Contradictory model or triangle population")
    if m["schema"]==EXPANDED:
        ancestry=m["space_ancestry_inventory"]
        require(set(ancestry)=={"aggregation_and_nesting_edges","outcomes","containment_outcomes","policy"}
                and count_ok(ancestry["aggregation_and_nesting_edges"],400000-model["relation_edges"]),"Invalid declared ancestry edge population")
        for key in ("outcomes","containment_outcomes"):
            require(isinstance(ancestry[key],dict) and all(isinstance(k,str) and 0<len(k)<=120 and count_ok(v,MAX_ELEMENTS) and v>0 for k,v in ancestry[key].items()),
                    "Invalid declared ancestry outcome population")
        require(sum(ancestry["containment_outcomes"].values())==model["model_elements"]
                and sum(ancestry["outcomes"].values())<=ancestry["containment_outcomes"].get("unique_containment",0),"Contradictory declared ancestry population")
    require(count_ok(s.get("explicit_direct_elements"),MAX_ELEMENTS),"Invalid direct storey population")
    counts_for_classes(s.get("classes"),s["explicit_direct_elements"])
    inventory={};guids=defaultdict(list);included={};included_triangles=0
    for role,count in (("included","included_elements"),("selected_omitted","selected_omitted"),("unselected","unselected_elements")):
        rows=m.get(role);require(isinstance(rows,list) and len(rows)==c[count],"Invalid inventory count")
        for r in rows:
            require(isinstance(r,dict) and step_ok(r.get("step_id")) and r["step_id"] not in inventory
                    and isinstance(r.get("type"),str) and TYPE.fullmatch(r["type"]),"Invalid or duplicate STEP inventory row")
            step=r["step_id"];g=r.get("guid")
            ancestors=identities.ancestors(r["type"])
            require("IfcElement" in ancestors and "IfcOpeningElement" not in ancestors,"Invalid declared accounted IFC element type")
            require(g is None or isinstance(g,str) and len(g)<=256,"Invalid inventory GUID")
            info={"step_id":step,"guid":g,"type":r["type"],"observed_state":role}
            identities.add({"step_id":step,"guid":g,"type":r["type"]},verified=role=="included")
            if role!="unselected":
                require(step_ok(r.get("containment_relation_step_id")),"Invalid selected containment STEP")
            if m["schema"]==EXPANDED and role!="unselected":
                require(r.get("selection_scope") in ("direct_storey","explicit_space_descendant"),"Invalid declared expanded membership")
                info["selection_scope"]=r["selection_scope"]
                rel=identity_ref(r.get("containment_relationship"),"IfcRelContainedInSpatialStructure")
                target=identity_ref(r.get("containment_target"))
                require(rel["step_id"]==r["containment_relation_step_id"],"Contradictory selected containment STEP")
                identities.relate(rel,target)
                chain=r.get("aggregation_chain")
                if r["selection_scope"]=="direct_storey":
                    require(target==selected_storey and chain==[],"Contradictory declared direct membership")
                else:
                    require(target["type"]=="IfcSpace","Invalid declared space containment target")
                    identities.chain(chain,target,selected_storey)
                # Compare stable identities, not revision-local STEP numbers.
                # A changed intermediate space or relation can be meaningful
                # even when emitted geometric paths are identical.
                info["declared_membership_path"]=[{"guid":x["guid"],"type":x["type"]} for x in
                                                  [target,*[hop["parent"] for hop in chain]]]
                info["declared_lineage_relationship_guids"]=[rel["guid"],*[hop["aggregation_relationship"]["guid"] for hop in chain]]
            elif role!="unselected":
                # Direct receipts declare relation STEP but not relation GUID.
                # It cannot alias any element, storey or unit identity.
                identities.add({"step_id":r["containment_relation_step_id"],"guid":None,"type":"IfcRelContainedInSpatialStructure"},verified=False)
            if role=="included":
                require(guid_ok(g) and count_ok(r.get("segments"),MAX_SEGMENTS) and r["segments"]>0 and step_ok(r.get("containment_relation_step_id")),"Invalid emitted identity/segment count")
                require(count_ok(r.get("mesh_triangles"),500000) and r["mesh_triangles"]>0
                        and count_ok(r.get("coplanar_faces_skipped"),r["mesh_triangles"]),"Invalid emitted mesh evidence")
                z=r.get("mesh_z_extent_m")
                require(isinstance(z,list) and len(z)==2 and all(point_number(x) for x in z) and z[0]<=z[1]
                        and (z[0]-1e-6<=config["section_z"]<=z[1]+1e-6 if config["mode"]=="section"
                             else z[0]<=config["band_top"] and z[1]>=config["band_bottom"]),"Declared mesh outside cut or band")
                included_triangles+=r["mesh_triangles"]
                info["segments"]=r["segments"];included[step]=info
            else:
                require(isinstance(r.get("reason"),str) and 0<len(r["reason"])<=120,"Missing exclusion reason")
                require(r["reason"]!="not_explicitly_selected_space","Partial-space inventory cannot be relabeled full-storey.")
                info["reason"]=r["reason"]
            inventory[step]=info
            if guid_ok(g):guids[g].append(info)
    identities.finish(m["source_step_entities"],m["unit_evidence"])
    require(included_triangles<=c["triangles"],"Contradictory declared triangle population")
    selected_classes=Counter(x["type"] for x in inventory.values() if x["observed_state"]!="unselected")
    if m["schema"]==DIRECT:
        require(c["selected_elements"]==s["explicit_direct_elements"] and selected_classes==s["classes"],"Contradictory direct storey population")
    if m["schema"]==EXPANDED:
        for name,scope_name in (("direct","direct_storey"),("space_descendant","explicit_space_descendant")):
            actual=Counter(x["observed_state"] for x in inventory.values() if x.get("selection_scope")==scope_name)
            for suffix,n in (("selected_elements",actual["included"]+actual["selected_omitted"]),("included_elements",actual["included"]),("selected_omitted",actual["selected_omitted"])):
                require(type(c.get(name+"_"+suffix)) is int and c[name+"_"+suffix]==n,"Declared expanded population mismatch")
        require(count_ok(s.get("explicit_unique_direct_elements"),MAX_ELEMENTS) and count_ok(s.get("explicit_unique_space_descendant_elements"),MAX_ELEMENTS)
                and c["direct_selected_elements"]==s["explicit_unique_direct_elements"]<=s["explicit_direct_elements"]
                and c["space_descendant_selected_elements"]==s["explicit_unique_space_descendant_elements"]
                and c["selected_elements"]<=m["space_ancestry_inventory"]["containment_outcomes"].get("unique_containment",0)
                and c["space_descendant_selected_elements"]<=m["space_ancestry_inventory"]["outcomes"].get("unique_explicit_storey_ancestor",0),
                "Contradictory expanded storey counts")
        descendant_classes=counts_for_classes(s.get("space_descendant_classes"),c["space_descendant_selected_elements"])
        require(descendant_classes==Counter(x["type"] for x in inventory.values() if x.get("selection_scope")=="explicit_space_descendant"),
                "Contradictory expanded storey class population")
        direct_classes=Counter(x["type"] for x in inventory.values() if x.get("selection_scope")=="direct_storey")
        require(all(n<=s["classes"].get(k,0) for k,n in direct_classes.items()),"Contradictory direct class subset")
    require(sum(r["segments"] for r in included.values())==c["segments"]
            and all(len(guids[i["guid"]])==1 for i in included.values()),"Duplicate emitted GUID or segment population")
    e=m.get("extent_m")
    require(isinstance(e,list) and len(e)==4 and all(point_number(x) for x in e) and e[0]<=e[2] and e[1]<=e[3],"Invalid extent")
    pw,ph=PAPERS[config["paper"]]
    require((e[2]-e[0])*1000/config["scale"]<=pw-30 and (e[3]-e[1])*1000/config["scale"]<=ph-72,"Declared extent does not fit sheet")
    require(canonical(m.get("pdf_emission"))==canonical({"explicit_separate_move_line":True,"decimal_places_pt":8,"extracted_path_line_count_rechecked":c["segments"],"pixel_visibility_verified":False}),"Invalid declared PDF readback")
    try:doc=ezdxf.read(io.StringIO(parts["specialty.dxf"].decode("utf-8")))
    except (ezdxf.DXFError,UnicodeError,ValueError,TypeError) as error:raise ValueError("Invalid DXF member") from error
    modelspace=doc.modelspace()
    require(doc.units==6 and len(modelspace)==c["segments"],"DXF units/modelspace population mismatch")
    recheck_nominal_viewport(doc,config,e)
    # Even a consistently rehashed relabel must not contradict actual
    # native partial-scope text. This is literal DXF evidence, not PDF
    # vector reread or proof that an externally changed title is authentic.
    require(not any(t.dxf.text.startswith("DRAFT | PARTIAL SPACES STEP ") or t.dxf.text.endswith(" | PARTIAL MEMBERS ONLY - NO ROOM COVERAGE")
                    for t in doc.layouts.get("LAMINA").query("TEXT")),"Partial-space DXF cannot be relabeled full-storey.")
    groups={}
    for line in modelspace:
        require(line.dxftype()=="LINE" and line.has_xdata("ARQUITECT"),"Unexpected modelspace entity")
        tags=line.get_xdata("ARQUITECT")
        require(len(tags)==3 and [t.code for t in tags]==[1000,1000,1071] and tags[0].value==source["sha256"],"DXF source tags mismatch")
        step=tags[2].value;info=included.get(step)
        require(step_ok(step) and info and tags[1].value==info["guid"] and line.dxf.layer==config["discipline"]+"_"+info["type"].upper(),"DXF emitted identity mismatch")
        layer=doc.layers.get(line.dxf.layer)
        require(not layer.is_off() and not layer.is_frozen() and layer.dxf.plot==1 and line.dxf.invisible==0
                and line.dxf.thickness==0 and tuple(line.dxf.extrusion)==(0,0,1),"Unexpected hidden or nonplanar draft line")
        a,b=line.dxf.start,line.dxf.end
        require(a.z==b.z==0 and a!=b and all(point_number(x) for x in (*a,*b)),"Invalid projected segment")
        groups.setdefault(step,[]).append([[a.x,a.y],[b.x,b.y]])
    require(set(groups)==set(included) and all(len(v)==included[k]["segments"] for k,v in groups.items()),"DXF segment counts mismatch")
    signature=digest([{"guid":included[k]["guid"],"step_id":k,"type":included[k]["type"],"segments":v} for k,v in groups.items()])
    require(signature==m.get("segment_content_sha256"),"Exact DXF segment digest mismatch")
    all_points=[p for v in groups.values() for seg in v for p in seg]
    extent=[min(p[0] for p in all_points),min(p[1] for p in all_points),max(p[0] for p in all_points),max(p[1] for p in all_points)]
    require(extent==e,"DXF projected extent mismatch")
    paths={i["guid"]:Counter(tuple(sorted((tuple(a),tuple(b)))) for a,b in groups[step]) for step,i in included.items()}
    return {"manifest":m,"archive_sha256":sha(raw),"scope":scope,"inventory":inventory,"guids":guids,"paths":paths}

def compare(before,after,*,confirm_common_project_coordinates=False):
    require(confirm_common_project_coordinates is True,"Operator must explicitly declare comparable project coordinates; no alignment inferred")
    a,b=inspect(before),inspect(after)
    require(canonical(a["scope"])==canonical(b["scope"]),"Unequal declared draft scope, units, scale or band")
    rows=[];unresolved=[]
    for g in sorted(set(a["guids"])|set(b["guids"])):
        left=a["guids"].get(g,[]);right=b["guids"].get(g,[])
        if len(left)>1 or len(right)>1 or any(x.get("reason")=="nonunique_or_invalid_element_guid" for x in left+right):
            unresolved.append({"guid":g,"reason":"ambiguous_guid_inventory","previous":left,"current":right});continue
        p=left[0] if left else None;q=right[0] if right else None
        row={"guid":g,"previous":p,"current":q}
        if p is None or q is None:row["status"]="only_observed_previous" if q is None else "only_observed_current"
        elif p["type"]!=q["type"]:row["status"]="unresolved_class_mismatch"
        elif p["observed_state"]!="included" or q["observed_state"]!="included":row["status"]="unresolved_not_emitted_both"
        else:
            pa,pb=a["paths"][g],b["paths"][g]
            row["status"]="emitted_paths_exact_match" if pa==pb else "emitted_paths_differ"
            row["previous_only_segment_occurrences"]=sum((pa-pb).values())
            row["current_only_segment_occurrences"]=sum((pb-pa).values())
            row["declared_membership_changed"]=p.get("selection_scope")!=q.get("selection_scope") or p.get("declared_membership_path")!=q.get("declared_membership_path")
            row["declared_lineage_relationship_changed"]=(p["declared_lineage_relationship_guids"]!=q["declared_lineage_relationship_guids"]
                 if "declared_lineage_relationship_guids" in p and "declared_lineage_relationship_guids" in q else None)
        rows.append(row)
    for side,data in (("previous",a),("current",b)):
        unresolved.extend({"side":side,"reason":"invalid_or_missing_guid","observed":r} for r in data["inventory"].values() if not guid_ok(r["guid"]))
    counts=dict(sorted(Counter(r["status"] for r in rows).items()))
    counts["ambiguous_or_invalid_identity_records"]=len(unresolved)
    counts["declared_membership_changed_among_emitted"]=sum(r.get("declared_membership_changed") is True for r in rows)
    counts["declared_lineage_relationship_changed_among_emitted"]=sum(r.get("declared_lineage_relationship_changed") is True for r in rows)
    def reference(data):
        m=data["manifest"]
        return {"archive_sha256":data["archive_sha256"],"manifest_sha256":m["manifest_sha256"],"source":m["source"],
                "storey_step_id":m["config"]["storey_step_id"],"segment_content_sha256":m["segment_content_sha256"],"artifacts":m["artifacts"],"coverage":m["coverage"]}
    refs={"previous":reference(a),"current":reference(b)}
    same_source=refs["previous"]["source"]==refs["current"]["source"]
    artifact_matches={name:refs["previous"]["artifacts"][name]==refs["current"]["artifacts"][name] for name in ("specialty.dxf","specialty.pdf")}
    report={"schema":"large-specialty-draft-comparison/v1","status":"documentary_projection_comparison_review_required","scope":a["scope"],
            "operator_declared_common_project_coordinates":True,"original_ifc_bytes_reread":False,"source_identity_authenticated":False,
            "pdf_vector_geometry_replayed":False,"dxf_nominal_viewport_rechecked":True,"cad_plot_verified":False,"whole_level_coverage_verified":False,"professional_approval":False,
            "same_declared_source_reference":same_source,"references":refs,"counts":counts,"guid_rows":rows,"unresolved_identity_records":unresolved,
            "artifact_byte_hash_matches":artifact_matches,"previous_artifacts_identical_to_current_and_same_source":same_source and refs["previous"]["manifest_sha256"]==refs["current"]["manifest_sha256"] and all(artifact_matches.values()),
            "previous_output_automatically_carried_forward":False,
            "limitations":["Reopened original ZIP members and verified declared manifest/artifact SHA and precise DXF modelspace segment digest, declared lineage consistency and nominal viewport metadata, not IFC originals, PDF visual mapping, CAD print or source authority.",
                           "Exact unordered endpoint/multiplicity comparisons only for equal valid unique GUID and class observed as emitted in both packages. STEP IDs remain revision-local references.",
                           "Only observed or omitted is not creation/deletion; scope is not the whole level or building. Project coordinates are operator-declared, never inferred or aligned.",
                           "Matching emitted paths are not unchanged source geometry, engineering design or professional approval. Never carry a previous source-tagged sheet to a new source revision."]}
    report["comparison_sha256"]=digest(report)
    return report
