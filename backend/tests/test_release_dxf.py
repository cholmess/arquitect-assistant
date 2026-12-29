import copy
import io
import json
import zipfile

import ezdxf
import pytest
from fastapi.testclient import TestClient

from app.core import release_closure as closure, release_ledger as ledger, cad_revision
from tests.test_release_closure import inputs,confirm
from tests.test_release_ledger import fixture as ledger_fixture


def dxf_fixture(mutator=None,layout_name="Model",other=True):
    d=ezdxf.new("R2018")
    b=d.blocks.new("EQUIP")
    b.add_line((0,0),(4,0))
    b.add_attdef("ID",insert=(0,1))
    b.add_attdef("MAT",insert=(0,4))
    b.add_attdef("UNIT",insert=(0,7))
    p=d.modelspace() if layout_name=="Model" else d.layouts.new(layout_name)
    i=p.add_blockref("EQUIP",(10,10));i.add_auto_attribs({"ID":"P-01","MAT":"PVC","UNIT":"texto"})
    if other:
        other_layout=d.layouts.new("OTHER")
        other_layout.add_blockref("EQUIP",(50,50)).add_auto_attribs({"ID":"P-01","MAT":"PVC","UNIT":"texto"})
    if mutator:mutator(d,p,b,i)
    s=io.StringIO();d.write(s)
    return s.getvalue().encode("utf-8")


def mixed_inputs(mutator=None,layout_name="Model",other=True):
    files,c,m=inputs();files.append(("equipment.dxf",dxf_fixture(mutator,layout_name,other)))
    c["changes"][0]["required_roles"].append("native_dxf")
    m["equipment.dxf"]={"role":"native_dxf","layout":layout_name,"block":"EQUIP","id_tag":"ID","aliases":{},
                         "fields":{"material":{"attribute_tag":"MAT","unit_tag":"UNIT"}}}
    return files,c,m


def unpack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:return {n:z.read(n) for n in z.namelist()}


def zip_bytes(parts):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    return out.getvalue()


def update_report_hash(r,key):
    r[key]=closure.digest({k:v for k,v in r.items() if k!=key})


def test_mixed_closure_exact_native_bytes_paper_layout_and_original():
    files,c,m=mixed_inputs(layout_name="EQUIP-SHEET")
    report=closure.preview(files,c,m)
    assert not report["blockers"] and len(report["proposals"])==3
    prop=next(p for p in report["proposals"] if p["role"]=="native_dxf")
    assert prop["layout"]=="EQUIP-SHEET" and prop["attribute_tag"]=="MAT" and prop["observed"]=="PVC"
    assert prop["matching_blocks_outside_layout"]==1
    result=unpack(closure.export(files,c,m,confirm(report)))
    source=dict(files)["equipment.dxf"];out=result["copies/equipment.dxf"]
    assert result["sources/equipment.dxf"]==source
    _,old,pairs=cad_revision.parse(source);doc,new,_=cad_revision.parse(out)
    idx=2*prop["group_index"]+1
    assert [i for i,(a,b) in enumerate(zip(old,new)) if a!=b]==[idx]
    assert new[idx].rstrip("\r\n")=='HDPE "A"'
    assert doc.entitydb.get(prop["attribute_handle"]).dxf.text=='HDPE "A"'
    assert doc.layouts.get("OTHER").query("INSERT")[0].get_attrib_text("MAT")=="PVC"
    receipt=json.loads(result["closure-evidence.json"])
    assert receipt["status"]=="verified_declared_mixed_closure"
    assert receipt["native_dxf_sources"]["equipment.dxf"]["sha256"]==closure.sha(source)
    assert not receipt["verification"]["blockers"] and not receipt["verification"]["proposals"]


