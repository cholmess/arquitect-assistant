import copy,io,json,re,zipfile
import ifcopenshell,ifcopenshell.guid
import ezdxf
import pytest
from app.core import large_specialty as draft, large_specialty_compare as compare
from test_large_specialty import fixture
from test_large_specialty_spaces import specimens

def emit(raw,cfg,name="model.ifc"):return draft.run(name,raw,compare.sha(raw),cfg)
def read(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:return {n:z.read(n) for n in z.namelist()}
def seal(parts,mutate=None):
    m=json.loads(parts["manifest.json"])
    if mutate:mutate(m)
    m["artifacts"]={k:compare.sha(parts[k]) for k in ("specialty.pdf","specialty.dxf")}
    m.pop("manifest_sha256");m["manifest_sha256"]=compare.digest(m)
    parts["manifest.json"]=compare.canonical(m)
    bio=io.BytesIO()
    with zipfile.ZipFile(bio,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for n,v in parts.items():z.writestr(n,v)
    return bio.getvalue()

@pytest.fixture(scope="module")
def pair():
    raw,cfg,g=fixture()
    model=ifcopenshell.file.from_string(raw.decode())
    beam=model.by_guid(g);storey=model.by_guid(cfg["storey_guid"])
    rel=next(r for r in model.by_type("IfcRelContainedInSpatialStructure") if r.RelatingStructure==storey)
    stable=model.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),ObjectPlacement=beam.ObjectPlacement,Representation=beam.Representation)
    gone=model.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),ObjectPlacement=beam.ObjectPlacement,Representation=beam.Representation)
    rel.RelatedElements=[beam,stable,gone]
    # Stable & disappearing entities have shared original representation;
    # clone beam's complete representation before changing explicit geometry.
    a=model.to_string().encode();bmodel=ifcopenshell.file.from_string(a.decode())
    beam2=bmodel.by_guid(g);rep=beam2.Representation
    from ifcopenshell.util.element import copy_deep
    beam2.Representation=copy_deep(bmodel,rep)
    extruded=beam2.Representation.Representations[0].Items[0]
    points=extruded.SweptArea.OuterCurve.Points;points.CoordList=tuple((p[0]*.8,*p[1:]) for p in points.CoordList)
    old=bmodel.by_guid(gone.GlobalId);old.GlobalId=ifcopenshell.guid.new()
    current_only=old.GlobalId
    b=bmodel.to_string()
    # Whole STEP identity renumbering, preserving every reference (synthetic
    # source has no # within quoted strings). Storey/GUID remains identical.
    b=re.sub(r"#([0-9]+)",lambda m:"#"+str(int(m[1])+1000),b).encode()
    cfg2={**cfg,"storey_step_id":cfg["storey_step_id"]+1000}
    return emit(a,cfg),emit(b,cfg2),g,stable.GlobalId,gone.GlobalId,current_only

def run(a,b):return compare.compare(a,b,confirm_common_project_coordinates=True)

def test_actual_two_versions_exact_paths_only_observed_step_renumbered(pair):
    a,b,changed,stable,old,new=pair
    r=run(a,b);rows={x["guid"]:x for x in r["guid_rows"]}
    assert rows[changed]["status"]=="emitted_paths_differ"
    assert rows[stable]["status"]=="emitted_paths_exact_match"
    assert rows[stable]["current"]["step_id"]==rows[stable]["previous"]["step_id"]+1000
    assert rows[old]["status"]=="only_observed_previous" and rows[new]["status"]=="only_observed_current"
    assert r["counts"]["unresolved_not_emitted_both"]==2
    assert not r["same_declared_source_reference"] and not r["previous_artifacts_identical_to_current_and_same_source"]
    assert not any(r["artifact_byte_hash_matches"].values())
    assert r["original_ifc_bytes_reread"] is False and r["professional_approval"] is False
    assert r["comparison_sha256"]==compare.digest({k:v for k,v in r.items() if k!="comparison_sha256"})
    assert run(a,b)==r

def test_raw_identical_only_same_manifest_same_source(pair):
    a,b,*_=pair
    r=run(a,a);assert r["previous_artifacts_identical_to_current_and_same_source"]
    assert r["artifact_byte_hash_matches"]=={"specialty.dxf":True,"specialty.pdf":True}
    assert not r["previous_output_automatically_carried_forward"]
    # Rehashed different manifest, identical source & artifact members cannot
    # be treated as byte-preserved prior manifest, even with paths identical.
    b=seal(read(a),lambda m:m["limitations"].append("Extra declared note"))
    assert not run(a,b)["previous_artifacts_identical_to_current_and_same_source"]

def test_no_shared_frame_no_comparison(pair):
    with pytest.raises(ValueError,match="coordinates"):compare.compare(pair[0],pair[1])

@pytest.mark.parametrize("field,value",[("scale",75),("band_top",1.1),("paper","A2"),("discipline","sanitario"),("level","Other"),("mode","section")])
def test_scope_drift_refused(pair,field,value):
    p=read(pair[0]);bad=seal(p,lambda m:m["config"].update({field:value}))
    with pytest.raises(ValueError):run(pair[0],bad)

