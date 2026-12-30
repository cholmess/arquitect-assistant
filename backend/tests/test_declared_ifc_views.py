"""One original mixed IFC, explicit occurrence scopes; no CAD output."""
import copy,json,os,subprocess,sys
from pathlib import Path

import ifcopenshell,ifcopenshell.api,numpy as np,pytest

from app.core import declared_ifc_views as op
from test_plan_compiler import box_ifc


def fixture():
    model=ifcopenshell.file.from_string(box_ifc(length=5,width=.2,height=3).decode())
    project=model.by_type("IfcProject")[0]
    floors=[]
    for name,z in (("Ground",0.),("MEZZ",3.),("MEZZ",6.)):
        floor=ifcopenshell.api.run("root.create_entity",model,ifc_class="IfcBuildingStorey",name=name)
        ifcopenshell.api.run("aggregate.assign_object",model,products=[floor],relating_object=project)
        mat=np.eye(4);mat[2,3]=z
        ifcopenshell.api.run("geometry.edit_object_placement",model,product=floor,matrix=mat,is_si=True)
        floors.append(floor)
    wall=model.by_type("IfcWall")[0]
    ifcopenshell.api.run("spatial.assign_container",model,products=[wall],relating_structure=floors[0])
    ctx=model.by_type("IfcGeometricRepresentationSubContext")[0]
    def add(kind,origin,length,width,height,floor):
        e=ifcopenshell.api.run("root.create_entity",model,ifc_class=kind,name=kind)
        rep=ifcopenshell.api.run("geometry.add_wall_representation",model,context=ctx,length=length,height=height,thickness=width)
        ifcopenshell.api.run("geometry.assign_representation",model,product=e,representation=rep)
        ifcopenshell.api.run("spatial.assign_container",model,products=[e],relating_structure=floor)
        mat=np.eye(4);mat[:3,3]=origin
        ifcopenshell.api.run("geometry.edit_object_placement",model,product=e,matrix=mat,is_si=True)
        return e
    gear=add("IfcSanitaryTerminal",(1.,1.,.1),.5,.4,.5,floors[0])
    high=add("IfcFurniture",(2.,1.,2.),.5,.5,.4,floors[0])
    upstairs=add("IfcFurniture",(3.,1.,3.1),.5,.5,.4,floors[1])
    def identity(e):return {"step_id":e.id(),"guid":e.GlobalId,"type":e.is_a()}
    return model.to_string().encode(),{"step_id":floors[0].id(),"guid":floors[0].GlobalId},identity(wall),identity(gear),identity(high),identity(upstairs)


@pytest.fixture(scope="module")
def case():
    blob,ground,wall,gear,high,upstairs=fixture();name="mixed.ifc";inv=op.inventory(name,blob);i=json.loads(inv)
    c={"schema":op.DECLARATION,"source":i["source"],"inventory_sha256":i["inventory_sha256"],
       "frame_declaration":{"reference":"Explicit project frame, metres","confirm_project_si_coordinates_no_transform":True},
       "views":[{"view_id":"A01","declared_role":"architecture-cut","storey":ground,"mode":"section",
                 "plane_z":1.2,"band_bottom":0,"band_top":3,"selected_occurrences":[wall]},
                {"view_id":"E01","declared_role":"equipment-projection","storey":ground,"mode":"projection",
                 "plane_z":1.2,"band_bottom":0,"band_top":1.2,"selected_occurrences":[gear,high]}]}
    return name,blob,inv,c,wall,gear,high,upstairs


