"""Explicit local recipe composer for one source and separate authored IFC views.

Only fill observed immutable identities and explicitly repeated declarations.
Candidate bundle carries exact existing typed inventory/declaration/recipe
bytes; source-plan and derivative confirmation remain entirely separate.
"""
import json

from app.core import declared_ifc_native as native, declared_ifc_views as views
from app.core import declared_ifc_tag_labels as tags, drawing_order_composer as ordinary
from app.core import drawing_production_work_order as work, plan_compiler as compiler
from app.core.sheet_profile import validate_profile
from app.core.cad_revision import proposal_id
from app.core import office_titleblock as tb

INVENTORY="mixed-native-composer-inventory/v1"
CHOICES="mixed-native-composer-choices/v1"
REVIEW="mixed-native-composer-review/v1"
BUNDLE="mixed-native-candidate-bundle/v1"
CONFIRM="mixed-native-composition-confirmation/v1"
MAX_BUNDLE=8*1024*1024
MAX_CHOICES=512*1024
LIMITATIONS=[
    "One exact original IFC and template. No automatically selected storey, occurrence, view, palette role, context, plane, sheet, Tag, label position or template entity.",
    "Fill only measured source identities and explicitly repeated fields from reviewed source-view and template catalogues. Literal Tag text only from an explicitly chosen eligible authored occurrence.",
    "Read-only composition review is not a geometry/placement/overlap proof or permission to produce drafts. Separate exact labelled or unlabelled source-plan review and confirmation are required.",
    "Candidate bundle integrity/digest is not identity/authorship authentication or evidence of professional approval, issue, submission or design."
]
require=work.require


def inventory(name,blob,template_name,template,*,include_tag_catalog,flat_selection=None,combined_selection=None):
    require(type(include_tag_catalog) is bool,"Explicitly choose whether to inspect authored Tags.")
    raw_source=views.inventory(name,blob)
    v=json.loads(raw_source)
    tr,blocked=ordinary.template_inventory(template_name,template,flat_selection,combined_selection)
    require(len(work.canonical(tr))<=ordinary.MAX_INVENTORY,"Native template catalogue exceeds local cap.")
    tag=None
    if include_tag_catalog:
        try:tag=json.loads(tags.catalog(name,blob))
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as e:
            blocked.append({"source":name,"reason":"Authored Tag catalogue not available: "+str(e)[:180]})
    result={"schema":INVENTORY,"status":"blocked" if blocked else "explicit_choices_required",
            "source_inventory":v,"source_inventory_raw":work.ident(raw_source),
            "template":tr,"include_tag_catalog":include_tag_catalog,"tag_catalogue":tag,
            "blockers":blocked,"selection_inferred":False,"geometry_evaluated":False,"professional_approval":False,
            "limitations":LIMITATIONS}
    result["inventory_sha256"]=proposal_id(result)
    data=work.canonical(result);require(len(data)<=MAX_BUNDLE,"Mixed inventory bundle exceeds local cap.")
    return data


