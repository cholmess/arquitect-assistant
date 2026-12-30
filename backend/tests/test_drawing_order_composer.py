import copy,json,os,subprocess,sys
from pathlib import Path
import pytest
from app.core import drawing_order_composer as op
from app.core.cad_revision import proposal_id
from test_drawing_production_work_order import scenario


def choices_from_order(order,inv):
    cfg=order["compiler_manifest"];spec=cfg["native_titleblock"];request=copy.deepcopy(spec["request"])
    request.pop("source_sha256")
    request["fields"]=[{k:v for k,v in f.items() if k!="value"} for f in request["fields"]]
    return {"schema":op.CHOICES,"inventory_sha256":json.loads(inv)["inventory_sha256"],"work_order_id":order["work_order_id"],
            "frame_declaration":order["frame_declaration"],"sources":[{"name":s["identity"]["name"],"discipline":s["discipline"],
            "level_bindings":s["level_bindings"]} for s in order["sources"]],"levels":cfg["levels"],"paper":cfg["paper"],
            "scale":cfg["scale"],"room_tags":cfg["room_tags"],"sheet_profile":cfg["sheet_profile"],
            "template_selection":{"name":order["native_template"]["name"],"sample_sheet_id":cfg["sheet_profile"]["sheets"][0]["sheet_id"],
                                  "request":request,"placement":spec["placement"]}}


@pytest.fixture(scope="module")
def sample():
    order,files=scenario();inv=op.inventory(["arq.ifc","san.ifc"],"office.dxf",files)
    r=json.loads(inv);assert r["status"]=="explicit_choices_required",r
    return order,files,inv,choices_from_order(order,inv)


def test_inventory_exact_metadata_and_unselected_candidates_only(sample,monkeypatch):
    order,files,inv,choices=sample;r=json.loads(inv)
    assert r["inventory_sha256"]==proposal_id({k:v for k,v in r.items() if k!="inventory_sha256"})
    for source,expected in zip(r["sources"],order["sources"]):
        assert source["identity"]==expected["identity"]
        s=source["storeys"][0];b=expected["level_bindings"][0]
        assert s["step_id"]==b["storey_step_id"] and s["guid"]==b["storey_guid"] and s["selectable_identity"] is True
        assert "discipline" not in source and "selected_storey" not in source
    c=r["template"]["catalog"]["candidates"][0]
    assert c["candidate_flat_block"] and {x["tag"] for x in c["field_tags"]}=={"ID","REV","SCALE"}
    assert "selected_insert" not in r["template"] and r["professional_approval"] is False
    # No geometry compiler/plan/execute invocation is allowed during composition.
    forbidden=lambda *args,**kwargs:pytest.fail("Composer attempted drawing plan/generation")
    monkeypatch.setattr(op.compiler,"compile_plans",forbidden)
    monkeypatch.setattr(op.work,"plan",forbidden);monkeypatch.setattr(op.work,"execute",forbidden)
    preview=json.loads(op.compose(inv,op.work.canonical(choices),files))
    assert preview["status"]=="template_preview_required" and not preview["template_confirmation_performed"]
    assert preview["candidate_order_emitted"] is False and preview["drawing_execution_performed"] is False
    assert len(preview["native_layouts"])==2
    assert preview["native_template_preview_confirmation_sha256"]==order["compiler_manifest"]["native_titleblock"]["confirmation_sha256"]
    assert preview["required_template_confirmation_sha256"]!=preview["native_template_preview_confirmation_sha256"]
    assert preview["candidate_order_raw"]==op.work.ident(op.work.canonical(order))
    final=op.compose(inv,op.work.canonical(choices),files,preview["required_template_confirmation_sha256"])
    # Exact existing valid order reproduced from measured identifiers and
    # explicit sample sheet metadata without any automatic field/role choice.
    assert final==op.work.canonical(order)
    op.work.order_inputs(final)


