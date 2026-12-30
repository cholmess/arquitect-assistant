"""Actual independently replayed native plans, not archives or reissue."""
import copy,json,os,re,subprocess,sys
from pathlib import Path
import ifcopenshell,ifcopenshell.api,numpy as np,pytest
from app.core import mixed_plan_revision as op, declared_ifc_native as native
from test_declared_ifc_literal_tags import labelled

ROOT=Path(__file__).resolve().parents[2]
work=op.work


def bundle(args):
    name,src,inv,decl,tpl,recipe=args
    plan=native.plan(*args)
    assert json.loads(plan)["status"]=="ready_for_exact_native_draft_confirmation"
    return dict(source_name=name,source=src,inventory=inv,declaration=decl,template=tpl,
                template_name=json.loads(recipe)["native_template"]["name"],recipe=recipe,plan=plan)


def pair(a,b,pairs=None):
    return work.canonical({"schema":op.PAIRING,"confirm_same_project_frame_no_transform":True,
                           "prior_plan":work.ident(a["plan"]),"current_plan":work.ident(b["plan"]),
                           "view_pairs":[{"prior_view_id":x,"current_view_id":y} for x,y in (pairs or [("A","A"),("E","E")])]})


def revise(prev,ids,*,shift_gear=False,shift_unselected=False,tag=False,scope=False,renumber=False,omit_transition=False,select_drop=False):
    model=ifcopenshell.file.from_string(prev["source"].decode())
    wall,gear,high,upper=ids
    def move(identity,xyz):
        mat=np.eye(4);mat[:3,3]=xyz
        ifcopenshell.api.run("geometry.edit_object_placement",model,product=model.by_id(identity["step_id"]),matrix=mat,is_si=True)
    if shift_gear:move(gear,(1.35,1.,.1))
    if shift_unselected:move(upper,(3.4,1.,3.1))
    if omit_transition:move(high,(2.,1.,.2))
    if tag:model.by_id(gear["step_id"]).Tag="EQ-L02"
    blob=model.to_string().encode();d=json.loads(prev["declaration"]);r=json.loads(prev["recipe"])
    if scope:d["frame_declaration"]["reference"]="Different operator-declared project frame"
    if select_drop:d["views"][1]["selected_occurrences"]=[d["views"][1]["selected_occurrences"][0]]
    if renumber:
        # Generated fixture contains no '#123' in literal values; explicit
        # source-local STEP renumbering without changing any authored GUID.
        blob=re.sub(rb"#([0-9]+)",lambda m:b"#"+str(int(m[1])+1000).encode(),blob)
        for v in d["views"]:
            v["storey"]["step_id"]+=1000
            for o in v["selected_occurrences"]:o["step_id"]+=1000
        for l in r["literal_tag_labels"]["labels"]:l["occurrence"]["step_id"]+=1000
    inv=native.views.inventory(prev["source_name"],blob);i=json.loads(inv)
    d.update(source=i["source"],inventory_sha256=i["inventory_sha256"]);decl=work.canonical(d)
    r.update(source=i["source"],inventory_raw=work.ident(inv),declaration_raw=work.ident(decl))
    cat=json.loads(native.tag_labels.catalog(prev["source_name"],blob))
    r["literal_tag_labels"]["tag_catalog_sha256"]=cat["catalog_sha256"]
    if tag:r["literal_tag_labels"]["labels"][0]["tag"]="EQ-L02"
    if shift_gear or tag:r["sheet_profile"]["sheets"][1].update(revision="R2",date="2026-12-30")
    return bundle((prev["source_name"],blob,inv,decl,prev["template"],work.canonical(r)))


@pytest.fixture(scope="module")
def revisions():
    args,ids,_=labelled(False)
    a=bundle(args)
    b=revise(a,ids,shift_gear=True,tag=True)
    c=revise(b,ids,shift_unselected=True)
    return a,b,c,ids


def selected(r,view,guid):
    return next(o for v in r["view_pairs"] if v["prior_view_id"]==view for o in v["selected_rows"] if o["guid"]==guid)