def inventory_inputs(raw):
    r=work.decode(raw,MAX_BUNDLE)
    require(work.exact(r,("schema","status","source_inventory","source_inventory_raw","template","include_tag_catalog","tag_catalogue",
                         "blockers","selection_inferred","geometry_evaluated","professional_approval","limitations","inventory_sha256"))
            and r["schema"]==INVENTORY and r["inventory_sha256"]==proposal_id({k:v for k,v in r.items() if k!="inventory_sha256"})
            and type(r["include_tag_catalog"]) is bool and r["limitations"]==LIMITATIONS
            and all(r[k] is False for k in ("selection_inferred","geometry_evaluated","professional_approval"))
            and isinstance(r["blockers"],list) and r["status"]==("blocked" if r["blockers"] else "explicit_choices_required"),
            "Mixed inventory bundle digest/schema invalid.")
    source=r["source_inventory"];template=r["template"]["identity"]
    require(isinstance(source,dict) and source.get("schema")==views.INVENTORY and source["inventory_sha256"]==proposal_id({k:v for k,v in source.items() if k!="inventory_sha256"}),
            "Source view catalogue invalid.")
    source_raw=work.canonical(source)
    require(len(source_raw)<=views.MAX_JSON and r["source_inventory_raw"]==work.ident(source_raw),"Source inventory identity changed.")
    source_id=work.source_identity(source["source"],".ifc",compiler.MAX_FILE)
    template_id=work.source_identity(template,".dxf",native.MAX_DXF)
    if r["tag_catalogue"] is not None:
        tag=r["tag_catalogue"]
        require(r["include_tag_catalog"] and isinstance(tag,dict) and tag.get("schema")==tags.CATALOG and tag["source"]==source_id
                and tag["catalog_sha256"]==proposal_id({k:v for k,v in tag.items() if k!="catalog_sha256"})
                and len(work.canonical(tag))<=tags.MAX_CATALOG
                and tag["selection_inferred"] is False and tag["professional_approval"] is False
                and tag["limitations"]==tags.LIMITATIONS and tag["status"]=="explicit_literal_tag_choices_required",
                "Tag catalogue invalid.")
    require(r["status"]=="blocked" or (r["tag_catalogue"] is not None)==r["include_tag_catalog"],
            "Ready catalogue presence differs from explicit Tag catalogue choice.")
    ordinary._flat(r["template"].get("flat_selection"));ordinary._combined(r["template"].get("combined_selection"))
    require(r["template"].get("flat_selection") is None or r["template"].get("combined_selection") is None,
            "Contradictory exact template inventory selection.")
    return r,source_id,template_id,source_raw


def missing_choices(c):
    missing=[]
    ordinary._missing(c,("schema","inventory_sha256","recipe_id","frame_declaration","paper","scale","project","views","template_selection"),"",missing)
    if "frame_declaration" in c:
        ordinary._missing(c["frame_declaration"],("reference","confirm_project_si_coordinates_no_transform"),"frame_declaration.",missing)
    if "project" in c:
        ordinary._missing(c["project"],("project_code","project_title","office","purpose"),"project.",missing)
    if "views" in c:
        require(isinstance(c["views"],list) and len(c["views"])<=views.MAX_VIEWS,"Explicit view list invalid.")
        if not c["views"]:missing.append("views[]")
        for i,v in enumerate(c["views"]):
            pre=f"views[{i}]."
            ordinary._missing(v,("view_id","declared_role","storey_step_id","mode","plane_z","band_bottom","band_top","selected_step_ids",
                                  "palette_role","context_view_ids","sheet","literal_tag_labels"),pre,missing)
            if "sheet" in v:
                ordinary._missing(v["sheet"],("level","sheet_id","title","revision","date","prepared_by"),pre+"sheet.",missing)
            if "selected_step_ids" in v:
                require(isinstance(v["selected_step_ids"],list) and len(v["selected_step_ids"])<=views.MAX_ELEMENTS,"Explicit selected occurrence list invalid.")
                if not v["selected_step_ids"]:missing.append(pre+"selected_step_ids[]")
            if "context_view_ids" in v:
                require(isinstance(v["context_view_ids"],list) and len(v["context_view_ids"])<views.MAX_VIEWS,"Context list invalid.")
            if "literal_tag_labels" in v:
                require(isinstance(v["literal_tag_labels"],list) and len(v["literal_tag_labels"])<=tags.MAX_LABELS,"Explicit Tag label list invalid.")
                for j,l in enumerate(v["literal_tag_labels"]):
                    lp=pre+f"literal_tag_labels[{j}]."
                    ordinary._missing(l,("step_id","placement","height_m"),lp,missing)
                    if "placement" in l:
                        place=l["placement"];require(isinstance(place,dict),"Explicit Tag placement object required.")
                        if "mode" not in place:missing.append(lp+"placement.mode")
                        else:
                            require(place["mode"] in ("absolute_xy","bbox_center_offset"),"Explicit Tag placement mode required.")
                            ordinary._missing(place,("mode","anchor_m" if place["mode"]=="absolute_xy" else "offset_m"),lp+"placement.",missing)
    ordinary.template_missing(c,missing)
    return sorted(missing)


