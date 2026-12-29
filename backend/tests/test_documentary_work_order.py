"""Actual synthetic sources and existing isolated workers, no network."""
import copy,csv,io,json,os,subprocess,sys,zipfile
from pathlib import Path
import pytest
from app.core import documentary_work_order as op, release_review_package as package, release_ledger as ledger

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from check_office_from_scratch import verify,STATIC_ZIP
CLI=ROOT/"scripts/documentary_work_order.py"

def csvbytes(header,rows,delimiter=","):
    text=io.StringIO(newline="")
    w=csv.writer(text,delimiter=delimiter,lineterminator="\n");w.writerow(header);w.writerows(rows)
    return text.getvalue().encode("utf-8")

def work_order(case,files,contract,mappings,config,sheets,links):
    register="registro-emision.csv";bindings="bindings.csv";mapping="mapping.csv"
    files={k:files[k] for k in [*mappings,*sheets,register]}
    files[bindings]=csvbytes(["sheet_id","pdf_file","pdf_page","dxf_file","dxf_layout"],links)
    files[mapping]=csvbytes(["canonical_id","field","sheet_id","sheet_revision"],
                             [[contract["changes"][0]["id"],contract["changes"][0]["field"],r["sheet_id"],r["sheet_revision"]] for r in csv.DictReader(io.StringIO(files[register].decode()))])
    i=lambda n:{"name":n,**op.ident(files[n])}
    o={"schema":op.SCHEMA,"work_order_id":case,"contract":contract,"mappings":mappings,"gate_config":config,"manual_obligations":[],
       "sources":{"closure":[i(n) for n in mappings],"sheets":[i(n) for n in sheets],"register":i(register),"bindings":i(bindings),"change_sheet_mapping":i(mapping)}}
    return op.canonical(o),files

def lumen():
    f=verify(STATIC_ZIP.read_bytes());cid="LUM-CTRL-08";field="modelo_controlador"
    c={"approved":True,"approved_by":"Coordinación DEMO Lumen","approval_ref":"DEMO-LUM-12-REV","changes":[{"id":cid,"field":field,"old":"DEMO-PRISMA-4","new":"DEMO-PRISMA-5","unit":"text","required_roles":["schedule","boq","spec_register"]}]}
    def m(role,d,idcol,val,unit,alias):
        return {"role":role,**d,"id_column":idcol,"fields":{field:{"value_column":val,"unit_column":unit}},"aliases":{cid:alias}}
    maps={"cuadro-lumen.xlsx":m("schedule",{"worksheet":"Cuadro iluminacion","header_row":2},"Identificador punto","Modelo equipo","Unidad modelo","LUM-EQ-08"),
          "cotizacion-lumen.csv":m("boq",{"delimiter":";"},"Linea proveedor","Referencia ofertada","Unidad modelo","COM-81"),
          "especificacion-lumen.docx":m("spec_register",{"table_index":1,"header_row":1},"Codigo ficha","Referencia modelo","Unidad","FIC-008")}
    pdf,dxf="laminas-lumen.pdf","laminas-lumen.dxf"
    g={"pdf_code_box":[.62,.79,.99,.90],"pdf_revision_box":[.62,.90,.99,.99],"pdf_code_prefix":"CODIGO","pdf_revision_prefix":"REV","dxf_block":"MARCO_ENTREGA","dxf_code_tag":"CODIGO","dxf_revision_tag":"REVISION"}
    return work_order("LUMEN-fixture",f,c,maps,g,[pdf,dxf],[["LUM-E101",pdf,1,dxf,"DISTRIBUCION"],["LUM-E602",pdf,2,dxf,"NOTAS_CONTROL"]])

