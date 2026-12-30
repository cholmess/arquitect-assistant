"""Typed mixed-source native drafts with exact selected view provenance."""
import copy,io,json,zipfile

import ezdxf,fitz,pytest

from app.core import declared_ifc_native as op, office_titleblock as tb
from test_declared_ifc_views import fixture
from test_native_ifc_compiler import template as block_template
from test_combined_native_stationery import combined_template


def data(combined=False):
    blob,ground,wall,gear,high,upstairs=fixture();name="mixed.ifc"
    inventory=op.views.inventory(name,blob);inv=json.loads(inventory)
    decl={"schema":op.views.DECLARATION,"source":inv["source"],"inventory_sha256":inv["inventory_sha256"],
          "frame_declaration":{"reference":"Explicit project SI frame, no transform","confirm_project_si_coordinates_no_transform":True},
          "views":[{"view_id":"A","declared_role":"architecture-cut","storey":ground,"mode":"section","plane_z":1.2,"band_bottom":0,"band_top":3,
                    "selected_occurrences":[wall]},
                   {"view_id":"E","declared_role":"equipment-projection","storey":ground,"mode":"projection","plane_z":1.2,"band_bottom":0,"band_top":1.2,
                    "selected_occurrences":[gear,high]}]}
    d=op.work.canonical(decl)
    if combined:
        template,req,place=combined_template();spec={"schema":"ifc-office-template/v1","request":req,"confirmation_sha256":tb.preview(template,req)["confirmation_sha256"],"placement":place}
    else:template,spec=block_template()
    recipe={"schema":op.RECIPE,"recipe_id":"SYNTHETIC-MIXED","source":inv["source"],"inventory_raw":op.work.ident(inventory),"declaration_raw":op.work.ident(d),
            "native_template":{"name":"office.dxf",**op.work.ident(template)},"paper":"A3","scale":50,"native_titleblock":spec,
            "sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"P01","project_title":"Mixed source","office":"Test","purpose":"Documentary review",
                         "sheets":[{"level":"Ground","discipline":role,"sheet_id":code,"title":title,"revision":"R1","date":"2026-12-29","prepared_by":"Operator"}
                                   for role,code,title in [("arquitectura","A01","Architecture section"),("otra","E01","Equipment projection")]]},
            "view_bindings":[{"view_id":"A","palette_role":"arquitectura","sheet_id":"A01","context_view_ids":[]},
                             {"view_id":"E","palette_role":"otra","sheet_id":"E01","context_view_ids":["A"]}]}
    return (name,blob,inventory,d,template,op.work.canonical(recipe)),(wall,gear,high,upstairs)


@pytest.fixture(scope="module",params=[False,True],ids=["block","combined"])
def completed(request):
    args,ids=data(request.param)
    plan=op.plan(*args);p=json.loads(plan);assert p["status"]=="ready_for_exact_native_draft_confirmation"
    archive=op.execute(*args,plan,p["confirmation_sha256"])
    return args,ids,plan,p,archive,request.param


def test_actual_native_drafts_single_exact_source_and_verified_context(completed):
    args,ids,plan,p,archive,combined=completed
    wall,gear,high,upstairs=ids
    assert p["geometry_proof"]["worker_scope"]["whole_source_nonopening_elements"]==4
    assert all("worker_view_binding_sha256" in v for v in p["geometry_proof"]["views"])
    assert p["sheets"][0]["extent_m"]==p["sheets"][1]["extent_m"]
    assert p["sheets"][0]["native_component"]["view_center_m"]==p["sheets"][1]["native_component"]["view_center_m"]
    receipt=json.loads(op.verify(*args,plan,p["confirmation_sha256"],archive))
    assert receipt["archive"]==op.work.ident(archive) and receipt["counts"]["verified_artifacts"]==4
    assert receipt["source"]=={"name":args[0],**op.work.ident(args[1])}
    assert receipt["source_tagged_endpoints_rechecked"] and not receipt["legacy_reissue_compatible"] and not receipt["professional_approval"]
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert set(z.namelist())=={"manifest.json","views/A/A01.dxf","views/A/A01.pdf","views/E/E01.dxf","views/E/E01.pdf"}
        m=json.loads(z.read("manifest.json"));assert m["source"]==p["source"]
        for s in m["sheets"]:
            path=s["paths"][0];doc=ezdxf.read(io.StringIO(z.read(path).decode()))
            tags=[(e.dxf.layer,*[t.value for t in e.get_xdata("ARQUITECT")]) for e in doc.modelspace()]
            assert all(t[1]==p["source"]["sha256"] for t in tags)
            expected={("arquitectura_IFCWALL",p["source"]["sha256"],wall["guid"],wall["step_id"])}
            if s["view_id"]=="E":expected.add(("otra_IFCSANITARYTERMINAL",p["source"]["sha256"],gear["guid"],gear["step_id"]))
            assert set(tags)==expected
            attrs=doc.layouts.get("LAMINA").query("INSERT")[0].attribs
            assert {a.dxf.tag:a.dxf.text for a in attrs}["ID"]==s["sheet_metadata"]["sheet_id"]
            if combined:assert {a.dxf.tag:a.dxf.text for a in attrs}["PAPER"]=="A3"
            with fitz.open(stream=z.read(s["paths"][1]),filetype="pdf") as pdf:assert s["sheet_metadata"]["sheet_id"] in pdf[0].get_text()
    with pytest.raises(ValueError):op.legacy.inspect_package(archive)