def _ids(candidate):
    return {k:work.ident(work.canonical(v)) for k,v in candidate.items()}


def _confirmation(review):
    return proposal_id({"schema":CONFIRM,**review})


def compose(name,blob,template_name,template,inventory_raw,choices_raw,confirmation=None):
    r,source_id,template_id,source_raw=inventory_inputs(inventory_raw)
    c=work.decode(choices_raw,MAX_CHOICES)
    missing=missing_choices(c)
    if "schema" in c:require(c["schema"]==CHOICES,"Explicit mixed choice schema required.")
    if "inventory_sha256" in c:require(c["inventory_sha256"]==r["inventory_sha256"],"Choices not bound to exact reviewed inventory.")
    require(confirmation is None or work.digest(confirmation),"Invalid composition confirmation.")
    require(views._source(name,blob)==source_id and template_name==template_id["name"] and isinstance(template,bytes)
            and work.ident(template)=={"sha256":template_id["sha256"],"bytes":template_id["bytes"]},
            "Original source/template changed.")
    require(inventory(name,blob,template_name,template,include_tag_catalog=r["include_tag_catalog"],
                      flat_selection=r["template"].get("flat_selection"),combined_selection=r["template"].get("combined_selection"))==inventory_raw,
            "Mixed inventory changed or fabricated; prepare a new inventory.")
    diagnostic={"schema":REVIEW,"inventory_raw":work.ident(inventory_raw),"choices_raw":work.ident(choices_raw),
                "professional_approval":False,"composition_confirmed":False,"candidate_bundle_emitted":False,
                "geometry_evaluated":False,"drawing_execution_performed":False,"limitations":LIMITATIONS}
    if r["status"]=="blocked" or missing:
        diagnostic.update(status="inventory_blocked" if r["status"]=="blocked" else "choices_required",blockers=r["blockers"],missing_choices=missing)
        return work.canonical(diagnostic)
    require(work.token(c["recipe_id"]) and isinstance(c["paper"],str) and c["paper"] in compiler.PAPERS and type(c["scale"]) is int
            and c["scale"] in (20,25,50,75,100,150,200,250,500),"Explicit recipe ID, supported paper and scale required.")
    floors={s["step_id"]:s for s in r["source_inventory"]["storeys"]}
    members={s["step_id"]:s for s in r["source_inventory"]["nonopening_elements"]}
    tagcat=r["tag_catalogue"];tagrows={t["step_id"]:t for t in tagcat["rows"]} if tagcat else {}
    declared=[];bindings=[];sheets=[];labels=[]
    for v in c["views"]:
        step=v["storey_step_id"]
        require(type(step) is int and step in floors and floors[step]["eligible_explicit_direct_storey"],"Explicit storey STEP not eligible; name is not selection.")
        floor=floors[step];occ=[]
        for k in v["selected_step_ids"]:
            require(type(k) is int and k in members,"Explicit occurrence STEP not observed.")
            occ.append(views.ident(members[k]))
        declared.append({k:v[k] for k in ("view_id","declared_role","mode","plane_z","band_bottom","band_top")}|{
            "storey":{"step_id":step,"guid":floor["guid"]},"selected_occurrences":occ})
        sheets.append({**v["sheet"],"discipline":v["palette_role"]})
        bindings.append({k:v[k] for k in ("view_id","palette_role","context_view_ids")}|{"sheet_id":v["sheet"]["sheet_id"]})
        tagsteps=set()
        for l in v["literal_tag_labels"]:
            k=l["step_id"]
            require(type(k) is int and k in v["selected_step_ids"] and k not in tagsteps,"Explicit Tag must be unique and selected in its primary view.")
            tagsteps.add(k);candidate=tagrows.get(k)
            require(candidate and candidate["status"]=="explicit_choice_required" and tags.literal(candidate["tag"])
                    and views.ident(candidate)==views.ident(members[k]),"Tag choice not eligible in reviewed exact authored catalogue.")
            placement=l["placement"]
            if placement["mode"]=="absolute_xy":tags._pair(placement["anchor_m"])
            else:tags._pair(placement["offset_m"],5)
            height=l["height_m"]
            require(type(height) in (int,float) and compiler.finite(height) and 0<height<=1 and 1.5<=height*1000/c["scale"]<=6.,
                    "Explicit supported Tag height/scale required.")
            labels.append({"view_id":v["view_id"],"occurrence":views.ident(candidate),"tag":candidate["tag"],
                           "placement":placement,"height_m":height})
    require(len(labels)<=tags.MAX_LABELS,"Literal Tag selection exceeds cap.")
    declaration={"schema":views.DECLARATION,"source":source_id,"inventory_sha256":r["source_inventory"]["inventory_sha256"],
                 "frame_declaration":c["frame_declaration"],"views":declared}
    d_raw=work.canonical(declaration)
    views._validate(r["source_inventory"],d_raw)
    profile={"schema":"office-sheet-profile/v1",**c["project"],"sheets":sheets}
    recipe={"schema":native.RECIPE,"recipe_id":c["recipe_id"],"source":source_id,"inventory_raw":work.ident(source_raw),
            "declaration_raw":work.ident(d_raw),"native_template":template_id,"paper":c["paper"],"scale":c["scale"],
            "sheet_profile":profile,"view_bindings":bindings,
            "native_titleblock":{"schema":"ifc-office-template/v1","request":{"source_sha256":template_id["sha256"]},
                                 "confirmation_sha256":"0"*64,"placement":c["template_selection"]["placement"]}}
    if labels:recipe["literal_tag_labels"]={"schema":tags.LABELS,"tag_catalog_sha256":tagcat["catalog_sha256"],"labels":labels}
    # Reuse typed recipe structural and scope validation before invoking the
    # native titleblock preview. No geometry worker or candidate generation.
    native.recipe_inputs(name,blob,source_raw,d_raw,template,work.canonical(recipe))
    meta=validate_profile(profile,{s["level"] for s in sheets},compiler.DISCIPLINES)
    spec,preview,layouts=ordinary.review_template(r["template"],c["template_selection"],meta,recipe,template)
    recipe["native_titleblock"]=spec
    recipe_raw=work.canonical(recipe)
    native.recipe_inputs(name,blob,source_raw,d_raw,template,recipe_raw)
    candidate={"source_inventory":r["source_inventory"],"view_declaration":declaration,"recipe":recipe}
    review={"inventory_raw":work.ident(inventory_raw),"inventory_sha256":r["inventory_sha256"],
            "choices_raw":work.ident(choices_raw),"choices_text":choices_raw.decode("utf-8"),
            "inventory_context":{k:v for k,v in r.items() if k!="source_inventory"},
            "candidate_identities":_ids(candidate),"native_preview":preview,"native_layouts":layouts}
    expected=_confirmation(review)
    if confirmation is None:
        diagnostic.update(status="composition_review_required",candidate=candidate,review=review,
                          required_composition_confirmation_sha256=expected,
                          native_template_preview_confirmation_sha256=spec["confirmation_sha256"],
                          label_geometry_placement_verified=False)
        data=work.canonical(diagnostic)
    else:
        require(confirmation==expected,"Complete composition changed; review all candidate source choices, labels and layouts again.")
        bundle={"schema":BUNDLE,"status":"candidate_ready_for_separate_source_plan","candidate":candidate,"review":review,
                "composition_confirmation_sha256":expected,"professional_approval":False,"geometry_evaluated":False,
                "drawing_execution_performed":False,"limitations":LIMITATIONS}
        bundle["bundle_sha256"]=proposal_id(bundle)
        data=work.canonical(bundle)
    require(len(data)<=MAX_BUNDLE,"Mixed composition result exceeds local cap.")
    return data


