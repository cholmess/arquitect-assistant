"""Read-only exact source/template inventory and explicit first drawing-order composer.

Only fill measured identity and explicitly declared duplicated fields; never
select a source, discipline, storey, frame, titleblock or approval by inference.
"""
from app.core import drawing_production_work_order as work, large_specialty, cad_execution, plan_compiler as compiler
from app.core.cad_base import MAX_DXF
from app.core.sheet_profile import validate_profile
from app.core.office_titleblock import SCHEMA as BLOCK,FLAT_SCHEMA as FLAT,COMBINED_SCHEMA as COMBINED
from app.core.office_sheet_composition import prepare_compiler_template,compiler_sheet
from app.core.cad_revision import proposal_id,sha

INVENTORY="drawing-production-inventory/v1"
CHOICES="drawing-production-choices/v1"
DIAGNOSTIC="drawing-production-composer-result/v1"
MAX_INVENTORY=2*1024*1024
MAX_CHOICES=512*1024
MAX_DIAGNOSTIC=2*1024*1024
LIMITATIONS=[
    "Exact selected source and template metadata only; no automatic source, discipline, room, level, frame or titleblock selection.",
    "Storey placement evidence is not frame alignment, containment coverage or a geometry plan.",
    "Composer fills measured byte IDs and explicit repeated declarations only. Template preview confirmation is not a drawing plan confirmation or permission to execute.",
    "Candidate work order requires separate source/geometry plan, human confirmation and verified derivative execution; no issue, approval or submission."
]
require=work.require


def _names(models,template):
    require(isinstance(models,list) and 1<=len(models)<=6,"Selecciona explícitamente 1–6 IFC.")
    require(all(work.token(n) and n.lower().endswith(".ifc") for n in models)
            and work.token(template) and template.lower().endswith(".dxf"),"Nombres de fuente explícitos inválidos.")
    names=[*models,template]
    require(len({n.casefold() for n in names})==len(names),"Nombres de fuente duplicados.")
    return names


def _flat(selection):
    if selection is None:return
    require(work.exact(selection,("layout","layer")) and all(isinstance(x,str) and 0<len(x)<=160 and x.isprintable() for x in selection.values())
            and selection["layout"].casefold()!="model","Selecciona layout de papel y capa explícitos.")


def _combined(selection):
    if selection is None:return
    require(work.exact(selection,("layout","layers")) and isinstance(selection["layout"],str) and 0<len(selection["layout"])<=160
            and selection["layout"].isprintable() and selection["layout"].casefold()!="model"
            and isinstance(selection["layers"],list) and 1<=len(selection["layers"])<=8
            and all(isinstance(x,str) and 0<len(x)<=160 and x.isprintable() for x in selection["layers"])
            and len(set(selection["layers"]))==len(selection["layers"]),"Selecciona layout y capas de papel combinadas explícitas.")


def template_inventory(template,blob,flat_selection=None,combined_selection=None):
    """Shared exact read-only template catalog, no IFC parse or field choices."""
    require(work.token(template) and template.lower().endswith(".dxf") and isinstance(blob,bytes) and 0<len(blob)<=MAX_DXF,
            "Explicit bounded native template required.")
    _flat(flat_selection);_combined(combined_selection)
    require(flat_selection is None or combined_selection is None,"Selecciona modo plano o combinado, no ambos.")
    identity={"name":template,**work.ident(blob)};blocked=[]
    template_row={"identity":identity,"flat_selection":flat_selection}
    if combined_selection is not None:template_row["combined_selection"]=combined_selection
    try:
        catalog=cad_execution.run("office_titleblock_catalog",{},[blob])
        require(catalog["source_sha256"]==identity["sha256"],"Catálogo de viñeta no corresponde a fuente.")
        template_row["catalog"]=catalog
        if flat_selection:
            require(any(x["layout"]==flat_selection["layout"] and flat_selection["layer"] in x["eligible_layers"] for x in catalog["flat_layouts"]),
                    "Capa/layout plano no está en inventario de plantilla.")
            result=cad_execution.run("office_titleblock_flat_catalog",flat_selection,[blob])
            require(result["source_sha256"]==identity["sha256"] and result["layout"]==flat_selection["layout"]
                    and result["layer"]==flat_selection["layer"],"Inventario plano no corresponde a selección.")
            template_row["flat_catalog"]=result
        if combined_selection:
            layout=combined_selection["layout"];catalogs=[]
            for layer in combined_selection["layers"]:
                require(any(x["layout"]==layout and layer in x["eligible_layers"] for x in catalog["flat_layouts"]),
                        "Capa/layout combinado no está en inventario de plantilla.")
                result=cad_execution.run("office_titleblock_flat_catalog",{"layout":layout,"layer":layer},[blob])
                require(result["source_sha256"]==identity["sha256"] and result["layout"]==layout and result["layer"]==layer,
                        "Inventario de papel combinado no corresponde a selección.")
                catalogs.append(result)
            template_row["combined_catalogs"]=catalogs
    except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as exc:
        blocked.append({"source":template,"reason":str(exc)[:200] or "Catálogo de plantilla no disponible."})
    return template_row,blocked


