import io,json,zipfile
import ezdxf
import fitz
import ifcopenshell
import pytest
from app.core import selected_space_draft as draft, space_membership_worklist as worklist
from test_large_specialty_spaces import specimens
from test_large_specialty import sha


def config(raw,g,names):
    r=worklist.read("A.ifc",raw,sha(raw))
    chosen=[{"step_id":s["step_id"],"guid":s["guid"]} for s in r["spaces"] if s["name"] in names]
    return {"schema":draft.SCHEMA,"worklist_sha256":r["worklist_sha256"],"spaces":chosen,
            "geometry_config":g,"confirm_partial_space_scope":True}


def inspect(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return json.loads(z.read("manifest.json")), z.read("specialty.dxf"), z.read("specialty.pdf")


@pytest.mark.parametrize("names,n",[({"Immediate"},1),({"Nested"},1),({"Immediate","Nested"},2)])
def test_scope_is_exact_explicit_not_parent_recursive(names,n):
    raw,_,g,beam,children=specimens()
    c=config(raw,g,names);m,d,p=inspect(draft.run("A.ifc",raw,sha(raw),c))
    assert m["schema"]=="large-specialty-selected-space-documentary-draft/v1"
    assert m["coverage"]["included_elements"]==n and m["coverage"]["direct_selected_elements"]==0
    assert m["coverage"]["selected_omitted"]==0
    assert m["partial_scope"]["request"]==c
    assert {e["containment_target"]["step_id"] for e in m["included"]}=={s["step_id"] for s in c["spaces"]}
    assert all(e["guid"] in children and e["guid"]!=beam for e in m["included"])
    assert m["coverage"]["included_elements"]+m["coverage"]["unselected_elements"]==m["model_scope"]["model_elements"]
    doc=ezdxf.read(io.StringIO(d.decode()))
    assert {l.get_xdata("ARQUITECT")[1].value for l in doc.modelspace().query("LINE")}=={e["guid"] for e in m["included"]}
    assert any("NO ROOM COVERAGE" in x.dxf.text for x in doc.layouts.get("LAMINA").query("TEXT"))
    with fitz.open(stream=p,filetype="pdf") as pdf:
        assert "PARTIAL SPACES STEP" in pdf[0].get_text() and "NO ROOM COVERAGE" in pdf[0].get_text()
    for key in ("whole_space_coverage_verified","geometry_clipped_to_space_boundary","surrounding_context_scope_included"):
        assert m["partial_scope"][key] is False


@pytest.mark.parametrize("mutation",["stale","absent","cross_level","ambiguous","duplicate","direct","unconfirmed"])
def test_invalid_scope_abstains(mutation):
    raw,_,g,beam,_=specimens()
    names={"Immediate"}
    if mutation=="cross_level":names.add("Other floor")
    if mutation=="ambiguous":names.add("Ambiguous")
    c=config(raw,g,names)
    if mutation=="stale":c["worklist_sha256"]="0"*64
    if mutation=="absent":c["spaces"][0]["step_id"]=123456789
    if mutation=="duplicate":c["spaces"].append(c["spaces"][0])
    if mutation=="direct":c["spaces"]=[{"step_id":g["storey_step_id"],"guid":g["storey_guid"]}]
    if mutation=="unconfirmed":c["confirm_partial_space_scope"]=False
    with pytest.raises(ValueError):draft.run("A.ifc",raw,sha(raw),c)


def test_unresolved_target_containment_blocks_whole_selection():
    raw,_,g,beam,_=specimens()
    m=ifcopenshell.file.from_string(raw.decode())
    first=next(s for s in m.by_type("IfcSpace") if s.Name=="Immediate")
    element=m.by_guid(beam)
    m.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),
                    RelatingStructure=first,RelatedElements=[element])
    raw=m.to_string().encode();c=config(raw,g,{"Immediate"})
    with pytest.raises(ValueError,match="Unresolved element containment"):
        draft.run("A.ifc",raw,sha(raw),c)


