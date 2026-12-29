"""Synthetic native office shapes inspired by, not copied from, licensed holdouts."""
import csv,io,json,zipfile

import ezdxf,pytest
from docx import Document
from openpyxl import Workbook

from app.core import office_mapping_profile as profile,release_closure as closure,release_ledger as ledger


def office(label,n=7,reverse=False,mutation=None):
    """Two fields and independently different row identities across four roles."""
    canonical=f"{label}-EQ"
    ids={"schedule":f"{label}-X","boq":f"{label}-C","spec_register":f"{label}-W","native_dxf":f"{label}-D"}
    names={"schedule":label+".xlsx","boq":label+".csv","spec_register":label+".docx","native_dxf":label+".dxf"}
    header=["Código","Modelo","Cantidad","U. medida","Observación"]
    names_field={"model":{"value_column":"Modelo","fixed_unit":"texto"},"count":{"value_column":"Cantidad","unit_column":"U. medida"}}
    wb=Workbook();ws=wb.active;ws.title="Equipamiento"
    ws.append(["Título de sección"]);ws.merge_cells("A1:E1");ws.append(header);ws.freeze_panes="B3"
    notes=wb.create_sheet("Contexto");notes.append(["Título externo"])
    word=Document();word.add_heading("Contexto independiente",1)
    first=word.add_table(rows=1,cols=2);first.cell(0,0).text="Otra tabla";first.cell(0,1).text="No tocar"
    table=word.add_table(rows=2,cols=5)
    for j in range(5):table.cell(0,j).text=f"Rótulo-{j}"
    for c,v in zip(table.rows[1].cells,header):c.text=v
    d=ezdxf.new("R2018");block=d.blocks.new("EQUIPO")
    block.add_line((0,0),(1,0))
    for j,t in enumerate(("ID","MODEL","COUNT","UNIT","NOTE")):block.add_attdef(t,insert=(0,j+1))
    lay=d.layouts.new("PLANILLA")
    outside=d.layouts.new("NO_EDITAR")
    if mutation!="outside_absent":outside.add_blockref("EQUIPO",(0,0)).add_auto_attribs({"ID":ids["native_dxf"],"MODEL":"NO-TOCAR","COUNT":"100","UNIT":"u","NOTE":"Contexto"})
    rows=list(range(n))
    if reverse:rows.reverse()
    csvrows=[]
    for i in rows:
        target=i==0
        v="MODELO-A" if target else f"M-{i}"
        quantity=2 if target else i+5
        key=lambda role:ids[role] if target else f"{label}-{role}-{i}"
        xlsx_quantity=str(quantity) if mutation=="numeric_to_text" else quantity
        ws.append([key("schedule"),v,xlsx_quantity,"u","Otra nota"])
        if mutation=="blank_nontarget" and i==1:ws.cell(ws.max_row,2).value=None
        if mutation=="hidden_nontarget" and i==1:ws.row_dimensions[ws.max_row].hidden=True
        row=table.add_row()
        for c,t in zip(row.cells,[key("spec_register"),v,str(quantity),"u","Contexto"]):c.text=t
        row.cells[4].add_paragraph("Texto libre no mapeado")
        if mutation=="docx_complex_nontarget" and i==1:row.cells[1].paragraphs[0].add_run(" adicional")
        csvrows.append([key("boq"),v,str(quantity),"u","Texto, libre"])
        ins=lay.add_blockref("EQUIPO",(i*3,0));ins.add_auto_attribs({"ID":key("native_dxf"),"MODEL":v,"COUNT":str(quantity),"UNIT":"u","NOTE":"Extra"})
    if mutation=="spreadsheet_formula_elsewhere":notes["A2"]="=1+2"
    if mutation=="docx_merge_header":table.cell(1,0).merge(table.cell(1,1))
    if mutation=="docx_merge_preheader":table.cell(0,0).merge(table.cell(0,1))
    if mutation=="duplicate_dxf":
        lay.add_blockref("EQUIPO",(99,99)).add_auto_attribs({"ID":ids["native_dxf"],"MODEL":"A","COUNT":"1","UNIT":"u","NOTE":"Extra"})
    if mutation=="csv_footer":csvrows.append(["","Total","99","u",""])
    if mutation=="csv_reorder":
        header=[header[0],header[2],header[1],*header[3:]]
        csvrows=[[r[0],r[2],r[1],*r[3:]] for r in csvrows]
    cbuf=io.StringIO();writer=csv.writer(cbuf,delimiter=";",lineterminator="\r\n");writer.writerows([header,*csvrows])
    xb=io.BytesIO();wb.save(xb);db=io.BytesIO();word.save(db);dx=io.StringIO();d.write(dx)
    files=[(names["schedule"],xb.getvalue()),(names["boq"],b"\xef\xbb\xbf"+cbuf.getvalue().encode()),(names["spec_register"],db.getvalue()),(names["native_dxf"],dx.getvalue().encode())]
    aliases={role:{canonical:local} for role,local in ids.items()}
    maps={
        names["schedule"]:{"role":"schedule","worksheet":"Equipamiento","header_row":2,"id_column":"Código","fields":names_field,"aliases":aliases["schedule"]},
        names["boq"]:{"role":"boq","delimiter":";","id_column":"Código","fields":names_field,"aliases":aliases["boq"]},
        names["spec_register"]:{"role":"spec_register","table_index":2,"header_row":2,"id_column":"Código","fields":names_field,"aliases":aliases["spec_register"]},
        names["native_dxf"]:{"role":"native_dxf","layout":"PLANILLA","block":"EQUIPO","id_tag":"ID","fields":{"model":{"attribute_tag":"MODEL","fixed_unit":"texto"},"count":{"attribute_tag":"COUNT","unit_tag":"UNIT"}},"aliases":aliases["native_dxf"]},
    }
    contract={"approved":True,"approved_by":"Synthetic test","approval_ref":label,"changes":[
        {"id":canonical,"field":"model","old":"MODELO-A","new":"MODELO-B","unit":"texto","required_roles":list(ids)},
        {"id":canonical,"field":"count","old":"2","new":"3","unit":"u","required_roles":list(ids)}]}
    selection={r:{"file":names[r],"aliases":aliases[r]} for r in ids}
    return files,contract,maps,selection


