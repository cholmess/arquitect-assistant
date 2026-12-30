import copy,io,json,zipfile
import ezdxf,ifcopenshell,ifcopenshell.api,numpy as np,pytest
from app.core import drawing_production_work_order as op,plan_compiler as compiler
from app.core.native_reissue import inspect_package
from app.core.cad_revision import sha,proposal_id
from test_native_ifc_compiler import fixture


def scenario():
    files,cfg,template=fixture()
    sources=[];out={}
    for name,raw in files:
        m=ifcopenshell.file.from_string(raw.decode())
        storey=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcBuildingStorey",name="Authored floor")
        ifcopenshell.api.run("aggregate.assign_object",m,products=[storey],relating_object=m.by_type("IfcProject")[0])
        ifcopenshell.api.run("geometry.edit_object_placement",m,product=storey,matrix=np.eye(4),is_si=True)
        ifcopenshell.api.run("spatial.assign_container",m,products=m.by_type("IfcElement"),relating_structure=storey)
        raw=m.to_string().encode();out[name]=raw
        sources.append({"identity":{"name":name,**op.ident(raw)},"discipline":cfg["disciplines"][name],
                        "level_bindings":[{"level":"Nivel 1","storey_guid":storey.GlobalId,"storey_step_id":storey.id()}]})
    out["office.dxf"]=template
    cfg["levels"]=[{k:cfg.pop(k) for k in ("level","section_z","band_bottom","band_top")}]
    cfg["paper"]="A3";cfg["room_tags"]=False
    order={"schema":op.SCHEMA,"work_order_id":"SYNTHETIC-ISSUE","frame_declaration":{"reference":"Explicit test same coordinate declaration","confirm_common_project_coordinates":True},
           "sources":sources,"native_template":{"name":"office.dxf",**op.ident(template)},"compiler_manifest":cfg}
    return order,out


@pytest.fixture(scope="module")
def completed():
    order,files=scenario();raw=op.canonical(order);plan=op.plan(raw,files);p=json.loads(plan)
    assert p["status"]=="ready_for_exact_drawing_confirmation",p
    output=op.execute(raw,files,plan,p["confirmation_sha256"])
    return order,files,raw,plan,p,output


def test_exact_plan_execution_and_received_only_independent_proof(completed):
    order,files,raw,plan,p,output=completed
    assert op.plan(raw,files)==plan
    assert len(p["source_level_evidence"])==2 and len(p["projection"]["sheets"])==2
    receipt=json.loads(op.verify(raw,files,plan,p["confirmation_sha256"],output))
    assert receipt["counts"]["verified_sheets"]==2 and receipt["counts"]["verified_artifacts"]==4
    assert receipt["archive"]==op.ident(output) and receipt["source_plan_reproduced"] is True
    assert receipt["exact_emitted_source_tags_rechecked"] is True and receipt["archive_bytes_reproduced"] is False
    assert all(receipt[x] is False for x in ("professional_approval","alignment_verified","design_inferred","authorship_authenticated","submission_performed"))
    assert receipt["receipt_sha256"]==proposal_id({k:v for k,v in receipt.items() if k!="receipt_sha256"})
    assert all(s["pdf_emission"]["endpoint_multiset_rechecked"] for s in receipt["sheets"])
    assert order["sources"][0]["identity"]["sha256"]==sha(files[order["sources"][0]["identity"]["name"]])


def test_stale_source_template_raw_order_plan_and_confirmation_refused(completed):
    order,files,raw,plan,p,_=completed
    for name in ("arq.ifc","office.dxf"):
        stale={**files,name:files[name]+b"\n"}
        with pytest.raises(ValueError,match="Fuente exacta cambió"):op.execute(raw,stale,plan,p["confirmation_sha256"])
    with pytest.raises(ValueError,match="plan cambiaron"):op.execute(raw+b"\n",files,plan,p["confirmation_sha256"])
    mutated=copy.deepcopy(p);mutated["projection"]["sheets"][0]["segments"]+=1
    mutated["confirmation_sha256"]=proposal_id({k:v for k,v in mutated.items() if k!="confirmation_sha256"})
    with pytest.raises(ValueError,match="plan cambiaron"):op.execute(raw,files,op.canonical(mutated),mutated["confirmation_sha256"])
    with pytest.raises(ValueError,match="Confirma|confirma"):op.execute(raw,files,plan,"0"*64)