def test_stale_exact_source_rejected_even_if_selection_same():
    raw,_,g,_,_=specimens();c=config(raw,g,{"Immediate"})
    # Header change alone changes exact SHA/worklist.
    changed=raw.replace(b"ISO-10303-21;",b"ISO-10303-21;\n",1)
    with pytest.raises(ValueError,match="worklist changed"):
        draft.run("A.ifc",changed,sha(changed),c)


def test_partial_never_accepted_as_full_package_and_empty_band_abstains():
    from app.core.large_specialty_compare import inspect as inspect_full
    raw,_,g,_,_=specimens();c=config(raw,g,{"Immediate"})
    blob=draft.run("A.ifc",raw,sha(raw),c)
    with pytest.raises(ValueError):
        inspect_full(blob)
    outside={**g,"section_z":101,"band_bottom":100,"band_top":102}
    with pytest.raises(ValueError):
        draft.run("A.ifc",raw,sha(raw),{**c,"geometry_config":outside})


def test_rehashed_partial_manifest_cannot_contradict_actual_dxf_scope():
    from collections import Counter
    from app.core.large_specialty_compare import inspect as inspect_full,EXPANDED
    from app.core.large_specialty_receipt import portable_receipt
    from test_large_specialty_compare import read as members,seal
    raw,_,g,_,_=specimens();c=config(raw,g,{"Immediate"})
    blob=draft.run("A.ifc",raw,sha(raw),c)
    def relabel(m):
        m["schema"]=EXPANDED;m.pop("partial_scope")
        m["model_scope"].pop("missing_containment_target")
        m["storey"]["explicit_unique_direct_elements"]=0
        m["storey"]["explicit_unique_space_descendant_elements"]=m["coverage"]["space_descendant_selected_elements"]
        m["storey"]["space_descendant_classes"]=dict(Counter(x["type"] for x in m["included"]+m["selected_omitted"]))
        m["limitations"][0]="Full declared scope"
    with pytest.raises(ValueError,match="Partial-space inventory"):inspect_full(seal(members(blob),relabel))
    def hide_inventory(m):
        relabel(m)
        for row in m["unselected"]:
            if row["reason"]=="not_explicitly_selected_space":row["reason"]="different_explicit_spatial_target"
    forged=seal(members(blob),hide_inventory)
    with pytest.raises(ValueError,match="Partial-space DXF"):inspect_full(forged)
    with pytest.raises(ValueError,match="Partial-space DXF"):portable_receipt(forged)


def test_partial_keeps_exact_malformed_unselected_membership_counts():
    raw,_,g,beam,_=specimens();model=ifcopenshell.file.from_string(raw.decode())
    # A malformed competing null target OUTSIDE selected scope must remain
    # unresolved, not poison the valid selected room or disappear from counts.
    element=model.by_guid(beam)
    rel=model.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),
        RelatingStructure=model.by_id(g["storey_step_id"]),RelatedElements=[element])
    text=model.to_string();line=next(s for s in text.splitlines() if s.startswith(f"#{rel.id()}="))
    raw=text.replace(line,line.rsplit(",",1)[0]+",$);").encode()
    c=config(raw,g,{"Immediate"});result,_,_=inspect(draft.run("A.ifc",raw,sha(raw),c))
    expected=worklist.read("A.ifc",raw,sha(raw))
    assert result["model_scope"]==expected["model_scope"]
    assert result["model_scope"]["ambiguous_containment"]==1
    assert next(x["reason"] for x in result["unselected"] if x["step_id"]==element.id())=="ambiguous_direct_containment"