def orion(folder):
    f={n:(folder/n).read_bytes() for n in ("cuadro-controlado.xlsx","presupuesto.csv","emision-orion.pdf","emision-orion.dxf","registro-emision.csv")}
    cid="EQ-DOS-04";field="referencia_catalogo"
    c={"approved":True,"approved_by":"Iris Ejemplo","approval_ref":"OD-034","changes":[{"id":cid,"field":field,"old":"DOSE-A17","new":"DOSE-B29","unit":"texto","required_roles":["schedule","boq"]}]}
    maps={"cuadro-controlado.xlsx":{"role":"schedule","worksheet":"Equipos","header_row":2,"id_column":"Código interno","aliases":{cid:"DOS-Q4"},"fields":{field:{"value_column":"Referencia catálogo","fixed_unit":"texto"}}},
          "presupuesto.csv":{"role":"boq","delimiter":",","id_column":"Partida","aliases":{cid:"PART-204"},"fields":{field:{"value_column":"Ref proveedor","fixed_unit":"texto"}}}}
    pdf,dxf="emision-orion.pdf","emision-orion.dxf"
    g={"pdf_code_box":[.68,.79,.99,.88],"pdf_revision_box":[.68,.89,.99,.99],"pdf_code_prefix":"DOC","pdf_revision_prefix":"ISS","dxf_block":"ORION_TITLE","dxf_code_tag":"DOCNO","dxf_revision_tag":"ISSUE"}
    return work_order("ORION-fixture",f,c,maps,g,[pdf,dxf],[["OR-403",pdf,2,dxf,"PLANTA_SUR"],["OR-407",pdf,1,dxf,"ALZADO_MODULO"]])


# The mandatory shard always exercises independently generated public synthetic
# sources. Supplying an authorized directory adds a distinct exact-source case;
# an invalid explicit directory fails, never silently substitutes a fixture.
@pytest.fixture(params=["public-formula"]+(["authorized-local"] if "ORION_SYNTHETIC_DIR" in os.environ else []))
def negative_case(request):
    if request.param=="authorized-local":
        folder=Path(os.environ["ORION_SYNTHETIC_DIR"])
        raw,files=orion(folder)
        name="cuadro-independiente.csv"
        mapping={"role":"schedule","delimiter":";","id_column":"Código interno","aliases":{"EQ-DOS-04":"DOS-Q4"},"fields":{"referencia_catalogo":{"value_column":"Referencia catálogo","unit_column":"Unidad dato"}}}
        return raw,files,name,(folder/name).read_bytes(),mapping,"OE-034"
    from openpyxl import load_workbook
    raw,files=lumen();order=json.loads(raw);name="cuadro-lumen.xlsx"
    wb=load_workbook(io.BytesIO(files[name]),data_only=False)
    wb["Cuadro iluminacion"]["B3"]="=B4"  # exact selected target, not an unrelated cell
    buf=io.BytesIO();wb.save(buf);files[name]=buf.getvalue()
    order["sources"]["closure"][0].update(op.ident(files[name]))
    order["work_order_id"]="PUBLIC-formula-fixture"
    alternate="registro-operativo-ficticio.csv"
    value=csvbytes(["Identificador punto","Modelo equipo","Unidad modelo"],[["LUM-EQ-08","DEMO-PRISMA-4","text"],["LUM-EQ-09","DEMO-PRISMA-4","text"]],";")
    mapping=copy.deepcopy(order["mappings"][name]);mapping.pop("worksheet");mapping.pop("header_row");mapping["delimiter"]=";"
    return op.canonical(order),files,alternate,value,mapping,"FICTICIO-ALT-1"

@pytest.fixture(scope="module")
def prepared():
    raw,files=lumen();p=op.plan(raw,files)
    return raw,files,p

def test_exact_lumen_plan_and_worker_execution(prepared):
    raw,files,p=prepared;r=json.loads(p)
    assert r["status"]=="ready_for_exact_derivative_confirmation"
    assert r["steps"]["literal_closure"]["state"]=="ready_for_exact_derivative_confirmation"
    assert len(r["steps"]["literal_closure"]["report"]["proposals"])==3
    assert r["steps"]["drawing_metadata"]["report"]["counts"]["metadata_verified"]==2
    assert len(r["steps"]["declared_sheet_links"]["declared_links"])==2
    assert r["steps"]["human_drawing_content_review"]["state"]=="manual_required" and not r["derivative_written"]
    original=files.copy()
    artifact,receipt=op.execute(raw,files,p,r["confirmation_sha256"])
    assert receipt["package"]==op.ident(artifact) and receipt["status"]=="human_drawing_review_required" and receipt["counts"]["drawing_content_reviewed"]==0
    assert not any(receipt[k] for k in ("professional_approval","drawing_content_reviewed","original_modified","submission_performed"))
    assert files==original
    with zipfile.ZipFile(io.BytesIO(artifact)) as z:
        assert tuple(z.namelist())==package.ALL_MEMBERS
        manifest=json.loads(z.read("paquete-revision.json"))
        assert manifest["status"]=="human_drawing_review_required" and manifest["counts"]["blockers"]==0
        assert z.read("registro-laminas.csv")==files["registro-emision.csv"] and z.read("vinculos-cambio-lamina.csv")==files["mapping.csv"]
        with zipfile.ZipFile(io.BytesIO(z.read("cierre-documental.zip"))) as closure:
            rows=list(csv.DictReader(io.StringIO(closure.read("copies/cotizacion-lumen.csv").decode()),delimiter=";"))
            assert [r["Referencia ofertada"] for r in rows]==["DEMO-PRISMA-4","DEMO-PRISMA-5","DEMO-NEBLINA-2"]