@pytest.mark.parametrize("kind",["wrong_storey","disjoint","unsupported","missing_profile"])
def test_blocked_or_unsupported_never_produces_partial_package(kind):
    order,files=scenario()
    if kind=="wrong_storey":order["sources"][0]["level_bindings"][0]["storey_step_id"]=123456789
    elif kind=="disjoint":
        cfg=order["compiler_manifest"];cfg["levels"][0].update(section_z=100,band_bottom=99,band_top=101)
    elif kind=="unsupported":
        files["arq.ifc"]=b"not IFC"
        order["sources"][0]["identity"]={"name":"arq.ifc",**op.ident(files["arq.ifc"])}
    else:
        order["compiler_manifest"]["sheet_profile"]["sheets"].pop()
        with pytest.raises(ValueError,match="todas las combinaciones"):op.plan(op.canonical(order),files)
        return
    raw=op.canonical(order);plan=op.plan(raw,files);p=json.loads(plan)
    assert p["status"]=="blocked" and p["blockers"]
    with pytest.raises(ValueError,match="sin bloqueos"):op.execute(raw,files,plan,p["confirmation_sha256"])


def test_wrong_valid_package_and_trailing_data_refused(completed):
    order,files,raw,plan,p,output=completed
    cfg=copy.deepcopy(order["compiler_manifest"]);cfg["sheet_profile"]["sheets"][0]["revision"]="R2"
    other=compiler.compile_plans([(s["identity"]["name"],files[s["identity"]["name"]]) for s in order["sources"]],cfg,native_template_blob=files["office.dxf"])
    inspect_package(other)
    with pytest.raises(ValueError,match="no corresponde"):op.verify(raw,files,plan,p["confirmation_sha256"],other)
    with pytest.raises(ValueError,match="Directorio ZIP"):op.verify(raw,files,plan,p["confirmation_sha256"],output+b"hidden")


def test_same_geometry_resealed_wrong_step_source_tag_refused(completed):
    _,files,raw,plan,p,output=completed
    with zipfile.ZipFile(io.BytesIO(output)) as z:parts={n:z.read(n) for n in z.namelist()}
    path="planos/arquitectura.dxf";doc=ezdxf.read(io.StringIO(parts[path].decode()))
    elem=doc.modelspace().query("LINE")[0]
    tags=list(elem.get_xdata("ARQUITECT"))
    elem.set_xdata("ARQUITECT",[(1000,tags[0].value),(1000,tags[1].value),(1071,tags[2].value+123)])
    f=io.StringIO();doc.write(f);parts[path]=f.getvalue().encode(doc.output_encoding)
    m=json.loads(parts["manifest.json"])
    for s in [*m["sheets"],*m["levels"][0]["sheets"]]:
        if s["discipline"]=="arquitectura":s["files"][path]=sha(parts[path]);s["native_titleblock"]["output_sha256"]=sha(parts[path])
    parts["manifest.json"]=json.dumps(m).encode()
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    bad=f.getvalue();inspect_package(bad)
    with pytest.raises(ValueError,match="Etiquetas exactas SHA/GUID/STEP"):op.verify(raw,files,plan,p["confirmation_sha256"],bad)


def test_self_consistent_manifest_extra_approval_and_contradictory_alias_refused(completed):
    _,files,raw,plan,p,output=completed
    with zipfile.ZipFile(io.BytesIO(output)) as z:parts={n:z.read(n) for n in z.namelist()}
    for mutate in (lambda m:m.update(professional_approval=True),lambda m:m.update(warnings=[{"reason":"fabricated"}])):
        m=json.loads(parts["manifest.json"]);mutate(m)
        f=io.BytesIO()
        with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
            for n,b in parts.items():z.writestr(n,json.dumps(m).encode() if n=="manifest.json" else b)
        with pytest.raises(ValueError,match="afirmaciones|contradictorios"):op.verify(raw,files,plan,p["confirmation_sha256"],f.getvalue())