@pytest.mark.parametrize("change",["step","extra_paper","pdf_text","paper_stream_clipping_or_annotation","paper_clip","attdef_default","attdef_layer","attrib_layer","view_scope","swapped_member"])
def test_resealed_mixed_native_artifacts_refuse_actual_false_evidence(completed,change):
    args,ids,plan,p,archive,combined=completed
    with zipfile.ZipFile(io.BytesIO(archive)) as z:parts={n:z.read(n) for n in z.namelist()}
    m=json.loads(parts["manifest.json"]);s=m["sheets"][1];path=s["paths"][0]
    if change in ("step","extra_paper","attdef_default","attdef_layer","attrib_layer"):
        doc=ezdxf.read(io.StringIO(parts[path].decode()))
        if change=="step":
            e=next(e for e in doc.modelspace() if e.dxf.layer=="otra_IFCSANITARYTERMINAL")
            tags=list(e.get_xdata("ARQUITECT"));e.set_xdata("ARQUITECT",[(1000,tags[0].value),(1000,tags[1].value),(1071,tags[2].value+1)])
        elif change=="extra_paper":doc.layouts.get("LAMINA").add_text("APROBADO",dxfattribs={"insert":(20,20),"height":2})
        else:
            ins=doc.layouts.get("LAMINA").query("INSERT")[0]
            ent=ins.attribs[0] if change=="attrib_layer" else next(e for e in doc.blocks.get(ins.dxf.name) if e.dxftype()=="ATTDEF")
            if change=="attdef_default":ent.dxf.text="APPROVED"
            else:
                doc.layers.new("WITNESS",dxfattribs={"color":7,"lineweight":25})
                ent.dxf.layer="WITNESS"
        f=io.StringIO();doc.write(f);parts[path]=f.getvalue().encode(doc.output_encoding)
    elif change in ("pdf_text","paper_stream_clipping_or_annotation","paper_clip"):
        path=s["paths"][1]
        with fitz.open(stream=parts[path],filetype="pdf") as pdf:
            if change=="pdf_text":pdf[0].insert_text((20,25),"APROBADO",fontsize=9)
            elif combined or change=="paper_clip":
                border=next(x for x in pdf[0].get_contents() if b" l" in pdf.xref_stream(x) and b"0.15000000" not in pdf.xref_stream(x))
                pdf.update_stream(border,b"q 0 0 0 0 re W n\n"+pdf.xref_stream(border)+b"\nQ")
            else:pdf[0].add_text_annot((20,25),"Unexpected annotation")
            parts[path]=pdf.tobytes()
    elif change=="view_scope":s["context_view_ids"]=[]
    else:parts[path]=parts[m["sheets"][0]["paths"][0]]
    s["files"][path]=op.sha(parts[path])
    if path.endswith(".dxf"):s["native_titleblock"]["output_sha256"]=op.sha(parts[path])
    parts["manifest.json"]=op.work.canonical(m)
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    # Same confirmed plan; use fixed isolated artifact verifier rather than
    # needlessly repeating the source geometry for each malicious mutation.
    with pytest.raises(ValueError):op.verify_isolated(f.getvalue(),args[4],p,plan)


def test_recipe_no_inferred_context_or_fake_roles_and_stale_plan():
    args,ids=data();r=json.loads(args[-1])
    p0=op.plan(*args);p=json.loads(p0)
    for mutate in (lambda r:r["view_bindings"][1].update(palette_role="arquitectura"),
                   lambda r:r["view_bindings"][1].update(context_view_ids=["A","A"]),
                   lambda r:r["view_bindings"][1].update(context_view_ids=["E"]),
                   lambda r:r["view_bindings"].pop()):
        c=copy.deepcopy(r);mutate(c)
        with pytest.raises(ValueError):op.plan(*args[:-1],op.work.canonical(c))
    c=copy.deepcopy(r);c["view_bindings"][1]["context_view_ids"]=[]
    new_args=(*args[:-1],op.work.canonical(c));new_plan=json.loads(op.plan(*new_args))
    assert new_plan["sheets"][1]["context_view_ids"]==[] and new_plan["sheets"][1]["segments"]<p["sheets"][1]["segments"]
    with pytest.raises(ValueError,match="inputs changed"):op.execute(*new_args,p0,p["confirmation_sha256"])