def test_exact_direct_and_expanded_never_paired():
    raw,cfg,cfg2,*_=specimens()
    a,b=emit(raw,cfg),emit(raw,cfg2)
    with pytest.raises(ValueError,match="Unequal"):run(a,b)
    report=run(b,b)
    assert report["counts"]["emitted_paths_exact_match"]==3
    assert report["counts"]["unresolved_not_emitted_both"]>=1

@pytest.mark.parametrize("mutate",[
 lambda m:m.update(segment_content_sha256="0"*64),
 lambda m:m.update(professional_approval=True),
 lambda m:m.update(whole_level_coverage_verified=True),
 lambda m:m["coverage"].update(segments=43),
 lambda m:m["included"][0].update(step_id=m["included"][1]["step_id"]),
 lambda m:m["included"][0].update(guid=m["included"][1]["guid"]),
 lambda m:m["included"][0].update(segments=1),
 lambda m:m.update(extent_m=[0,0,1,1]),
 lambda m:m["pdf_emission"].update(pixel_visibility_verified=True),
])
def test_resealed_internal_contradiction(pair,mutate):
    with pytest.raises(ValueError):run(pair[0],seal(read(pair[0]),mutate))

def test_resealed_native_line_edit_without_segment_digest(pair):
    parts=read(pair[0]);doc=ezdxf.read(io.StringIO(parts["specialty.dxf"].decode()))
    line=next(iter(doc.modelspace()));line.dxf.start=(.123,.456,0)
    out=io.StringIO();doc.write(out);parts["specialty.dxf"]=out.getvalue().encode()
    with pytest.raises(ValueError,match="segment digest"):run(pair[0],seal(parts))

def test_wrong_zip_member_hash_duplicate_trailing_and_bounded(pair):
    a=pair[0];parts=read(a);parts["specialty.pdf"]+=b"tampered"
    z=io.BytesIO()
    with zipfile.ZipFile(z,"w") as f:
        for n,v in parts.items():f.writestr(n,v)
    with pytest.raises(ValueError,match="Member digest mismatch"):run(a,z.getvalue())
    with pytest.raises(ValueError,match="ZIP envelope"):run(a,a+b"tail")
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as f:
        for n,v in parts.items():f.writestr(n,v)
        f.writestr("specialty.dxf",b"other")
    with pytest.raises(ValueError,match="directory"):run(a,b.getvalue())

def test_new_source_identical_emitted_paths_is_not_new_sheet_preservation():
    raw,cfg,g=fixture()
    a=emit(raw,cfg);b=emit(raw+b"\n ",cfg)
    r=run(a,b)
    assert r["counts"]["emitted_paths_exact_match"]==1 and r["counts"]["unresolved_not_emitted_both"]==2
    assert r["references"]["previous"]["segment_content_sha256"]==r["references"]["current"]["segment_content_sha256"]
    assert not r["same_declared_source_reference"] and not r["previous_artifacts_identical_to_current_and_same_source"]
    assert not any(r["artifact_byte_hash_matches"].values())

def test_exact_conversion_declared_unit_chain_and_rejection():
    from test_ifc_conversion_length_units import conversion,install_project
    raw,cfg,g=fixture()
    model=ifcopenshell.file.from_string(raw.decode());orig=model.by_type("IfcProject")[0].UnitsInContext.Units[0]
    install_project(model,conversion(model,orig,value=1.0))
    actual=emit(model.to_string().encode(),cfg)
    assert run(actual,actual)["counts"]["emitted_paths_exact_match"]==1
    with pytest.raises(ValueError,match="Unequal"):run(emit(raw,cfg),actual)
    bad=seal(read(actual),lambda m:m["unit_evidence"]["conversion_chain"][0].update(factor_raw_numeric_repr="2.0"))
    with pytest.raises(ValueError,match="conversion factor"):run(actual,bad)

def test_ambiguous_omitted_guid_never_matched_or_called_removed(pair):
    a,b,*_=pair
    def mutate(m):
        first,second=m["unselected"];second["guid"]=first["guid"]
    ambiguous=seal(read(a),mutate)
    r=run(ambiguous,b)
    assert r["counts"]["ambiguous_or_invalid_identity_records"]==1
    assert r["unresolved_identity_records"][0]["reason"]=="ambiguous_guid_inventory"

def test_cli_exclusive_output(pair,tmp_path):
    import os,subprocess,sys
    from pathlib import Path
    script=Path(__file__).resolve().parents[2]/"scripts"/"compare_large_specialty_drafts.py"
    a,b,tmp=tmp_path/"a.zip",tmp_path/"b.zip",tmp_path/"comparison.json"
    a.write_bytes(pair[0]);b.write_bytes(pair[1])
    args=[sys.executable,str(script),str(a),str(b),"--confirm-common-project-coordinates","--output",str(tmp)]
    result=subprocess.run(args,capture_output=True,timeout=30,env={**os.environ,"OPENBLAS_NUM_THREADS":"1"})
    assert result.returncode==0,result.stderr.decode()
    r=json.loads(tmp.read_bytes());assert r==run(pair[0],pair[1])
    old=tmp.read_bytes()
    assert subprocess.run(args,capture_output=True,timeout=30).returncode!=0 and tmp.read_bytes()==old