def test_stale_sources_plan_and_confirmation_fail_without_writer(prepared,monkeypatch):
    raw,files,p=prepared;r=json.loads(p);confirm=r["confirmation_sha256"]
    monkeypatch.setattr(op,"_tool",lambda *_:pytest.fail("stale input must fail before worker"))
    changed=dict(files);changed["registro-emision.csv"]+=b"\n"
    with pytest.raises(ValueError,match="Cambió una fuente"):op.execute(raw,changed,p,confirm)
    for args in ((raw+b"\n",files,p,confirm),(raw,files,p,"0"*64)):
        with pytest.raises(ValueError,match="Plan obsoleto"):op.execute(*args)

def test_resealed_plan_forgery_refused_after_fresh_worker_preview(prepared):
    raw,files,p=prepared;r=json.loads(p)
    r["steps"]["human_drawing_content_review"]["state"]="reviewed"
    r["confirmation_sha256"]=op.digest({k:v for k,v in r.items() if k!="confirmation_sha256"})
    with pytest.raises(ValueError,match="Plan obsoleto o alterado"):op.execute(raw,files,op.canonical(r),r["confirmation_sha256"])

def test_duplicate_or_unapproved_order_refused_early(prepared):
    raw,files,p=prepared
    for mutate in (lambda r:r["sources"]["closure"].append(r["sources"]["closure"][0]),lambda r:r["contract"].update(approved=False),lambda r:r["sources"]["closure"][0].update(name="../escape.xlsx")):
        order=json.loads(raw);mutate(order)
        with pytest.raises(ValueError):op.order_inputs(op.canonical(order))
    with pytest.raises(ValueError):op.order_inputs(raw[:-1]+b',"schema":"documentary-work-order/v1"}')
    missing=json.loads(raw);removed=missing["sources"]["closure"].pop();del missing["mappings"][removed["name"]]
    with pytest.raises(ValueError,match="roles requeridos"):op.order_inputs(op.canonical(missing))

def test_duplicate_and_pending_sheet_mapping_never_promoted(prepared):
    raw,files,p=prepared;order=json.loads(raw);g=json.loads(p)["steps"]["drawing_metadata"]["report"]
    row=files["mapping.csv"].splitlines(keepends=True)[1]
    for bad in (files["mapping.csv"]+row,files["mapping.csv"]+b"LUM-CTRL-08,modelo_controlador,,\n"):
        changed=dict(files);changed["mapping.csv"]=bad
        with pytest.raises(ValueError):op._match_links(order,changed,g)

def test_formula_blocks_execution(negative_case):
    raw,files,*_=negative_case;p=op.plan(raw,files);r=json.loads(p)
    assert r["status"]=="blocked_manual_review_required" and r["steps"]["literal_closure"]["state"]=="blocked"
    assert any(x["reason"]=="xlsx_formula_workbook_read_only" for x in r["steps"]["literal_closure"]["report"]["blockers"])
    assert r["steps"]["drawing_metadata"]["state"]=="metadata_ready_only" and r["steps"]["human_drawing_content_review"]["state"]=="manual_required"
    with pytest.raises(ValueError,match="Plan obsoleto"):op.execute(raw,files,p,r["confirmation_sha256"])