def bundle_inputs(raw):
    """Recover exact canonical existing typed artifacts, not proof of consent.
    The typed planner still independently replays original source, template
    and geometry and needs a separate exact plan confirmation.
    """
    b=work.decode(raw,MAX_BUNDLE)
    require(work.exact(b,("schema","status","candidate","review","composition_confirmation_sha256","professional_approval",
                         "geometry_evaluated","drawing_execution_performed","limitations","bundle_sha256"))
            and b["schema"]==BUNDLE and b["status"]=="candidate_ready_for_separate_source_plan"
            and b["bundle_sha256"]==proposal_id({k:v for k,v in b.items() if k!="bundle_sha256"})
            and b["limitations"]==LIMITATIONS and all(b[k] is False for k in ("professional_approval","geometry_evaluated","drawing_execution_performed")),
            "Candidate bundle integrity/schema invalid.")
    c=b["candidate"];review=b["review"]
    require(work.exact(c,("source_inventory","view_declaration","recipe")) and
            work.exact(review,("inventory_raw","inventory_sha256","choices_raw","choices_text","inventory_context","candidate_identities","native_preview","native_layouts"))
            and review["candidate_identities"]==_ids(c) and b["composition_confirmation_sha256"]==_confirmation(review),
            "Candidate composition/artifact identities changed.")
    inventory_raw=work.canonical(c["source_inventory"]);declaration_raw=work.canonical(c["view_declaration"]);recipe_raw=work.canonical(c["recipe"])
    require(len(inventory_raw)<=views.MAX_JSON and len(declaration_raw)<=views.MAX_DECLARATION and len(recipe_raw)<=native.MAX_RECIPE,
            "Typed candidate artifact cap exceeded.")
    inv,decl,recipe=c["source_inventory"],c["view_declaration"],c["recipe"]
    preview=review["native_preview"]
    require(inv["schema"]==views.INVENTORY and inv["inventory_sha256"]==proposal_id({k:v for k,v in inv.items() if k!="inventory_sha256"})
            and decl["schema"]==views.DECLARATION and recipe["schema"]==native.RECIPE
            and decl["source"]==recipe["source"]==inv["source"] and decl["inventory_sha256"]==inv["inventory_sha256"]
            and recipe["inventory_raw"]==work.ident(inventory_raw) and recipe["declaration_raw"]==work.ident(declaration_raw)
            and preview["source_sha256"]==recipe["native_template"]["sha256"] and preview["confirmation_sha256"]==recipe["native_titleblock"]["confirmation_sha256"]
            and preview["confirmation_sha256"]==proposal_id({k:v for k,v in preview.items() if k!="confirmation_sha256"}),
            "Typed candidate internal source/template binding invalid.")
    # Reconstruct the exact reviewed canonical inventory without duplicating
    # the (potentially large) source inventory already in candidate.
    context=review["inventory_context"]
    require(isinstance(context,dict) and "source_inventory" not in context,
            "Reviewed inventory context invalid.")
    reconstructed=work.canonical({**context,"source_inventory":inv})
    require(len(reconstructed)<=MAX_BUNDLE and work.ident(reconstructed)==review["inventory_raw"],
            "Exact reviewed inventory bytes changed.")
    observed,source_id,template_id,source_raw=inventory_inputs(reconstructed)
    require(observed["status"]=="explicit_choices_required" and observed["inventory_sha256"]==review["inventory_sha256"]
            and source_raw==inventory_raw and source_id==recipe["source"] and template_id==recipe["native_template"],
            "Exact reviewed inventory scope changed or blocked.")
    _candidate_matches_choices(c,review,inventory_raw,declaration_raw,observed)
    return inventory_raw,declaration_raw,recipe_raw


