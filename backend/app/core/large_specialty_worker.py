"""Dedicated source-bound explicit direct-storey mesh projection/section."""
import ctypes
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
import resource
import signal
import sys
import zipfile
from collections import Counter,defaultdict

class DraftRejected(ValueError):pass

def require(ok,message):
    if not ok:raise DraftRejected(message)


def parent_guard():
    require(sys.platform.startswith("linux") and len(sys.argv)==3 and sys.argv[1].isdigit(),"Worker parent unverified")
    expected=int(sys.argv[1])
    require(expected>1 and os.getppid()==expected,"Worker parent changed")
    require(ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)==0 and os.getppid()==expected,
            "Worker parent death guard unavailable")


# Arm before heavy library import or reading any source bytes.
if __name__=="__main__":
    try:
        parent_guard()
        resource.setrlimit(resource.RLIMIT_CPU,(75,75))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

# Same backend package on the fixed worker path; no inherited user-site/env.
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import large_specialty as api
from app.core.ifc_products_worker import project_unit,placement
from app.core.plan_geometry import validate_vertices,cut_triangles,band_outline
from app.core.plan_compiler import bounds,generate_dxf,generate_pdf,PAPERS,PT,PDF_COLORS
from app.core.cad_revision import proposal_id
from app.core.large_specialty_spaces import SpaceAncestry,identity

MAX_ROOTS=250000
MAX_ELEMENTS=10000
MAX_SELECTED=3500
MAX_REL_EDGES=400000
MAX_TRIANGLES=500000
MAX_SEGMENTS=50000
MAX_STOREYS=100
MAX_MARKERS=12000000
MAX_STEP_ENTITIES=2000000
# Search only STEP declarations and quoted/comment boundaries. References
# and #...= inside escaped strings/comments are not entity definitions.
STEP_TOKEN=re.compile(r"""['"]|/\*|#\s*([0-9]+)\s*=""",re.ASCII)

def declared_step_ids(text):
    """Bound exact STEP identity inventory before the native parser can
    silently collapse duplicate IDs or omit malformed entity records."""
    seen=set();pos=0
    while match:=STEP_TOKEN.search(text,pos):
        token=match.group();pos=match.end()
        if token=="/*":
            end=text.find("*/",pos)
            require(end>=0,"Comentario STEP sin cierre.")
            pos=end+2
        elif token in ("'",'"'):
            while True:
                end=text.find(token,pos)
                require(end>=0,"Texto STEP sin cierre.")
                pos=end+1
                # STEP doubles apostrophes inside a string.
                if token=="'" and text[pos:pos+1]=="'":pos+=1
                else:break
        else:
            digits=match[1]
            require(len(digits)<=10,"Identificador STEP excede límite.")
            step=int(digits)
            require(0<step<=2147483647 and step not in seen,"Identidad STEP duplicada o inválida.")
            seen.add(step)
            require(len(seen)<=MAX_STEP_ENTITIES,"Modelo excede límite de entidades STEP.")
    require(bool(seen),"Fuente STEP sin entidades declaradas.")
    return seen



def literal(v,n=120):
    return v if isinstance(v,str) and len(v)<=n and v.isprintable() else None


def element_info(e):
    return {"step_id":e.id(),"guid":literal(e.GlobalId,22),"type":e.is_a()}