def test_primary_empty_blocks_even_when_context_has_geometry():
    args,ids=data();decl=json.loads(args[3]);decl["views"][1]["selected_occurrences"]=[ids[2]]
    d=op.work.canonical(decl);r=json.loads(args[-1]);r["declaration_raw"]=op.work.ident(d)
    modified=(*args[:3],d,args[4],op.work.canonical(r))
    plan=op.plan(*modified);p=json.loads(plan)
    assert p["status"]=="blocked" and p["blockers"]==[{"view_id":"E","reason":"no_primary_selected_geometry_emitted"}]
    with pytest.raises(ValueError):op.execute(*modified,plan,p["confirmation_sha256"])


def test_native_cli_exact_source_plan_execute_verify_private_outputs(tmp_path):
    import subprocess,sys,os
    from pathlib import Path
    args,_=data(True)
    name,blob,inv,decl,template,recipe=args
    source=tmp_path/name;inventory=tmp_path/"inventory.json";declaration=tmp_path/"declaration.json";native=tmp_path/"office.dxf";recipe_path=tmp_path/"recipe.json"
    for p,b in zip((source,inventory,declaration,native,recipe_path),(blob,inv,decl,template,recipe)):p.write_bytes(b)
    script=Path(__file__).resolve().parents[2]/"scripts"/"declared_ifc_native.py"
    def run(mode,out,*extra):
        return subprocess.run([sys.executable,str(script),mode,str(source),"--inventory",str(inventory),"--declaration",str(declaration),
            "--template",str(native),"--recipe",str(recipe_path),"--output",str(out),*map(str,extra)],capture_output=True,timeout=45)
    plan=tmp_path/"plan.json";archive=tmp_path/"draft.zip";receipt=tmp_path/"receipt.json"
    res=run("plan",plan);assert res.returncode==0,res.stderr
    p=json.loads(plan.read_bytes());assert p["status"]=="ready_for_exact_native_draft_confirmation"
    assert run("plan",plan).returncode!=0
    confirm=p["confirmation_sha256"]
    res=run("execute",archive,"--plan",plan,"--confirm",confirm);assert res.returncode==0,res.stderr
    res=run("verify",receipt,"--plan",plan,"--confirm",confirm,"--artifact",archive);assert res.returncode==0,res.stderr
    r=json.loads(receipt.read_bytes());assert r["source_plan_reproduced"] and r["archive"]==op.work.ident(archive.read_bytes())
    assert all(x.stat().st_mode&0o777==0o600 for x in (plan,archive,receipt))
    assert source.read_bytes()==blob and native.read_bytes()==template
    link=tmp_path/"source-alias.ifc";os.link(source,link)
    assert run("plan",tmp_path/"bad.json").returncode!=0 and not (tmp_path/"bad.json").exists()


def test_unbound_approval_copy_in_sheet_register_is_refused():
    args,_=data();recipe=json.loads(args[-1]);recipe["sheet_profile"]["sheets"][1]["title"]="APPROVED"
    with pytest.raises(ValueError,match="Approval/signature"):op.plan(*args[:-1],op.work.canonical(recipe))

@pytest.mark.parametrize("role",["estructura","incendios"])
def test_shared_legacy_rgb_admitted_when_one_expected_role_with_architecture_context(role):
    args,_=data(False);recipe=json.loads(args[-1])
    recipe["view_bindings"][1]["palette_role"]=role
    recipe["sheet_profile"]["sheets"][1]["discipline"]=role
    args=(*args[:-1],op.work.canonical(recipe))
    raw=op.plan(*args);p=json.loads(raw)
    archive=op.execute(*args,raw,p["confirmation_sha256"])
    verified=json.loads(op.verify(*args,raw,p["confirmation_sha256"],archive))
    assert verified["counts"]["verified_artifacts"]==4
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        m=json.loads(z.read("manifest.json"));doc=ezdxf.read(io.StringIO(z.read(m["sheets"][1]["paths"][0]).decode()))
        assert {e.dxf.layer for e in doc.modelspace()}=={"arquitectura_IFCWALL",role+"_IFCSANITARYTERMINAL"}
        # Historical matching remains as before: repeated global RGB is not
        # accepted by the old caller, even on a single exact expected role.
        from app.core.native_pdf_vectors import verify
        with pytest.raises(ValueError):
            verify(z.read(m["sheets"][1]["paths"][1]),doc,m["sheets"][1]["native_component"],op.compiler.PAPERS[p["paper"]])

def test_same_color_roles_refuse_before_native_plan_confirmation():
    args,_=data(False);r=json.loads(args[-1])
    for b,s,role in zip(r["view_bindings"],r["sheet_profile"]["sheets"],("estructura","incendios")):
        b["palette_role"]=s["discipline"]=role
    with pytest.raises(ValueError,match="Ambiguous overlapping PDF palette"):
        op.plan(*args[:-1],op.work.canonical(r))
