"""Read-only local operator environment preflight (not Docker, no start/install/network)."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import re
import resource
import shlex
import selectors
import signal
import time
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCK = Path("deploy/pilot/python-requirements.lock")
ROOTS = ("backend", "scripts", str(LOCK))
REV = re.compile(r"[a-f0-9]{40}\Z", re.ASCII)
VERSION = (3, 12, 16)
GIB = 1024**3
# Conservative recommendation, not a measured job guarantee: launcher plus
# isolated native worker each have a 3 GiB virtual address-space ceiling.
MIN_HOST = 8 * GIB
MIN_AVAILABLE = 4 * GIB
MIN_CPUS = 2
SYSTEM_BIN = Path("/usr/bin")
CHILD_ENV = {"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","LC_ALL":"C.UTF-8"}
OUTPUT_CAP=4*1024*1024
PINS = re.compile(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)\Z", re.ASCII)


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def local_environment(env):
    # Only inspect names/presence, never print values. No proxy/remote launch,
    # alternate module/cache or Git checkout/config override is accepted.
    forbidden = {"PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE", "PYTHONSTARTUP",
                 "PYTHONPYCACHEPREFIX", "PYTHONINSPECT", "LD_PRELOAD", "LD_LIBRARY_PATH",
                 "SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY", "DOCKER_HOST", "DOCKER_CONTEXT",
                 "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}
    require(not any(v and (k.upper() in forbidden or k.upper().endswith("_PROXY")
                         or k.upper().startswith("GIT_") and k.upper() not in {"GIT_OPTIONAL_LOCKS"}
                         or k.upper().startswith("LD_AUDIT")) for k,v in env.items()),
            "Quita variables de proxy, SSH/remoto, Python, cargador o Git antes de ejecutar localmente.")
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site, "Ejecuta Python con -I -B -S (aislado, sin bytecode ni hooks de site).")


def executable(name):
    # Caller PATH cannot nominate an executable. Trusted installed OS path only.
    p=SYSTEM_BIN/name
    require(name in ("git","tesseract") and p.is_file() and not p.is_symlink()
            and not os.access(p,os.W_OK) and not os.access(p.parent,os.W_OK),
            "Herramienta local no disponible en ruta de sistema no modificable.")
    return str(p)


def run(*args, timeout=20, env=None):
    """Read-only commands with bounded stdout, suppressed stderr and reap."""
    require(Path(args[0]).is_absolute(),"Herramienta local requiere ruta absoluta.")
    child=None;completed=False
    try:
        child=subprocess.Popen(args,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,env=env or CHILD_ENV,start_new_session=True)
        deadline=time.monotonic()+timeout;output=bytearray()
        with selectors.DefaultSelector() as poll:
            poll.register(child.stdout,selectors.EVENT_READ)
            while True:
                remain=deadline-time.monotonic()
                require(remain>0 and poll.select(remain),"Comprobación local excede tiempo.")
                chunk=os.read(child.stdout.fileno(),65536)
                if not chunk:break
                require(len(output)+len(chunk)<=OUTPUT_CAP,"Salida de comprobación fuera de límites.")
                output.extend(chunk)
        require(child.wait(timeout=max(.001,deadline-time.monotonic()))==0,"Comprobación local no completada.")
        completed=True
        return bytes(output)
    except (OSError,subprocess.SubprocessError) as exc:
        raise RuntimeError("Comprobación local no completada: "+Path(args[0]).name) from exc
    finally:
        if child is not None:
            if not completed:
                try:os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                child.wait()
            child.stdout.close()


def git(*args):
    env={**CHILD_ENV,"GIT_OPTIONAL_LOCKS":"0","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
         "GIT_ATTR_NOSYSTEM":"1","GIT_NO_REPLACE_OBJECTS":"1","GIT_NO_LAZY_FETCH":"1","GIT_ALLOW_PROTOCOL":"","GIT_TERMINAL_PROMPT":"0"}
    return run(executable("git"),"--no-optional-locks","--no-replace-objects",
               "--git-dir="+str(ROOT/".git"),"--work-tree="+str(ROOT),"-c","core.fsmonitor=false",*args,env=env)


def object_digest(kind,raw):
    return hashlib.sha1(kind.encode()+b" "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def open_directory(path):
    # Anchor each directory against symlink substitution, starting from /.
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC|os.O_NOFOLLOW
    require(path.is_absolute() and ".." not in path.parts,"Ruta de checkout inválida.")
    fd=os.open("/",flags)
    try:
        for name in path.parts[1:]:
            other=os.open(name,flags,dir_fd=fd);os.close(fd);fd=other
        return fd
    except BaseException:
        os.close(fd);raise


def read_tracked(path,mode=None,cap=OUTPUT_CAP):
    require(not path.is_absolute() and ".." not in path.parts,"Ruta de fuente inesperada.")
    p=ROOT/path
    for item in [p,*p.parents]:
        if item==ROOT:break
        require(not item.is_symlink(),"Enlace simbólico en fuente de aplicación.")
    parent=open_directory(p.parent);fd=None;current=None
    sig=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_mode,x.st_nlink)
    try:
        st=os.stat(path.name,dir_fd=parent,follow_symlinks=False)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<=st.st_size<=cap,"Fuente regular acotada requerida.")
        require(mode is None or bool(st.st_mode&stat.S_IXUSR)==(mode=="100755"),"Permiso ejecutable de fuente distinto.")
        fd=os.open(path.name,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW,dir_fd=parent)
        require(sig(st)==sig(os.fstat(fd)),"Fuente cambió durante comprobación.")
        with os.fdopen(fd,"rb") as f:
            fd=None;raw=f.read(cap+1);opened=os.fstat(f.fileno())
        current=open_directory(p.parent)
        a,b=os.fstat(parent),os.fstat(current)
        require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino) and len(raw)==st.st_size
                and sig(st)==sig(opened)==sig(os.stat(path.name,dir_fd=current,follow_symlinks=False)),"Fuente cambió durante comprobación.")
        return raw
    finally:
        if fd is not None:os.close(fd)
        if current is not None:os.close(current)
        os.close(parent)


def source_blob(path,expected,mode=None):
    raw=read_tracked(path,mode)
    require(object_digest("blob",raw)==expected,"Bytes de fuente no coinciden con el commit revisado.")
    return len(raw)


def verified_tree(revision):
    # Validate raw commit and every referenced tree object hash; no replace
    # refs, index/stat-cache assumptions, filters, hooks or working-tree diff.
    raw=git("cat-file","commit",revision)
    require(object_digest("commit",raw)==revision,"Objeto de commit no reproduce SHA revisado.")
    first=raw.split(b"\n",1)[0]
    require(re.fullmatch(rb"tree [a-f0-9]{40}",first),"Árbol de commit inválido.")
    entries={};dirs=0;tree_bytes=0;deadline=time.monotonic()+60
    def walk(digest,prefix,depth):
        nonlocal dirs,tree_bytes
        dirs+=1;require(dirs<=2000 and depth<=32 and time.monotonic()<deadline,"Árbol de fuentes fuera de límites.")
        blob=git("cat-file","tree",digest);tree_bytes+=len(blob)
        require(tree_bytes<=OUTPUT_CAP and object_digest("tree",blob)==digest,"Árbol revisado no reproduce SHA.")
        pos=0;seen=set()
        while pos<len(blob):
            space=blob.find(b" ",pos);end=blob.find(b"\0",space+1)
            require(pos<space<end and end+21<=len(blob),"Entrada de árbol inválida.")
            mode=blob[pos:space].decode("ascii");name=blob[space+1:end].decode("utf-8")
            require(name not in ("",".","..",".git") and "/" not in name and name not in seen,"Nombre de árbol inválido.")
            seen.add(name);oid=blob[end+1:end+21].hex();path=prefix/name;pos=end+21
            require(mode in ("40000","100644","100755"),"Fuente de aplicación no regular en commit revisado.")
            if mode=="40000":walk(oid,path,depth+1)
            else:
                entries[str(path)]=(mode,oid);require(len(entries)<=2000,"Inventario de fuente fuera de límites.")
    walk(first[5:].decode("ascii"),Path(),0)
    return entries


def verify_checkout(expected):
    require(isinstance(expected,str) and REV.fullmatch(expected),"Proporciona SHA completo del commit revisado por la oficina.")
    gd=ROOT/".git"
    require(gd.is_dir() and not gd.is_symlink() and (gd/"objects").is_dir() and not (gd/"objects").is_symlink()
            and all(not (gd/p).is_symlink() for p in ("objects/info","objects/pack"))
            and not any(os.path.lexists(gd/p) for p in ("commondir","objects/info/alternates")),
            "Sólo checkout Git independiente local, sin almacén alternativo.")
    revision=git("rev-parse","HEAD").decode("ascii").strip()
    require(revision==expected,"HEAD no coincide con el commit revisado.")
    require(git("rev-parse","--show-object-format").strip()==b"sha1","Formato de repositorio no verificado.")
    require(not os.path.lexists(ROOT/".env"),"No se admite .env en la raíz del checkout.")
    # No --exclude-standard: catches ignored and untracked files together,
    # including artifacts outside source, without opening any of their bytes.
    require(not git("ls-files","--others","-z"),"Checkout no limpio: extras ignorados/no seguidos; prepara una copia nueva (Extras ignorados).")
    flags=git("ls-files","-v","-z").split(b"\0")
    require(all(not x or x.startswith(b"H ") for x in flags),"Índice con rutas omitidas o assume-unchanged.")
    tree=verified_tree(expected);index={}
    for item in git("ls-files","--stage","-z").split(b"\0"):
        if not item:continue
        info,filename=item.split(b"\t",1);mode,digest,stage=info.decode("ascii").split()
        name=filename.decode("utf-8")
        require(stage=="0" and name not in index,"Índice no limpio.")
        index[name]=(mode,digest)
    require(index==tree,"Índice no limpio; no coincide con commit revisado.")
    count=total=all_bytes=0
    for filename,(mode,digest) in tree.items():
        try:size=source_blob(Path(filename),digest,mode)
        except (OSError,RuntimeError) as e:raise RuntimeError("Checkout no limpio: bytes, tipo o ruta revisada no coinciden.") from e
        all_bytes+=size
        if any(filename==r or filename.startswith(r+"/") for r in ROOTS):
            count+=1;total+=size
        require(all_bytes<=32*1024*1024,"Inventario de fuente fuera de límites.")
    require(count>0,"No se encontró fuente de aplicación.")
    return {"checkout_revision":revision,"exact_application_files":count,"exact_application_bytes":total,
            "exact_tracked_files":len(tree),"exact_tracked_bytes":all_bytes}


def virtual_site():
    # CPython 3.12 -S deliberately leaves sys.prefix at the base interpreter,
    # so inspect the executable's venv layout without importing or running site.
    exe=Path(sys.executable)
    require(exe.is_absolute() and exe.parent.name=="bin","Usa intérprete del entorno virtual dedicado.")
    root=exe.parent.parent;fd=open_directory(root)
    try:
        mark=os.stat("pyvenv.cfg",dir_fd=fd,follow_symlinks=False)
        require(stat.S_ISREG(mark.st_mode) and mark.st_nlink==1 and mark.st_size<=16384,"Entorno virtual dedicado requerido.")
        conf=os.open("pyvenv.cfg",os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW,dir_fd=fd)
        with os.fdopen(conf,"rb") as f:
            st=os.fstat(f.fileno());require((st.st_dev,st.st_ino,st.st_size)==(mark.st_dev,mark.st_ino,mark.st_size),"Configuración de entorno cambió.")
            raw=f.read(16385);require(len(raw)==st.st_size,"Configuración de entorno cambió.")
    finally:os.close(fd)
    values=[line.split("=",1)[1].strip().lower() for line in raw.decode("utf-8").splitlines()
            if "=" in line and line.split("=",1)[0].strip().lower()=="include-system-site-packages"]
    require(values==["false"],"Entorno virtual debe excluir paquetes del sistema.")
    site=root/"lib"/f"python{VERSION[0]}.{VERSION[1]}"/"site-packages"
    fd=open_directory(site);os.close(fd)
    require(not any(x.name.lower().endswith(".pth") or x.name.lower().startswith(("sitecustomize","usercustomize"))
                    for x in site.iterdir()),"No se admiten hooks .pth/sitecustomize en el entorno dedicado.")
    # A sourceless sitecustomize in site root can execute at normal launcher
    # startup; also decline a cached form even if normally unused.
    cache=site/"__pycache__"
    require(not cache.exists() or not any(x.name.lower().startswith(("sitecustomize","usercustomize")) for x in cache.iterdir()),
            "No se admiten hooks de site en bytecode.")
    return site


def verify_python():
    require(sys.platform=="linux" and platform.machine().lower() in ("x86_64","amd64"),
            "Sólo entorno local Linux x86_64 verificado; Windows/ARM no admitidos por esta guía.")
    require(sys.implementation.name=="cpython" and sys.version_info[:3]==VERSION,
            "Usa CPython 3.12.16 del entorno revisado.")
    site=virtual_site()
    lock=read_tracked(LOCK,cap=64*1024)
    require(0<len(lock)<=64*1024, "Lock fuera de límites.")
    pins={}
    for line in lock.decode("ascii").splitlines():
        if not line or line.startswith("#"):continue
        m=PINS.fullmatch(line)
        require(m is not None, "Lock de dependencias inesperado.")
        name,version=m.groups();canonical=re.sub(r"[-_.]+","-",name).lower()
        require(canonical not in pins, "Dependencia duplicada en lock.")
        pins[canonical]=version
    actual={}
    extra=set()
    for dist in metadata.distributions(path=[str(site)]):
        name=dist.metadata.get("Name","")
        key=re.sub(r"[-_.]+","-",name).lower()
        if key in pins:
            require(key not in actual, "Metadatos de dependencia duplicados.")
            actual[key]=dist.version
        elif key:extra.add(key)
    missing=sorted(k for k,v in pins.items() if actual.get(k)!=v)
    require(not missing, "Versiones ausentes/distintas al lock revisado: "+", ".join(missing))
    return {"python":".".join(map(str,VERSION)),"architecture":"linux-x86_64",
            "exact_pinned_dependency_versions":len(pins),"lock_sha256":hashlib.sha256(lock).hexdigest(),
            "non_lock_distribution_names_count":len(extra),"version_metadata_not_binary_attestation":True}


def memory_cpu():
    # Host /proc is an observation, not proof of physical capacity, especially
    # under containers/quotas. Report cgroup v2 when visible, without assuming.
    m={}
    for line in Path("/proc/meminfo").read_text("ascii").splitlines():
        key,_,value=line.partition(":")
        if key in ("MemTotal","MemAvailable"):
            match=re.fullmatch(r"\s*([0-9]+) kB",value)
            require(match is not None, "Memoria Linux no verificable.")
            m[key]=int(match[1])*1024
    require(set(m)=={"MemTotal","MemAvailable"} and 0<m["MemAvailable"]<=m["MemTotal"], "Memoria Linux no verificable.")
    cpus=len(os.sched_getaffinity(0))
    require(cpus>0, "CPU Linux no verificable.")
    total,available=m["MemTotal"],m["MemAvailable"]
    quota_visible=False
    # Only the process's standard cgroup v2 path, when visible; do not probe
    # other processes, customer data, or arbitrary external paths.
    cg=Path("/sys/fs/cgroup")
    try:
        group=next(x[3:] for x in Path("/proc/self/cgroup").read_text("ascii").splitlines() if x.startswith("0::"))
        path=cg/group.lstrip("/")
        require(".." not in Path(group).parts,"Cgroup inválido.")
        for candidate in (path,*path.parents):
            if candidate==cg.parent:break
            if not candidate.is_relative_to(cg):break
            limit=(candidate/"memory.max").read_text("ascii").strip()
            if limit!="max":
                bound=int(limit);used=int((candidate/"memory.current").read_text("ascii").strip())
                total=min(total,bound);available=min(available,max(0,bound-used))
            quota,period=(candidate/"cpu.max").read_text("ascii").split()
            if quota!="max":cpus=min(cpus,int(quota)/int(period))
        quota_visible=True
    except (OSError,StopIteration,ValueError):
        pass
    hard=resource.getrlimit(resource.RLIMIT_AS)[1]
    require(hard==resource.RLIM_INFINITY or hard>=3*GIB, "Límite duro de espacio virtual inferior a 3 GiB.")
    return {"host_memory_gib":round(m["MemTotal"]/GIB,2),"host_available_gib":round(m["MemAvailable"]/GIB,2),
            "observed_effective_memory_gib":round(total/GIB,2),"observed_effective_available_gib":round(available/GIB,2),
            "observed_effective_cpus":round(cpus,2),"cgroup_v2_limits_visible":quota_visible,
            "recommended_capacity_observed":total>=MIN_HOST and available>=MIN_AVAILABLE and cpus>=MIN_CPUS}


IMPORT_PROBE="""import os,resource,sys
resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
roots=[os.path.realpath(x) for x in [*sys.path,sys.argv[1],sys.argv[2],"/usr/share/fonts","/usr/local/share/fonts"] if x]
def local_only(event,args):
    # ezdxf may try to create its absent font-cache directory. The fixed
    # /dev/null cache parent is not a directory; deny benign cache generation.
    if event=='os.mkdir' and isinstance(args[0],(str,bytes)) and os.path.realpath(os.fsdecode(args[0])).startswith('/dev/null/'):
        raise PermissionError('Read-only import probe: no font cache')
    if event.startswith(('socket.','subprocess.')) or event in ('os.system','os.posix_spawn','os.exec','os.fork','os.forkpty',
       'os.remove','os.rename','os.mkdir','os.rmdir','os.link','os.symlink','os.chmod','os.chown','os.truncate','os.utime','os.setxattr','os.removexattr'):
        raise RuntimeError('Unexpected network/start/write attempt during import probe')
    if event=='open':
        path,mode,flags=args
        if (flags is not None and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)) or (isinstance(mode,str) and any(x in mode for x in 'wax+')):
            raise RuntimeError('Unexpected write attempt during import probe')
        if isinstance(path,int):
            if path not in (0,1,2):raise RuntimeError('Unexpected descriptor during import probe')
        else:
            p=os.path.realpath(os.fsdecode(path))
            if not any(p==r or p.startswith(r+os.sep) for r in roots) and p not in ('/dev/null','/proc/cpuinfo','/proc/meminfo','/sys/fs/cgroup/memory.max','/sys/fs/cgroup/memory/memory.limit_in_bytes','/sys/fs/cgroup/cpu/cpu.cfs_quota_us','/sys/fs/cgroup/cpu/cpu.cfs_period_us','/sys/fs/cgroup/cpu.max','/etc/localtime','/etc/mime.types','/etc/httpd/mime.types','/etc/apache2/mime.types') and os.path.exists(p):
                raise RuntimeError('Unexpected external read during import probe')