def test_clear_missing_paths_no_candidate_or_template_confirmation(sample):
    _,files,inv,choices=sample
    sparse={"schema":op.CHOICES,"inventory_sha256":choices["inventory_sha256"],"sources":[{"name":"arq.ifc"}],
            "template_selection":{"name":"office.dxf","request":{"schema":op.BLOCK}}}
    r=json.loads(op.compose(inv,op.work.canonical(sparse),files))
    assert r["status"]=="choices_required" and r["candidate_order_emitted"] is False
    assert {"frame_declaration","levels","sources[0].discipline","sources[0].level_bindings","template_selection.sample_sheet_id",
            "template_selection.request.insert_handle","template_selection.request.fields"}<=set(r["missing_choices"])
    assert "required_template_confirmation_sha256" not in r


@pytest.mark.parametrize("alteration",["storey","role","frame","sample","tag","confirm"])
def test_invalid_explicit_selection_or_hash_rejected(sample,alteration):
    _,files,inv,choices=sample;c=copy.deepcopy(choices);confirmation=None
    if alteration=="storey":c["sources"][0]["level_bindings"][0]["storey_step_id"]=123456789
    elif alteration=="role":c["sources"][1]["discipline"]="arquitectura"
    elif alteration=="frame":c["frame_declaration"]["confirm_common_project_coordinates"]=False
    elif alteration=="sample":c["template_selection"]["sample_sheet_id"]="ABSENT"
    elif alteration=="tag":c["template_selection"]["request"]["fields"][0]["tag"]="UNKNOWN"
    else:confirmation="0"*64
    with pytest.raises(ValueError):op.compose(inv,op.work.canonical(c),files,confirmation)


def test_stale_and_resealed_inventory_rejected(sample):
    _,files,inv,choices=sample
    r=json.loads(inv);r["sources"][0]["storeys"][0]["name"]="FABRICATED"
    r["inventory_sha256"]=proposal_id({k:v for k,v in r.items() if k!="inventory_sha256"})
    with pytest.raises(ValueError,match="Inventario o fuentes cambiaron"):op.compose(op.work.canonical(r),op.work.canonical({**choices,"inventory_sha256":r["inventory_sha256"]}),files)
    for n in ("arq.ifc","office.dxf"):
        with pytest.raises(ValueError,match="Inventario o fuentes cambiaron"):
            op.compose(inv,op.work.canonical(choices),{**files,n:files[n]+b"\n"})
    with pytest.raises(ValueError,match="Inventario o fuentes cambiaron"):op.compose(inv+b"\n",op.work.canonical(choices),files)


def test_unsupported_source_inventory_blocks_composition(sample):
    _,files,_,choices=sample
    broken={**files,"arq.ifc":b"not IFC"}
    inv=op.inventory(["arq.ifc","san.ifc"],"office.dxf",broken);r=json.loads(inv)
    assert r["status"]=="blocked" and r["blockers"][0]["source"]=="arq.ifc"
    choices={**choices,"inventory_sha256":r["inventory_sha256"]}
    result=json.loads(op.compose(inv,op.work.canonical(choices),broken))
    assert result["status"]=="inventory_blocked" and result["candidate_order_emitted"] is False