def test_actual_selected_geometry_change_and_other_context_unchanged_endpoints(revisions,monkeypatch):
    a,b,c,ids=revisions;wall,gear,high,upper=ids
    def forbidden(*args,**kw):pytest.fail("Read-only register invoked artifact generation")
    monkeypatch.setattr(native,"execute",forbidden);monkeypatch.setattr(native,"execute_with_receipt",forbidden)
    monkeypatch.setattr(native,"_render",forbidden);monkeypatch.setattr(native,"verify_isolated",forbidden)
    raw=op.compare(a,b,pair(a,b));r=json.loads(raw);e=selected(r,"E",gear["guid"]);w=selected(r,"A",wall["guid"]);h=selected(r,"E",high["guid"])
    assert e["status"]=="changed_observed_selected_endpoints" and e["endpoint_comparison_performed"]
    assert e["prior"]["endpoint_multiset_sha256"]!=e["current"]["endpoint_multiset_sha256"]
    assert e["label_observation"]["status"]=="label_evidence_differs" and {"tag","placement"}-set(e["label_observation"]["changed_fields"])=={"placement"}
    assert "anchor_m" in e["label_observation"]["changed_fields"]
    assert w["status"]=="same_observed_selected_endpoints" and w["endpoint_comparison_performed"]
    assert h["status"]=="both_omitted_same_reason" and not h["endpoint_comparison_performed"]
    s=r["view_pairs"][1];assert s["context_comparison"]["status"]=="same_declared_context_pairing_order"
    assert s["context_comparison"]["paired_context_observations"][0]["selected_status_counts"]=={"same_observed_selected_endpoints":1}
    assert "revision" in s["presentation"]["sheet_metadata_changed_fields"]
    assert r["report_sha256"]==native.proposal_id({k:v for k,v in r.items() if k!="report_sha256"})
    assert r["current_draft_separate_generation_and_review_required"]
    assert not any(r[k] for k in ("alignment_verified","professional_approval","drawing_written","archive_reissue_supported","model_unchanged_verified","sheet_bytes_unchanged_verified"))
    # Real unselected occurrence movement changes exact source and plans but
    # cannot become 'model unchanged' even if selected endpoint hashes match.
    r=json.loads(op.compare(b,c,pair(b,c)))
    assert r["prior"]["source"]["sha256"]!=r["current"]["source"]["sha256"]
    assert selected(r,"E",gear["guid"])["status"]=="same_observed_selected_endpoints"
    assert selected(r,"A",wall["guid"])["status"]=="same_observed_selected_endpoints"
    assert not r["geometry_outside_selection_compared"] and not r["model_unchanged_verified"]
    assert not any(o["guid"]==upper["guid"] for v in r["view_pairs"] for o in v["selected_rows"])


def test_actual_step_renumber_and_scope_declared_no_transform(revisions):
    a,_,_,ids=revisions
    b=revise(a,ids,renumber=True)
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert r["counts"]["comparable_selected_scope_pairs"]==2
    o=selected(r,"E",ids[1]["guid"])
    assert o["status"]=="same_observed_selected_endpoints"
    assert o["current"]["step_id"]==o["prior"]["step_id"]+1000
    assert r["view_pairs"][1]["prior_scope"]["unit_evidence_sha256"]!=r["view_pairs"][1]["current_scope"]["unit_evidence_sha256"]
    assert r["view_pairs"][1]["prior_scope"]["unit_semantics_sha256"]==r["view_pairs"][1]["current_scope"]["unit_semantics_sha256"]
    assert not r["alignment_verified"]
    b=revise(a,ids,scope=True)
    r=json.loads(op.compare(a,b,pair(a,b,[("E","E")])))
    assert r["counts"]=={"paired_views":1,"comparable_selected_scope_pairs":0,"scope_abstained_pairs":1,"unpaired_prior_views":1,"unpaired_current_views":1}
    v=r["view_pairs"][0];assert v["scope_abstention_reasons"]==["different_explicit_frame_declaration"]
    assert not v["selected_comparison_performed"] and v["selected_rows"]==[]
    assert v["context_comparison"]["status"]=="context_pairing_incomplete"


def test_actual_omission_transition_and_selected_scope_drop(revisions):
    a,_,_,ids=revisions
    b=revise(a,ids,omit_transition=True)
    r=json.loads(op.compare(a,b,pair(a,b)))
    h=selected(r,"E",ids[2]["guid"]);assert h["status"]=="omission_to_emitted" and not h["endpoint_comparison_performed"]
    r=json.loads(op.compare(b,a,pair(b,a)))
    assert selected(r,"E",ids[2]["guid"])["status"]=="emitted_to_omission"
    c=revise(a,ids,select_drop=True)
    r=json.loads(op.compare(a,c,pair(a,c)))
    h=selected(r,"E",ids[2]["guid"]);assert h["status"]=="prior_selection_only" and h["other_inventory"]["status"]=="unique_same_class_not_selected"