@pytest.mark.parametrize("mutator",[
    lambda d,p,b,i:setattr(i.attribs[0].dxf,"flags",1),  # hidden ID
    lambda d,p,b,i:setattr(i.attribs[1].dxf,"flags",1),  # hidden value
    lambda d,p,b,i:setattr(i.attribs[2].dxf,"flags",1),  # hidden unit
    lambda d,p,b,i:setattr(i.dxf,"row_count",2),
    lambda d,p,b,i:setattr(i.dxf,"xscale",2),
    lambda d,p,b,i:setattr(i.attribs[1].dxf,"text","%<FIELD>%"),
    lambda d,p,b,i:setattr(i.attribs[1].dxf,"text","=SUM(1,2)"),
    lambda d,p,b,i:setattr(i.attribs[1].dxf,"halign",5),
    lambda d,p,b,i:setattr(d.layers.get("0").dxf,"plot",0),
    lambda d,p,b,i:d.layers.get("0").off(),
    lambda d,p,b,i:d.layers.get("0").freeze(),
    lambda d,p,b,i:i.new_extension_dict().add_xrecord("DEPENDENCY"),
    lambda d,p,b,i:setattr(b.block.dxf,"flags",4),
    lambda d,p,b,i:b.add_blockref(d.blocks.new("INNER").name,(0,0)),
    lambda d,p,b,i:p.add_blockref("EQUIP",(20,20)).add_auto_attribs({"ID":"P-01","MAT":"PVC","UNIT":"texto"}),
    lambda d,p,b,i:setattr(i.attribs[2].dxf,"text","kg"),
    lambda d,p,b,i:setattr(i.attribs[1].dxf,"text","ABS"),
])
def test_unsafe_target_blocks_entire_transaction(mutator):
    f,c,m=mixed_inputs(mutator)
    report=closure.preview(f,c,m)
    assert report["status"]=="blocked",report
    with pytest.raises(ValueError,match="bloqueada"):closure.export(f,c,m,confirm(report))


def test_exact_layout_identity_alias_unit_and_stale_source():
    f,c,m=mixed_inputs()
    m["equipment.dxf"]["layout"]="model" # exact spelling matters
    assert closure.preview(f,c,m)["blockers"]
    m["equipment.dxf"]["layout"]="Model"
    m["equipment.dxf"]["fields"]["material"]={"attribute_tag":"MAT","fixed_unit":"texto"}
    p=closure.preview(f,c,m);assert not p["blockers"]
    mutated=[*f[:-1],("equipment.dxf",dxf_fixture())]
    with pytest.raises(ValueError,match="Confirma"):closure.export(mutated,c,m,confirm(p))
    invalid=copy.deepcopy(m);invalid["equipment.dxf"]["fields"]["material"]={"attribute_tag":"ID","fixed_unit":"texto"}
    with pytest.raises(ValueError,match="independientes"):closure.preview(f,c,invalid)
    c["changes"][0]["new"]="%<FIELD>%"
    assert any(b["reason"]=="dxf_read_only_instruction" for b in closure.preview(f,c,m)["blockers"])


def test_ledger_rechecks_original_and_exact_after_not_drawing_approval():
    f,c,m=mixed_inputs();raw=closure.export(f,c,m,confirm(closure.preview(f,c,m)))
    _,gate,register,mapping=ledger_fixture()
    result=ledger.build(raw,gate,register,mapping)["manifest"]
    assert result["status"]=="human_drawing_review_required" and not result["professional_approval"]
    assert result["verification_boundaries"]["native_dxf_source_output_bytes_rechecked"] is True
    assert result["verification_boundaries"]["drawing_artifact_bytes_rechecked"] is False
    assert result["cases"][0]["native_dxf_attribute_status"]=="source_and_output_byte_diff_independently_rechecked"
    assert "ATTRIB MAT" in ledger.build(raw,gate,register,mapping)["checklist_csv"]
    parts=unpack(raw);del parts["sources/equipment.dxf"]
    with pytest.raises(ValueError,match="fuente original"):ledger.build(zip_bytes(parts),gate,register,mapping)