def _candidate_matches_choices(candidate,review,inventory_raw,declaration_raw,observed):
    """Pure consistency guard against substituted valid-looking candidate scope.

    The bundle is not authentication: somebody can rewrite both explicit
    choices and their self-hashes. The typed source planner independently
    rechecks original source/Tag/template afterwards. This guard prevents
    changing resolved engineering fields without changing the visible choices.
    """
    require(isinstance(review["choices_text"],str),"Original explicit choices missing.")
    raw=review["choices_text"].encode("utf-8")
    require(work.ident(raw)==review["choices_raw"],"Original raw choices digest changed.")
    c=work.decode(raw,MAX_CHOICES)
    require(not missing_choices(c) and c["schema"]==CHOICES and c["inventory_sha256"]==review["inventory_sha256"],
            "Original explicit choices incomplete or not bound to review.")
    inv,decl,recipe=candidate["source_inventory"],candidate["view_declaration"],candidate["recipe"]
    views._validate(inv,declaration_raw)
    keys={"schema","recipe_id","source","inventory_raw","declaration_raw","native_template","paper","scale","native_titleblock","sheet_profile","view_bindings"}
    require(set(recipe) in (keys,keys|{"literal_tag_labels"}) and work.token(recipe["recipe_id"])
            and type(c["scale"]) is int and type(recipe["scale"]) is int and recipe["scale"] in (20,25,50,75,100,150,200,250,500)
            and recipe["paper"] in compiler.PAPERS and work.exact(recipe["native_titleblock"],("schema","request","confirmation_sha256","placement"))
            and recipe["native_titleblock"]["schema"]=="ifc-office-template/v1",
            "Candidate exact recipe schema or numeric scale changed.")
    require(recipe["recipe_id"]==c["recipe_id"] and decl["frame_declaration"]==c["frame_declaration"]
            and recipe["paper"]==c["paper"] and recipe["scale"]==c["scale"],"Candidate recipe or frame differs from original explicit choices.")
    expected_views=[];bindings=[];sheets=[];label_choices=[]
    for v in c["views"]:
        floor=next((s for s in inv["storeys"] if s["step_id"]==v["storey_step_id"] and s["eligible_explicit_direct_storey"]),None)
        require(floor is not None and type(v["storey_step_id"]) is int,"Original explicit storey choice not found.")
        bystep={s["step_id"]:s for s in inv["nonopening_elements"]}
        require(all(type(step) is int and step in bystep for step in v["selected_step_ids"]),"Original explicit occurrence choice not found.")
        expected_views.append({k:v[k] for k in ("view_id","declared_role","mode","plane_z","band_bottom","band_top")}|{
            "storey":{"step_id":floor["step_id"],"guid":floor["guid"]},"selected_occurrences":[views.ident(bystep[s]) for s in v["selected_step_ids"]]})
        bindings.append({k:v[k] for k in ("view_id","palette_role","context_view_ids")}|{"sheet_id":v["sheet"]["sheet_id"]})
        sheets.append({**v["sheet"],"discipline":v["palette_role"]})
        for l in v["literal_tag_labels"]:
            require(type(l["step_id"]) is int and l["step_id"] in v["selected_step_ids"],"Original explicit Tag occurrence not selected.")
            label_choices.append({"view_id":v["view_id"],"occurrence":views.ident(bystep[l["step_id"]]),
                                  "placement":l["placement"],"height_m":l["height_m"]})
    profile={"schema":"office-sheet-profile/v1",**c["project"],"sheets":sheets}
    require(work.canonical(expected_views)==work.canonical(decl["views"]) and work.canonical(bindings)==work.canonical(recipe["view_bindings"])
            and work.canonical(profile)==work.canonical(recipe["sheet_profile"]),
            "Candidate view, context or sheet scope differs from original explicit choices.")
    label_config=recipe.get("literal_tag_labels")
    require(("literal_tag_labels" in recipe)==bool(label_choices),"Candidate literal Tag scope differs from choices.")
    if label_choices:
        require(work.exact(label_config,("schema","tag_catalog_sha256","labels")) and label_config["schema"]==tags.LABELS
                and work.digest(label_config["tag_catalog_sha256"]) and isinstance(label_config["labels"],list)
                and all(work.exact(l,("view_id","occurrence","tag","placement","height_m")) and tags.literal(l["tag"]) for l in label_config["labels"])
                and work.canonical([{k:v for k,v in l.items() if k!="tag"} for l in label_config["labels"]])==work.canonical(label_choices),
                "Candidate literal Tag occurrence/placement differs from original explicit choices.")
        cat=observed["tag_catalogue"]
        require(observed["include_tag_catalog"] and isinstance(cat,dict) and cat["catalog_sha256"]==label_config["tag_catalog_sha256"]
                and cat["status"]=="explicit_literal_tag_choices_required" and cat["limitations"]==tags.LIMITATIONS
                and cat["professional_approval"] is False and cat["selection_inferred"] is False
                and isinstance(cat["rows"],list),"Candidate exact reviewed Tag catalogue changed.")
        bystep={r["step_id"]:r for r in cat["rows"]}
        require(len(bystep)==len(cat["rows"]),"Duplicate reviewed Tag occurrence.")
        seen=set()
        for l in label_config["labels"]:
            step=l["occurrence"]["step_id"];row=bystep.get(step);key=(l["view_id"],step)
            require(key not in seen and row and row["status"]=="explicit_choice_required" and views.ident(row)==l["occurrence"]
                    and row["tag"]==l["tag"] and type(row["global_exact_occurrences"]) is int and row["global_exact_occurrences"]==1
                    and row["tag_utf8_sha256"]==tags.sha(l["tag"].encode("utf-8")),"Candidate literal Tag differs from exact reviewed catalogue.")
            seen.add(key)
    t=c["template_selection"];spec=recipe["native_titleblock"];req=spec["request"]
    require(t["name"]==recipe["native_template"]["name"] and spec["placement"]==t["placement"]
            and req["source_sha256"]==recipe["native_template"]["sha256"],"Candidate native placement/source differs from choices.")
    reduced={k:v for k,v in req.items() if k not in ("source_sha256","declared_paper","fields")}
    reduced["fields"]=[{k:v for k,v in f.items() if k!="value"} for f in req["fields"]]
    require(work.canonical(reduced)==work.canonical(t["request"]),"Candidate template entity/role choice changed.")
    metas=validate_profile(profile,{s["level"] for s in sheets},compiler.DISCIPLINES)
    require(all(not tb.APPROVAL.search(v) for m in metas.values() for v in m.values() if isinstance(v,str)),
            "Approval/signature declarations are not admitted in candidate drafts.")
    required=ordinary.resolve_template_request(observed["template"],t,metas,recipe)
    require(work.canonical(required)==work.canonical(req),"Candidate native request differs from exact reviewed template catalogue.")
    sample=[m for m in metas.values() if m["sheet_id"]==t["sample_sheet_id"]]
    require(len(sample)==1,"Original sample sheet choice not found.")
    for f in req["fields"]:
        role=f["role"];value=f"1:{c['scale']}" if role=="scale" else c["paper"] if role=="paper" else sample[0][role]
        require(f["value"]==value,"Candidate native sample field value differs from choices.")
    require(("declared_paper" in req)==(req["schema"]==ordinary.COMBINED)
            and (req["schema"]!=ordinary.COMBINED or req["declared_paper"]==c["paper"]),"Declared native paper differs from choices.")
    preview=review["native_preview"]
    _preview_scope(preview,req)
    roles={x["role"] for x in preview["template"]["entities"] if x["kind"]=="ATTDEF"}
    layouts=[{"sheet_id":meta["sheet_id"],"level":meta["level"],"discipline":meta["discipline"],
              "layout":ordinary.compiler_sheet(spec,(roles,preview),meta,c["scale"])["content_signature_component"]} for meta in metas.values()]
    require(work.canonical(layouts)==work.canonical(review["native_layouts"]),"Candidate all-sheet layout review differs from original choices.")