def test_cli_exact_private_plan_and_output_collision(prepared,tmp_path):
    raw,files,p=prepared
    src=tmp_path/"src";src.mkdir();order=tmp_path/"order.json";order.write_bytes(raw)
    for n,b in files.items():(src/n).write_bytes(b)
    out=tmp_path/"plan.json";cmd=[sys.executable,str(CLI),"plan",str(order),str(src),"--output",str(out)]
    result=subprocess.run(cmd,capture_output=True,timeout=120)
    assert result.returncode==0,result.stderr
    assert out.read_bytes()==p and out.stat().st_mode&0o777==0o600
    result=subprocess.run(cmd,capture_output=True,timeout=15)
    assert result.returncode!=0 and out.read_bytes()==p
    assert not list(tmp_path.glob(".work-order-*"))
    destination=tmp_path/"review.zip";execute_cmd=[sys.executable,str(CLI),"execute",str(order),str(src),"--plan",str(out),"--confirm",json.loads(p)["confirmation_sha256"],"--output",str(destination)]
    result=subprocess.run(execute_cmd,capture_output=True,timeout=120)
    assert result.returncode==0,result.stderr
    receipt=json.loads(result.stdout);assert receipt["package"]==op.ident(destination.read_bytes()) and receipt["status"]=="human_drawing_review_required"
    assert destination.stat().st_mode&0o777==0o600 and not list(tmp_path.glob(".work-order-*"))
    assert all((src/n).read_bytes()==b for n,b in files.items())



def test_explicit_operational_alternative_still_native_pending(tmp_path,negative_case):
    raw,files,name,alternate,mapping,reference=negative_case;order=json.loads(raw)
    native=order["sources"]["closure"][0]
    order["sources"]["closure"][0]={"name":name,**op.ident(alternate)}
    order["mappings"].pop(native["name"])
    order["mappings"][name]=mapping
    order["manual_obligations"]=[{"role":"schedule","source":native,"declaration_reference":reference,"reason":"Original nativo pendiente de reemisión por autora, no sustituido por registro operacional."}]
    files[name]=alternate;raw=op.canonical(order)
    p=op.plan(raw,files);r=json.loads(p)
    assert r["steps"]["literal_closure"]["state"]=="ready_for_exact_derivative_confirmation"
    assert r["steps"]["drawing_metadata"]["state"]=="metadata_ready_only"
    assert r["steps"]["manual_native_obligations"]["state"]=="blocked"
    assert r["steps"]["manual_native_obligations"]["obligations"][0]["source"]==native
    assert r["status"]=="blocked_manual_review_required" and not r["derivative_written"]
    with pytest.raises(ValueError,match="Plan obsoleto"):op.execute(raw,files,p,r["confirmation_sha256"])
    src=tmp_path/"src";src.mkdir();order_path=tmp_path/"order.json";order_path.write_bytes(raw);plan_path=tmp_path/"plan.json";plan_path.write_bytes(p)
    for n,b in files.items():(src/n).write_bytes(b)
    out=tmp_path/"review.zip"
    result=subprocess.run([sys.executable,str(CLI),"execute",str(order_path),str(src),"--plan",str(plan_path),"--confirm",r["confirmation_sha256"],"--output",str(out)],capture_output=True,timeout=15)
    assert result.returncode!=0 and not out.exists() and not list(tmp_path.glob(".work-order-*"))
    assert all((src/n).read_bytes()==b for n,b in files.items())

def test_cli_refuses_symlink_fifo_and_directory_symlink_without_worker(prepared,tmp_path):
    raw,files,p=prepared
    src=tmp_path/"src";src.mkdir();order=tmp_path/"order.json";order.write_bytes(raw)
    for n,b in files.items():(src/n).write_bytes(b)
    first=next(iter(files));path=src/first;backup=tmp_path/"backup";path.rename(backup);path.symlink_to(backup)
    out=tmp_path/"plan.json";cmd=[sys.executable,str(CLI),"plan",str(order),str(src),"--output",str(out)]
    assert subprocess.run(cmd,capture_output=True,timeout=15).returncode!=0 and not out.exists()
    path.unlink();os.mkfifo(path)
    assert subprocess.run(cmd,capture_output=True,timeout=15).returncode!=0 and not out.exists()
    path.unlink();backup.rename(path)
    link=tmp_path/"linked";link.symlink_to(src,target_is_directory=True)
    assert subprocess.run([sys.executable,str(CLI),"plan",str(order),str(link),"--output",str(out)],capture_output=True,timeout=15).returncode!=0 and not out.exists()
    assert not list(tmp_path.glob(".work-order-*"))