def test_ledger_rejects_other_geometry_edit_even_with_rehashed_receipt():
    f,c,m=mixed_inputs();raw=closure.export(f,c,m,confirm(closure.preview(f,c,m)))
    parts=unpack(raw);name="equipment.dxf";path="copies/"+name
    _,lines,pairs=cad_revision.parse(parts[path])
    start=next(i for i,p in enumerate(pairs) if p==(0,"LINE"))
    index=next(i for i in range(start+1,len(pairs)) if pairs[i][0]==10)
    line=lines[2*index+1];ending=line[len(line.rstrip("\r\n")):]
    lines[2*index+1]="99.0"+ending
    parts[path]="".join(lines).encode()
    receipt=json.loads(parts["closure-evidence.json"])
    output_files=[(n.split("/",1)[1],b) for n,b in parts.items() if n.startswith("copies/")]
    receipt["outputs"][name]={"sha256":closure.sha(parts[path]),"bytes":len(parts[path])}
    receipt["verification"]=closure.scan(output_files,c,m,require_distinct_sources=False)[0]
    assert not receipt["verification"]["blockers"]
    update_report_hash(receipt,"receipt_sha256")
    parts["closure-evidence.json"]=json.dumps(receipt).encode()
    _,gate,register,mapping=ledger_fixture()
    with pytest.raises(ValueError,match="fuera de ATTRIB"):ledger.build(zip_bytes(parts),gate,register,mapping)


def test_api_actual_worker_preview_export():
    from main import app
    files,c,m=mixed_inputs()
    multipart=[("files",(name,data,"application/octet-stream")) for name,data in files]
    client=TestClient(app)
    r=client.post("/api/v1/release-closure/preview",files=multipart,data={"contract":json.dumps(c),"mappings":json.dumps(m)})
    assert r.status_code==200,r.text
    result=client.post("/api/v1/release-closure/export",files=multipart,data={"contract":json.dumps(c),"mappings":json.dumps(m),"confirmation":json.dumps(confirm(r.json()))})
    assert result.status_code==200,result.text
    assert "sources/equipment.dxf" in unpack(result.content)


def test_real_office_plus_dxf_demo_assets_complete_native_closure():
    from pathlib import Path
    demo=Path(__file__).resolve().parents[2]/"frontend"/"public"/"examples"/"release-office-demo"
    config=json.loads((demo/"configuration.json").read_text())
    c,m=config["contract"],config["mappings"]
    c["changes"][0]["required_roles"].append("native_dxf")
    m["demo-equipos.dxf"]={"role":"native_dxf","layout":"Model","block":"DEMO_EQUIPMENT","id_tag":"ID",
                          "aliases":{},"fields":{"modelo":{"attribute_tag":"MODEL","unit_tag":"UNIT"}}}
    files=[(name,(demo/name).read_bytes()) for name in m]
    p=closure.preview(files,c,m);assert not p["blockers"],p
    native=next(q for q in p["proposals"] if q["role"]=="native_dxf")
    assert native["observed"]=="MX-A"
    raw=closure.export(files,c,m,confirm(p))
    receipt,rescan=ledger.closure_contents(raw)
    assert receipt["status"]=="verified_declared_mixed_closure"
    assert all(r["status"]=="already_current" for r in rescan["coverage"])


