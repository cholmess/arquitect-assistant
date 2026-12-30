"""Explicit STEP choices produce exact old typed source-view recipes."""
import copy,json,os,subprocess,sys
from pathlib import Path

import pytest

from app.core import mixed_native_composer as op
from test_declared_ifc_native import data
from test_declared_ifc_literal_tags import labelled


def choice_from_old(args,bundle):
    name,blob,inventory,declaration,template,recipe=args
    dec=json.loads(declaration);r=json.loads(recipe);profile=r["sheet_profile"];spec=r["native_titleblock"]
    req=copy.deepcopy(spec["request"]);req.pop("source_sha256");req.pop("declared_paper",None)
    req["fields"]=[{k:v for k,v in x.items() if k!="value"} for x in req["fields"]]
    project={k:v for k,v in profile.items() if k not in ("schema","sheets")}
    byview={v["view_id"]:v for v in dec["views"]};bysheet={s["sheet_id"]:s for s in profile["sheets"]}
    views=[]
    for b in r["view_bindings"]:
        v=byview[b["view_id"]];sheet=bysheet[b["sheet_id"]]
        labels=[{"step_id":x["occurrence"]["step_id"],"placement":x["placement"],"height_m":x["height_m"]}
                for x in r.get("literal_tag_labels",{}).get("labels",[]) if x["view_id"]==v["view_id"]]
        views.append({k:v[k] for k in ("view_id","declared_role","mode","plane_z","band_bottom","band_top")}|
            {"storey_step_id":v["storey"]["step_id"],"selected_step_ids":[x["step_id"] for x in v["selected_occurrences"]],
             "palette_role":b["palette_role"],"context_view_ids":b["context_view_ids"],
             "sheet":{k:value for k,value in sheet.items() if k!="discipline"},"literal_tag_labels":labels})
    return {"schema":op.CHOICES,"inventory_sha256":json.loads(bundle)["inventory_sha256"],"recipe_id":r["recipe_id"],
            "frame_declaration":dec["frame_declaration"],"paper":r["paper"],"scale":r["scale"],"project":project,"views":views,
            "template_selection":{"name":r["native_template"]["name"],"sample_sheet_id":profile["sheets"][0]["sheet_id"],
                                  "request":req,"placement":spec["placement"]}}


@pytest.fixture(scope="module",params=[False,True],ids=["block-unlabelled","combined-labelled"])
def case(request):
    args=(labelled(True)[0] if request.param else data(False)[0])
    name,blob,_,_,template,recipe=args
    combined={"layout":"PAPER","layers":["0","GUIDE"]} if request.param else None
    bundle=op.inventory(name,blob,"office.dxf",template,include_tag_catalog=request.param,combined_selection=combined)
    c=choice_from_old(args,bundle)
    return args,bundle,c,request.param


def composer_args(case):
    args,bundle,c,_=case
    return args[0],args[1],"office.dxf",args[4],bundle,op.work.canonical(c)


@pytest.fixture(scope="module")
def reviewed(case):
    preview=json.loads(op.compose(*composer_args(case)))
    assert preview["status"]=="composition_review_required"
    return preview


def test_complete_explicit_choices_preserve_old_exact_recipe_and_no_geometry(case,reviewed,monkeypatch):
    args,bundle,c,labelled_mode=case
    def forbidden(*_a,**_k):pytest.fail("Composer entered geometry/plan/generation")
    monkeypatch.setattr(op.views,"prepare",forbidden);monkeypatch.setattr(op.native,"plan",forbidden)
    monkeypatch.setattr(op.native,"execute",forbidden);monkeypatch.setattr(op.compiler,"geometry",forbidden)
    result=op.compose(*composer_args(case),reviewed["required_composition_confirmation_sha256"])
    inv,d,r=op.bundle_inputs(result)
    assert (inv,d,r)==(args[2],args[3],args[5])
    value=json.loads(result);assert not value["professional_approval"] and not value["geometry_evaluated"]
    assert value["review"]["candidate_identities"]=={"source_inventory":op.work.ident(inv),"view_declaration":op.work.ident(d),"recipe":op.work.ident(r)}
    assert reviewed["native_template_preview_confirmation_sha256"]!=reviewed["required_composition_confirmation_sha256"]
    assert len(reviewed["review"]["native_layouts"])==2
    assert ("literal_tag_labels" in json.loads(r))==labelled_mode


