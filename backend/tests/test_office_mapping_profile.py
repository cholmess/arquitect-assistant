"""Synthetic repeated retail closures in CSV, native XLSX/DOCX/DXF."""
import copy,io,json,zipfile
import ezdxf,pytest
from docx import Document
from openpyxl import Workbook
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.office_mapping_profile import router
from app.core import office_mapping_profile as profile,release_closure as closure,release_ledger as ledger


def release(label,old_value,new_value,mutation=None):
    identity="P-"+label;alias_b="B-"+label;alias_s="S-"+label;alias_x="X-"+label
    book=Workbook();ws=book.active;ws.title="Equipos";ws.append(["ID","Modelo","Nota"]);ws.append([identity,old_value,"context"])
    word=Document();tab=word.add_table(rows=2,cols=3)
    for i,x in enumerate(["ID","Modelo","Unidad"]):tab.cell(0,i).text=x
    for i,x in enumerate([alias_s,old_value,"texto"]):tab.cell(1,i).text=x
    d=ezdxf.new("R2018");b=d.blocks.new("EQUIP");b.add_line((0,0),(4,0))
    for i,tag in enumerate(("ID","MODEL","UNIT")):b.add_attdef(tag,insert=(0,i+1))
    ins=d.modelspace().add_blockref("EQUIP",(10,10));ins.add_auto_attribs({"ID":alias_x,"MODEL":old_value,"UNIT":"texto"})
    csv=f"ID;Modelo;Unidad\n{alias_b};{old_value};texto\n".encode()
    if mutation:
        changed=mutation(book,ws,word,tab,d,b,ins,csv)
        if isinstance(changed,bytes):csv=changed
    xb=io.BytesIO();book.save(xb);db=io.BytesIO();word.save(db);dx=io.StringIO();d.write(dx)
    names={"schedule":label+"-schedule.xlsx","boq":label+"-boq.csv","spec_register":label+"-spec.docx","native_dxf":label+"-native.dxf"}
    files=[(names["schedule"],xb.getvalue()),(names["boq"],csv),(names["spec_register"],db.getvalue()),(names["native_dxf"],dx.getvalue().encode())]
    mappings={
      names["schedule"]:{"role":"schedule","worksheet":"Equipos","header_row":1,"id_column":"ID","fields":{"model":{"value_column":"Modelo","fixed_unit":"texto"}},"aliases":{}},
      names["boq"]:{"role":"boq","delimiter":";","id_column":"ID","fields":{"model":{"value_column":"Modelo","unit_column":"Unidad"}},"aliases":{identity:alias_b}},
      names["spec_register"]:{"role":"spec_register","table_index":1,"header_row":1,"id_column":"ID","fields":{"model":{"value_column":"Modelo","unit_column":"Unidad"}},"aliases":{identity:alias_s}},
      names["native_dxf"]:{"role":"native_dxf","layout":"Model","block":"EQUIP","id_tag":"ID","fields":{"model":{"attribute_tag":"MODEL","unit_tag":"UNIT"}},"aliases":{identity:alias_x}}
    }
    contract={"approved":True,"approved_by":"PRIVATE_APPROVER_"+label,"approval_ref":"PRIVATE_REF_"+label,
              "changes":[{"id":identity,"field":"model","old":old_value,"new":new_value,"unit":"texto","required_roles":list(names)}]}
    selection={r:{"file":n,"aliases":copy.deepcopy(mappings[n]["aliases"])} for r,n in names.items()}
    return files,contract,mappings,selection


def emitted(files,c,m):
    r=closure.preview(files,c,m);assert not r["blockers"],r["blockers"]
    return closure.export(files,c,m,{"preview_sha256":r["preview_sha256"],"approved_proposal_ids":[p["proposal_id"] for p in r["proposals"]]})


@pytest.fixture(scope="module")
def portable():
    old,c,m,_=release("OLD_TARGET","OLD_VALUE_SECRET","OLD_NEW_SECRET")
    blob=emitted(old,c,m)
    r=profile.candidate(blob)
    assert r["status"]=="profile_candidate_available",r
    return r["profile"],blob


def test_repeated_release_profile_private_values_absent_and_new_contract_required(portable):
    p,blob=portable
    raw=json.dumps(p).encode()
    for secret in (b"OLD_TARGET",b"OLD_VALUE_SECRET",b"OLD_NEW_SECRET",b"PRIVATE_APPROVER",b"PRIVATE_REF",b"approved_by",b"approval_ref",b"receipt_sha256"):
        assert secret not in raw
    assert set(p["roles"])==closure.ROLES
    assert all("aliases" not in v["mapping"] for v in p["roles"].values())
    new,c,m,s=release("NEW_TARGET","NEW_VALUE","NEW_APPROVED_VALUE")
    r=profile.apply(raw,new,s)
    assert r["status"]=="mapping_proposal_requires_new_approved_contract" and r["mappings"]==m
    assert r["new_contract_required"] and not r["approval_inherited"] and r["proposal_only"] and "contract" not in r
    assert r["effort_proxy"]=={"required_role_selections":4,"reused_field_bindings":4,"reused_locator_bindings":11,"new_alias_declarations":3}
    # Actual fresh approval is declared separately, never from the profile.
    out=emitted(new,c,r["mappings"]);receipt,verified=ledger.closure_contents(out)
    assert len(verified["coverage"])==4 and not verified["proposals"]
    assert profile.candidate(out)["profile"]==p