@pytest.mark.parametrize("which",["forged_endpoint","forged_receipt","changed_raw_plan","changed_source","changed_template","changed_inventory","changed_pair","duplicate_pair","wrong_plan_pin","blocked"])
def test_forgery_stale_original_and_pairing_rejected(revisions,which,monkeypatch):
    a,b,*_=revisions;b=dict(b);p=json.loads(b["plan"])
    pairs=None
    if which=="forged_endpoint":
        p["geometry_proof"]["views"][0]["selected"][0]["endpoint_multiset_sha256"]="f"*64
        p["geometry_proof"]["proof_sha256"]=native.proposal_id({k:v for k,v in p["geometry_proof"].items() if k!="proof_sha256"})
        p["confirmation_sha256"]=native.proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"})
        b["plan"]=work.canonical(p)
    elif which=="forged_receipt":b["plan"]=work.canonical({"schema":native.RECEIPT,"professional_approval":True})
    elif which=="changed_raw_plan":b["plan"]+=b"\n"
    elif which=="changed_source":b["source"]+=b"\n"
    elif which=="changed_template":b["template"]+=b"\n"
    elif which=="changed_inventory":b["inventory"]+=b"\n"
    elif which=="changed_pair":pairs=[("A","UNKNOWN")]
    elif which=="duplicate_pair":pairs=[("A","A"),("A","E")]
    elif which=="blocked":
        p.update(status="blocked",blockers=[{"reason":"blocked"}]);p["confirmation_sha256"]=native.proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"});b["plan"]=work.canonical(p)
    pairing=pair(a,b,pairs)
    if which=="wrong_plan_pin":
        cfg=json.loads(pairing);cfg["prior_plan"]["sha256"]="0"*64;pairing=work.canonical(cfg)
    if which not in ("forged_endpoint","changed_raw_plan"):
        monkeypatch.setattr(native,"confirmed",lambda *_a:pytest.fail("Invalid selections reached native replays"))
    with pytest.raises(ValueError):op.compare(a,b,pairing)


def test_local_cli_atomic_exact_report_and_source_no_mutation(revisions,tmp_path):
    a,b,*_=revisions;paths={}
    for side,bun in (("prior",a),("current",b)):
        d=tmp_path/side;d.mkdir()
        for k in op.CAPS:
            name=bun["source_name"] if k=="source" else bun["template_name"] if k=="template" else k+".json"
            p=d/name;p.write_bytes(bun[k]);paths[side,k]=p
    pairing=tmp_path/"pair.json";pairing.write_bytes(pair(a,b));out=tmp_path/"report.json"
    cmd=[sys.executable,str(ROOT/"scripts/mixed_plan_revision.py"),"--pairing",str(pairing),"--output",str(out)]
    for (side,k),f in paths.items():cmd.extend([f"--{side}-{k}",str(f)])
    run=subprocess.run(cmd,capture_output=True,timeout=120);assert run.returncode==0,run.stderr
    assert out.read_bytes()==op.compare(a,b,pair(a,b)) and out.stat().st_mode&0o777==0o600
    for (side,k),f in paths.items():assert f.read_bytes()==(a if side=="prior" else b)[k]
    assert subprocess.run(cmd,capture_output=True,timeout=15).returncode!=0
    # Same name, changed bytes after plan: no result is published.
    p=paths["current","source"];p.write_bytes(p.read_bytes()+b"\n")
    new=tmp_path/"refused.json";cmd[cmd.index("--output")+1]=str(new)
    assert subprocess.run(cmd,capture_output=True,timeout=30).returncode!=0 and not new.exists()
    assert not list(tmp_path.glob(".drawing-order-*"))