def test_local_cli_inventory_compose_preview_then_candidate_and_caps(tmp_path,sample):
    order,files,inv,choices=sample;source_dir=tmp_path/"sources";source_dir.mkdir()
    for n,b in files.items():(source_dir/n).write_bytes(b)
    script=Path(__file__).resolve().parents[2]/"scripts"/"drawing_order_composer.py"
    def run(*args):return subprocess.run([sys.executable,str(script),*map(str,args)],capture_output=True,timeout=120)
    inventory_path=tmp_path/"inventory.json"
    cmd=["inventory",source_dir,"--ifc","arq.ifc","--ifc","san.ifc","--template","office.dxf","--output",inventory_path]
    result=run(*cmd);assert result.returncode==0,result.stderr
    assert inventory_path.read_bytes()==inv
    choice_path=tmp_path/"choices.json";choice_path.write_bytes(op.work.canonical(choices))
    preview_path=tmp_path/"preview.json";result=run("compose",inventory_path,choice_path,source_dir,"--output",preview_path)
    assert result.returncode==0,result.stderr
    preview=json.loads(preview_path.read_bytes());assert preview["status"]=="template_preview_required"
    out=tmp_path/"order.json";result=run("compose",inventory_path,choice_path,source_dir,"--confirm-template",
                                      preview["required_template_confirmation_sha256"],"--output",out)
    assert result.returncode==0,result.stderr and out.read_bytes()==op.work.canonical(order)
    assert out.read_bytes()==op.work.canonical(order)
    assert all(p.stat().st_mode&0o777==0o600 for p in (inventory_path,preview_path,out))
    assert run(*cmd).returncode!=0
    for n,b in files.items():assert (source_dir/n).read_bytes()==b
    # Sparse oversized source preflight refuses before reading/worker.
    with (source_dir/"arq.ifc").open("wb") as f:f.truncate(op.compiler.MAX_FILE+1)
    assert run("inventory",source_dir,"--ifc","arq.ifc","--template","office.dxf","--output",tmp_path/"oversize.json").returncode!=0
    assert not (tmp_path/"oversize.json").exists()
    (source_dir/"arq.ifc").unlink();(source_dir/"arq.ifc").symlink_to(source_dir/"san.ifc")
    assert run("inventory",source_dir,"--ifc","arq.ifc","--template","office.dxf","--output",tmp_path/"link.json").returncode!=0
    assert not (tmp_path/"link.json").exists()


def test_flat_template_inventory_requires_explicit_layer_and_handles(sample):
    order,files,_,_=sample
    import ezdxf,io
    from test_office_titleblock import flat_fixture
    blob,request=flat_fixture();doc=ezdxf.read(io.StringIO(blob.decode()))
    layout=doc.layouts.get("SHEET")
    for tag,role,point in (("REV","revision",(230,25)),("SCALE","scale",(300,25))):
        field=layout.add_text("PRIVATE_OLD",height=2.5,dxfattribs={"insert":point,"layer":"TITLE"})
        request["fields"].append({"source_handle":field.dxf.handle,"tag":tag,"role":role,"value":"OLD"})
    out=io.StringIO();doc.write(out);blob=out.getvalue().encode(doc.output_encoding)
    files={**files,"office.dxf":blob}
    flat={"layout":"SHEET","layer":"TITLE"}
    inv=op.inventory(["arq.ifc","san.ifc"],"office.dxf",files,flat)
    r=json.loads(inv);assert r["template"]["flat_catalog"]["layout"]=="SHEET"
    choices=choices_from_order(order,inv)
    request.pop("source_sha256");request["fields"]=[{k:v for k,v in f.items() if k!="value"} for f in request["fields"]]
    choices["template_selection"]["request"]=request
    choices["template_selection"]["placement"]["reserved_rect_mm"]=[195,2,415,50]
    # Existing fixture sample sheet id is explicit; old paper text does not
    # supply values. They come only from declared sample metadata.
    preview=json.loads(op.compose(inv,op.work.canonical(choices),files))
    assert preview["status"]=="template_preview_required"
    raw=op.compose(inv,op.work.canonical(choices),files,preview["required_template_confirmation_sha256"])
    candidate,_=op.work.order_inputs(raw)
    assert candidate["compiler_manifest"]["native_titleblock"]["request"]["schema"]==op.FLAT
    assert {f["role"]:f["value"] for f in candidate["compiler_manifest"]["native_titleblock"]["request"]["fields"]}=={
        "sheet_id":"A01","revision":"R1","scale":"1:50"}
    noflat=op.inventory(["arq.ifc","san.ifc"],"office.dxf",files)
    wrong={**choices,"inventory_sha256":json.loads(noflat)["inventory_sha256"]}
    with pytest.raises(ValueError,match="inventario plano"):op.compose(noflat,op.work.canonical(wrong),files)