@pytest.mark.parametrize("mutation,role",[
    (lambda book,ws,word,tab,d,b,ins,csv:csv.replace(b"ID;Modelo;",b"ID;Modelo cambiado;"),"boq"),
    (lambda book,ws,word,tab,d,b,ins,csv:setattr(ws,"title","Otra hoja"),"schedule"),
    (lambda book,ws,word,tab,d,b,ins,csv:setattr(ws.row_dimensions[2],"hidden",True),"schedule"),
    (lambda book,ws,word,tab,d,b,ins,csv:ws.cell(2,2,"=SUM(1,2)"),"schedule"),
    (lambda book,ws,word,tab,d,b,ins,csv:tab.cell(1,1).paragraphs[0].add_run("extra"),"spec_register"),
    (lambda book,ws,word,tab,d,b,ins,csv:setattr(ins.attribs[1].dxf,"flags",1),"native_dxf"),
    (lambda book,ws,word,tab,d,b,ins,csv:b.add_attdef("EXTRA",insert=(0,5)),"native_dxf"),
    (lambda book,ws,word,tab,d,b,ins,csv:csv+csv.splitlines()[1]+b"\n","boq"),
])
def test_drift_hidden_unsupported_duplicate_blocks_whole_proposal(portable,mutation,role):
    p,_=portable;files,c,m,s=release("NEW","VALUE","NEW",mutation)
    r=profile.apply(json.dumps(p).encode(),files,s)
    assert r["status"]=="profile_reuse_blocked" and r["mappings"] is None
    assert role in {b["role"] for b in r["blockers"]}


def test_profile_hash_role_selection_alias_collision_and_no_implicit_reuse(portable):
    p,_=portable;files,c,m,s=release("NEW","VALUE","NEW")
    tampered=copy.deepcopy(p);tampered["roles"]["boq"]["mapping"]["delimiter"]=","
    with pytest.raises(ValueError,match="Perfil"):profile.apply(json.dumps(tampered).encode(),files,s)
    partial=copy.deepcopy(s);partial.pop("boq")
    with pytest.raises(ValueError,match="cada rol"):profile.apply(json.dumps(p).encode(),files,partial)
    wrong=copy.deepcopy(s);wrong["boq"]["aliases"]={"P-NEW":"UNKNOWN"}
    assert profile.apply(json.dumps(p).encode(),files,wrong)["mappings"] is None
    wrong=copy.deepcopy(s);wrong["boq"]["aliases"]={"P-NEW":"B-NEW","P-OTHER":"B-NEW"}
    assert profile.apply(json.dumps(p).encode(),files,wrong)["mappings"] is None
    wrong=copy.deepcopy(s);wrong["boq"]["aliases"]={"P-NEW":"B-NEW","B-NEW":"C-NEW"}
    assert profile.apply(json.dumps(p).encode(),files,wrong)["mappings"] is None


def test_actual_receipt_verification_and_worker_api(portable,monkeypatch):
    p,blob=portable;files,_,m,s=release("NEW","VALUE","NEW")
    # Web process must never re-read native files; same fixed worker/gate.
    def unexpected(*a,**k):raise AssertionError("native reread in web process")
    monkeypatch.setattr(ledger,"closure_contents",unexpected)
    from main import app
    client=TestClient(app)
    r=client.post("/api/v1/office-mapping-profile/candidate",files={"closure":("old.zip",blob)})
    assert r.status_code==200,r.text;assert r.json()["profile"]==p
    q=client.post("/api/v1/office-mapping-profile/apply",files=[("profile",("profile.json",json.dumps(p).encode()))]+[("files",(n,b)) for n,b in files],data={"selection":json.dumps(s)})
    assert q.status_code==200,q.text;assert q.json()["mappings"]==m
    with zipfile.ZipFile(io.BytesIO(blob)) as z:parts={n:z.read(n) for n in z.namelist()}
    filename=next(n for n in parts if n.endswith("-boq.csv"));parts[filename]=parts[filename].replace(b"OLD_NEW_SECRET",b"FORGED")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    assert client.post("/api/v1/office-mapping-profile/candidate",files={"closure":("bad.zip",out.getvalue())}).status_code==422


def test_verified_receipt_with_unmapped_blank_value_remains_structural_candidate():
    from tests.test_release_closure import inputs,confirm
    files,c,m=inputs()
    out=closure.export(files,c,m,confirm(closure.preview(files,c,m)))
    r=profile.candidate(out)
    assert r["status"]=="profile_candidate_available",r
    assert next(o for o in r["observations"] if o["role"]=="boq")["blank_value_cells"]==1
    assert "B-1" not in json.dumps(r["profile"])


def test_dxf_case_or_duplicate_unselected_id_rejected(portable):
    p,_=portable
    def changed_case(book,ws,word,tab,d,b,ins,csv):
        ins.attribs[1].dxf.tag="model"
    def duplicate(book,ws,word,tab,d,b,ins,csv):
        d.modelspace().add_blockref("EQUIP",(20,20)).add_auto_attribs({"ID":ins.get_attrib_text("ID"),"MODEL":"literal","UNIT":"texto"})
    for mutation in (changed_case,duplicate):
        files,c,m,s=release("NEW","VALUE","NEW",mutation)
        r=profile.apply(json.dumps(p).encode(),files,s)
        assert r["mappings"] is None and r["blockers"][0]["role"]=="native_dxf"
