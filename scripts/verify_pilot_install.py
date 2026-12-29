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
PRIVATE_NETWORK='arquitect-local-pilot_pilot_private'
INGRESS_NETWORK='arquitect-local-pilot_pilot_ingress'
RUNTIME_FORMAT=(
    '{"user":{{json .Config.User}},"read_only":{{json .HostConfig.ReadonlyRootfs}},'
    '"privileged":{{json .HostConfig.Privileged}},"cap_drop":{{json .HostConfig.CapDrop}},'
    '"security_opt":{{json .HostConfig.SecurityOpt}},"bind_count":{{len .HostConfig.Binds}},'
    '"mount_types":"{{range .Mounts}}{{.Type}}:{{.Destination}};{{end}}",'
    '"log_driver":{{json .HostConfig.LogConfig.Type}},"restart":{{json .HostConfig.RestartPolicy.Name}},'
    '"memory":{{json .HostConfig.Memory}},"swap":{{json .HostConfig.MemorySwap}},'
    '"pids":{{json .HostConfig.PidsLimit}}}'
)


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


def verify_runtime_policy(docker,cid,service):
    # Select only nonsensitive runtime fields; never inspect container env,
    # mount source paths, application logs or full Docker configuration.
    flags=json.loads(run(*docker,'inspect','--format',RUNTIME_FORMAT,cid))
    require(flags.get('user')=='10001:10001' and flags.get('read_only') is True
            and flags.get('privileged') is False and flags.get('cap_drop')==['ALL']
            and any(v in ('no-new-privileges:true','no-new-privileges') for v in flags.get('security_opt') or []),
            f'{service} runtime security differs from the pilot profile.')
    require(flags.get('bind_count')==0 and flags.get('mount_types') in ('','tmpfs:/tmp;')
            and flags.get('log_driver')=='none' and flags.get('restart')=='no',
            f'{service} runtime persistence/restart differs from the pilot profile.')
    require(type(flags.get('memory')) is int and flags['memory']>0 and flags.get('swap')==flags['memory']
            and flags.get('pids')==(128 if service=='api' else 64),
            f'{service} runtime memory/process ceilings differ from the pilot profile.')
    names=set(run(*docker,'inspect','--format','{{range $n,$v := .NetworkSettings.Networks}}{{$n}} {{end}}',cid).split())
    expected={PRIVATE_NETWORK} if service=='api' else {PRIVATE_NETWORK,INGRESS_NETWORK}
    require(names==expected,f'{service} runtime network identity differs from the pilot profile.')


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
        verify_runtime_policy(docker,cid,service)
        image_ids[service]=image
    require(run(*docker,'network','inspect','--format','{{.Internal}} {{.Driver}}',PRIVATE_NETWORK)=='true bridge',
            'API private Docker network is not internal-only.')
    require(run(*docker,'network','inspect','--format','{{.Internal}} {{.Driver}} {{index .Options "com.docker.network.bridge.host_binding_ipv4"}}',INGRESS_NETWORK)=='false bridge 127.0.0.1',
            'Web ingress Docker network does not retain loopback-default binding.')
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
        else:
            # Pin the reviewed socket context in copyable commands instead of
            # resolving a possibly changed active context at build/start time.
            prefix=' '.join(compose)
            result['build_command']=f'{prefix} build --build-arg ARCHITECT_PILOT_REVISION={revision}'
            result['start_command']=f'{prefix} up -d --no-build --wait --wait-timeout 90'
        print(json.dumps(result,indent=2))
        return 0
    except (RuntimeError,ValueError,OSError) as exc:
        print(f'Pilot verification failed: {exc}',file=sys.stderr)
        return 2


if __name__=='__main__':sys.exit(main())
