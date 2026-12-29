"""Offline operator: explicit exact plan, assembly, separately reproduced receipt."""
import argparse,json,os,resource,stat,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def read_regular(path,cap,require):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC),'rb') as f:
        info=os.fstat(f.fileno());require(stat.S_ISREG(info.st_mode) and 0<info.st_size<=cap,'Se requiere archivo regular acotado.')
        def signature(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        b=f.read(cap+1)
        # Reject same-length concurrent edits and pathname replacement
        # during read, not merely size-changing mutations. No guarantee
        # is made about the source path after this captured read.
        require(len(b)==info.st_size and signature(info)==signature(os.fstat(f.fileno()))==signature(path.stat()),'Archivo cambió durante lectura.')
        return b

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    for name in ('plan','assemble','verify'):
        q=sub.add_parser(name);q.add_argument('previous',type=Path);q.add_argument('contract',type=Path);q.add_argument('delta',type=Path)
        q.add_argument('--retire',type=Path,help='Explicit reviewed [level,discipline] removals only.');q.add_argument('--output',type=Path,required=True)
        if name!='plan':q.add_argument('--plan',type=Path,required=True);q.add_argument('--confirm',required=True)
        if name=='verify':q.add_argument('--full',type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith('linux'):p.error('Local bounded Linux operator only.')
    resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
    sys.path.insert(0,str(ROOT/'backend'));from app.core import contract_full_operator as op, contract_full_reissue as core
    def read(path,cap):return read_regular(path,cap,core.require)
    try:
        core.require(not os.path.lexists(a.output),'Salida ya existe.')
        inputs=(read(a.previous,core.MAX_ARCHIVE),read(a.contract,core.MAX_CONTRACT),read(a.delta,core.MAX_ARCHIVE),read(a.retire,op.MAX_RETIRE) if a.retire else None)
        if a.mode=='plan':data=op.plan(*inputs)
        elif a.mode=='assemble':data=op.assemble(*inputs,read(a.plan,op.MAX_PLAN),a.confirm)
        else:data=op.verify(*inputs,read(a.plan,op.MAX_PLAN),a.confirm,read(a.full,core.MAX_ARCHIVE))
        # Stage only the requested derivative in the chosen destination;
        # publish an exclusive complete inode without overwrite. No source is
        # copied and handled failures remove staging.
        fd,tmp=tempfile.mkstemp(prefix='.contract-output-',dir=a.output.parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
            os.link(tmp,a.output,follow_symlinks=False)
        finally:os.unlink(tmp)
        if a.mode=='plan':
            d=json.loads(data);r=d['review'];print('Revisión documental: '+r['baseline_revision']+' → '+r['current_revision'])
            for row in r['actions']:print(row['level']+' / '+row['discipline']+': '+row['action'])
            print('Retiro(s) explícito(s) pendiente(s): '+json.dumps([x for x in r['retirement_required'] if x not in r['explicit_retirement']],ensure_ascii=False))
            print('Confirmación exacta: '+d['operator_confirmation_sha256'] if r['can_export'] else 'No ensamblable hasta revisar los retiros y preparar un plan nuevo.')
        else:print('Salida local de revisión documental; no emitido ni aprobado.')
        print(f'CPU s: {resource.getrusage(resource.RUSAGE_SELF).ru_utime+resource.getrusage(resource.RUSAGE_SELF).ru_stime:.3f}; peak RSS KiB: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}')
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:p.exit(1,'Operación rechazada: '+str(e)[:240]+'\n')
    return 0
if __name__=='__main__':sys.exit(main())
