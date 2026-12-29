"""Local exact decision-source evidence and separate replay. No source mutation."""
import argparse, os, stat, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.core import decision_source_binding as op, office_literal_reverify as replay

def read(path,cap):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC),'rb') as f:
        before=os.fstat(f.fileno())
        op.require(stat.S_ISREG(before.st_mode) and 0<before.st_size<=cap,'Se requiere archivo regular acotado.')
        raw=f.read(cap+1);after=os.fstat(f.fileno())
        def signature(info):return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        op.require(len(raw)==before.st_size and signature(before)==signature(after)==signature(path.stat()),'Archivo cambió durante lectura.')
        return raw

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('contract',type=Path);p.add_argument('selection',type=Path)
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--output',type=Path);g.add_argument('--verify',type=Path)
    a=p.parse_args()
    try:
        if a.output is not None:op.require(not os.path.lexists(a.output),'Salida ya existe.')
        args=(a.source.name,read(a.source,op.MAX_SOURCE),read(a.contract,op.MAX_CONTRACT),read(a.selection,op.MAX_SELECTION))
        if a.verify:result=op.verify(*args,read(a.verify,op.MAX_RECEIPT))
        else:
            result=op.bind(*args)
            fd,tmp=tempfile.mkstemp(prefix='.decision-binding-',dir=a.output.parent)
            try:
                with os.fdopen(fd,'wb') as f:f.write(replay.canonical(result));f.flush();os.fsync(f.fileno())
                os.link(tmp,a.output,follow_symlinks=False)
            finally:os.unlink(tmp)
        print(f"{result['selected_literal_count']} literales exactos; relación declarada por operador, requiere revisión humana. No autenticación ni aprobación.")
    except (ValueError,OSError,TypeError,KeyError,UnicodeError) as e:p.exit(1,'Rechazado: '+str(e)[:240]+'\n')
if __name__=='__main__':main()