def inventory(models,template,files,flat_selection=None,combined_selection=None):
    names=_names(models,template);_flat(flat_selection);_combined(combined_selection)
    require(flat_selection is None or combined_selection is None,"Selecciona modo plano o combinado, no ambos.")
    require(isinstance(files,dict) and set(files)==set(names) and all(isinstance(files[n],bytes) for n in names),
            "Se requieren sólo los archivos explícitamente elegidos.")
    require(all(0<len(files[n])<=compiler.MAX_FILE for n in models) and sum(len(files[n]) for n in models)<=compiler.MAX_TOTAL
            and 0<len(files[template])<=MAX_DXF,"Fuentes fuera de límites ordinarios.")
    identities={n:{"name":n,**work.ident(files[n])} for n in names}
    require(len({i["sha256"] for i in identities.values()})==len(names),"Fuentes con bytes duplicados.")
    sources=[];blocked=[]
    for n in models:
        row={"identity":identities[n]}
        try:
            r=large_specialty.run(n,files[n],identities[n]["sha256"],space_catalog=True)
            require(r["source"]=={"filename":n,"sha256":identities[n]["sha256"]}
                    and r["source_step_identity_inventory_verified"] is True,"Catálogo IFC no corresponde a fuente.")
            selected=[]
            for s in r["storeys"]:
                allowed=(s["guid_unique"] is True and s["terminal_storey_guard"]["status"]=="unique_terminal_storey_boundary"
                         and isinstance(s["placement_origin_m"],list) and len(s["placement_origin_m"])==3)
                selected.append({"step_id":s["step_id"],"guid":s["guid"],"name":s["name"],"raw_elevation":s["raw_elevation"],
                                 "placement_origin_m":s["placement_origin_m"],"guid_unique":s["guid_unique"],
                                 "terminal_storey_guard":s["terminal_storey_guard"],"selectable_identity":allowed})
            row.update(ifc_schema=r["ifc_schema"],source_step_entities=r["source_step_entities"],
                       unit_evidence=r["unit_evidence"],storeys=selected,catalog_sha256=proposal_id(r))
            if not any(s["selectable_identity"] for s in selected):
                blocked.append({"source":n,"reason":"No hay identidad de nivel IFC con ubicación explícita elegible."})
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as exc:
            row["storeys"]=[];blocked.append({"source":n,"reason":str(exc)[:200] or "Catálogo IFC no disponible."})
        sources.append(row)
    template_row,template_blockers=template_inventory(template,files[template],flat_selection,combined_selection)
    blocked.extend(template_blockers)
    report={"schema":INVENTORY,"status":"blocked" if blocked else "explicit_choices_required",
            "sources":sources,"template":template_row,"blockers":blocked,
            "source_selection_inferred":False,"alignment_verified":False,"design_inferred":False,
            "professional_approval":False,"limitations":LIMITATIONS}
    report["inventory_sha256"]=proposal_id(report)
    raw=work.canonical(report);require(len(raw)<=MAX_INVENTORY,"Inventario excede límite.")
    return raw