def test_single_source_two_declared_views_and_exact_known_endpoint_evidence(case,monkeypatch):
    name,blob,inv,c,wall,gear,high,upstairs=case
    original=op.compiler.geometry;calls=[]
    def observed(data,cfg):calls.append((data,cfg));return original(data,cfg)
    monkeypatch.setattr(op.compiler,"geometry",observed)
    monkeypatch.setattr(op.compiler,"compile_plans",lambda *_a,**_k:pytest.fail("Scope evidence invoked drawing compiler"))
    result=json.loads(op.prove(name,blob,inv,op.work.canonical(c)))
    assert len(calls)==1 and calls[0][0]==blob and len(calls[0][1]["views"])==2
    assert result["source"]=={"name":name,**op.work.ident(blob)} and result["source_identities_rechecked"]
    assert result["worker_scope"]["whole_source_nonopening_elements"]==4 and not result["worker_scope"]["selected_only_native_extraction"]
    a,e=result["views"];assert a["counts"]["selected_occurrences"]==1 and a["counts"]["emitted_occurrences"]==1 and a["counts"]["excluded_nonopening_occurrences"]==3
    assert a["selected"][0]["step_id"]==wall["step_id"] and a["selected"][0]["type"]=="IfcWall"
    assert e["counts"]["selected_occurrences"]==2 and e["counts"]["emitted_occurrences"]==1 and e["counts"]["omitted_occurrences"]==1
    assert e["counts"]["excluded_nonopening_occurrences"]==2
    low,upper=e["selected"];assert low["step_id"]==gear["step_id"] and low["type"]=="IfcSanitaryTerminal"
    assert upper["step_id"]==high["step_id"] and upper["reason"]=="outside_or_no_section"
    # Independently known SI rectangle of the below-plane equipment.
    points=[(1.,1.),(1.,1.4),(1.5,1.4),(1.5,1.)]
    expected=sorted(tuple(sorted((x,y))) for x,y in zip(points,points[1:]+points[:1]))
    assert low["segment_count"]==4 and low["endpoint_multiset_sha256"]==op.hash_rows(expected)
    assert not any(result[k] for k in ("selection_inferred","drawing_written","professional_approval","alignment_verified"))
    assert result["proof_sha256"]==op.proposal_id({k:v for k,v in result.items() if k!="proof_sha256"})
    assert len([s for s in json.loads(inv)["storeys"] if s["name"]=="MEZZ"])==2


@pytest.mark.parametrize("change",["wrong_guid","wrong_class","other_storey","duplicate","reference","band","frame","name_only","empty"])
def test_explicit_bad_scope_cannot_reach_geometry(case,monkeypatch,change):
    name,blob,inv,c,wall,gear,high,upstairs=case;c=copy.deepcopy(c)
    v=c["views"][1];row=v["selected_occurrences"][0]
    if change=="wrong_guid":row["guid"]=wall["guid"]
    elif change=="wrong_class":row["type"]="IfcFurniture"
    elif change=="other_storey":v["selected_occurrences"]=[upstairs]
    elif change=="duplicate":v["selected_occurrences"].append(row)
    elif change=="reference":v["plane_z"]=1.1
    elif change=="band":v["band_bottom"]=-100
    elif change=="frame":c["frame_declaration"]["confirm_project_si_coordinates_no_transform"]=False
    elif change=="name_only":v["storey"]={"name":"MEZZ"}
    else:v["selected_occurrences"]=[]
    monkeypatch.setattr(op.compiler,"geometry",lambda *_a,**_k:pytest.fail("Invalid explicit scope entered geometry worker"))
    with pytest.raises(ValueError):op.prove(name,blob,inv,op.work.canonical(c))


def test_stale_and_forged_inventory_rejected_even_when_rehashed(case,monkeypatch):
    name,blob,inv,c,wall,gear,high,upstairs=case
    monkeypatch.setattr(op.compiler,"geometry",lambda *_a,**_k:pytest.fail("Invalid source inventory reached geometry"))
    with pytest.raises(ValueError):op.prove(name,blob+b"\n",inv,op.work.canonical(c))
    r=json.loads(inv);r["nonopening_elements"][0]["storey"]={"step_id":999,"guid":wall["guid"]}
    r["inventory_sha256"]=op.proposal_id({k:v for k,v in r.items() if k!="inventory_sha256"})
    c={**c,"inventory_sha256":r["inventory_sha256"]}
    with pytest.raises(ValueError,match="fabricated"):op.prove(name,blob,op.work.canonical(r),op.work.canonical(c))