def test_missing_entire_source_or_sheet_returns_exact_choice_paths(sample):
    _,files,inv,choices=sample
    c=copy.deepcopy(choices);c["sources"].pop()
    result=json.loads(op.compose(inv,op.work.canonical(c),files))
    assert result["status"]=="choices_required" and result["missing_choices"]==["sources[san.ifc]"]
    c=copy.deepcopy(choices);c["sheet_profile"]["sheets"].pop()
    result=json.loads(op.compose(inv,op.work.canonical(c),files))
    assert result["status"]=="choices_required" and result["missing_choices"]==["sheet_profile.sheets[Nivel 1/alcantarillado]"]


@pytest.fixture(scope="module")
def composition_review(sample):
    _,files,inv,choices=sample
    return json.loads(op.compose(inv,op.work.canonical(choices),files))


@pytest.mark.parametrize("changed",["placement","non_sample_revision","frame","raw_choices","native_hash"])
def test_composition_confirmation_binds_all_reviewed_choices_and_layouts(sample,composition_review,changed):
    _,files,inv,choices=sample
    preview=composition_review
    token=preview["required_template_confirmation_sha256"]
    c=copy.deepcopy(choices)
    if changed=="placement":c["template_selection"]["placement"]["viewport_rect_mm"][0]+=1
    elif changed=="non_sample_revision":c["sheet_profile"]["sheets"][1]["revision"]="R2"
    elif changed=="frame":c["frame_declaration"]["reference"]="Replacement explicit declaration"
    elif changed=="native_hash":token=preview["native_template_preview_confirmation_sha256"]
    raw=op.work.canonical(c)+(b"\n" if changed=="raw_choices" else b"")
    with pytest.raises(ValueError,match="Composición de plantilla cambió"):
        op.compose(inv,raw,files,token)
    if changed in ("placement","non_sample_revision"):
        fresh=json.loads(op.compose(inv,raw,files))
        assert fresh["native_template_preview_confirmation_sha256"]==preview["native_template_preview_confirmation_sha256"]
        assert fresh["required_template_confirmation_sha256"]!=token
        if changed=="placement":
            candidate=op.compose(inv,raw,files,fresh["required_template_confirmation_sha256"])
            assert fresh["candidate_order_raw"]==op.work.ident(candidate)
            assert json.loads(candidate)["compiler_manifest"]["native_titleblock"]["confirmation_sha256"]==fresh["native_template_preview_confirmation_sha256"]


def test_stale_raw_bytes_and_malformed_choices_reject_before_metadata_workers(sample,monkeypatch):
    _,files,inv,choices=sample
    monkeypatch.setattr(op,"inventory",lambda *_a,**_k:pytest.fail("obviously stale/malformed input entered metadata workers"))
    raw=op.work.canonical(choices)
    n="arq.ifc";bad=bytes([files[n][0]^1])+files[n][1:]
    for fi in ({**files,n:bad},{**files,"extra.ifc":b"extra"}):
        with pytest.raises(ValueError,match="Inventario o fuentes cambiaron"):op.compose(inv,raw,fi)
    for bad_raw in (b'{"schema":"x","schema":"y"}',op.work.canonical({**choices,"schema":"unknown"}),
                    op.work.canonical({**choices,"inventory_sha256":"0"*64})):
        with pytest.raises(ValueError):op.compose(inv,bad_raw,files)
    with pytest.raises(ValueError,match="Confirmación"):op.compose(inv,raw,files,"not-a-hash")


def test_extra_sheet_scope_cannot_produce_confirmable_preview(sample,monkeypatch):
    _,files,inv,choices=sample
    c=copy.deepcopy(choices)
    extra=copy.deepcopy(c["sheet_profile"]["sheets"][0])
    extra.update(discipline="electricidad",sheet_id="E99")
    c["sheet_profile"]["sheets"].append(extra)
    def fail_preview(action,opts,blobs):
        if action=="office_titleblock_preview":pytest.fail("out-of-scope sheet reached confirmation preview")
        return real_run(action,opts,blobs)
    real_run=op.cad_execution.run;monkeypatch.setattr(op.cad_execution,"run",fail_preview)
    with pytest.raises(ValueError,match="no declarados"):op.compose(inv,op.work.canonical(c),files)