def inventory_inputs(raw):
    report=work.decode(raw,MAX_INVENTORY)
    require(isinstance(report,dict) and report.get("schema")==INVENTORY and isinstance(report.get("sources"),list)
            and 1<=len(report["sources"])<=6 and isinstance(report.get("template"),dict),"Inventario explícito inválido.")
    identities=[work.source_identity(s["identity"],".ifc",compiler.MAX_FILE) for s in report["sources"]]
    template=work.source_identity(report["template"]["identity"],".dxf",MAX_DXF)
    models=[s["name"] for s in identities];_names(models,template["name"])
    require(sum(s["bytes"] for s in identities)<=compiler.MAX_TOTAL,"Fuentes IFC fuera de límite ordinario.")
    require(len({s["sha256"] for s in identities+[template]})==len(identities)+1,"Fuentes con bytes duplicados.")
    flat=report["template"].get("flat_selection");_flat(flat)
    combined=report["template"].get("combined_selection");_combined(combined)
    require(flat is None or combined is None,"Inventario plano/combinado contradictorio.")
    require(work.digest(report.get("inventory_sha256")) and report["inventory_sha256"]==proposal_id({k:v for k,v in report.items() if k!="inventory_sha256"}),
            "Autodigest de inventario no coincide.")
    return report,identities+[template],flat


def _missing(o,keys,prefix,missing):
    require(isinstance(o,dict),f"Objeto explícito requerido: {prefix or 'choices'}.")
    require(set(o)<=set(keys),f"Campos no admitidos: {prefix or 'choices'}.")
    missing.extend(prefix+k for k in sorted(set(keys)-set(o)))


def template_missing(c,missing):
    if "template_selection" in c:
        t=c["template_selection"];_missing(t,("name","sample_sheet_id","request","placement"),"template_selection.",missing)
        if "placement" in t:
            keys=("schema","reserved_rect_mm","viewport_rect_mm","confirm_reserved_area")
            if (isinstance(t.get("request"),dict) and t["request"].get("schema")==COMBINED) or (isinstance(t["placement"],dict) and t["placement"].get("schema")=="office-sheet-placement-combined/v1"):
                keys+=("paper_reserved_rects_mm","draft_warning_insert_mm")
            _missing(t["placement"],keys,"template_selection.placement.",missing)
        if "request" in t:
            r=t["request"];require(isinstance(r,dict),"Solicitud de plantilla explícita requerida.")
            prefix="template_selection.request."
            if "schema" not in r:missing.append(prefix+"schema")
            else:
                schema=r["schema"];require(schema in (BLOCK,FLAT,COMBINED),"Esquema de selección de plantilla no admitido.")
                common=("schema","layout","static_text_handles","fields","confirm_blank_stationery","confirm_paper_mm")
                extra=(("insert_handle",) if schema==BLOCK else ("geometry_handles","confirm_standard_font_substitution","confirm_discard_xdata") if schema==FLAT else ("insert_handle","paper_geometry_handles","paper_static_text_handles","excluded_paper_handles","confirm_standard_font_substitution","confirm_discard_xdata"))
                _missing(r,common+extra,prefix,missing)
                if "fields" in r:
                    require(isinstance(r["fields"],list) and len(r["fields"])<=48,"Campos de viñeta fuera de límites.")
                    if not r["fields"]:missing.append(prefix+"fields[]")
                    for i,f in enumerate(r["fields"]):
                        _missing(f,("tag","role") if schema in (BLOCK,COMBINED) else ("source_handle","tag","role"),prefix+f"fields[{i}].",missing)

def choice_missing(c):
    missing=[]
    keys=("schema","inventory_sha256","work_order_id","frame_declaration","sources","levels","scale","paper","room_tags","sheet_profile","template_selection")
    _missing(c,keys,"",missing)
    if "frame_declaration" in c:_missing(c["frame_declaration"],("reference","confirm_common_project_coordinates"),"frame_declaration.",missing)
    if "sources" in c:
        require(isinstance(c["sources"],list) and len(c["sources"])<=6,"Lista explícita de fuentes inválida.")
        if not c["sources"]:missing.append("sources[]")
        for i,s in enumerate(c["sources"]):
            pre=f"sources[{i}].";_missing(s,("name","discipline","level_bindings"),pre,missing)
            if "level_bindings" in s:
                require(isinstance(s["level_bindings"],list) and len(s["level_bindings"])<=8,"Lista explícita de niveles inválida.")
                if not s["level_bindings"]:missing.append(pre+"level_bindings[]")
                for j,b in enumerate(s["level_bindings"]):_missing(b,("level","storey_guid","storey_step_id"),pre+f"level_bindings[{j}].",missing)
    if "levels" in c:
        require(isinstance(c["levels"],list) and len(c["levels"])<=8,"Lista explícita de cortes inválida.")
        if not c["levels"]:missing.append("levels[]")
        for i,l in enumerate(c["levels"]):_missing(l,("level","section_z","band_bottom","band_top"),f"levels[{i}].",missing)
    if "sheet_profile" in c:
        profile=c["sheet_profile"]
        _missing(profile,("schema","project_code","project_title","office","purpose","sheets"),"sheet_profile.",missing)
        if "sheets" in profile:
            require(isinstance(profile["sheets"],list) and len(profile["sheets"])<=72,"Registro explícito de láminas inválido.")
            if not profile["sheets"]:missing.append("sheet_profile.sheets[]")
            for i,s in enumerate(profile["sheets"]):_missing(s,("level","discipline","sheet_id","title","revision","date","prepared_by"),f"sheet_profile.sheets[{i}].",missing)
    template_missing(c,missing)
    return sorted(missing)