def test_disjoint_declared_specialty_refuses_partial_architecture_only_scope():
    order,files=scenario()
    m=ifcopenshell.file.from_string(files["san.ifc"].decode())
    matrix=np.eye(4);matrix[0,3]=1000.;matrix[2,3]=2.
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=m.by_type("IfcElement")[0],matrix=matrix,is_si=True)
    files["san.ifc"]=m.to_string().encode()
    order["sources"][1]["identity"]={"name":"san.ifc",**op.ident(files["san.ifc"])}
    p=json.loads(op.plan(op.canonical(order),files))
    assert p["status"]=="blocked" and p["projection"]["sheets"][0]["discipline"]=="arquitectura"
    assert p["blockers"][0]["missing_sheets"]==[["Nivel 1","alcantarillado"]]


def test_local_cli_exact_plan_execute_verify_and_exclusive_output(tmp_path):
    import os,sys,subprocess
    from pathlib import Path
    order,files=scenario();source_dir=tmp_path/"sources";source_dir.mkdir()
    for name,b in files.items():(source_dir/name).write_bytes(b)
    order_path=tmp_path/"order.json";order_path.write_bytes(op.canonical(order))
    script=Path(__file__).resolve().parents[2]/"scripts"/"drawing_production_work_order.py"
    def run(mode,out,*args):
        return subprocess.run([sys.executable,str(script),mode,str(order_path),str(source_dir),"--output",str(out),*map(str,args)],capture_output=True,timeout=120)
    plan_path=tmp_path/"plan.json";result=run("plan",plan_path);assert result.returncode==0,result.stderr
    confirm=json.loads(plan_path.read_bytes())["confirmation_sha256"]
    archive=tmp_path/"draft.zip";result=run("execute",archive,"--plan",plan_path,"--confirm",confirm);assert result.returncode==0,result.stderr
    receipt_path=tmp_path/"receipt.json";result=run("verify",receipt_path,"--plan",plan_path,"--confirm",confirm,"--artifact",archive);assert result.returncode==0,result.stderr
    receipt=json.loads(receipt_path.read_bytes());assert receipt["archive"]==op.ident(archive.read_bytes())
    assert all((p.stat().st_mode&0o777)==0o600 for p in (plan_path,archive,receipt_path))
    assert all((source_dir/n).read_bytes()==b for n,b in files.items())
    assert run("plan",plan_path).returncode!=0
    # A symlink is not an allowed source, even when target bytes match.
    original=source_dir/"arq.ifc";alternate=tmp_path/"alias.ifc";alternate.write_bytes(files["arq.ifc"]);original.unlink();original.symlink_to(alternate)
    assert run("plan",tmp_path/"bad.json").returncode!=0 and not (tmp_path/"bad.json").exists()


def test_bounded_json_and_explicit_frame_declaration_only():
    with pytest.raises(ValueError):op.decode(b'{"x":1,"x":2}',op.MAX_ORDER)
    with pytest.raises(ValueError):op.decode(b'{"x":1e1000}',op.MAX_ORDER)
    with pytest.raises(ValueError):op.decode(b'['*33+b']'*33,op.MAX_ORDER)
    order,_=scenario();order["frame_declaration"]["confirm_common_project_coordinates"]="true"
    with pytest.raises(ValueError,match="confirma explícitamente"):op.order_inputs(op.canonical(order))


