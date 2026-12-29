"""Explicit local order composition from current human declarations, not approval."""
import argparse
import os
import re
from pathlib import Path
import resource
import secrets
import stat
import sys

import documentary_work_order as runner
op=runner.op

SELECTION_SCHEMA="documentary-work-order-selection/v1"
PREVIEW_SCHEMA="documentary-work-order-composition-preview/v1"
MAX_CLOSURE_CONFIG=op.MAX_ORDER
MAX_GATE_CONFIG=64*1024
MAX_SELECTION=64*1024


def open_directory(path):
    # Do not silently normalize away a symlink/.. segment; the operator
    # must name the actual directory without traversal or symlinks.
    op.require(".." not in Path(path).parts,"Ruta local explícita sin segmentos ascendentes requerida.")
    return runner.open_source_directory(path)


def read_local(path,cap):
    fd=open_directory(path.parent)
    try:
        before=os.stat(path.name,dir_fd=fd,follow_symlinks=False)
        op.require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0<before.st_size<=cap,"Declaración regular única y acotada requerida (sin enlaces).")
        raw,inode=runner.read_regular(path.name,before.st_size,dir_fd=fd)
        after=os.stat(path.name,dir_fd=fd,follow_symlinks=False)
        op.require(inode==(before.st_dev,before.st_ino) and len(raw)==before.st_size and runner._signature(before)==runner._signature(after) and after.st_nlink==1,"Declaración cambió durante lectura.")
        return raw
    finally:
        os.close(fd)


def destination(path):
    op.require(path.name not in ("",".",".."),"Nombre de salida explícito requerido.")
    fd=open_directory(path.parent)
    try:
        try:os.stat(path.name,dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:return fd
        raise ValueError("Salida ya existe.")
    except BaseException:
        os.close(fd);raise


def publish(path,dir_fd,data):
    # Keep the exact directory pinned from preflight. Both staging and the
    # exclusive final link are relative to that descriptor, never a symlinked
    # pathname. Recheck the operator's explicit directory before publication.
    tmp=".work-order-"+secrets.token_hex(16)
    flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW
    fd=os.open(tmp,flags,0o600,dir_fd=dir_fd)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),0o600);f.write(data);f.flush();os.fsync(f.fileno())
        current=open_directory(path.parent)
        try:
            a,b=os.fstat(dir_fd),os.fstat(current)
            op.require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Directorio de salida cambió durante composición.")
        finally:os.close(current)
        os.link(tmp,path.name,src_dir_fd=dir_fd,dst_dir_fd=dir_fd,follow_symlinks=False)
    finally:
        os.unlink(tmp,dir_fd=dir_fd)


def _entry(name,exts,cap):
    # Existing name/extension policy, validated before filesystem operations.
    e={"name":name,"bytes":1,"sha256":"0"*64}
    op._source(e,exts,cap)
    return name,cap


def _declarations(closure_raw,gate_raw,selection_raw):
    c=op.decode(closure_raw,MAX_CLOSURE_CONFIG)
    g=op.decode(gate_raw,MAX_GATE_CONFIG)
    s=op.decode(selection_raw,MAX_SELECTION)
    op.require(op.exact(c,("contract","mappings")),"Se requiere exportación exacta de contrato y mapeos, no un perfil, preview o recibo.")
    op.require(op.exact(s,("schema","work_order_id","purpose","current_authorization","sources","manual_obligations")) and s["schema"]==SELECTION_SCHEMA and op.closure.token(s["work_order_id"]),"Selección de fuentes inválida.")
    a=s["current_authorization"];contract=c["contract"]
    op.require(op.exact(a,("confirmed","approved_by","approval_ref")) and a["confirmed"] is True and isinstance(contract,dict) and contract.get("approved") is True and a["approved_by"]==contract.get("approved_by") and a["approval_ref"]==contract.get("approval_ref"),"Se requiere declaración actual explícita y coincidente del responsable y referencia; no se hereda aprobación del archivo.")
    op.require(s["purpose"] in ("current","synthetic") and isinstance(a["approval_ref"],str),"Declara propósito real actual o ejemplo sintético.")
    # Keep the explicit synthetic label in the actual work order ID. Refuse
    # recognizable demo declaration references in actual mode. This is not
    # a classifier or proof of current authorization/authorship.
    demo_id=s["work_order_id"].upper().startswith("DEMO-")
    demo_ref=a["approval_ref"].upper().startswith("DEMO-")
    demo_actor=isinstance(a["approved_by"],str) and bool(re.search(r"\bDEMO\b",a["approved_by"],re.I))
    op.require((s["purpose"]=="synthetic" and demo_id) or (s["purpose"]=="current" and not demo_id and not demo_ref and not demo_actor),"Separa el ejemplo DEMO de una orden real actual.")
    src=s["sources"]
    op.require(op.exact(src,("closure","sheets","register","bindings","change_sheet_mapping")) and isinstance(src["closure"],list) and 1<=len(src["closure"])<=op.closure.MAX_FILES and isinstance(src["sheets"],list) and 1<=len(src["sheets"])<=12,"Inventario explícito inválido.")
    items=[_entry(n,{"csv","xlsx","docx","dxf"},op.closure.MAX_BYTES) for n in src["closure"]]
    items += [_entry(n,{"pdf","dxf"},op.gate.MAX_FILE) for n in src["sheets"]]
    items += [_entry(src[k],{"csv"},cap) for k,cap in (("register",op.gate.MAX_CSV),("bindings",op.gate.MAX_CSV),("change_sheet_mapping",op.ledger.MAX_MAPPING))]
    manual=s["manual_obligations"]
    op.require(isinstance(manual,list) and len(manual)<=4 and all(op.exact(m,("role","source","declaration_reference","reason")) for m in manual),"Obligaciones nativas manuales inválidas.")
    items += [_entry(m["source"],{"xlsx","docx","dxf"},op.gate.MAX_FILE) for m in manual]
    op.require(len({n.casefold() for n,_ in items})==len(items),"Nombres de fuentes duplicados o ambiguos.")
    return c,g,s,items