def _diagnostic(status,report,raw_choices,**kwargs):
    value={"schema":DIAGNOSTIC,"status":status,"inventory_sha256":report["inventory_sha256"],
           "choices_raw":work.ident(raw_choices),"professional_approval":False,"candidate_order_emitted":False,
           "drawing_execution_performed":False,"limitations":LIMITATIONS,**kwargs}
    encoded=work.canonical(value);require(len(encoded)<=MAX_DIAGNOSTIC,"Resultado de composición excede límite.")
    return encoded


def resolve_template_request(template_row,t,sheets,cfg):
    """Fill exact observed template choices without reading source bytes."""
    require(t["name"]==template_row["identity"]["name"],"Plantilla elegida no coincide con inventario.")
    sample=[s for s in sheets.values() if s["sheet_id"]==t["sample_sheet_id"]]
    require(len(sample)==1,"Selecciona código exacto de lámina de muestra para campos de viñeta.")
    req=dict(t["request"])
    require(req["confirm_blank_stationery"] is True and req["confirm_paper_mm"] is True,"Declara papelería neutra y unidades explícitamente.")
    # Inventory contains the actual native candidates or explicit flat layer.
    if req["schema"] in (BLOCK,COMBINED):
        hits=[x for x in template_row["catalog"]["candidates"] if x["layout"]==req["layout"] and x["insert_handle"]==req["insert_handle"]]
        require(len(hits)==1 and hits[0]["candidate_flat_block"] is True,"INSERT/layout exacto no elegible en inventario.")
        require(all(isinstance(f["tag"],str) and f["tag"] in {x["tag"] for x in hits[0]["field_tags"]} for f in req["fields"]),
                "Campo exacto no observado en plantilla.")
        require(isinstance(req["static_text_handles"],list) and all(isinstance(h,str) for h in req["static_text_handles"]) and set(req["static_text_handles"])<={x["handle"] for x in hits[0]["text_labels"]},
                "Etiqueta estática no observada en plantilla.")
        if req["schema"]==COMBINED:
            selection=template_row.get("combined_selection");catalogs=template_row.get("combined_catalogs")
            require(isinstance(selection,dict) and selection["layout"]==req["layout"] and isinstance(catalogs,list),
                    "Selecciona inventario explícito combinado de layout/capas.")
            handles={x["handle"] for fc in catalogs for x in fc["entities"]}
            require(all(isinstance(req[k],list) for k in ("paper_geometry_handles","paper_static_text_handles","excluded_paper_handles"))
                    and all(isinstance(h,str) for h in req["paper_geometry_handles"]+req["paper_static_text_handles"]+req["excluded_paper_handles"])
                    and set(req["paper_geometry_handles"]+req["paper_static_text_handles"]+req["excluded_paper_handles"])<=handles,
                    "Handle de papel combinado no observado en inventario.")
            req["declared_paper"]=cfg["paper"]
    else:
        fc=template_row.get("flat_catalog")
        require(isinstance(fc,dict) and fc["layout"]==req["layout"],"Selecciona inventario plano explícito de layout/capa.")
        handles={x["handle"] for x in fc["entities"]}
        require(isinstance(req["geometry_handles"],list) and isinstance(req["static_text_handles"],list)
                and all(isinstance(h,str) for h in req["geometry_handles"]+req["static_text_handles"]+[f["source_handle"] for f in req["fields"]])
                and set(req["geometry_handles"]+req["static_text_handles"]+[f["source_handle"] for f in req["fields"]])<=handles,
                "Handle plano no observado en inventario.")
    fields=[]
    for f in req["fields"]:
        role=f["role"];require(isinstance(role,str) and (role=="scale" or role in sample[0] or role=="paper" and req["schema"]==COMBINED),"Rol de campo no corresponde a lámina declarada.")
        value=f"1:{cfg['scale']}" if role=="scale" else cfg["paper"] if role=="paper" else sample[0][role]
        fields.append({**f,"value":value})
    req["fields"]=fields;req["source_sha256"]=template_row["identity"]["sha256"]
    return req