def test_first_issue_tag_witness_preserves_room_label_occurrences_and_outside_omission():
    from app.core.native_first_source_evidence import assert_sheet
    digest="a"*64;wall="0"+"A"*21;room="0"+"B"*21;outside="0"+"C"*21
    level={"source_models":[{"discipline":"arquitectura","sha256":digest,
            "provenance":[{"guid":wall,"step_id":1,"type":"IfcWall","segments":1}],
            "room_labels":[{"guid":room,"step_id":2,"source_sha256":digest},{"guid":outside,"step_id":3,"source_sha256":digest}]}],
           "warnings":[{"reason":"room_label_outside_sheet_geometry","guid":outside}]}
    doc=ezdxf.new();doc.appids.new("ARQUITECT")
    line=doc.modelspace().add_line((0,0),(1,1),dxfattribs={"layer":"arquitectura_IFCWALL"})
    line.set_xdata("ARQUITECT",[(1000,digest),(1000,wall),(1071,1)])
    for name in ("room","description"):
        last=doc.modelspace().add_text(name,dxfattribs={"layer":"ARQUITECTURA_ROOM_TAGS"})
        last.set_xdata("ARQUITECT",[(1000,digest),(1000,room),(1071,2)])
    sheet={"discipline":"arquitectura","segments":1,"room_labels":1}
    assert_sheet(doc,level,sheet)
    last.set_xdata("ARQUITECT",[(1000,digest),(1000,room),(1071,3)])
    with pytest.raises(ValueError,match="Etiquetas exactas"):assert_sheet(doc,level,sheet)


@pytest.mark.parametrize("kind",["audit","paper_approval","insert_rotation","hidden_attribute","pdf_approval","pdf_path","source_tag","class_tag"])
def test_resealed_first_package_refuses_extra_or_fabricated_inventory(completed,kind):
    import fitz
    _,files,raw,plan,p,output=completed
    with zipfile.ZipFile(io.BytesIO(output)) as z:parts={n:z.read(n) for n in z.namelist()}
    path="planos/arquitectura.dxf"
    if kind in ("paper_approval","insert_rotation","hidden_attribute","source_tag","class_tag"):
        doc=ezdxf.read(io.StringIO(parts[path].decode()));layout=doc.layouts.get("LAMINA")
        if kind=="paper_approval":layout.add_text("APROBADO POR PROFESIONAL",dxfattribs={"insert":(20,20),"height":3})
        elif kind=="insert_rotation":layout.query("INSERT")[0].dxf.rotation=180
        elif kind=="hidden_attribute":layout.query("INSERT")[0].attribs[0].dxf.flags=1
        else:
            e=doc.modelspace().query("LINE")[0];tags=list(e.get_xdata("ARQUITECT"))
            if kind=="source_tag":e.set_xdata("ARQUITECT",[(1000,sha(files["san.ifc"])),(1000,tags[1].value),(1071,tags[2].value)])
            else:
                doc.layers.new("arquitectura_IFCSLAB",dxfattribs={"color":7});e.dxf.layer="arquitectura_IFCSLAB"
        buf=io.StringIO();doc.write(buf);parts[path]=buf.getvalue().encode(doc.output_encoding)
    elif kind.startswith("pdf_"):
        path="planos/arquitectura.pdf"
        with fitz.open(stream=parts[path],filetype="pdf") as pdf:
            if kind=="pdf_approval":pdf[0].insert_text((20,28),"APROBADO POR PROFESIONAL",fontsize=9)
            else:pdf[0].draw_line((50,25),(100,25),color=(0,0,0))
            parts[path]=pdf.tobytes()
    m=json.loads(parts["manifest.json"])
    for s in [*m["sheets"],*m["levels"][0]["sheets"]]:
        if s["discipline"]=="arquitectura":
            s["files"][path]=sha(parts[path])
            if path.endswith(".dxf"):s["native_titleblock"]["output_sha256"]=sha(parts[path])
            if kind=="audit":s["native_titleblock"].update(original_entities_verified=999999,editable_attributes=999999,source_dxf_sha256="0"*64)
    parts["manifest.json"]=json.dumps(m).encode();buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    forged=buf.getvalue();inspect_package(forged)
    with pytest.raises(ValueError,match="primera emisión|Geometría o etiquetas|Etiquetas exactas"):op.verify(raw,files,plan,p["confirmation_sha256"],forged)


