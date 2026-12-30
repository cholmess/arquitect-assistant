"""Local read-only drawing source inventory and explicit candidate order composer."""
import argparse,json,os,resource,stat,sys
from pathlib import Path
from drawing_production_work_order import captured,open_directory,destination,publish,signature
ROOT=Path(__file__).resolve().parents[1]
FLAGS=os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW


def read_file(path,cap,require):
    directory=open_directory(path.parent,require)
    try:
        data,_=captured(os.open(path.name,FLAGS,dir_fd=directory),
                        lambda:os.stat(path.name,dir_fd=directory,follow_symlinks=False),cap,require)
        return data
    finally:os.close(directory)


def read_sources(directory,models,template,op,declared=None):
    names=op._names(models,template)
    fd=open_directory(directory,op.require)
    try:
        observed={};inodes=set();sizes={}
        # Complete size and identity preflight before reading any source.
        for name in names:
            cap=op.compiler.MAX_FILE if name in models else op.MAX_DXF
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            inode=(st.st_dev,st.st_ino)
            op.require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=cap and inode not in inodes,
                       "Fuente regular única de tamaño acotado requerida.")
            if declared is not None:op.require(st.st_size==declared[name]["bytes"],"Fuente cambió de tamaño; prepara inventario nuevo.")
            sizes[name]=st.st_size;observed[name]=signature(st);inodes.add(inode)
        op.require(sum(sizes[n] for n in models)<=op.compiler.MAX_TOTAL,"Fuentes IFC fuera de límite total.")
        files={}
        for name in names:
            data,inode=captured(os.open(name,FLAGS,dir_fd=fd),lambda:os.stat(name,dir_fd=fd,follow_symlinks=False),
                                sizes[name],op.require)
            op.require(inode==observed[name][:2] and signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==observed[name],
                       "Fuente cambió durante lectura.")
            if declared is not None:op.require(op.work.ident(data)=={"bytes":declared[name]["bytes"],"sha256":declared[name]["sha256"]},
                                               "Fuente exacta cambió; prepara inventario nuevo.")
            files[name]=data
        for name,sig in observed.items():
            op.require(signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==sig,"Fuente cambió durante lectura.")
        current=open_directory(directory,op.require)
        try:
            a,b=os.fstat(fd),os.fstat(current)
            op.require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Directorio de fuentes cambió durante lectura.")
        finally:os.close(current)
        return files
    finally:os.close(fd)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("inventory");p.add_argument("source_dir",type=Path)
    p.add_argument("--ifc",action="append",required=True);p.add_argument("--template",required=True)
    p.add_argument("--flat-layout");p.add_argument("--flat-layer");p.add_argument("--combined-layout");p.add_argument("--paper-layer",action="append");p.add_argument("--output",type=Path,required=True)
    p=sub.add_parser("compose");p.add_argument("inventory",type=Path);p.add_argument("choices",type=Path);p.add_argument("source_dir",type=Path)
    p.add_argument("--confirm-template");p.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if not sys.platform.startswith("linux"):parser.error("Local bounded Linux operator required.")
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_NUM_THREADS"]="1"
    sys.path.insert(0,str(ROOT/"backend"))
    from app.core import drawing_order_composer as op
    from app.core.office_sheet_composition import CombinedPlacementError
    out=None
    try:
        out=destination(args.output,op.require)
        if args.mode=="inventory":
            op.require((args.flat_layout is None)==(args.flat_layer is None),"Selecciona layout y capa plana juntos.")
            flat={"layout":args.flat_layout,"layer":args.flat_layer} if args.flat_layout is not None else None
            op.require((args.combined_layout is None)==(args.paper_layer is None),"Selecciona layout y capas combinadas juntos.")
            combined={"layout":args.combined_layout,"layers":args.paper_layer} if args.combined_layout is not None else None
            data=op.inventory(args.ifc,args.template,read_sources(args.source_dir,args.ifc,args.template,op),flat,combined)
        else:
            inv=read_file(args.inventory,op.MAX_INVENTORY,op.require)
            choices=read_file(args.choices,op.MAX_CHOICES,op.require)
            _,ids,_=op.inventory_inputs(inv)
            names=[i["name"] for i in ids]
            files=read_sources(args.source_dir,names[:-1],names[-1],op,{i["name"]:i for i in ids})
            data=op.compose(inv,choices,files,args.confirm_template)
        publish(args.output,out,data,op.require)
        result=json.loads(data)
        if result["schema"]==op.work.SCHEMA:print("Orden candidata preparada. No es un plan confirmado; ejecuta plan y revisa antes de generar.")
        else:
            print(result["status"])
            if result.get("missing_choices"):print("Decisiones pendientes: "+json.dumps(result["missing_choices"],ensure_ascii=False))
            if result.get("required_template_confirmation_sha256"):
                print("Revisa todas las decisiones y láminas. Confirmación de composición de plantilla: "+result["required_template_confirmation_sha256"])
        return 0
    except CombinedPlacementError as exc:
        parser.exit(1,"Operación rechazada: "+str(exc)+"\nDiagnóstico local: "+json.dumps(exc.diagnostic,ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n")
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError,OSError,RecursionError) as exc:
        parser.exit(1,"Operación rechazada: "+str(exc)[:240]+"\n")
    finally:
        if out is not None:os.close(out)

if __name__=="__main__":sys.exit(main())