def _preview_scope(preview,req):
    """Check explicit selected/reduced preview records, not native geometry."""
    require(work.exact(preview,("status","source_sha256","template","selected_geometry","selected_labels","selected_fields","limitations","confirmation_sha256"))
            and preview["status"]=="office_titleblock_review_required","Candidate template preview scope invalid.")
    ir=preview["template"]
    common=("schema","source_sha256","layout","insert_handle","source_block","paper_mm","block_base","insertion_mm","entities")
    block=("omitted_unselected_text","omitted_unbound_fields")
    flat=("font_substitutions","discarded_entity_xdata","unselected_layout_entities")
    combined=("declared_paper","selected_paper_geometry_count","selected_paper_label_count","excluded_paper_entities",
              "unselected_unsupported_layout_entities","paper_font_substitutions","paper_discarded_entity_xdata")
    schema=req["schema"]
    limits=tb.LIMITATIONS+["Modo combinado explícito: se reconstruye el bloque editable junto con las entidades de papel elegidas en coordenadas exactas del layout. No se trasladan viewports, guías no imprimibles, otros objetos o valores anteriores. Las entidades de papel seleccionadas quedan dentro del bloque editable de destino; fuente sin cambios."] if schema==ordinary.COMBINED else tb.LIMITATIONS
    require(preview["limitations"]==limits,"Native preview limitations changed.")
    require(work.exact(ir,common+(flat if schema==ordinary.FLAT else block+combined if schema==ordinary.COMBINED else block))
            and ir["schema"]==schema and ir["source_sha256"]==req["source_sha256"] and ir["layout"]==req["layout"]
            and ir["insert_handle"]==req.get("insert_handle") and isinstance(ir["entities"],list)
            and len(ir["entities"])<=tb.MAX_ENTITIES,"Candidate native preview/template identity changed.")
    entities=ir["entities"];handles=[e["source_handle"] for e in entities]
    require(len(set(handles))==len(handles),"Duplicate native preview handles.")
    fields=[e for e in entities if e["kind"]=="ATTDEF"]
    texts=[e for e in entities if e["kind"]=="TEXT"]
    geom=[e for e in entities if e["kind"] not in ("TEXT","ATTDEF")]
    require(all(e["kind"] in ("LINE","LWPOLYLINE","CIRCLE","ARC") for e in geom)
            and all(type(preview[k]) is int for k in ("selected_fields","selected_labels","selected_geometry"))
            and (preview["selected_fields"],preview["selected_labels"],preview["selected_geometry"])==(len(fields),len(texts),len(geom))
            and {(f["tag"],f["role"],f["value"]) for f in fields}=={(f["tag"],f["role"],f["value"]) for f in req["fields"]}
            and len(fields)==len(req["fields"]),"Candidate native preview field values or counts changed.")
    if schema==ordinary.FLAT:
        require({e["source_handle"] for e in geom}==set(req["geometry_handles"])
                and {e["source_handle"] for e in texts}==set(req["static_text_handles"])
                and {(e["source_handle"],e["tag"]) for e in fields}=={(f["source_handle"],f["tag"]) for f in req["fields"]},
                "Candidate flat preview selected handles changed.")
    else:
        require({e["source_handle"] for e in texts if e.get("source_scope")!="paper"}==set(req["static_text_handles"]),
                "Candidate block preview static text selection changed.")
    if schema==ordinary.COMBINED:
        require(ir["declared_paper"]==req["declared_paper"]
                and {e["source_handle"] for e in geom if e.get("source_scope")=="paper"}==set(req["paper_geometry_handles"])
                and {e["source_handle"] for e in texts if e.get("source_scope")=="paper"}==set(req["paper_static_text_handles"])
                and {e["handle"] for e in ir["excluded_paper_entities"]}==set(req["excluded_paper_handles"])
                and len(ir["excluded_paper_entities"])==len(req["excluded_paper_handles"]),
                "Candidate combined preview paper selection/exclusion changed.")