def _order(c,g,s,pins):
    src=s["sources"]
    return {"schema":op.SCHEMA,"work_order_id":s["work_order_id"],"contract":c["contract"],"mappings":c["mappings"],"gate_config":g,
        "sources":{"closure":[pins[n] for n in src["closure"]],"sheets":[pins[n] for n in src["sheets"]],
          **{k:pins[src[k]] for k in ("register","bindings","change_sheet_mapping")}},
        "manual_obligations":[{**m,"source":pins[m["source"]]} for m in s["manual_obligations"]]}


def compose_candidate(closure_raw,gate_raw,selection_raw,source_dir):
    c,g,s,items=_declarations(closure_raw,gate_raw,selection_raw)
    fd=open_directory(source_dir)
    files={};pins={};observed={};inodes=set()
    try:
        # All size and aggregate checks occur before a source byte is read.
        for name,cap in items:
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            inode=(st.st_dev,st.st_ino)
            op.require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=cap and inode not in inodes,"Archivo regular, distinto y acotado requerido.")
            inodes.add(inode);observed[name]=runner._signature(st)
            pins[name]={"name":name,"bytes":st.st_size,"sha256":op.raw_sha(name.encode("ascii"))}
        # Existing final schema/role/cap validation before reading bytes;
        # provisional distinct name digests never escape this function.
        op.order_inputs(op.canonical(_order(c,g,s,pins)))
        for name,_cap in items:
            blob,inode=runner.read_regular(name,pins[name]["bytes"],dir_fd=fd)
            op.require(len(blob)==pins[name]["bytes"] and inode==observed[name][:2] and runner._signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==observed[name],"Fuente cambió durante composición.")
            files[name]=blob;pins[name]={"name":name,**op.ident(blob)}
        for name,_ in items:
            op.require(runner._signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==observed[name],"Fuente cambió durante composición.")
        st=os.fstat(fd);current=os.stat(source_dir,follow_symlinks=False)
        op.require((st.st_dev,st.st_ino)==(current.st_dev,current.st_ino),"Directorio de fuentes cambió durante composición.")
    finally:
        os.close(fd)
    order=_order(c,g,s,pins);raw=op.canonical(order)
    op.order_inputs(raw) # exact real digests, duplicate bytes, full schema
    # Only existing bounded CSV parsing; no native parsing or worker call.
    # Metadata not yet verified is expected; stale/unbound/missing declared
    # source identities or links are not an acceptable composition.
    links=op._match_links(order,files,None)
    op.require(all(b["reason"]=="sheet_metadata_not_verified" for b in links["blockers"]),"Registro, pares PDF/DXF o vínculos incompletos, duplicados o no coinciden con las fuentes/revisión exactas.")
    preview={"schema":PREVIEW_SCHEMA,"status":"requires_explicit_current_order_confirmation","purpose":s["purpose"],
             "declarations":{"closure_config":op.ident(closure_raw),"gate_config":op.ident(gate_raw),"selection":op.ident(selection_raw)},
             "order":order,"order_raw":op.ident(raw),"mapped_sheet_links":len(links["declared_links"]),
             "native_sources_parsed":False,"worker_executed":False,"professional_approval_verified":False,"derivative_written":False,
             "limitations":["Human-declared authorization and current scope; identity, currentness of external approval and technical completeness are not authenticated.",
                            "Selected bytes pinned only; no native content verification, drawing review, planned literal execution, issue or submission.",
                            "A separate exact runner plan and confirmation are still required. Manual obligations remain blocking."]}
    preview["confirmation_sha256"]=op.digest(preview)
    return raw,preview


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("preview","compose"))
    p.add_argument("source_dir",type=Path)
    p.add_argument("--closure-config",required=True,type=Path)
    p.add_argument("--gate-config",required=True,type=Path)
    p.add_argument("--selection",required=True,type=Path)
    p.add_argument("--confirm")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Operador local Linux acotado requerido.")
    if (a.mode=="preview" and (a.output is not None or a.confirm is not None)) or (a.mode=="compose" and (a.output is None or a.confirm is None)):p.error("Preview sin salida ni confirmación; compose exige ambas.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    output_fd=None
    try:
        if a.output is not None:
            output_fd=destination(a.output)
        raw,preview=compose_candidate(read_local(a.closure_config,MAX_CLOSURE_CONFIG),read_local(a.gate_config,MAX_GATE_CONFIG),read_local(a.selection,MAX_SELECTION),a.source_dir)
        if a.mode=="preview":
            print(op.canonical(preview).decode("utf-8"))
        else:
            op.require(a.confirm==preview["confirmation_sha256"],"Confirmación de composición ausente, obsoleta o distinta. Revisa de nuevo las declaraciones y fuentes exactas.")
            publish(a.output,output_fd,raw)
            print(op.canonical({"status":"order_composed_not_planned","order_raw":op.ident(raw),"confirmation_sha256":a.confirm,"worker_executed":False,"professional_approval_verified":False}).decode("utf-8"))
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError,op.csv.Error) as e:
        p.exit(1,"Composición rechazada: "+str(e)[:240]+"\n")
    finally:
        if output_fd is not None:os.close(output_fd)

if __name__=="__main__":
    sys.exit(main())