def inventory(model):
    roots=model.by_type("IfcRoot");require(len(roots)<=MAX_ROOTS,"Modelo excede límite de raíces IFC.")
    guid_counts=Counter(r.GlobalId for r in roots)
    all_elements=model.by_type("IfcElement")
    require(len(all_elements)<=MAX_ELEMENTS,"Modelo excede límite de elementos IFC.")
    elems={e.id():e for e in all_elements if not e.is_a("IfcOpeningElement")}
    opening_count=len(all_elements)-len(elems)
    storeys=model.by_type("IfcBuildingStorey");require(1<=len(storeys)<=MAX_STOREYS,"Niveles IFC ausentes o exceden límite.")
    relations=defaultdict(list);edges=0
    for rel in model.by_type("IfcRelContainedInSpatialStructure"):
        target=rel.RelatingStructure
        for elem in rel.RelatedElements or ():
            edges+=1;require(edges<=MAX_REL_EDGES,"Modelo excede límite de relaciones IFC.")
            if elem.id() in elems and target:relations[elem.id()].append((rel.id(),target))
    _,unit=project_unit(model)
    require(unit["status"]=="explicit" and unit["metres_per_unit"] is not None,"Unidad de longitud IFC explícita requerida.")
    # The native geometry kernel does not reliably multiply nested IFC
    # conversion factors (observed 1000x scale error). Keep metadata-only
    # conversion support intact; this geometry service must abstain.
    require(unit["ifc_class"]=="IfcSIUnit" or
            (unit["ifc_class"]=="IfcConversionBasedUnit" and len(unit.get("conversion_chain",[]))==2
             and unit["conversion_chain"][-1]["ifc_class"]=="IfcSIUnit"),
            "Unidad de longitud IFC de conversión anidada no admitida por la geometría dedicada.")
    catalog=[]
    for s in sorted(storeys,key=lambda e:e.id()):
        items=[elems[k] for k,v in relations.items() if len(v)==1 and v[0][1].id()==s.id()]
        p=placement(s,unit["metres_per_unit"])
        catalog.append({"step_id":s.id(),"guid":literal(s.GlobalId,22),"name":literal(s.Name),
                        "guid_unique":bool(isinstance(s.GlobalId,str) and api.GUID.fullmatch(s.GlobalId) and guid_counts[s.GlobalId]==1),
                        "raw_elevation":s.Elevation if isinstance(s.Elevation,(int,float)) and math.isfinite(s.Elevation) else None,
                        "placement_origin_m":p.get("origin_m"),"explicit_direct_elements":len(items),
                        "classes":dict(sorted(Counter(e.is_a() for e in items).items()))})
    # Keep model_elements as the existing accounted population for clients;
    # explicitly expose the larger IfcElement population and excluded voids.
    counts={"model_elements":len(elems),"model_ifc_elements_total":len(all_elements),
            "excluded_opening_elements":opening_count,"model_roots":len(roots),"relation_edges":edges,
            "uncontained":sum(not relations[e] for e in elems),
            "ambiguous_containment":sum(len(relations[e])>1 for e in elems),
            "direct_other_spatial_target":sum(len(relations[e])==1 and not relations[e][0][1].is_a("IfcBuildingStorey") for e in elems)}
    return elems,relations,catalog,counts,unit,guid_counts


def documentary_pdf(elements,extent,config,meta):
    """Explicit high-precision PDF line commands, no implicit path closure.

    The ordinary PyMuPDF Shape helper serializes points with six significant
    digits; close points on a large paper sheet can collapse. Dedicated output
    preserves explicit separate move/line pairs at 8 decimal places, then
    rejects extraction count mismatch rather than silently drop a line.
    This does not prove pixel visibility or engineering equivalence.
    """
    import fitz
    pw,ph=PAPERS[config["paper"]];x0,y0,x1,y1=extent
    factor=1000*PT/config["scale"]
    ox=15*PT+((pw-30)*PT-(x1-x0)*factor)/2
    oy=42*PT+((ph-72)*PT-(y1-y0)*factor)/2
    def point(xy):return ox+(xy[0]-x0)*factor,ph*PT-(oy+(y1-xy[1])*factor)
    color=PDF_COLORS[config["discipline"]]
    lines=[f"q {color[0]:.8f} {color[1]:.8f} {color[2]:.8f} RG 0.85 w\n"]
    for elem in elements:
        for a,b in elem["segments"]:
            ax,ay=point(a);bx,by=point(b)
            lines.append(f"{ax:.8f} {ay:.8f} m {bx:.8f} {by:.8f} l\n")
    lines.append("S Q\n")
    # Same established draft frame and nominal scale, no geometry drawn by
    # the legacy helper. Append only the exact documentary geometry commands.
    frame=generate_pdf([],extent,config["level"],config["discipline"],config["scale"],
                       config["section_z"],config["band_bottom"],config["band_top"],config["paper"],sheet_meta=meta)
    with fitz.open(stream=frame,filetype="pdf") as d:
        page=d[0]
        xref=d.get_new_xref();d.update_object(xref,"<<>>");d.update_stream(xref,"".join(lines).encode("ascii"))
        d.xref_set_key(page.xref,"Contents","["+" ".join(f"{x} 0 R" for x in [*page.get_contents(),xref])+"]")
        result=d.tobytes(garbage=4,deflate=True)
    with fitz.open(stream=result,filetype="pdf") as d:
        # Re-read generated stream, not the in-memory input. The exact path
        # count is necessary but not full geometry proof; independent benchmark
        # also matches every endpoint to DXF modelspace at paper transform.
        count=0
        for path in d[0].get_drawings():
            if path.get("color") is None or any(abs(a-b)>.001 for a,b in zip(path["color"],color)):continue
            for item in path["items"]:
                if item[0]=="l":count+=1
                elif item[0]=="re":count+=4
                else:raise DraftRejected("Comando vectorial PDF generado no verificable.")
        require(count==sum(len(e["segments"]) for e in elements),"La relectura vectorial PDF no conserva el número de líneas; no se entrega paquete.")
    return result