def review_template(template_row,t,sheets,cfg,template_blob):
    """Reproduce observed selection and all-sheet native layout preview only."""
    req=resolve_template_request(template_row,t,sheets,cfg)
    preview=cad_execution.run("office_titleblock_preview",{"request":req},[template_blob])
    require(preview["source_sha256"]==req["source_sha256"] and work.digest(preview["confirmation_sha256"])
            and preview["confirmation_sha256"]==proposal_id({k:v for k,v in preview.items() if k!="confirmation_sha256"}),
            "Vista previa de viñeta no corresponde.")
    prospective={"schema":"ifc-office-template/v1","request":req,"confirmation_sha256":preview["confirmation_sha256"],"placement":t["placement"]}
    # Read-only prospective validation; this hash is NOT a human confirmation.
    validated=prepare_compiler_template(template_blob,prospective,compiler.PAPERS[cfg["paper"]])
    require(work.canonical(validated[1])==work.canonical(preview),"Vista previa de viñeta no reproduce resultado observado.")
    layouts=[{"sheet_id":meta["sheet_id"],"level":meta["level"],"discipline":meta["discipline"],
              "layout":compiler_sheet(prospective,validated,meta,cfg["scale"])["content_signature_component"]}
             for meta in sheets.values()]
    return prospective,preview,layouts