def test_cli_rejects_untrusted_nonregular_inputs_and_private_exclusive_output(tmp_path):
    import os,stat,subprocess,sys
    from pathlib import Path
    raw,_,g,_,_=specimens();c=config(raw,g,{"Immediate"})
    root=Path(__file__).resolve().parents[2]
    source=tmp_path/"A.ifc";source.write_bytes(raw)
    request=tmp_path/"request.json";request.write_text(json.dumps(c))
    output=tmp_path/"partial.zip"
    fifo=tmp_path/"fifo";os.mkfifo(fifo)
    link=tmp_path/"linked.ifc";link.symlink_to(source)
    def run(src,req,dst):
        return subprocess.run([sys.executable,str(root/"scripts/selected_space_draft.py"),str(src),
            "--source-sha256",sha(raw),"--request",str(req),"--output",str(dst)],timeout=15,capture_output=True,umask=0)
    assert run(source,fifo,output).returncode!=0 and not output.exists()
    assert run(fifo,request,output).returncode!=0 and not output.exists()
    assert run(link,request,output).returncode!=0 and not output.exists()
    assert run(source,request,output).returncode==0
    original=output.read_bytes();assert stat.S_IMODE(output.stat().st_mode)==0o600
    assert run(source,request,output).returncode!=0 and output.read_bytes()==original
    dangling=tmp_path/"dangling.zip";target=tmp_path/"unexpected.zip";dangling.symlink_to(target)
    assert run(source,request,dangling).returncode!=0 and not target.exists()


def test_max_selected_scope_and_filename_binding():
    raw,_,g,_,_=specimens();c=config(raw,g,{"Immediate"})
    with pytest.raises(ValueError,match="worklist changed"):draft.run("Renamed.ifc",raw,sha(raw),c)
    with pytest.raises(ValueError,match="source and SHA"):draft.run("A.ifc",raw,"f"*64,c)
    with pytest.raises(ValueError,match="1–4"):draft.validate({**c,"spaces":c["spaces"]*5})


def test_four_exact_spaces_emitted_and_one_empty_geometry_refuses_all():
    raw,_,g,beam,_=specimens();model=ifcopenshell.file.from_string(raw.decode())
    source=model.by_guid(beam);floor=model.by_id(g["storey_step_id"])
    added=[]
    for name in ("Third","Fourth"):
        room=model.create_entity("IfcSpace",GlobalId=ifcopenshell.guid.new(),Name=name,CompositionType="ELEMENT")
        model.create_entity("IfcRelAggregates",GlobalId=ifcopenshell.guid.new(),RelatingObject=floor,RelatedObjects=[room])
        member=model.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),ObjectPlacement=source.ObjectPlacement,Representation=source.Representation)
        model.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),RelatingStructure=room,RelatedElements=[member])
        added.append(member)
    names={"Immediate","Nested","Third","Fourth"};raw=model.to_string().encode();c=config(raw,g,names)
    m,d,p=inspect(draft.run("A.ifc",raw,sha(raw),c))
    ids=sorted(r["step_id"] for r in c["spaces"]);title="PARTIAL SPACES STEP "+",".join(map(str,ids))
    assert len(ids)==m["coverage"]["included_elements"]==4
    doc=ezdxf.read(io.StringIO(d.decode()))
    assert any(title in t.dxf.text for t in doc.layouts.get("LAMINA").query("TEXT"))
    with fitz.open(stream=p,filetype="pdf") as pdf:assert title in pdf[0].get_text()
    added[-1].Representation=None
    changed=model.to_string().encode();c=config(changed,g,names)
    with pytest.raises(ValueError,match="At least one explicitly selected space"):draft.run("A.ifc",changed,sha(changed),c)


@pytest.mark.parametrize("bad",[b"Z",b"ZPK\x03\x04",b"Z"+b"x"*100,b""])
def test_invalid_worker_success_framing_is_not_a_package(monkeypatch,bad):
    raw,_,g,_,_=specimens();c=config(raw,g,{"Immediate"})
    monkeypatch.setattr(draft,"_capture_worker",lambda *_a,**_k:bad)
    with pytest.raises(ValueError,match="Bounded selected-space draft unavailable"):
        draft.run("A.ifc",raw,sha(raw),c)