@pytest.mark.parametrize("case",[
    "transparent_layer","multiline_attr_flag","multiline_definition_flag","tiny_nonuniform",
    "field_in_target","field_in_layout","field_in_another_layout","unselected_duplicate_attr",
    "unselected_duplicate_definition","handle_pointer","nested_target","target_wipeout",
])
def test_additional_raw_dependency_and_visibility_abstentions(case):
    def mutate(d,p,b,i):
        if case=="transparent_layer":
            d.layers.get("0").transparency=1.0
        elif case=="multiline_attr_flag":
            i.attribs[1].dxf.attribute_type=2
        elif case=="multiline_definition_flag":
            b.query("ATTDEF")[1].dxf.attribute_type=4
        elif case=="tiny_nonuniform":
            i.dxf.xscale=1e-10;i.dxf.yscale=1e-9;i.dxf.zscale=1e-10
        elif case=="field_in_target":
            b.add_text("%<FIELD>%")
        elif case=="field_in_layout":
            p.add_text("%<\\AcObjProp Object(%<\\_ObjId 123>%).TextString>%")
        elif case=="field_in_another_layout":
            d.layouts.get("OTHER").add_mtext("%<FIELD>%")
        elif case=="unselected_duplicate_attr":
            i.add_attrib("EXTRA","x");i.add_attrib("EXTRA","y")
        elif case=="unselected_duplicate_definition":
            b.add_attdef("EXTRA");b.add_attdef("EXTRA")
        elif case=="handle_pointer":
            d.appids.new("PTR")
            p.add_line((0,0),(1,0)).set_xdata("PTR",[(1005,i.attribs[1].dxf.handle)])
        elif case=="nested_target":
            outer=d.blocks.new("OUTER")
            outer.add_blockref("EQUIP",(0,0)).add_auto_attribs({"ID":"P-01","MAT":"PVC","UNIT":"texto"})
            p.add_blockref("OUTER",(20,20))
        else:
            b.add_wipeout([(0,0),(5,0),(5,5),(0,5)])
    files,c,m=mixed_inputs(mutate)
    p=closure.preview(files,c,m)
    assert p["blockers"],case
    with pytest.raises(ValueError,match="bloqueada"):
        closure.export(files,c,m,confirm(p))


def test_raw_group1_duplicate_and_utf8_mixed_line_endings():
    files,c,m=mixed_inputs(layout_name="EQUIP-SHEET")
    name="equipment.dxf";original=dict(files)[name]
    _,lines,pairs=cad_revision.parse(original)
    p=next(q for q in closure.preview(files,c,m)["proposals"] if q["file"]==name)
    idx=p["group_index"]*2
    duplicate="".join(lines[:idx+2]+["  1\n","PVC\n"]+lines[idx+2:]).encode("utf-8")
    f=[(n,duplicate if n==name else b) for n,b in files]
    assert closure.preview(f,c,m)["blockers"]
    # User-provided non-ASCII literal; group code, EOL and all other bytes
    # unchanged even if legacy editor used mixed LF/CRLF.
    mixed=b"".join((line.rstrip("\r\n")+"\r\n" if i%2 else line).encode("utf-8") for i,line in enumerate(lines))
    c["changes"][0]["new"]="Válvula Ñ"
    f=[(n,mixed if n==name else b'Item,Material,Unit\nP-01,PVC,texto\n' if n=="spec.csv" else b) for n,b in files]
    r=closure.preview(f,c,m);assert not r["blockers"],r
    q=next(q for q in r["proposals"] if q["file"]==name)
    result=unpack(closure.export(f,c,m,confirm(r)))
    new=result["copies/"+name]
    before=mixed.splitlines(keepends=True);after=new.splitlines(keepends=True)
    assert [i for i,(a,b) in enumerate(zip(before,after)) if a!=b]==[q["group_index"]*2+1]
    assert after[q["group_index"]*2+1]=="Válvula Ñ\r\n".encode("utf-8")
    assert result["sources/"+name]==mixed


def _geometry_edit(blob,new_value="99.0"):
    _,lines,pairs=cad_revision.parse(blob)
    start=next(i for i,p in enumerate(pairs) if p==(0,"LINE"))
    index=next(i for i in range(start+1,len(pairs)) if pairs[i][0]==10)
    line=lines[2*index+1];ending=line[len(line.rstrip("\r\n")):]
    lines[2*index+1]=new_value+ending
    return "".join(lines).encode("utf-8")


def test_rehashed_source_only_geometry_edit_does_not_match_original_copy():
    files,c,m=mixed_inputs();raw=closure.export(files,c,m,confirm(closure.preview(files,c,m)))
    parts=unpack(raw);name="equipment.dxf";src="sources/"+name
    changed=_geometry_edit(parts[src])
    modified_files=[(n,changed if n==name else b) for n,b in files]
    # Recompute every correlated preview/confirmation/source hash via a
    # valid closure of the altered source, but retain the old output copy.
    altered=unpack(closure.export(modified_files,c,m,confirm(closure.preview(modified_files,c,m))))
    fake=json.loads(altered["closure-evidence.json"])
    original=json.loads(parts["closure-evidence.json"])
    fake["outputs"]=original["outputs"]
    fake["verification"]=original["verification"]
    update_report_hash(fake,"receipt_sha256")
    parts[src]=changed;parts["closure-evidence.json"]=json.dumps(fake).encode()
    _,gate,register,mapping=ledger_fixture()
    with pytest.raises(ValueError,match="fuera de ATTRIB"):
        ledger.build(zip_bytes(parts),gate,register,mapping)


