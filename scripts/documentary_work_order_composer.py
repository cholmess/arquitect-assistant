"""Explicit local order composition from current human declarations, not approval."""
import argparse
import os
from pathlib import Path
import resource
import secrets
import stat
import sys

import documentary_work_order as runner
op=runner.op

from app.core import documentary_work_order_composer as core
SELECTION_SCHEMA=core.SELECTION_SCHEMA
PREVIEW_SCHEMA=core.PREVIEW_SCHEMA
MAX_CLOSURE_CONFIG=core.MAX_CLOSURE_CONFIG
MAX_GATE_CONFIG=core.MAX_GATE_CONFIG
MAX_SELECTION=core.MAX_SELECTION
_declarations=core._declarations
_order=core._order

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
        core.validate_source_sizes(closure_raw,gate_raw,selection_raw,{n:p["bytes"] for n,p in pins.items()})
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
    return core.compose_candidate_bytes(closure_raw,gate_raw,selection_raw,files)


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
            core.confirm_candidate(preview,a.confirm)
            publish(a.output,output_fd,raw)
            print(op.canonical({"status":"order_composed_not_planned","order_raw":op.ident(raw),"confirmation_sha256":a.confirm,"worker_executed":False,"professional_approval_verified":False}).decode("utf-8"))
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError,op.csv.Error) as e:
        p.exit(1,"Composición rechazada: "+str(e)[:240]+"\n")
    finally:
        if output_fd is not None:os.close(output_fd)

if __name__=="__main__":
    sys.exit(main())
