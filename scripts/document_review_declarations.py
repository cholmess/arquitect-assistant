"""Local review declaration template/export/reverification; never submit or approve."""
import argparse,os,resource,stat,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['template','build','verify']);p.add_argument('inputs',nargs=5,type=Path,metavar='EXACT_FIVE_INPUTS')
    p.add_argument('--declarations',type=Path);p.add_argument('--receipt',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(75,75))
    sys.path.insert(0,str(ROOT/'backend'));from app.core import document_review_declarations as core,release_review_package as package
    def read(path,cap):
        with path.open('rb') as f:
            s=os.fstat(f.fileno());
            if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<=cap:raise ValueError('Archivo regular acotado requerido.')
            b=f.read(cap+1)
            if len(b)!=s.st_size:raise ValueError('Archivo cambió durante lectura.')
            return b
    try:
        if a.mode=='template' and (not a.output or a.declarations or a.receipt) or a.mode=='build' and (not a.output or not a.declarations or a.receipt) or a.mode=='verify' and (not a.receipt or not a.declarations or a.output):raise ValueError('Argumentos incompatibles.')
        blobs=[read(path,cap) for path,cap in zip(a.inputs,package.LIMITS)]
        if a.mode=='template':data=core.canonical(core.template(*blobs));core.require(len(data)<=core.MAX_DECLARATIONS,'Plantilla fuera de límites.')
        elif a.mode=='build':data=core.build(*blobs,declarations_raw=read(a.declarations,core.MAX_DECLARATIONS))
        else:
            core.verify(*blobs,declarations_raw=read(a.declarations,core.MAX_DECLARATIONS),receipt_raw=read(a.receipt,core.MAX_DECLARATIONS));print('Recibo reproducido exactamente; declaración no autenticada.');return 0
        with a.output.open('xb') as f:f.write(data)
        print('Archivo local; declaraciones recibidas, no aprobación.')
    except (ValueError,OSError,TypeError,KeyError,RuntimeError) as e:p.exit(1,'Operación rechazada: '+str(e)[:300]+'\n')
    return 0
if __name__=='__main__':sys.exit(main())