def export(files,c,m):
    preview=closure.preview(files,c,m)
    assert not preview["blockers"],preview["blockers"]
    assert len(preview["proposals"])==8
    return closure.export(files,c,m,{"preview_sha256":preview["preview_sha256"],"approved_proposal_ids":[p["proposal_id"] for p in preview["proposals"]]})


@pytest.fixture(scope="module")
def initial_profile():
    files,c,m,_=office("initial")
    r=profile.candidate(export(files,c,m));assert r["profile"],r
    return r["profile"]


def test_heterogeneous_two_fields_varying_rows_order_non_target_blank(initial_profile):
    # Different row count/order/identities, exact structure, no assumed future values.
    files,c,m,s=office("later",n=37,reverse=True,mutation="blank_nontarget")
    r=profile.apply(json.dumps(initial_profile).encode(),files,s)
    assert r["mappings"]==m,r["blockers"]
    assert r["effort_proxy"]=={"required_role_selections":4,"reused_field_bindings":8,"reused_locator_bindings":11,"new_alias_declarations":4}
    assert next(x for x in r["observations"] if x["role"]=="schedule")["blank_value_cells"]==1
    _,verified=ledger.closure_contents(export(files,c,r["mappings"]))
    assert len(verified["coverage"])==8 and not verified["blockers"] and not verified["proposals"]


@pytest.mark.parametrize("mutation,role",[
    ("numeric_to_text","schedule"),
    ("hidden_nontarget","schedule"),
    ("spreadsheet_formula_elsewhere","schedule"),
    ("docx_complex_nontarget","spec_register"),
    ("docx_merge_header","spec_register"),
    ("docx_merge_preheader","spec_register"), # intentionally conservative until invariant supported
    ("csv_footer","boq"),
    ("csv_reorder","boq"),
    ("outside_absent","native_dxf"),
    ("duplicate_dxf","native_dxf"),
])
def test_whole_profile_abstains_on_heterogeneous_drift(initial_profile,mutation,role):
    files,_,_,s=office("later",mutation=mutation)
    r=profile.apply(json.dumps(initial_profile).encode(),files,s)
    assert r["status"]=="profile_reuse_blocked" and r["mappings"] is None,r
    assert role in {x["role"] for x in r["blockers"]}


def test_candidate_abstains_when_approved_rows_safe_but_other_profile_rows_not(initial_profile):
    # Closure touches one declared identity; profile covers all mapped rows.
    files,c,m,_=office("later",mutation="docx_complex_nontarget")
    emitted=export(files,c,m)
    r=profile.candidate(emitted)
    assert r["status"]=="profile_candidate_blocked" and r["profile"] is None
    assert {x["role"] for x in r["blockers"]}=={"spec_register"}