def test_actual_role_plane_and_explicit_view_rename_with_presentation(revisions):
    a,_,_,ids=revisions
    d=json.loads(a["declaration"]);r=json.loads(a["recipe"])
    # Distinct explicit view IDs, same prior/current project frame, both planes
    # deliberately move. No inference that a renamed view means same scope.
    for v in d["views"]:
        v["view_id"]+="2";v["plane_z"]=1.3
        if v["mode"]=="projection":v["band_top"]=1.3
    r["view_bindings"][0]["view_id"]="A2"
    r["view_bindings"][1].update(view_id="E2",context_view_ids=["A2"],palette_role="agua_potable")
    r["sheet_profile"]["sheets"][1]["discipline"]="agua_potable"
    r["literal_tag_labels"]["labels"][0]["view_id"]="E2"
    raw=work.canonical(d);r["declaration_raw"]=work.ident(raw);r["scale"]=75
    b=bundle((a["source_name"],a["source"],a["inventory"],raw,a["template"],work.canonical(r)))
    result=json.loads(op.compare(a,b,pair(a,b,[("A","A2"),("E","E2")])))
    assert result["counts"]["scope_abstained_pairs"]==2
    assert "different_plane_z" in result["view_pairs"][0]["scope_abstention_reasons"]
    v=result["view_pairs"][1]
    assert {"different_plane_z","different_band_top"}<=set(v["scope_abstention_reasons"])
    assert {"scale","palette_role","native_component","planned_paths"}<=set(v["presentation"]["changed_components"])
    assert v["context_comparison"]["any_paired_context_scope_abstained"] and not v["selected_rows"]


def test_actual_same_guid_different_class_never_cross_matched(revisions):
    a,_,_,ids=revisions
    model=ifcopenshell.file.from_string(a["source"].decode())
    gear=ids[1];new=ifcopenshell.api.run("root.reassign_class",model,product=model.by_id(gear["step_id"]),ifc_class="IfcFurniture")
    assert new.GlobalId==gear["guid"] and new.is_a()!=gear["type"]
    ident=native.views.ident({"guid":new.GlobalId,"step_id":new.id(),"type":new.is_a()})
    blob=model.to_string().encode();inv=native.views.inventory(a["source_name"],blob);i=json.loads(inv)
    d=json.loads(a["declaration"]);d.update(source=i["source"],inventory_sha256=i["inventory_sha256"])
    d["views"][1]["selected_occurrences"][0]=ident;raw=work.canonical(d)
    r=json.loads(a["recipe"]);r.update(source=i["source"],inventory_raw=work.ident(inv),declaration_raw=work.ident(raw))
    r.pop("literal_tag_labels")  # no inferred label for a changed class
    b=bundle((a["source_name"],blob,inv,raw,a["template"],work.canonical(r)))
    result=json.loads(op.compare(a,b,pair(a,b)))
    rows=[o for v in result["view_pairs"] for o in v["selected_rows"] if o["guid"]==gear["guid"]]
    assert len(rows)==2 and {o["status"] for o in rows}=={"prior_selection_only","current_selection_only"}
    assert all(not o["endpoint_comparison_performed"] and o["other_inventory"]["status"]=="guid_observed_different_class_no_match" for o in rows)


def test_cli_size_preflight_and_links_reject_before_any_read(tmp_path,monkeypatch):
    import importlib.util
    sys.path.insert(0,str(ROOT/"scripts"))
    spec=importlib.util.spec_from_file_location("revision_cli",ROOT/"scripts/mixed_plan_revision.py")
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    a=tmp_path/"a";b=tmp_path/"b";a.write_bytes(b"123");b.write_bytes(b"456")
    monkeypatch.setattr(cli,"captured",lambda *_:pytest.fail("Rejected input reached file read"))
    with pytest.raises(ValueError,match="64 MiB"):cli.capture({"a":a,"b":b},{"a":5,"b":5},5,op.require)
    with pytest.raises(ValueError,match="bounded"):cli.capture({"a":a},{"a":2},10,op.require)
    link=tmp_path/"link";link.symlink_to(a)
    with pytest.raises(ValueError,match="bounded"):cli.capture({"a":link},{"a":5},10,op.require)
    hard=tmp_path/"hard";os.link(a,hard)
    with pytest.raises(ValueError,match="bounded"):cli.capture({"a":a},{"a":5},10,op.require)