@pytest.mark.parametrize("change",["missing","duplicate","wrong_class","wrong_guid","wrong_count","wrong_segments"])
def test_worker_population_or_provenance_contradiction_refused(case,monkeypatch,change):
    name,blob,inv,c,*_=case
    original=op.compiler.geometry
    def corrupted(data,cfg):
        r=original(data,cfg);binding=r["views"][0];v=binding["result"]
        if change=="missing":v["omitted"].pop()
        elif change=="duplicate":v["omitted"].append(copy.deepcopy(v["omitted"][0]))
        elif change=="wrong_class":v["elements"][0]["type"]="IfcFurniture"
        elif change=="wrong_guid":v["elements"][0]["guid"]=c["views"][1]["selected_occurrences"][0]["guid"]
        elif change=="wrong_count":v["input_elements"]+=1
        else:v["segments"]+=1
        binding["result_sha256"]=op.proposal_id(v)
        binding["binding_sha256"]=op.proposal_id({"source_sha256":r["source_sha256"],**{k:binding[k] for k in ("index","request","result_sha256")}})
        return r
    monkeypatch.setattr(op.compiler,"geometry",corrupted)
    with pytest.raises(ValueError):op.prove(name,blob,inv,op.work.canonical(c))


def test_cli_private_evidence_outputs_no_source_mutation(case,tmp_path):
    name,blob,inv,c,*_=case
    script=Path(__file__).resolve().parents[2]/"scripts"/"declared_ifc_views.py"
    source=tmp_path/name;source.write_bytes(blob);inventory=tmp_path/"inventory.json";declaration=tmp_path/"declaration.json";proof=tmp_path/"proof.json"
    declaration.write_bytes(op.work.canonical(c))
    def run(*args):return subprocess.run([sys.executable,str(script),*map(str,args)],capture_output=True,timeout=45)
    p=run("inventory",source,"--output",inventory);assert p.returncode==0,p.stderr
    assert inventory.read_bytes()==inv
    p=run("prove",source,"--inventory",inventory,"--declaration",declaration,"--output",proof)
    assert p.returncode==0,p.stderr
    assert json.loads(proof.read_bytes())["source"]=={"name":name,**op.work.ident(blob)}
    assert source.read_bytes()==blob and all(x.stat().st_mode&0o777==0o600 for x in (inventory,proof))
    assert run("inventory",source,"--output",inventory).returncode!=0
    alias=tmp_path/"alias.ifc";os.link(source,alias)
    assert run("inventory",source,"--output",tmp_path/"bad.json").returncode!=0
    assert not (tmp_path/"bad.json").exists() and not list(tmp_path.glob(".drawing-order-*"))


def test_all_selected_above_projection_plane_reports_empty_not_success(case):
    name,blob,inv,c,wall,gear,high,upstairs=case;c=copy.deepcopy(c)
    c["views"]=[{**c["views"][1],"selected_occurrences":[high]}]
    r=json.loads(op.prove(name,blob,inv,op.work.canonical(c)))
    v=r["views"][0]
    assert v["status"]=="no_selected_geometry_emitted" and v["counts"]["selected_segments"]==0
    assert v["counts"]["omitted_occurrences"]==1 and v["selected"][0]["reason"]=="outside_or_no_section"
    assert r["drawing_written"] is False

@pytest.mark.parametrize("change",["swap","retag","wrong_source","extra","extra_view","wrong_request","wrong_index","stale_digest","projection_coplanar","projection_reason","zero_triangles"])
def test_bound_worker_view_scope_and_canonical_result_refused(case,monkeypatch,change):
    name,blob,inv,c,*_=case
    original=op.compiler.geometry
    def corrupted(data,cfg):
        r=original(data,cfg)
        if change=="swap":r["views"].reverse()
        elif change=="retag":
            r["views"].reverse()
            for index,x in enumerate(r["views"]):x.update(index=index,request=cfg["views"][index])
        elif change=="wrong_source":r["source_sha256"]="f"*64
        elif change=="extra":r["professional_approval"]=True
        elif change=="extra_view":r["views"].append(copy.deepcopy(r["views"][1]))
        elif change=="wrong_request":r["views"][1]["request"]["z"]=999
        elif change=="wrong_index":r["views"][1]["index"]=0
        elif change=="stale_digest":r["views"][1]["result"]["elements"][0]["segments"][0][0][0]+=0.1
        else:
            v=r["views"][1]["result"]
            if change=="projection_coplanar":v["elements"][0]["coplanar_faces_skipped"]=1
            elif change=="projection_reason":v["omitted"][0]["reason"]="coplanar_or_outside_cut"
            else:
                # Rehash both view results to preserve the equal triangle
                # total while contradicting actual emitted line population.
                for x in r["views"]:
                    x["result"]["triangles"]=0;x["result_sha256"]=op.proposal_id(x["result"])
            r["views"][1]["result_sha256"]=op.proposal_id(v)
            for x in r["views"]:x["binding_sha256"]=op.proposal_id({"source_sha256":r["source_sha256"],**{k:x[k] for k in ("index","request","result_sha256")}})
        return r
    monkeypatch.setattr(op.compiler,"geometry",corrupted)
    with pytest.raises(ValueError):op.prove(name,blob,inv,op.work.canonical(c))