def test_actual_duplicate_sheet_link_blocks_complete_plan(prepared):
    raw,files,_=prepared;order=json.loads(raw);changed=dict(files)
    changed["mapping.csv"]+=changed["mapping.csv"].splitlines(keepends=True)[1]
    order["sources"]["change_sheet_mapping"]={"name":"mapping.csv",**op.ident(changed["mapping.csv"])}
    raw=op.canonical(order);p=op.plan(raw,changed);r=json.loads(p)
    assert r["steps"]["literal_closure"]["state"]=="ready_for_exact_derivative_confirmation"
    assert r["steps"]["drawing_metadata"]["state"]=="metadata_ready_only"
    assert r["steps"]["declared_sheet_links"]["state"]=="blocked"
    assert r["status"]=="blocked_manual_review_required" and not r["derivative_written"]
    with pytest.raises(ValueError,match="Plan obsoleto"):op.execute(raw,changed,p,r["confirmation_sha256"])


def test_generated_formula_target_and_explicit_native_obligation_block_combined_output():
    """Always exercised in CI; no private ORION files or real office data needed."""
    from openpyxl import load_workbook
    raw,files=lumen();order=json.loads(raw)
    name="cuadro-lumen.xlsx"
    wb=load_workbook(io.BytesIO(files[name]),data_only=False)
    wb["Cuadro iluminacion"]["B3"]="=B4"
    buf=io.BytesIO();wb.save(buf)
    changed=dict(files);changed[name]=buf.getvalue()
    entry=next(x for x in order["sources"]["closure"] if x["name"]==name)
    entry.update(op.ident(changed[name]))
    p=op.plan(op.canonical(order),changed);r=json.loads(p)
    assert r["status"]=="blocked_manual_review_required"
    assert r["steps"]["literal_closure"]["state"]=="blocked"
    assert any(x["reason"]=="xlsx_formula_workbook_read_only" for x in r["steps"]["literal_closure"]["report"]["blockers"])
    assert r["steps"]["drawing_metadata"]["state"]=="metadata_ready_only"
    with pytest.raises(ValueError,match="Plan obsoleto"):op.execute(op.canonical(order),changed,p,r["confirmation_sha256"])
    # A separately declared fictional literal register does not satisfy an
    # explicitly pending native-source obligation. This is a synthetic
    # authorization case, not evidence of an actual office export.
    alternate="registro-operativo-ficticio.csv"
    changed[alternate]=csvbytes(["Identificador punto","Modelo equipo","Unidad modelo"],[["LUM-EQ-08","DEMO-PRISMA-4","text"],["LUM-EQ-09","DEMO-PRISMA-4","text"]],";")
    original=dict(entry)
    entry.clear();entry.update({"name":alternate,**op.ident(changed[alternate])})
    mapping=order["mappings"].pop(name);mapping.pop("worksheet");mapping.pop("header_row");mapping["delimiter"]=";"
    order["mappings"][alternate]=mapping
    order["manual_obligations"]=[{"role":"schedule","source":original,"declaration_reference":"FICTICIO-ALT-1","reason":"La planilla nativa sigue pendiente de reemisión por su autora."}]
    p=op.plan(op.canonical(order),changed);r=json.loads(p)
    assert r["steps"]["literal_closure"]["state"]=="ready_for_exact_derivative_confirmation"
    assert r["steps"]["drawing_metadata"]["state"]=="metadata_ready_only"
    assert r["steps"]["manual_native_obligations"]["state"]=="blocked"
    assert r["steps"]["manual_native_obligations"]["obligations"][0]["source"]==original
    assert r["status"]=="blocked_manual_review_required" and r["derivative_written"] is False
    with pytest.raises(ValueError,match="Plan obsoleto"):op.execute(op.canonical(order),changed,p,r["confirmation_sha256"])