def test_fully_reforged_source_and_copy_are_not_authenticity_positive_control():
    files,c,m=mixed_inputs()
    original=dict(files)["equipment.dxf"]
    changed=_geometry_edit(original)
    modified=[(n,changed if n=="equipment.dxf" else b) for n,b in files]
    # A valid self-hashed receipt for a *different provided source* can prove
    # its own literal diff, not authenticate that source as the real prior
    # issue. This must never grant technical approval or drawing currentness.
    forged=closure.export(modified,c,m,confirm(closure.preview(modified,c,m)))
    _,gate,register,mapping=ledger_fixture()
    result=ledger.build(forged,gate,register,mapping)["manifest"]
    assert result["verification_boundaries"]["native_dxf_source_output_bytes_rechecked"] is True
    assert result["verification_boundaries"]["receipt_authorship_authenticated"] is False
    assert result["verification_boundaries"]["drawing_artifact_bytes_rechecked"] is False
    assert result["professional_approval"] is False
    assert result["status"]=="human_drawing_review_required"


def test_windows_crlf_source_and_already_current_native_are_exact():
    files,c,m=mixed_inputs()
    new=c["changes"][0]["new"]
    source=dxf_fixture(lambda d,p,b,i:setattr(i.attribs[1].dxf,"text",new)).replace(b"\n",b"\r\n")
    files=[(n,source if n=="equipment.dxf" else b) for n,b in files]
    report=closure.preview(files,c,m);assert not report["blockers"],report
    native=next(q for q in report["coverage"] if q["file"]=="equipment.dxf")
    assert native["status"]=="already_current"
    assert not any(q["file"]=="equipment.dxf" for q in report["proposals"])
    raw=closure.export(files,c,m,confirm(report))
    parts=unpack(raw)
    assert parts["sources/equipment.dxf"]==parts["copies/equipment.dxf"]==source
    _,g,r,links=ledger_fixture()
    assert ledger.build(raw,g,r,links)["manifest"]["verification_boundaries"]["native_dxf_source_output_bytes_rechecked"]
    # Bare CR is not a supported DXF delimiter.
    with pytest.raises(ValueError):
        cad_revision.parse(source.replace(b"\r\n",b"\r"))


def test_native_original_and_output_unchanged_hash_semantics_after_rehash():
    files,c,m=mixed_inputs()
    raw=closure.export(files,c,m,confirm(closure.preview(files,c,m)))
    parts=unpack(raw)
    receipt=json.loads(parts["closure-evidence.json"])
    # A duplicate original entry can never be masked by adding a self-hash.
    parts["sources/extra.dxf"]=parts["sources/equipment.dxf"]
    _,g,r,links=ledger_fixture()
    with pytest.raises(ValueError):
        ledger.build(zip_bytes(parts),g,r,links)


def test_native_file_without_declared_native_role_is_not_claimed_as_case_coverage():
    f,c,m=mixed_inputs()
    c["changes"][0]["required_roles"].remove("native_dxf")
    report=closure.preview(f,c,m);assert not report["blockers"]
    assert not any(x["role"]=="native_dxf" for x in report["coverage"])
    raw=closure.export(f,c,m,confirm(report));_,g,r,links=ledger_fixture()
    result=ledger.build(raw,g,r,links)["manifest"]
    case=result["cases"][0]
    assert "native_dxf_attribute_status" not in case
    assert not any(row["role"]=="native_dxf" for row in case["roles"])
    assert result["professional_approval"] is False
