"""Public reproducible source-only ordinary training; no prewritten plan."""
import io,json,subprocess,sys,zipfile
from pathlib import Path
import ezdxf,fitz,ifcopenshell,pytest
from app.core import drawing_order_composer as composer,drawing_production_work_order as op

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/"scripts/generate_ordinary_native_training.py"
AR="arq-aurora.ifc";SAN="san-aurora.ifc";TPL="papel-aurora.dxf";BRIEF="ENCARGO.md"


def generate(path,*args):
    return subprocess.run([sys.executable,"-I","-B",str(SCRIPT),"--out",str(path),*args],capture_output=True,timeout=45)


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    path=tmp_path_factory.mktemp("ordinary-training")/"sources"
    r=generate(path);assert r.returncode==0,r.stderr
    return path,{f.name:f.read_bytes() for f in path.iterdir()}


def test_source_only_private_exact_roles_world_geometry_and_fields(generated,tmp_path):
    directory,files=generated
    assert set(files)=={AR,SAN,TPL,BRIEF}
    assert directory.stat().st_mode&0o777==0o700 and all(f.stat().st_mode&0o777==0o600 for f in directory.iterdir())
    assert all(0<len(files[n])<32*1024 for n in files)
    brief=files[BRIEF].decode("utf-8")
    assert all(value in brief for value in ("AURORA-DOC-01","AUR-27","A-101","S-201","R02","R03","2026-12-30","No inventes"))
    expected=[(AR,"IfcWall",(0.,0.,5.,.2),{"mode":"section","z":1.2}),
              (SAN,"IfcPipeSegment",(1.,0.,3.,.1),{"mode":"projection","z":1.2,"bottom":0.,"top":3.})]
    guids=set()
    for name,kind,bbox,cfg in expected:
        raw=files[name];model=ifcopenshell.file.from_string(raw.decode())
        roots=model.by_type("IfcRoot");current={r.GlobalId for r in roots}
        assert len(current)==len(roots) and not (guids&current);guids|=current
        assert model.header.file_name.name==name and model.header.file_name.time_stamp=="2000-01-01T00:00:00"
        element,=model.by_type("IfcElement");storey,=model.by_type("IfcBuildingStorey")
        assert element.is_a()==kind and storey.Name=="Authored floor"
        assert len(element.ContainedInStructure)==1 and element.ContainedInStructure[0].RelatingStructure==storey
        assert model.by_type("IfcProject")[0].UnitsInContext.Units[0].Prefix=="MILLI"
        # Independent ordinary geometry reader exercises SI conversion and
        # exact authored placement, not merely fixture header metadata.
        g=op.compiler.geometry(raw,cfg)
        assert g["input_elements"]==1 and len(g["elements"])==1 and not g["omitted"]
        e=g["elements"][0];assert e["guid"]==element.GlobalId and e["type"]==kind
        pts=[p for seg in e["segments"] for p in seg]
        actual=(min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts))
        assert actual==pytest.approx(bbox,abs=1e-6)
    doc=ezdxf.read(io.StringIO(files[TPL].decode()))
    assert doc.dxfversion=="AC1032" and doc.units==4
    ins,=doc.layouts.get("A3").query("INSERT");assert ins.dxf.name=="OFFICE" and tuple(ins.dxf.insert)[:2]==(300,5)
    assert {a.dxf.tag:a.dxf.text for a in ins.attribs}=={"ID":"SAMPLE-ID","REV":"SAMPLE-REV","SCALE":"SAMPLE-SCALE"}
    assert [x.dxf.text for x in doc.blocks.get("OFFICE").query("TEXT")]==["DOCUMENT"]
    assert [x.dxf.text for x in doc.modelspace().query("TEXT")]==["MODEL-SAMPLE"]
    # New process and fresh directory produce byte-identical originals under
    # the pinned writer; no reused private data or artifact generation.
    second=tmp_path/"again";r=generate(second);assert r.returncode==0,r.stderr
    assert files=={f.name:f.read_bytes() for f in second.iterdir()}


def test_never_overwrite_links_or_output_prepared_json(generated,tmp_path):
    directory,files=generated
    assert generate(directory).returncode!=0
    link=tmp_path/"link";link.symlink_to(directory,target_is_directory=True)
    assert generate(link).returncode!=0
    assert generate(link/"new").returncode!=0 and not (directory/"new").exists()
    dangling=tmp_path/"dangling";dangling.symlink_to(tmp_path/"absent",target_is_directory=True)
    assert generate(dangling).returncode!=0 and not (tmp_path/"absent").exists()
    assert generate(directory/".."/"traversal").returncode!=0
    out=tmp_path/"unsupported";assert generate(out,"--exemplars").returncode!=0 and not out.exists()
    assert files=={f.name:f.read_bytes() for f in directory.iterdir()}