def rebuilt_source(a,model,*,select=None,with_labels=True,edit=None):
    """Rebuild every exact declaration from the supplied modified synthetic model."""
    blob=model.to_string().encode();inv=native.views.inventory(a["source_name"],blob);i=json.loads(inv)
    d=json.loads(a["declaration"]);r=json.loads(a["recipe"])
    d.update(source=i["source"],inventory_sha256=i["inventory_sha256"])
    floors={x["guid"]:x for x in i["storeys"]};members={x["step_id"]:x for x in i["nonopening_elements"]}
    for v in d["views"]:
        f=floors[v["storey"]["guid"]];v["storey"]={k:f[k] for k in ("step_id","guid")}
        v["selected_occurrences"]=[native.views.ident(members[x["step_id"]]) for x in v["selected_occurrences"]]
    if select is not None:d["views"][1]["selected_occurrences"]=select(members)
    if with_labels:
        cat=json.loads(native.tag_labels.catalog(a["source_name"],blob));r["literal_tag_labels"]["tag_catalog_sha256"]=cat["catalog_sha256"]
        for l in r["literal_tag_labels"]["labels"]:
            l["occurrence"]=native.views.ident(members[l["occurrence"]["step_id"]])
            selected_tag=next(x for x in cat["rows"] if x["step_id"]==l["occurrence"]["step_id"])
            l["tag"]=selected_tag["tag"]
    else:r.pop("literal_tag_labels",None)
    if edit:edit(d,r)
    raw=work.canonical(d);r.update(source=i["source"],inventory_raw=work.ident(inv),declaration_raw=work.ident(raw))
    return bundle((a["source_name"],blob,inv,raw,a["template"],work.canonical(r)))


def test_actual_same_step_different_guid_and_unselected_global_duplicate_never_match(revisions):
    a,_,_,ids=revisions;_,gear,high,upper=ids
    m=ifcopenshell.file.from_string(a["source"].decode());replacement=ifcopenshell.guid.new()
    m.by_id(gear["step_id"]).GlobalId=replacement
    b=rebuilt_source(a,m)
    r=json.loads(op.compare(a,b,pair(a,b)))
    old=selected(r,"E",gear["guid"]);new=next(x for v in r["view_pairs"] for x in v["selected_rows"] if x["guid"]==replacement)
    assert old["status"]=="prior_selection_only" and new["status"]=="current_selection_only"
    assert old["prior"]["step_id"]==new["current"]["step_id"] and not old["endpoint_comparison_performed"] and not new["endpoint_comparison_performed"]
    m=ifcopenshell.file.from_string(a["source"].decode());m.by_id(upper["step_id"]).GlobalId=gear["guid"]
    mat=np.eye(4);mat[:3,3]=(2.,1.,.2)
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=m.by_id(high["step_id"]),matrix=mat,is_si=True)
    # Duplicate is now excluded in current scope; another explicit emitted
    # selection makes the current plan valid. Never pair by the reused GUID.
    b=rebuilt_source(a,m,select=lambda rows:[native.views.ident(rows[high["step_id"]])],with_labels=False)
    r=json.loads(op.compare(a,b,pair(a,b)));old=selected(r,"E",gear["guid"])
    assert old["status"]=="prior_selection_only" and old["other_inventory"]["status"]=="ambiguous_guid_no_match"
    assert not old["endpoint_comparison_performed"]


def test_actual_unit_conversion_and_changed_placement_origin_abstain(revisions):
    from ifcopenshell.util.unit import convert_file_length_units
    a,_,_,ids=revisions;m=ifcopenshell.file.from_string(a["source"].decode())
    converted=convert_file_length_units(m,"METER")
    b=rebuilt_source(a,converted)
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert all("different_unit_semantics_sha256" in v["scope_abstention_reasons"] and not v["selected_comparison_performed"] for v in r["view_pairs"])
    m=ifcopenshell.file.from_string(a["source"].decode());d=json.loads(a["declaration"])
    floor=m.by_id(d["views"][0]["storey"]["step_id"]);mat=np.eye(4);mat[:3,3]=(0.2,0.,0.)
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=floor,matrix=mat,is_si=True,should_transform_children=False)
    b=rebuilt_source(a,m);r=json.loads(op.compare(a,b,pair(a,b)))
    assert all("different_observed_storey_origin" in v["scope_abstention_reasons"] and not v["selected_comparison_performed"] for v in r["view_pairs"])


def test_actual_tag_only_and_context_drop_keep_endpoint_and_presentation_distinct(revisions):
    a,_,_,ids=revisions;m=ifcopenshell.file.from_string(a["source"].decode());m.by_id(ids[1]["step_id"]).Tag="EQ-NEW"
    b=rebuilt_source(a,m,edit=lambda d,r:r["view_bindings"][1].update(context_view_ids=[]))
    r=json.loads(op.compare(a,b,pair(a,b)));o=selected(r,"E",ids[1]["guid"])
    assert o["status"]=="same_observed_selected_endpoints" and set(o["label_observation"]["changed_fields"])=={"tag","tag_utf8_sha256"}
    v=r["view_pairs"][1];assert v["context_comparison"]["status"]=="declared_context_pairing_order_or_selection_changed"
    assert not v["context_comparison"]["context_sheet_content_equivalence_verified"] and not r["sheet_bytes_unchanged_verified"]