def test_ordinary_geometry_transport_remains_existing_shape(case):
    _,blob,_,c,*_=case
    v=c["views"][0];view={"mode":v["mode"],"z":v["plane_z"],"bottom":v["band_bottom"],"top":v["band_top"]}
    old=op.compiler.geometry(blob,{"views":[view],"include_rooms":False})
    bound=op.compiler.geometry(blob,{"views":[view],"include_rooms":False,"bound_view_evidence":True})
    assert set(old)=={"views"} and old["views"]==[bound["views"][0]["result"]]
    assert bound["source_sha256"]==op.work.ident(blob)["sha256"] and bound["views"][0]["request"]==view


def test_source_parent_replacement_and_sparse_or_pipe_refused(tmp_path,monkeypatch):
    import importlib.util
    scripts=Path(__file__).resolve().parents[2]/"scripts";sys.path.insert(0,str(scripts))
    spec=importlib.util.spec_from_file_location("declared_views_cli_qa",scripts/"declared_ifc_views.py");cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    parent=tmp_path/"sources";parent.mkdir();path=parent/"model.ifc";path.write_bytes(b"test exact bytes")
    original=cli.captured
    def retarget(*args):
        result=original(*args)
        parent.rename(tmp_path/"old");parent.mkdir();path.write_bytes(b"replacement")
        return result
    monkeypatch.setattr(cli,"captured",retarget)
    with pytest.raises(ValueError,match="directory changed"):cli.read(path,1024,op.require)
    monkeypatch.setattr(cli,"captured",original)
    path.unlink();os.mkfifo(path)
    with pytest.raises(ValueError):cli.read(path,1024,op.require)
    path.unlink()
    with path.open("wb") as f:f.truncate(1025)
    with pytest.raises(ValueError):cli.read(path,1024,op.require)
    path.unlink();path.symlink_to(tmp_path/"old"/"model.ifc")
    with pytest.raises(OSError):cli.read(path,1024,op.require)
    assert (tmp_path/"old"/"model.ifc").read_bytes()==b"test exact bytes"


def test_actual_duplicate_occurrence_guid_does_not_enter_selected_direct_scope(case,monkeypatch):
    name,blob,_,c,wall,gear,*_=case
    model=ifcopenshell.file.from_string(blob.decode())
    model.by_id(gear["step_id"]).GlobalId=wall["guid"]
    changed=model.to_string().encode()
    inv=op.inventory(name,changed);r=json.loads(inv)
    for step in (wall["step_id"],gear["step_id"]):
        evidence=next(x for x in r["nonopening_elements"] if x["step_id"]==step)
        assert evidence["identity_unique"] is False and evidence["membership"]=="unresolved"
    c=copy.deepcopy(c);c["source"]=r["source"];c["inventory_sha256"]=r["inventory_sha256"]
    monkeypatch.setattr(op.compiler,"geometry",lambda *_a,**_k:pytest.fail("ambiguous occurrence reached worker"))
    with pytest.raises(ValueError,match="exact unique direct-storey"):op.prove(name,changed,inv,op.work.canonical(c))


def test_actual_duplicate_step_definition_rejected_before_inventory(case):
    name,blob,*_=case
    line=next(x for x in blob.splitlines() if x.startswith(b"#") and b"=" in x)
    duplicate=blob.replace(line,line+b"\n"+line,1)
    with pytest.raises(ValueError):op.inventory(name,duplicate)