def test_actual_independent_composition_plan_and_native_output_unchanged_sources(generated):
    directory,all_files=generated;files={n:all_files[n] for n in (AR,SAN,TPL)}
    inv_raw=composer.inventory([AR,SAN],TPL,files);inv=json.loads(inv_raw)
    assert inv["status"]=="explicit_choices_required"
    sources=[];profile=[]
    for source,role,code,title,revision in zip(inv["sources"],("arquitectura","alcantarillado"),("A-101","S-201"),("Planta arquitectura","Planta alcantarillado"),("R02","R03")):
        level,=source["storeys"];assert level["name"]=="Authored floor" and level["selectable_identity"] and level["placement_origin_m"]==[0,0,0]
        sources.append({"name":source["identity"]["name"],"discipline":role,"level_bindings":[{"level":"Nivel 1","storey_guid":level["guid"],"storey_step_id":level["step_id"]}]})
        profile.append({"level":"Nivel 1","discipline":role,"sheet_id":code,"title":title,"revision":revision,"date":"2026-12-30","prepared_by":"Equipo Aurora"})
    candidate,=inv["template"]["catalog"]["candidates"]
    assert candidate["layout"]=="A3" and candidate["block_name"]=="OFFICE" and candidate["candidate_flat_block"]
    static,=candidate["text_labels"];assert static["text"]=="DOCUMENT"
    assert {x["tag"] for x in candidate["field_tags"]}=={"ID","REV","SCALE"}
    # Test-only independent operator choices, from the natural brief and
    # observed catalog; never emitted by the public training generator.
    choices={"schema":composer.CHOICES,"inventory_sha256":inv["inventory_sha256"],"work_order_id":"AURORA-DOC-01",
             "frame_declaration":{"reference":"Marco local AURORA, coordenadas comunes SI declaradas","confirm_common_project_coordinates":True},
             "sources":sources,"levels":[{"level":"Nivel 1","section_z":1.2,"band_bottom":0,"band_top":3}],
             "scale":50,"paper":"A3","room_tags":False,
             "sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"AUR-27","project_title":"Centro Aurora","office":"Taller Aurora","purpose":"Revision documental inicial","sheets":profile},
             "template_selection":{"name":TPL,"sample_sheet_id":"A-101",
                 "request":{"schema":"office-native-titleblock/v1","layout":"A3","insert_handle":candidate["insert_handle"],
                            "static_text_handles":[static["handle"]],"fields":[{"tag":k,"role":v} for k,v in (("ID","sheet_id"),("REV","revision"),("SCALE","scale"))],
                            "confirm_blank_stationery":True,"confirm_paper_mm":True},
                 "placement":{"schema":"office-sheet-placement/v1","reserved_rect_mm":[295,2,405,50],
                              "viewport_rect_mm":[15,60,405,250],"confirm_reserved_area":True}}}
    raw=op.canonical(choices);preview=json.loads(composer.compose(inv_raw,raw,files))
    assert preview["status"]=="template_preview_required" and not preview["candidate_order_emitted"]
    order=composer.compose(inv_raw,raw,files,preview["required_template_confirmation_sha256"])
    plan=op.plan(order,files);p=json.loads(plan)
    assert p["status"]=="ready_for_exact_drawing_confirmation" and not p["professional_approval"]
    with pytest.raises(ValueError):op.execute(order,files,plan,"0"*64)
    archive=op.execute(order,files,plan,p["confirmation_sha256"])
    receipt=json.loads(op.verify(order,files,plan,p["confirmation_sha256"],archive))
    assert receipt["counts"]["verified_sheets"]==2 and receipt["counts"]["verified_artifacts"]==4
    assert not receipt["professional_approval"] and receipt["exact_emitted_source_tags_rechecked"]
    ids={}
    for name in (AR,SAN):
        model=ifcopenshell.file.from_string(files[name].decode());elem,=model.by_type("IfcElement")
        # Keep the corresponding model alive while extracting authored identity.
        ids[name]=(op.ident(files[name])["sha256"],elem.GlobalId,elem.id())
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        m=json.loads(z.read("manifest.json"))
        for paper,code,rev,sources_expected in (("arquitectura","A-101","R02",[AR]),("alcantarillado","S-201","R03",[AR,SAN])):
            s=next(s for s in m["sheets"] if s["discipline"]==paper);assert s["sheet_metadata"]["sheet_id"]==code
            dxf=z.read(f"planos/{paper}.dxf");doc=ezdxf.read(io.StringIO(dxf.decode()))
            assert doc.units==6 and {tuple(t.value for t in e.get_xdata("ARQUITECT")) for e in doc.modelspace().query("LINE")}=={ids[n] for n in sources_expected}
            ins,=doc.layouts.get("LAMINA").query("INSERT");assert {a.dxf.tag:a.dxf.text for a in ins.attribs}=={"ID":code,"REV":rev,"SCALE":"1:50"}
            assert not doc.modelspace().query("TEXT") and b"MODEL-SAMPLE" not in dxf and b"SAMPLE-ID" not in dxf
            with fitz.open(stream=z.read(f"planos/{paper}.pdf"),filetype="pdf") as pdf:
                text=pdf[0].get_text();assert all(v in text for v in (code,rev,"1:50","DOCUMENT","BORRADOR DOCUMENTAL"))
                assert "SAMPLE" not in text
                assert pdf[0].rect.width==pytest.approx(420*72/25.4,abs=.01)
    assert all_files=={f.name:f.read_bytes() for f in directory.iterdir()}
