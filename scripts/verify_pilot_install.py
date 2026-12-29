"""Read-only office IT preflight / running verification; never starts containers.

Uses only stdlib, Git and local Docker Compose. No external requests, secrets,
database reads, or customer data. Run on the trusted local Docker host.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
DEMO=Path('frontend/public/examples/retail-mep-pilot/retail-mep-pilot.zip')
HTTP_DEMO='/examples/retail-mep-pilot/retail-mep-pilot.zip'
MAX_DEMO=64*1024*1024
REV=re.compile(r'[0-9a-f]{40}\Z')
BUILD_ROOTS=('backend/app/','frontend/src/','frontend/public/','deploy/pilot/')


def require(value,message):
    if not value:raise RuntimeError(message)


def run(*args,timeout=20):
    # Never display command stderr or environment; diagnostics are fixed text.
    try:
        return subprocess.run(args,cwd=ROOT,check=True,capture_output=True,text=True,
                              timeout=timeout).stdout.strip()
    except (OSError,subprocess.SubprocessError) as exc:
        raise RuntimeError(f'Required local command failed: {args[0]} {args[1] if len(args)>1 else ""}') from exc


def checkout_revision():
    revision=run('git','rev-parse','HEAD')
    require(REV.fullmatch(revision),'Expected full Git revision.')
    require(not run('git','status','--porcelain','--untracked-files=all'),
            'Checkout has tracked/untracked changes. Use a fresh clean checkout.')
    # Ignored files can still enter the Docker context allowlisted source trees.
    # Reject all ignored additions there except Python bytecode excluded by .dockerignore.
    ignored=run('git','ls-files','--others','--ignored','--exclude-standard','--',*BUILD_ROOTS)
    require(not any('/__pycache__/' not in '/'+p and not p.endswith('.pyc') for p in ignored.splitlines()),
            'Ignored extras in application build source trees. Use a fresh clean checkout.')
    return revision


def local_docker():
    disallowed=('DOCKER_HOST','DOCKER_CONTEXT','COMPOSE_FILE','COMPOSE_PROJECT_NAME','COMPOSE_PROFILES','COMPOSE_ENV_FILES')
    require(not any(os.environ.get(k) for k in disallowed),'Unset Docker/Compose routing overrides.')
    require(not (ROOT/'.env').exists(),'Use a fresh checkout without a root .env.')
    context=run('docker','context','show')
    require(re.fullmatch(r'[A-Za-z0-9_.-]+',context),'Unexpected Docker context name.')
    endpoint=run('docker','context','inspect',context,'--format','{{.Endpoints.docker.Host}}')
    require(endpoint.startswith('unix:///') or endpoint.startswith('npipe:////./pipe/'),
            'Docker context is not a local socket. Do not use SSH/TCP remote Docker.')
    docker=('docker','--context',context)
    version=run(*docker,'version','--format','{{.Server.Version}}')
    match=re.match(r'(\d+)\.',version)
    require(match and int(match[1])>=28,'Docker Engine 28+ required for loopback binding safety.')
    info=run(*docker,'info','--format','{{.OSType}} {{.Architecture}} {{.MemTotal}} {{.NCPU}}').split()
    require(len(info)==4 and info[0]=='linux' and info[1] in ('x86_64','amd64'),
            'Use the tested Linux amd64 Docker engine; emulation not verified.')
    memory,cores=int(info[2]),int(info[3])
    compose=(*docker,'compose','-f','compose.pilot.json')
    run(*compose,'config','--quiet')
    return docker,compose,{'engine':version,'linux_amd64':True,'engine_memory_gib':round(memory/(1024**3),1),
                           'engine_cpus':cores,'recommended_10gib_3cpu_available':memory>=10*1024**3 and cores>=3}


def get_loopback(path,cap):
    # Direct fixed local connection, no proxies, redirects or dynamic host.
    conn=http.client.HTTPConnection('127.0.0.1',8080,timeout=10)
    try:
        conn.request('GET',path,headers={'Connection':'close'})
        resp=conn.getresponse()
        require(resp.status==200 and resp.getheader('Cache-Control')=='no-store','Loopback health/demo failed.')
        content=resp.read(cap+1)
        require(len(content)<=cap,'Loopback response exceeds expected cap.')
        return content
    finally:conn.close()


def verify_running(docker,compose,revision):
    require(run(*compose,'port','web','8080')=='127.0.0.1:8080','Web is not published at exact loopback port.')
    image_ids={}
    for service,networks in (('api',1),('web',2)):
        cid=run(*compose,'ps','-q',service)
        require(re.fullmatch(r'[0-9a-f]{12,64}',cid),'Expected exactly one running pilot service.')
        image=run(*docker,'inspect','--format','{{.Image}}',cid)
        require(re.fullmatch(r'sha256:[0-9a-f]{64}',image),'Unexpected image ID.')
        require(run(*docker,'image','inspect','--format','{{index .Config.Labels "org.opencontainers.image.revision"}}',image)==revision,
                f'{service} revision label does not match checkout. Rebuild reviewed exact source.')
        require(run(*docker,'inspect','--format','{{.State.Health.Status}}',cid)=='healthy',f'{service} not healthy.')
        require(run(*docker,'inspect','--format','{{len .NetworkSettings.Networks}}',cid)==str(networks),'Unexpected network membership count.')
        ports=run(*docker,'inspect','--format','{{range $p,$m := .NetworkSettings.Ports}}{{range $m}}{{.HostIp}}:{{.HostPort}}{{end}}{{end}}',cid)
        require(ports==('' if service=='api' else '127.0.0.1:8080'),'Unexpected published ports.')
        image_ids[service]=image
    langs=run(*compose,'exec','-T','api','tesseract','--list-langs').splitlines()
    require({'eng','spa'}<=set(langs),'Running API missing English/Spanish OCR packs.')
    health=json.loads(get_loopback('/health',65536))
    require(health.get('status')=='healthy','API health not healthy.')
    source=ROOT/DEMO
    require(source.is_file() and 0<source.stat().st_size<=MAX_DEMO,'Bundled synthetic ZIP missing or oversized.')
    actual=get_loopback(HTTP_DEMO,MAX_DEMO)
    require(actual==source.read_bytes(),'Served synthetic demo differs from clean checkout.')
    return {'running_revision_labels_match':True,'image_ids':image_ids,'health':'healthy','ocr_languages':['eng','spa'],
            'synthetic_demo_sha256':hashlib.sha256(actual).hexdigest(),'published_port':'127.0.0.1:8080'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--running',action='store_true',help='Additionally inspect an already running local pilot.')
    args=p.parse_args()
    try:
        revision=checkout_revision()
        docker,compose,host=local_docker()
        result={'checkout_revision':revision,'local_docker_preflight':host,
                'revision_label_is_declaration_not_signed_attestation':True}
        if args.running:result.update(verify_running(docker,compose,revision))
        else:result['build_command']=f'docker compose -f compose.pilot.json build --build-arg ARCHITECT_PILOT_REVISION={revision}'
        print(json.dumps(result,indent=2))
        return 0
    except (RuntimeError,ValueError,OSError) as exc:
        print(f'Pilot verification failed: {exc}',file=sys.stderr)
        return 2


if __name__=='__main__':sys.exit(main())