def verify_partial_stamp(dxf,pdf,meta):
    """Read both generated native declarations; not rendered/CAD-print proof."""
    import ezdxf,fitz
    doc=ezdxf.read(io.StringIO(dxf.decode("utf-8")))
    texts=[e.dxf.text for e in doc.layouts.get("LAMINA").query("TEXT")]
    with fitz.open(stream=pdf,filetype="pdf") as page:
        require(len(page)==1,"Partial draft PDF page count differs.")
        pdf_text=page[0].get_text()
    require(all(any(label in text for text in texts) and label in pdf_text
                for label in (meta["title"],meta["purpose"])),"Partial scope declaration missing from native artifact.")


def extract(model,options,step_entity_count,*,partial=None):
    elems,rels,storeys,counts,unit,guids=inventory(model)
    config=options["config"]
    binding={"filename":options["name"],"sha256":options["source_sha256"]}
    base={"source":binding,"ifc_schema":model.schema,"unit_evidence":unit,"model_scope":counts,
          "professional_approval":False,"design_inferred":False,"whole_level_coverage_verified":False,"source_step_identity_inventory_verified":True,"source_step_entities":step_entity_count,"geometry_unit_policy":"explicit_si_or_single_conversion_to_si"}
    expanded=config is not None and config["schema"]==api.SPACE_SCHEMA
    if expanded or options["space_catalog"]:
        ancestry=SpaceAncestry(model,guids,counts["relation_edges"],MAX_REL_EDGES)
        ancestry_counts,descendants,descendant_classes,containment_counts,exact_direct=ancestry.census(elems)
        base["space_ancestry_inventory"]={"aggregation_and_nesting_edges":ancestry.aggregation_and_nesting_edges,
            "outcomes":dict(sorted(ancestry_counts.items())),
            "containment_outcomes":dict(sorted(containment_counts.items())),
            "policy":"unique_ifcspace_aggregation_to_storey_only"}
        storeys=[{**s,"explicit_unique_space_descendant_elements":descendants[s["step_id"]],
                  "explicit_unique_direct_elements":exact_direct[s["step_id"]],
                  "terminal_storey_guard":ancestry.storey_guard(model.by_id(s["step_id"])),
                  "space_descendant_classes":dict(sorted(descendant_classes[s["step_id"]].items()))} for s in storeys]
    if config is None:
        return {**base,"schema":"large-specialty-storey-spaces-catalog/v1" if options["space_catalog"] else "large-specialty-storey-catalog/v1",
                "status":"explicit_storey_selection_review_required","storeys":storeys,
                "limitations":["Niveles y contención directa explícitos del IFC; elevación/ubicación no determinan banda de corte ni prueban cobertura del nivel. IfcOpeningElement se contabiliza aparte y no se proyecta como elemento independiente.",
                *(["Descendientes: sólo espacios IFC por ascendencia de agregación unívoca, no zonas, elevación, proximidad ni espacios ambiguos. No se incluyen salvo declaración explícita en otra solicitud."] if options["space_catalog"] else [])]}
    api.validate_request(config)
    matches=[s for s in storeys if s["step_id"]==config["storey_step_id"] and s["guid"]==config["storey_guid"] and s["guid_unique"]]
    require(len(matches)==1,"Nivel IFC exacto, único y explícito no coincide.")
    chosen=matches[0];sid=chosen["step_id"]
    if expanded:
        require(chosen["terminal_storey_guard"]["status"]=="unique_terminal_storey_boundary",
                "Límite de nivel IFC con ascendencia competidora, cíclica o no verificable; alcance ampliado rechazado.")
    if partial is not None:
        require(expanded and partial["target_steps"] and partial["member_steps"],
                "Partial draft requires validated explicit space members.")
        require(all(partial["model_scope"][k]==counts[k] for k in ("model_elements","model_ifc_elements_total",
                    "excluded_opening_elements","model_roots","relation_edges")),"Partial source population differs from worklist.")
        # The full-storey legacy model_scope stays unchanged; partial output
        # uses the exact replayed worklist counters including malformed targets.
        base["model_scope"]=partial["model_scope"]
    selected=[];unselected=[];omitted=[];selection={}
    for k,e in sorted(elems.items()):
        rs=rels[k];info=element_info(e)
        if expanded:
            status,relation,target=ancestry.containment(k)
            if status!="unique_containment":
                unresolved={**info,"reason":status}
                if relation is not None:unresolved["containment_relationship"]=identity(relation)
                if target is not None:unresolved["containment_target"]=identity(target)
                unselected.append(unresolved)
                continue
            relation_step=relation.id()
        else:
            if len(rs)!=1:
                unselected.append({**info,"reason":"missing_direct_containment" if not rs else "ambiguous_direct_containment"})
                continue
            relation_step,target=rs[0]
        scope="direct_storey"
        chain=[]
        if target.id()!=sid:
            if not expanded or not target.is_a("IfcSpace"):
                unselected.append({**info,"reason":"different_explicit_spatial_target","containment_relation_step_id":relation_step,"target_step_id":target.id()})
                continue
            resolution=ancestry.resolve(target)
            if resolution["status"]!="unique_explicit_storey_ancestor":
                unselected.append({**info,"reason":resolution["status"],"containment_relation_step_id":relation_step,"target_step_id":target.id()})
                continue
            if resolution["storey"]["step_id"]!=sid:
                unselected.append({**info,"reason":"space_ancestor_other_storey","containment_relation_step_id":relation_step,
                                   "target_step_id":target.id(),"ancestor_storey":resolution["storey"]})
                continue
            scope="explicit_space_descendant";chain=resolution["aggregation_chain"]
        if partial is not None and target.id() not in partial["target_steps"]:
            unselected.append({**info,"reason":"not_explicitly_selected_space",
                               "containment_relation_step_id":relation_step,"target_step_id":target.id()})
            continue
        info={**info,"containment_relation_step_id":relation_step}
        if expanded:
            info.update(selection_scope=scope,containment_target=identity(target),
                        containment_relationship=identity(relation),aggregation_chain=chain)
        selection[k]=info
        if not isinstance(e.GlobalId,str) or not api.GUID.fullmatch(e.GlobalId) or guids[e.GlobalId]!=1:
            omitted.append({**info,"reason":"nonunique_or_invalid_element_guid"})
        elif not e.Representation:
            omitted.append({**info,"reason":"no_representation"})
        else:selected.append(e)
    if partial is not None:
        require(set(selection)==partial["member_steps"],"Selected membership differs from exact source worklist.")
    require(len(selected)+len(omitted)<=MAX_SELECTED,"Nivel explícito excede límite de elementos seleccionados.")
    require(bool(selected),"Nivel sin geometría elegible de contención directa.")
    import ifcopenshell.geom
    settings=ifcopenshell.geom.settings();settings.set("use-world-coords",True);settings.set("convert-back-units",False)
    iterator=ifcopenshell.geom.iterator(settings,model,1,include=selected)
    by_id={e.id():e for e in selected};seen=set();elements=[];provenance=[];triangles=segments=0
    if iterator.initialize():
        while True:
            shape=iterator.get();k=shape.id
            require(k in by_id and k not in seen,"Geometría no vinculada de forma unívoca a selección IFC.")
            e=by_id[k];seen.add(k);info=selection[k]
            vs0=shape.geometry.verts;fs0=shape.geometry.faces
            require(len(vs0)%3==len(fs0)%3==0,"Malla IFC no verificable.")
            triangles+=len(fs0)//3
            require(triangles<=MAX_TRIANGLES,"Límite de triángulos del nivel excedido.")
            vs=[tuple(vs0[i:i+3]) for i in range(0,len(vs0),3)];fs=[tuple(fs0[i:i+3]) for i in range(0,len(fs0),3)]
            try:
                if not vs or not fs or not validate_vertices(vs) or any(not 0<=v<len(vs) for face in fs for v in face):raise ValueError()
                low,high=min(v[2] for v in vs),max(v[2] for v in vs)
                z,lo,hi=config["section_z"],config["band_bottom"],config["band_top"]
                if config["mode"]=="section":
                    intersects=low-1e-6<=z<=high+1e-6
                    lines,coplanar=cut_triangles(vs,fs,z) if intersects else ([],0)
                else:
                    intersects=low<=hi and high>=lo
                    lines=band_outline(vs,fs,lo,hi) if intersects else []
                    coplanar=0
            except Exception:
                omitted.append({**info,"reason":"unsupported_geometry"})
            else:
                segments+=len(lines)
                require(segments<=MAX_SEGMENTS,"Límite de segmentos del borrador dedicado excedido.")
                if lines:
                    elements.append({**info,"segments":lines,"discipline":config["discipline"],"source_sha256":options["source_sha256"]})
                    provenance.append({**info,"segments":len(lines),"coplanar_faces_skipped":coplanar,
                                       "mesh_z_extent_m":[low,high],"mesh_triangles":len(fs)})
                else:omitted.append({**info,"reason":"outside_declared_cut_or_band" if not intersects else "coplanar_or_no_section" if coplanar else "no_extracted_segments"})
            if not iterator.next():break
    for e in selected:
        if e.id() not in seen:omitted.append({**selection[e.id()],"reason":"kernel_no_output"})
    require(len(elements)+len(omitted)+len(unselected)==counts["model_elements"],"Cobertura IFC no contabilizada.")
    require(bool(elements) and segments>0,"Nivel y banda explícitos sin trayectorias documentales.")
    if partial is not None:
        require({e["containment_target"]["step_id"] for e in provenance}==partial["target_steps"],
                "At least one explicitly selected space has no emitted paths in the declared band.")
    ex=bounds(elements);pw,ph=PAPERS[config["paper"]]
    require((ex[2]-ex[0])*1000/config["scale"]<=pw-30 and (ex[3]-ex[1])*1000/config["scale"]<=ph-72,"Geometría no cabe en papel/escala explícitos.")
    # Derived generic draft title only, never a fabricated office project
    # revision, signature or author. Source + exact declared scope is in JSON.
    actual_level=chosen["name"] if isinstance(chosen["name"],str) and api.LEVEL.fullmatch(chosen["name"]) else f"IFC STEP {sid}"
    meta={"sheet_id":"DRAFT","title":"Existing model "+config["mode"],"revision":"UNVERIFIED",
          "project_code":"LOCAL-OPERATOR","project_title":f"IFC STEP {sid} / SHA {options['source_sha256'][:12]}","office":"No office attribution",
          "discipline":config["discipline"],"level":actual_level,"date":"NOT DECLARED","purpose":"DIRECT + EXPLICIT SPACES" if expanded else "DIRECT STOREY ONLY",
          "prepared_by":"Local operator draft, not professional"}
    if partial is not None:
        meta.update(title="PARTIAL SPACES STEP "+",".join(str(k) for k in sorted(partial["target_steps"])),
                    purpose="PARTIAL MEMBERS ONLY - NO ROOM COVERAGE")
    dxf=generate_dxf(elements,ex,config["level"],config["discipline"],config["scale"],config["paper"],sheet_meta=meta)
    pdf=documentary_pdf(elements,ex,config,meta)
    require(len(dxf)+len(pdf)<=api.MAX_PACKAGE,"Artefactos exceden límite del paquete local.")
    if partial is not None:
        verify_partial_stamp(dxf,pdf,meta)
    hashes={"specialty.dxf":hashlib.sha256(dxf).hexdigest(),"specialty.pdf":hashlib.sha256(pdf).hexdigest()}
    report={**base,"schema":"large-specialty-space-documentary-draft/v1" if expanded else "large-specialty-documentary-draft/v1","status":"documentary_draft_review_required",
            "config":config,"storey":chosen,"operator_level_alias":config["level"],"displayed_ifc_level":actual_level,"extent_m":ex,
            "coverage":{"included_elements":len(elements),"selected_omitted":len(omitted),"unselected_elements":len(unselected),
                        "selected_elements":len(elements)+len(omitted),"triangles":triangles,"segments":segments},
            "included":provenance,"selected_omitted":omitted,"unselected":unselected,"artifacts":hashes,
            "pdf_emission":{"explicit_separate_move_line":True,"decimal_places_pt":8,"extracted_path_line_count_rechecked":segments,"pixel_visibility_verified":False},
            "segment_content_sha256":proposal_id([{k:e[k] for k in ("guid","step_id","type","segments")} for e in elements]),
            "limitations":["Sólo elementos directamente contenidos por una relación IFC única en el nivel seleccionado. Otros niveles/espacios o contención ausente/ambigua no se incluyeron; el alcance no representa todo el nivel ni redes que cruzan niveles. IfcOpeningElement se contabiliza aparte y no se proyecta como elemento independiente.",
                           "Sección horizontal o silueta proyectada de mallas IFC existentes dentro de una banda explícita. No diseño, dimensionamiento, centros de tubería, simbología, conectividad, cotas ni cálculo técnico.",
                           "Coordenadas IFC de proyecto en metros, no georreferenciación, alineación con otros modelos ni prueba de interferencias. PDF vectorial y DXF editable de borrador, escala nominal al imprimir 100%; no impresión CAD verificada.",
                           "No firma, aprobación profesional, permiso ni conformidad normativa. La especialidad y el alias de nivel son declaraciones del operador; la lámina muestra nombre IFC explícito o STEP, no valida especialidad ni identidad profesional."]}
    if expanded:
        report["limitations"][0]="Alcance explícito: contención única con GUID verificado, directa al nivel o IfcSpace con cadena de agregación única a ese nivel. El límite del nivel no admite ascendencia competidora/cíclica. Espacios ambiguos/cíclicos/sin padre, otros niveles y zonas no incluidos; IfcOpeningElement se contabiliza aparte; no se verifica cobertura completa."
        report["coverage"].update({
            "direct_selected_elements":sum(e["selection_scope"]=="direct_storey" for e in selection.values()),
            "space_descendant_selected_elements":sum(e["selection_scope"]=="explicit_space_descendant" for e in selection.values()),
            "direct_included_elements":sum(e["selection_scope"]=="direct_storey" for e in provenance),
            "space_descendant_included_elements":sum(e["selection_scope"]=="explicit_space_descendant" for e in provenance),
            "direct_selected_omitted":sum(e["selection_scope"]=="direct_storey" for e in omitted),
            "space_descendant_selected_omitted":sum(e["selection_scope"]=="explicit_space_descendant" for e in omitted)})
    if partial is not None:
        report["schema"]="large-specialty-selected-space-documentary-draft/v1"
        report["partial_scope"]=partial["scope"]
        report["limitations"][0]="PARTIAL: only directly contained elements of explicitly selected IfcSpace identities; no surrounding context selection, implicit nested spaces, direct-storey members or whole room/level coverage. Unresolved containment targeted at a selected space is refused, not silently skipped."
    report["manifest_sha256"]=proposal_id(report)
    manifest_bytes=json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
    require(len(dxf)+len(pdf)+len(manifest_bytes)<=api.MAX_PACKAGE,
            "Paquete local descomprimido excede límite de artefactos y evidencia.")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("specialty.dxf",dxf);z.writestr("specialty.pdf",pdf)
        z.writestr("manifest.json",manifest_bytes)
    raw=out.getvalue();require(len(raw)<=api.MAX_PACKAGE,"Paquete local excede límite.")
    return raw