def test_cli_same_size_replacement_before_read_refused(tmp_path,monkeypatch):
    import importlib.util
    sys.path.insert(0,str(ROOT/"scripts"))
    spec=importlib.util.spec_from_file_location("qa_revision_cli",ROOT/"scripts/mixed_plan_revision.py")
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    a=tmp_path/"a";b=tmp_path/"replacement";a.write_bytes(b"123");b.write_bytes(b"456")
    real_open=os.open
    def race(path,*args,**kw):
        if path=="a":os.replace(b,a)
        return real_open(path,*args,**kw)
    monkeypatch.setattr(os,"open",race)
    monkeypatch.setattr(cli,"captured",lambda *_:pytest.fail("Replacement bytes reached file read"))
    with pytest.raises(ValueError,match="before read"):cli.capture({"source":a},{"source":3},4,op.require)


@pytest.mark.parametrize("tilt", [False,True],ids=["upright-rotation","nonupright"])
def test_actual_storey_orientation_change_same_world_endpoints_abstains(revisions,tilt):
    a,_,_,_=revisions;m=ifcopenshell.file.from_string(a["source"].decode());d=json.loads(a["declaration"])
    floor=m.by_id(d["views"][0]["storey"]["step_id"]);mat=np.eye(4)
    if tilt:mat[:3,:3]=[[1.,0.,0.],[0.,0.,-1.],[0.,1.,0.]]
    else:mat[:2,:2]=[[0.,-1.],[1.,0.]]
    # Same authored storey GUID/origin and same source world child endpoints,
    # but changed local placement orientation. No transform applied by report.
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=floor,matrix=mat,is_si=True,should_transform_children=False)
    b=rebuilt_source(a,m)
    p=json.loads(a["plan"]);q=json.loads(b["plan"])
    def endpoints(plan):
        return [[(x["guid"],x["endpoint_multiset_sha256"]) for x in v["selected"] if x["result"]=="emitted"] for v in plan["geometry_proof"]["views"]]
    assert endpoints(p)==endpoints(q)
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert r["prior"]["storey_placement_witness_sha256"] and r["current"]["storey_placement_witness_sha256"]
    for v in r["view_pairs"]:
        assert v["prior_scope"]["storey_origin_m"]==v["current_scope"]["storey_origin_m"]==[0.,0.,0.]
        assert v["prior_scope"]["storey_placement_witness"]["rotation_deg"]==0
        c=v["current_scope"]["storey_placement_witness"]
        if tilt:assert c["upright_xy"] is False and c["rotation_deg"] is None and "storey_orientation_unverified" in v["scope_abstention_reasons"]
        else:assert c["upright_xy"] is True and c["rotation_deg"]==90 and "different_observed_storey_orientation" in v["scope_abstention_reasons"]
        assert not v["selected_comparison_performed"] and not v["selected_rows"]
    assert not r["alignment_verified"] and not r["model_unchanged_verified"]


def test_contradictory_placement_witness_never_promotes_exact_replayed_plan(revisions,monkeypatch):
    a,b,*_=revisions
    from app.core.mixed_plan_storey_placement_worker import witness
    i=json.loads(a["inventory"]);d=json.loads(a["declaration"])
    req={"source":i["source"],"storeys":[d["views"][0]["storey"]],"ifc_schema":i["ifc_schema"],
         "source_step_entities":i["source_step_entities"],"unit_evidence":i["unit_evidence"]}
    w=witness(a["source"],req);w["storeys"][0]["step_id"]+=1
    w["witness_sha256"]=native.proposal_id({k:v for k,v in w.items() if k!="witness_sha256"})
    monkeypatch.setattr(op,"_capture_worker",lambda *_a:b"J"+work.canonical(w))
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert r["prior"]["exact_plan_reproduced"] and r["current"]["exact_plan_reproduced"]
    assert r["prior"]["storey_placement_witness_sha256"] is None and r["current"]["storey_placement_witness_sha256"] is None
    assert all("storey_orientation_unverified" in v["scope_abstention_reasons"] and not v["selected_comparison_performed"] for v in r["view_pairs"])