def test_cli_guard_hardlinked_declarations_external_source_and_symlink_parent(tmp_path,sample):
    _,files,inv,choices=sample;src=tmp_path/"src";src.mkdir()
    for n,b in files.items():(src/n).write_bytes(b)
    script=Path(__file__).resolve().parents[2]/"scripts"/"drawing_order_composer.py"
    def run(*args):return subprocess.run([sys.executable,str(script),*map(str,args)],capture_output=True,timeout=15)
    inv_path=tmp_path/"inv.json";inv_path.write_bytes(inv)
    choice_path=tmp_path/"choices.json";choice_path.write_bytes(op.work.canonical(choices))
    target=tmp_path/"target";target.mkdir();alias=tmp_path/"alias";alias.symlink_to(target,target_is_directory=True)
    out=tmp_path/"order.json"
    assert run("compose",inv_path,choice_path,src,"--output",alias/"order.json").returncode!=0 and not list(target.iterdir())
    assert run("compose",inv_path,choice_path,alias/".."/"src","--output",out).returncode!=0 and not out.exists()
    hard=tmp_path/"linked-choices.json";os.link(choice_path,hard)
    assert run("compose",inv_path,hard,src,"--output",out).returncode!=0 and not out.exists()
    hard.unlink()
    a=src/"arq.ifc";external=tmp_path/"external.ifc";a.rename(external);os.link(external,a)
    assert run("compose",inv_path,choice_path,src,"--output",out).returncode!=0 and not out.exists()
    a.unlink();external.rename(a)
    assert all((src/n).read_bytes()==b for n,b in files.items()) and not list(tmp_path.glob(".drawing-order-*"))


def test_misrouted_template_preview_digest_or_exact_replay_refused(sample,monkeypatch):
    _,files,inv,choices=sample
    original=op.cad_execution.run
    calls=[]
    def false_preview(action,opts,blobs):
        result=original(action,opts,blobs)
        if action=="office_titleblock_preview":
            calls.append(True)
            if len(calls)==1:result["status"]="invented"
        return result
    monkeypatch.setattr(op.cad_execution,"run",false_preview)
    with pytest.raises(ValueError,match="Vista previa de viñeta no corresponde"):
        op.compose(inv,op.work.canonical(choices),files)
    assert len(calls)==1


def test_sparse_aggregate_refused_before_any_read_and_source_race_detected(tmp_path,sample,monkeypatch):
    from importlib import import_module
    scripts=Path(__file__).resolve().parents[2]/"scripts"
    monkeypatch.syspath_prepend(str(scripts))
    cli=import_module("drawing_order_composer")
    sparse=tmp_path/"sparse";sparse.mkdir()
    names=[f"M{i}.ifc" for i in range(4)]
    for n in names:
        with (sparse/n).open("wb") as f:f.truncate(op.compiler.MAX_FILE)
    (sparse/"office.dxf").write_bytes(b"x")
    real=cli.captured
    monkeypatch.setattr(cli,"captured",lambda *_a,**_k:pytest.fail("aggregate preflight read source bytes"))
    with pytest.raises(ValueError,match="límite total"):
        cli.read_sources(sparse,names,"office.dxf",op)
    _,files,_,_=sample;src=tmp_path/"race";src.mkdir()
    for name,b in files.items():(src/name).write_bytes(b)
    calls=[]
    def race(*a,**k):
        result=real(*a,**k);calls.append(True)
        if len(calls)==2:
            p=src/"arq.ifc";before=p.read_bytes();p.write_bytes(bytes([before[0]^1])+before[1:])
        return result
    monkeypatch.setattr(cli,"captured",race)
    with pytest.raises(ValueError,match="Fuente cambió durante lectura"):
        cli.read_sources(src,["arq.ifc","san.ifc"],"office.dxf",op)
    assert len(calls)==3