sys.addaudithook(local_only)
sys.path.extend([sys.argv[1],sys.argv[2]])
import uvicorn,ezdxf,ifcopenshell,fitz,openpyxl,docx,reportlab
from app.local_work_order_portal import create_app
print('LOCAL_IMPORT_OK')
"""


def probe_imports():
    # Correct -I -B -S invocation means no startup hooks before audit.
    # The trusted native modules may bypass Python audit; this is NOT a sandbox.
    require(not os.path.lexists("/nonexistent"),"No se dispone de HOME ausente para comprobación de sólo lectura.")
    env={**CHILD_ENV,"HOME":"/nonexistent","XDG_CONFIG_HOME":"/dev/null","XDG_CACHE_HOME":"/dev/null","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1",
         "NUMEXPR_NUM_THREADS":"1","BLIS_NUM_THREADS":"1","VECLIB_MAXIMUM_THREADS":"1"}
    require(run(sys.executable,"-I","-B","-S","-c",IMPORT_PROBE,str(virtual_site()),str(ROOT/"backend"),timeout=45,env=env)
            .splitlines()[-1:]==[b"LOCAL_IMPORT_OK"],"Importaciones del operador no verificadas.")


def ocr_capability():
    # Optional: only local binary language metadata. No model/download or OCR.
    try:
        raw=run(executable("tesseract"),"--list-langs",timeout=10)
        lines=set(raw.decode("utf-8").splitlines())
        return {"tesseract_listed":True,"english":"eng" in lines,"spanish":"spa" in lines,
                "recognition_not_tested":True}
    except (RuntimeError,UnicodeError):
        return {"tesseract_listed":False,"english":False,"spanish":False,"recognition_not_tested":True}


def verify(expected,port):
    require(type(port) is int and 1024<=port<=65535,"Puerto local fuera de rango.")
    local_environment(os.environ)
    identity=verify_checkout(expected)
    python=verify_python()
    capacity=memory_cpu()
    probe_imports()
    require(verify_python()==python,"Entorno Python cambió durante preflight.")
    # Recheck HEAD and cleanliness after probe; the launch remains a separate
    # administrator action. Never attest future state or exact installed binaries.
    require(verify_checkout(expected)==identity,"Checkout cambió durante preflight.")
    result={**identity,**python,"capacity":capacity,"runtime_imports_ok":True,"optional_ocr":ocr_capability(),
            "service_started":False,"network_operations_requested":False,"customer_data_read":False,
            "trusted_local_host_and_browser_required":True,"port_availability_not_checked":True,
            "status":"local_preflight_observed" if capacity["recommended_capacity_observed"] else "capacity_review_required",
            "launch_after_admin_review":shlex.join([sys.executable,"-I","-B",str(ROOT/"scripts/documentary_work_order_portal.py"),"--enable-local-portal","--port",str(port)]),
            "operator_instructions":"Sólo mismo equipo/perfil limpio y origen sin service worker previo. Abre el enlace aleatorio de terminal; no compartir ni copiar a tickets. Ctrl+C, espera cierre, cierra pestaña/perfil y custodia descargas autorizadas. No usar proxy, túnel ni sesión remota. No implica seguridad, capacidad de trabajo ni aprobación garantizada."}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected-revision",required=True,help="SHA completo previamente revisado")
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    try:
        result=verify(a.expected_revision,a.port)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result["status"]=="local_preflight_observed" else 3
    except RuntimeError as exc:
        print(f"Preflight rechazado: {exc}",file=sys.stderr)
        return 2
    except (ValueError,UnicodeError,OSError,AttributeError):
        print("Preflight rechazado: entorno, archivo o metadatos no verificables.",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