def main():
    options=json.loads(sys.argv[2]);require(set(options)=={"name","source_sha256","config","space_catalog"} and type(options["space_catalog"]) is bool,"Configuración del worker inválida.")
    raw=sys.stdin.buffer.read(api.MAX_SOURCE+1)
    require(0<len(raw)<=api.MAX_SOURCE and hashlib.sha256(raw).hexdigest()==options["source_sha256"],"Fuente IFC exacta fuera de límites.")
    require(b"\x00" not in raw and raw.count(b"#")<=MAX_MARKERS,"Límite preliminar de referencias IFC excedido.")
    text=raw.decode("utf-8-sig");del raw
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),"Solo IFC STEP de texto.")
    declared=declared_step_ids(text)
    import ifcopenshell
    model=ifcopenshell.file.from_string(text);del text
    # The native entity index is unique even when by_type retains duplicate
    # malformed definitions. Compare all IDs to the independently read
    # declarations; this is identity accounting only, not IFC conformance.
    parsed=model.wrapped_data.entity_names()
    require(len(parsed)==len(declared) and set(parsed)==declared,
            "Inventario de identidades STEP no coincide con las entidades parseadas.")
    step_entity_count=len(declared);del declared,parsed
    data=extract(model,options,step_entity_count)
    if isinstance(data,bytes):sys.stdout.buffer.write(b"Z"+data)
    else:
        encoded=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        require(len(encoded)<=api.MAX_CATALOG,"Catálogo excede límite.");sys.stdout.buffer.write(b"J"+encoded)


if __name__=="__main__":
    try:main()
    except DraftRejected as error:sys.stdout.buffer.write(b"E"+json.dumps({"error":str(error)[:300]},ensure_ascii=False).encode())
    except Exception:sys.stdout.buffer.write(b"E"+json.dumps({"error":"No se pudo obtener geometría IFC dedicada verificable."}).encode())