def test_missing_operator_choice_returns_paths_not_preview(case):
    args,bundle,c,_=case;c=copy.deepcopy(c)
    c["views"][1].pop("storey_step_id");c["views"][0]["sheet"].pop("revision");c["template_selection"]["request"].pop("fields")
    result=json.loads(op.compose(*composer_args(case)[:-1],op.work.canonical(c)))
    assert result["status"]=="choices_required" and not result["candidate_bundle_emitted"]
    assert {"views[1].storey_step_id","views[0].sheet.revision","template_selection.request.fields"}<=set(result["missing_choices"])
    assert "required_composition_confirmation_sha256" not in result


@pytest.mark.parametrize("change",["raw_choices","context","sheet","placement","literal_or_frame","native_hash"])
def test_stale_composition_review_cannot_be_reused(case,reviewed,change):
    args,bundle,c,_=case;c=copy.deepcopy(c)
    token=reviewed["required_composition_confirmation_sha256"]
    if change=="context":c["views"][1]["context_view_ids"]=[]
    elif change=="sheet":c["views"][1]["sheet"]["revision"]="R2"
    elif change=="placement":c["template_selection"]["placement"]["viewport_rect_mm"][0]+=1
    elif change=="literal_or_frame":
        if case[3]:c["views"][1]["literal_tag_labels"][0]["placement"]["offset_m"][0]+=.1
        else:c["frame_declaration"]["reference"]="Changed explicit frame declaration"
    elif change=="native_hash":token=reviewed["native_template_preview_confirmation_sha256"]
    raw=op.work.canonical(c)+(b"\n" if change=="raw_choices" else b"")
    with pytest.raises(ValueError,match="Complete composition changed"):op.compose(*composer_args(case)[:-1],raw,token)


def test_stale_original_or_malformed_raw_choices_refused_before_workers(case,monkeypatch):
    args,bundle,c,_=case
    monkeypatch.setattr(op,"inventory",lambda *_a,**_k:pytest.fail("stale source or malformed choices read metadata"))
    source=args[1];mutated=bytes([source[0]^1])+source[1:]
    with pytest.raises(ValueError,match="Original source/template changed"):
        op.compose(args[0],mutated,"office.dxf",args[4],bundle,op.work.canonical(c))
    for raw in (b'{"schema":"x","schema":"y"}',op.work.canonical({**c,"inventory_sha256":"0"*64})):
        with pytest.raises(ValueError):op.compose(*composer_args(case)[:-1],raw)


def test_resealed_source_inventory_cannot_select_invented_occurrence(case):
    args,bundle,c,_=case;i=json.loads(bundle);src=i["source_inventory"]
    src["nonopening_elements"][0]["guid"]="FABRICATED"
    src["inventory_sha256"]=op.proposal_id({k:v for k,v in src.items() if k!="inventory_sha256"})
    i["source_inventory_raw"]=op.work.ident(op.work.canonical(src));i["inventory_sha256"]=op.proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
    c={**c,"inventory_sha256":i["inventory_sha256"]}
    with pytest.raises(ValueError,match="changed or fabricated"):
        op.compose(args[0],args[1],"office.dxf",args[4],op.work.canonical(i),op.work.canonical(c))


@pytest.mark.parametrize("change",["wrong_floor","wrong_step","label_not_selected","cross_context","extra_engineering"])
def test_explicit_scope_guard(case,change):
    args,bundle,c,_=case;c=copy.deepcopy(c)
    if change=="wrong_floor":c["views"][0]["storey_step_id"]=999999
    elif change=="wrong_step":c["views"][0]["selected_step_ids"]=[999999]
    elif change=="label_not_selected":c["views"][1]["literal_tag_labels"]=[{"step_id":c["views"][0]["selected_step_ids"][0],
        "placement":{"mode":"absolute_xy","anchor_m":[0,0]},"height_m":.12}]
    elif change=="cross_context":c["views"][1]["context_view_ids"]=["EQ"] # unknown or own primary
    else:c["views"][0]["selected_classes"]=["IfcWall"]
    with pytest.raises(ValueError):op.compose(*composer_args(case)[:-1],op.work.canonical(c))