def compose(inventory_raw,choices_raw,files,template_confirmation=None):
    r,ids,flat=inventory_inputs(inventory_raw)
    names=[i["name"] for i in ids];template=names[-1]
    # Reject malformed decisions and obviously stale originals before any
    # metadata worker; a self-hashed report is still NOT a trusted inventory.
    choices=work.decode(choices_raw,MAX_CHOICES)
    require(isinstance(choices,dict),"Decisiones explícitas inválidas.")
    missing=choice_missing(choices)
    if "schema" in choices:require(choices["schema"]==CHOICES,"Esquema de decisiones inválido.")
    if "inventory_sha256" in choices:require(choices["inventory_sha256"]==r["inventory_sha256"],"Decisiones no vinculadas al inventario exacto.")
    require(template_confirmation is None or work.digest(template_confirmation),"Confirmación de composición inválida.")
    require(isinstance(files,dict) and set(files)==set(names) and
            all(isinstance(files[i["name"]],bytes) and len(files[i["name"]])==i["bytes"] and
                work.ident(files[i["name"]])=={"bytes":i["bytes"],"sha256":i["sha256"]} for i in ids),
            "Inventario o fuentes cambiaron; prepara inventario nuevo.")
    # Exact raw report + actual metadata replay. A resealed invented inventory
    # or replaced original cannot supply a candidate order.
    require(inventory(names[:-1],template,files,flat,r["template"].get("combined_selection"))==inventory_raw,"Inventario o fuentes cambiaron; prepara inventario nuevo.")
    if r["status"]=="blocked":return _diagnostic("inventory_blocked",r,choices_raw,blockers=r["blockers"],missing_choices=missing)
    if missing:return _diagnostic("choices_required",r,choices_raw,missing_choices=missing)
    require(work.token(choices["work_order_id"]) and type(choices["room_tags"]) is bool,"ID de orden y etiquetas de recinto explícitos requeridos.")
    frame=choices["frame_declaration"]
    require(frame["confirm_common_project_coordinates"] is True and isinstance(frame["reference"],str)
            and 0<len(frame["reference"].strip())<=250 and frame["reference"].isprintable(),"Confirma referencia de coordenadas comunes explícita.")
    cfg={"levels":choices["levels"],"scale":choices["scale"],"paper":choices["paper"],"room_tags":choices["room_tags"],
         "confirm_common_coordinates":frame["confirm_common_project_coordinates"],"sheet_profile":choices["sheet_profile"]}
    levels=compiler.levels_from_config(cfg);labels={l["level"] for l in levels}
    actual={s["identity"]["name"]:s for s in r["sources"]}
    sources=[];roles={};scope_missing=[]
    for s in choices["sources"]:
        name=s["name"];require(isinstance(name,str) and name in actual and name not in roles,"Fuente elegida no corresponde a inventario.")
        require(isinstance(s["discipline"],str) and s["discipline"] in compiler.DISCIPLINES,"Especialidad explícita inválida.")
        rows=s["level_bindings"]
        require(len(rows)<=len(labels),"Vínculos de nivel fuera del alcance explícito.")
        available={i["step_id"]:i for i in actual[name]["storeys"] if i["selectable_identity"]}
        for b in rows:
            require(type(b["storey_step_id"]) is int and isinstance(b["storey_guid"],str) and isinstance(b["level"],str)
                    and b["level"] in labels and b["storey_step_id"] in available
                    and available[b["storey_step_id"]]["guid"]==b["storey_guid"],"Vínculo de nivel no corresponde a catálogo exacto.")
        require(len({b["level"] for b in rows})==len(rows) and len({b["storey_step_id"] for b in rows})==len(rows),"Niveles repetidos.")
        scope_missing.extend(f"sources[{name}].level_bindings[{l}]" for l in sorted(labels-{b["level"] for b in rows}))
        roles[name]=s["discipline"];sources.append({"identity":actual[name]["identity"],"discipline":s["discipline"],"level_bindings":rows})
    require(len(set(roles.values()))==len(roles),"Especialidades declaradas repetidas.")
    scope_missing.extend(f"sources[{n}]" for n in sorted(set(actual)-set(roles)))
    if scope_missing:return _diagnostic("choices_required",r,choices_raw,missing_choices=sorted(scope_missing))
    cfg["disciplines"]=roles;compiler.validate([(n,b"x") for n in roles],cfg)
    sheets=validate_profile(cfg["sheet_profile"],labels,compiler.DISCIPLINES)
    expected_sheets={(l,d) for l in labels for d in roles.values()}
    require(set(sheets or {})<=expected_sheets,"Registro de láminas incluye niveles/especialidades no declarados.")
    absent=expected_sheets-set(sheets or {})
    if absent:return _diagnostic("choices_required",r,choices_raw,missing_choices=[f"sheet_profile.sheets[{l}/{d}]" for l,d in sorted(absent)])
    prospective,preview,layouts=review_template(r["template"],choices["template_selection"],sheets,cfg,files[template])
    # The native titleblock's existing hash binds only sample stationery.
    # This operator must separately confirm the complete read-only composition
    # (all raw decisions, every sheet layout, exact candidate order). Keep the
    # underlying compiler hash unchanged, never substitute the outer consent.
    cfg["native_titleblock"]=prospective
    order={"schema":work.SCHEMA,"work_order_id":choices["work_order_id"],"frame_declaration":frame,
           "sources":sources,"native_template":r["template"]["identity"],"compiler_manifest":cfg}
    raw=work.canonical(order);work.order_inputs(raw)
    confirmation=proposal_id({"schema":"drawing-production-composition-confirmation/v1",
        "inventory_raw":work.ident(inventory_raw),"choices_raw":work.ident(choices_raw),
        "native_preview":preview,"native_layouts":layouts,"candidate_order_raw":work.ident(raw)})
    if template_confirmation is None:
        return _diagnostic("template_preview_required",r,choices_raw,inventory_raw=work.ident(inventory_raw),
                           template_preview=preview,native_layouts=layouts,candidate_order_raw=work.ident(raw),
                           required_template_confirmation_sha256=confirmation,
                           native_template_preview_confirmation_sha256=preview["confirmation_sha256"],
                           template_confirmation_performed=False)
    require(template_confirmation==confirmation,
            "Composición de plantilla cambió o no fue confirmada explícitamente; vuelve a revisar todas las decisiones y láminas.")
    return raw