def test_bad_confirmation_or_order_never_starts_workers(completed,monkeypatch):
    _,files,raw,plan,p,_=completed
    monkeypatch.setattr(op,"prepare",lambda *_a,**_k:pytest.fail("invalid prior confirmation dispatched source worker"))
    for r,c in [(raw,"0"*64),(raw+b" ",p["confirmation_sha256"])]:
        with pytest.raises(ValueError):op.execute(r,files,plan,c)


def test_cli_linked_or_ambiguous_paths_refused_before_workers(tmp_path):
    import os,sys,subprocess
    from pathlib import Path
    order,files=scenario();src=tmp_path/"sources";src.mkdir()
    for name,b in files.items():(src/name).write_bytes(b)
    order_path=tmp_path/"order.json";order_path.write_bytes(op.canonical(order))
    script=Path(__file__).resolve().parents[2]/"scripts"/"drawing_production_work_order.py"
    def run(directory,out,orderfile=order_path):
        return subprocess.run([sys.executable,str(script),"plan",str(orderfile),str(directory),"--output",str(out)],capture_output=True,timeout=10)
    target=tmp_path/"actual";target.mkdir();alias=tmp_path/"alias";alias.symlink_to(target,target_is_directory=True)
    assert run(src,alias/"plan.json").returncode!=0 and not list(target.iterdir())
    source_alias=tmp_path/"source-alias";source_alias.symlink_to(src,target_is_directory=True)
    output=tmp_path/"plan.json"
    assert run(source_alias,output).returncode!=0 and not output.exists()
    assert run(alias/".."/"sources",output).returncode!=0 and not output.exists()
    first=src/"arq.ifc";external=tmp_path/"external.ifc";first.rename(external)
    for create in (lambda:os.link(external,first),lambda:os.mkfifo(first),lambda:first.symlink_to(external)):
        create();assert run(src,output).returncode!=0 and not output.exists();first.unlink()
    external.rename(first)
    linked_order=tmp_path/"linked-order.json";os.link(order_path,linked_order)
    assert run(src,output,linked_order).returncode!=0 and not output.exists()
    assert not list(tmp_path.glob(".drawing-order-*"))


def test_real_native_room_labels_preserved_in_both_artifact_oracles():
    from test_plan_compiler import box_ifc
    order,files=scenario();m=ifcopenshell.file.from_string(box_ifc(width=4).decode())
    storey=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcBuildingStorey",name="Level")
    ifcopenshell.api.run("aggregate.assign_object",m,products=[storey],relating_object=m.by_type("IfcProject")[0])
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=storey,matrix=np.eye(4),is_si=True)
    ifcopenshell.api.run("spatial.assign_container",m,products=m.by_type("IfcElement"),relating_structure=storey)
    ctx=m.by_type("IfcGeometricRepresentationSubContext")[0]
    room=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcSpace",name="R-01")
    room.LongName="Bodega"
    ifcopenshell.api.run("aggregate.assign_object",m,products=[room],relating_object=storey)
    rep=ifcopenshell.api.run("geometry.add_wall_representation",m,context=ctx,length=5,height=3,thickness=4)
    ifcopenshell.api.run("geometry.assign_representation",m,product=room,representation=rep)
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=room,matrix=np.eye(4),is_si=True)
    files["arq.ifc"]=m.to_string().encode()
    order["sources"][0]["identity"]={"name":"arq.ifc",**op.ident(files["arq.ifc"])}
    order["sources"][0]["level_bindings"][0].update(storey_guid=storey.GlobalId,storey_step_id=storey.id())
    order["compiler_manifest"]["room_tags"]=True
    raw=op.canonical(order);plan=op.plan(raw,files);p=json.loads(plan)
    assert p["status"]=="ready_for_exact_drawing_confirmation",p
    assert all(s["room_labels"]==1 for s in p["projection"]["sheets"])
    output=op.execute(raw,files,plan,p["confirmation_sha256"])
    assert json.loads(op.verify(raw,files,plan,p["confirmation_sha256"],output))["pre_titleblock_source_dxf_hash_reproduced"] is False