def test_bundle_corruption_and_false_approval_refused(case,reviewed):
    raw=op.compose(*composer_args(case),reviewed["required_composition_confirmation_sha256"])
    b=json.loads(raw)
    b["candidate"]["recipe"]["view_bindings"][1]["context_view_ids"]=[]
    b["bundle_sha256"]=op.proposal_id({k:v for k,v in b.items() if k!="bundle_sha256"})
    with pytest.raises(ValueError,match="identities changed"):op.bundle_inputs(op.work.canonical(b))
    # Even coherently rehashing all candidate identities/confirmation
    # cannot silently substitute scope while retaining actual explicit choices.
    b=json.loads(raw);b["candidate"]["recipe"]["view_bindings"][1]["context_view_ids"]=[]
    b["review"]["candidate_identities"]=op._ids(b["candidate"])
    b["composition_confirmation_sha256"]=op._confirmation(b["review"])
    b["bundle_sha256"]=op.proposal_id({k:v for k,v in b.items() if k!="bundle_sha256"})
    with pytest.raises(ValueError,match="scope differs"):op.bundle_inputs(op.work.canonical(b))
    b=json.loads(raw);b["professional_approval"]=True;b["bundle_sha256"]=op.proposal_id({k:v for k,v in b.items() if k!="bundle_sha256"})
    with pytest.raises(ValueError,match="integrity/schema"):op.bundle_inputs(op.work.canonical(b))


def _reseal_bundle(b):
    b["review"]["candidate_identities"]=op._ids(b["candidate"])
    b["composition_confirmation_sha256"]=op._confirmation(b["review"])
    b["bundle_sha256"]=op.proposal_id({k:v for k,v in b.items() if k!="bundle_sha256"})
    return op.work.canonical(b)


def test_exact_reviewed_inventory_context_and_resolved_tag(case,reviewed):
    raw=op.compose(*composer_args(case),reviewed["required_composition_confirmation_sha256"])
    b=json.loads(raw);ctx=b["review"]["inventory_context"]
    reconstructed=op.work.canonical({**ctx,"source_inventory":b["candidate"]["source_inventory"]})
    assert reconstructed==case[1] and "source_inventory" not in ctx
    mutations=[]
    if case[3]:
        mutations.extend([
            lambda b:b["candidate"]["recipe"]["literal_tag_labels"]["labels"][0].update(tag="WRONG"),
            lambda b:b["candidate"]["recipe"]["literal_tag_labels"].update(tag_catalog_sha256="f"*64),
        ])
    mutations.extend([
        lambda b:b["review"]["inventory_context"].update(professional_approval=True),
        lambda b:b["review"]["inventory_context"]["template"]["identity"].update(sha256="f"*64),
        lambda b:b["review"]["inventory_context"].update(source_inventory=b["candidate"]["source_inventory"]),
        lambda b:b["review"].pop("inventory_context"),
        lambda b:b["candidate"]["recipe"].update(scale=50.0),
        lambda b:b["candidate"]["recipe"].update(professional_approval=True),
        lambda b:b["candidate"]["recipe"]["native_titleblock"].update(professional_approval=True),
    ])
    for mutate in mutations:
        b=json.loads(raw);mutate(b)
        with pytest.raises(ValueError):op.bundle_inputs(_reseal_bundle(b))


def test_coherently_resealed_native_preview_field_does_not_override_choices(case,reviewed):
    raw=op.compose(*composer_args(case),reviewed["required_composition_confirmation_sha256"])
    b=json.loads(raw);p=b["review"]["native_preview"];r=b["candidate"]["recipe"]
    field=next(e for e in p["template"]["entities"] if e["kind"]=="ATTDEF")
    field["value"]="FORGED"
    p["confirmation_sha256"]=op.proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"})
    r["native_titleblock"]["confirmation_sha256"]=p["confirmation_sha256"]
    # Also reseal dependent sheet layouts with the substituted preview.
    c=case[2];metas=op.validate_profile(r["sheet_profile"],{s["level"] for s in r["sheet_profile"]["sheets"]},op.compiler.DISCIPLINES)
    roles={e["role"] for e in p["template"]["entities"] if e["kind"]=="ATTDEF"}
    b["review"]["native_layouts"]=[{"sheet_id":m["sheet_id"],"level":m["level"],"discipline":m["discipline"],
        "layout":op.ordinary.compiler_sheet(r["native_titleblock"],(roles,p),m,c["scale"])["content_signature_component"]} for m in metas.values()]
    with pytest.raises(ValueError,match="field values or counts changed"):op.bundle_inputs(_reseal_bundle(b))


def test_actual_combined_labelled_bundle_cli_private_and_no_intermediate_artifact(tmp_path):
    args,_,_=labelled(True);name,blob,_,_,template,_=args
    source=tmp_path/name;source.write_bytes(blob);native=tmp_path/"office.dxf";native.write_bytes(template)
    inventory=tmp_path/"inventory-bundle.json";choices=tmp_path/"choices.json";review=tmp_path/"review.json";bundle=tmp_path/"candidate.json"
    plan=tmp_path/"plan.json";archive=tmp_path/"draft.zip";receipt=tmp_path/"receipt.json"
    scripts=Path(__file__).resolve().parents[2]/"scripts"
    def run(script,*args,success=True):
        r=subprocess.run([sys.executable,str(scripts/script),*map(str,args)],capture_output=True,timeout=60)
        if success:assert r.returncode==0,r.stderr
        else:assert r.returncode!=0
    run("mixed_native_composer.py","inventory",source,"--template",native,"--include-tags","--combined-layout","PAPER",
        "--combined-layer","0","--combined-layer","GUIDE","--output",inventory)
    choices.write_bytes(op.work.canonical(choice_from_old(args,inventory.read_bytes())))
    common=[source,"--template",native,"--inventory",inventory,"--choices",choices]
    run("mixed_native_composer.py","compose",*common,"--output",review)
    v=json.loads(review.read_bytes());assert v["status"]=="composition_review_required" and not archive.exists()
    run("mixed_native_composer.py","compose",*common,"--confirm",v["required_composition_confirmation_sha256"],"--output",bundle)
    assert op.bundle_inputs(bundle.read_bytes())==(args[2],args[3],args[5])
    native_args=[source,"--template",native,"--bundle",bundle]
    run("declared_ifc_native.py","plan",*native_args,"--output",plan)
    p=json.loads(plan.read_bytes());assert p["schema"]==op.native.TAG_PLAN and p["status"]=="ready_for_exact_native_draft_confirmation"
    run("declared_ifc_native.py","execute",*native_args,"--plan",plan,"--confirm",p["confirmation_sha256"],"--output",archive)
    run("declared_ifc_native.py","verify",*native_args,"--plan",plan,"--confirm",p["confirmation_sha256"],"--artifact",archive,"--output",receipt)
    assert json.loads(receipt.read_bytes())["counts"]["verified_literal_tag_labels"]==1
    assert all(x.stat().st_mode&0o777==0o600 for x in (inventory,review,bundle,plan,archive,receipt))
    assert source.read_bytes()==blob and native.read_bytes()==template
    run("declared_ifc_native.py","plan",*native_args,"--recipe",choices,"--output",tmp_path/"bad.json",success=False)
    assert not (tmp_path/"bad.json").exists()
    link=tmp_path/"hardlink.json";os.link(bundle,link)
    run("declared_ifc_native.py","plan",source,"--template",native,"--bundle",link,"--output",tmp_path/"bad.json",success=False)
    assert not (tmp_path/"bad.json").exists()
