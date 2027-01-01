"""Static local pilot packaging contract check; no Docker/network required.
This is not nginx/Compose binary syntax validation or a container runtime test.
"""
import ast
from importlib import metadata
import json
from pathlib import Path
import re
import runpy
import sys

ROOT=Path(__file__).resolve().parents[1]
MIB=1024*1024


def require(condition,message):
    if not condition:raise RuntimeError(message)


def declared_limits(root=ROOT):
    # Read exact source of backend limits without executing/importing it.
    config=ast.parse((root/'backend/app/core/config.py').read_text())
    max_file=None
    for item in ast.walk(config):
        if isinstance(item,ast.AnnAssign) and isinstance(item.target,ast.Name) and item.target.id=='max_file_size':
            max_file=_number(item.value,{'MIB':MIB})
    require(max_file is not None,'Could not determine configured certificate default.')
    tree=ast.parse((root/'backend/app/core/upload_admission.py').read_text())
    assignments={t.id:n.value for n in tree.body if isinstance(n,ast.Assign) for t in n.targets if isinstance(t,ast.Name)}
    routes=assignments['ROUTE_LIMITS'];require(isinstance(routes,ast.Dict),'ROUTE_LIMITS must remain a literal dict.')
    limits={ast.literal_eval(k):_number(v,{'MIB':MIB,'settings.max_file_size':max_file}) for k,v in zip(routes.keys,routes.values)}
    return limits,_number(assignments['FALLBACK_LIMIT'],{'MIB':MIB})


def _number(node,values):
    if isinstance(node,ast.Constant) and type(node.value) is int:return node.value
    if isinstance(node,ast.Name) and node.id in values:return values[node.id]
    if isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name):
        key=node.value.id+'.'+node.attr
        if key in values:return values[key]
    if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Mult,ast.Add)):
        a,b=_number(node.left,values),_number(node.right,values)
        return a*b if isinstance(node.op,ast.Mult) else a+b
    raise RuntimeError('Nonliteral route cap: review/update packaging checker.')


def package_name(name):return re.sub(r'[-_.]+','-',name).lower()


def pins(path):
    result={}
    for line in path.read_text().splitlines():
        line=line.split('#',1)[0].strip()
        if not line:continue
        match=re.fullmatch(r'([A-Za-z0-9_.-]+)(?:\[[A-Za-z0-9_,.-]+\])?==([^\s;]+)',line)
        require(match is not None,f'Non-exact dependency pin in {path.name}.')
        name,version=package_name(match.group(1)),match.group(2)
        require(name not in result,f'Duplicate dependency pin in {path.name}.')
        result[name]=version
    return result


def check(root=ROOT,check_installed=False):
    compose=json.loads((root/'compose.pilot.json').read_text());services=compose['services']
    require(set(services)=={'api','web'},'Pilot must contain only API and web.')
    api,web=services['api'],services['web']
    require(not api.get('ports') and web.get('ports')==['127.0.0.1:8080:8080'],'Only web loopback port 8080 may be published.')
    require(compose.get('networks')=={'pilot_private':{'internal':True},'pilot_ingress':{'driver':'bridge','driver_opts':{'com.docker.network.bridge.host_binding_ipv4':'127.0.0.1'}}},'Require private API network and loopback-default web ingress bridge.')
    require(not compose.get('volumes') and not compose.get('secrets'),'No persistent volumes or secret mounts by default.')
    for name,service in services.items():
        require(service.get('platform')=='linux/amd64',f'{name} platform must match tested lock.')
        require(service.get('user')=='10001:10001' and service.get('read_only') is True,f'{name} must be nonroot/read-only.')
        require(service.get('cap_drop')==['ALL'] and 'no-new-privileges:true' in service.get('security_opt',[]),f'{name} privilege restrictions missing.')
        expected_networks=['pilot_private'] if name=='api' else ['pilot_private','pilot_ingress']
        require(service.get('networks')==expected_networks and not service.get('volumes') and not service.get('privileged') and not service.get('network_mode') and not service.get('env_file'),f'{name} has unexpected host/volume access.')
        require(service.get('logging')=={'driver':'none'} and service.get('restart')=='no',f'{name} persistent logging/restart not disabled.')
        require(service.get('init') is True and service.get('pids_limit',0)>0 and service.get('ulimits',{}).get('core')=={'soft':0,'hard':0},f'{name} process/core bounds missing.')
        require(service.get('mem_limit') and service.get('memswap_limit')==service.get('mem_limit') and service.get('cpus'),f'{name} memory/CPU bounds missing.')
        require(len(service.get('tmpfs',[]))==1 and all(x in service['tmpfs'][0] for x in ('/tmp:','noexec','nosuid','nodev','size=')),f'{name} bounded scratch missing.')
        require(service.get('healthcheck',{}).get('test'),f'{name} health check missing.')
    require(api['environment']=={'ARCHITECT_MAX_DOCUMENT_REQUESTS':'${ARCHITECT_MAX_DOCUMENT_REQUESTS:-1}',
                                 'ARCHITECT_IFC_MAX_KERNELS':'${ARCHITECT_IFC_MAX_KERNELS:-1}',
                                 'ARCHITECT_WORKSPACE_SERVER_ENABLED':'false','ARCHITECT_WORKSPACE_V2_SERVER_ENABLED':'false','DEBUG':'false',
                                 'DATABASE_URL':'sqlite:////tmp/arquitect-pilot.sqlite'},'Unexpected API environment/remote workspace configuration.')
    require(api['mem_limit']=='${ARCHITECT_API_MEMORY:-8g}' and api['cpus']=='${ARCHITECT_API_CPUS:-2.0}','Review documented API resource defaults.')
    require(web['depends_on']=={'api':{'condition':'service_healthy'}},'Proxy must wait for API health.')
    api_docker=(root/'deploy/pilot/api.Dockerfile').read_text();web_docker=(root/'deploy/pilot/web.Dockerfile').read_text()
    require('USER 10001:10001' in api_docker and 'USER 10001:10001' in web_docker,'Dockerfile nonroot runtime missing.')
    require('python-requirements.lock' in api_docker and '--no-deps --only-binary=:all:' in api_docker and 'pip check' in api_docker,'Python exact lock installation missing.')
    require('tesseract-ocr-spa' in api_docker and 'grep -qx spa' in api_docker,'Spanish OCR language missing.')
    require('npm ci' in web_docker and 'package-lock.json' in web_docker and 'frontend/index.html frontend/vite.config.mjs' in web_docker,'NPM lock/CSP build configuration missing.')
    require('REACT_APP_ENABLE_SERVER_WORKSPACE=false' in web_docker and 'REACT_APP_ENABLE_SERVER_WORKSPACE_V2=false' in web_docker,
            'Private workspace panels must remain disabled in the pilot build.')
    require('COPY backend/main.py' in api_docker and 'large_ifc_main.py' not in api_docker,
            'Dedicated large IFC server must not be packaged in the pilot API entrypoint.')
    require(all('LABEL org.opencontainers.image.revision=${ARCHITECT_PILOT_REVISION}' in d for d in (api_docker,web_docker)),'Missing operator revision labels.')
    require('ENTRYPOINT ["nginx"]' in web_docker and 'ENTRYPOINT ["python", "pilot_entrypoint.py"]' in api_docker,'Unexpected image entrypoint.')
    ignore=(root/'.dockerignore').read_text().splitlines()
    require('**' in ignore and '!backend/app/**' in ignore and '!frontend/src/**' in ignore and '!frontend/public/**' in ignore and '**/.env' in ignore and '**/node_modules/**' in ignore,'Docker context allowlist missing.')
    require(not any(line in ignore for line in ('!backend/**','!**','!.git/**','!examples/**')),'Docker context too broad.')
    locked=pins(root/'deploy/pilot/python-requirements.lock');declared=pins(root/'backend/requirements.txt')
    require(all(locked.get(name)==version for name,version in declared.items()),'Python lock drift from direct requirements.')
    if check_installed:
        for name,version in locked.items():require(metadata.version(name)==version,f'Installed dependency drift: {name}.')
    npm=json.loads((root/'frontend/package.json').read_text());lock=json.loads((root/'frontend/package-lock.json').read_text())
    require(lock['lockfileVersion']==3 and lock['packages']['']['dependencies']==npm['dependencies'] and lock['packages']['']['devDependencies']==npm['devDependencies'],'NPM lock drift from package.json.')
    nginx=(root/'deploy/pilot/nginx.conf').read_text();proxy=(root/'deploy/pilot/nginx-proxy.conf').read_text()
    expected,fallback=declared_limits(root)
    entries=re.findall(r'location ~ \^(/api/v1/[a-z0-9/-]+)\(/\|\$\) \{ client_max_body_size (\d+)m; include /etc/nginx/pilot-proxy\.conf; \}',nginx)
    mapped={path:int(num)*MIB for path,num in entries}
    require(len(entries)==len(mapped) and mapped==expected,'Nginx ingress caps no longer match backend route limits.')
    require([len(p) for p,_ in entries]==sorted((len(p) for p,_ in entries),reverse=True),'Nginx regex location precedence is not longest-first.')
    require(mapped['/api/v1/plan-compiler/native-reissue/preview']==mapped['/api/v1/plan-compiler/native-reissue/export']==192*MIB,'Native reissue ingress must allow exact 192MiB aggregate.')
    require(f'location /api/v1/ {{ client_max_body_size {fallback//MIB}m;' in nginx and 'client_max_body_size 192m;' in nginx,'Fallback/overall body cap drift.')
    require('location = /api/v1/server-workspaces { return 404; }' in nginx and 'location ^~ /api/v1/server-workspaces/ { return 404; }' in nginx,'Workspace API must remain blocked.')
    require('location = /api/v2/server-workspaces { return 404; }' in nginx and 'location ^~ /api/v2/server-workspaces/ { return 404; }' in nginx,'V2 workspace API must remain blocked.')
    require('location = /api/v1/large-ifc { return 404; }' in nginx and 'location ^~ /api/v1/large-ifc/ { return 404; }' in nginx,'Dedicated large IFC API must remain blocked.')
    require(all(v in nginx for v in ('"127.0.0.1:8080" 1;','"localhost:8080" 1;','if ($pilot_host_ok = 0) { return 403; }','if ($pilot_origin_ok = 0) { return 403; }','if ($pilot_fetch_ok = 0) { return 403; }','try_files $uri $uri/ /index.html;','client_body_timeout 60s;')),'Proxy host/origin/SPA/timeout policy missing.')
    require(all(v in proxy for v in ('proxy_pass http://api:8000;','proxy_request_buffering off;','proxy_buffering off;','proxy_next_upstream off;','proxy_set_header Authorization "";','proxy_set_header Proxy-Authorization "";','proxy_set_header Cookie "";','proxy_set_header X-Forwarded-For "";','proxy_set_header X-Forwarded-Host "";','proxy_set_header X-Forwarded-Port "";','proxy_set_header X-Forwarded-Prefix "";','proxy_set_header X-Real-IP "";','proxy_set_header Forwarded "";','proxy_set_header X-Forwarded-Proto http;','proxy_hide_header Access-Control-Allow-Origin;','proxy_hide_header Set-Cookie;','proxy_read_timeout 600s;')),'Proxy streaming/private upstream/security/timeouts drift.')
    require("COPY --chown=node:node frontend/public/ ./public/" in web_docker and "COPY --from=builder /build/build/ /usr/share/nginx/html/" in web_docker,
            "Public assets no longer copied by pilot image.")
    training=runpy.run_path(str(root/"scripts/check_native_training_downloads.py"))["verify_directory"](root/"frontend/public")
    starter=runpy.run_path(str(root/"scripts/check_neutral_stationery_download.py"))
    neutral=starter["verify_directory"](root/"frontend/public")
    require(starter["verify"](starter["deterministic_zip"](starter["read_sources"](root)))==neutral,"Neutral starter static ZIP differs from exact original files.")
    return {'native_training_downloads':training,'neutral_stationery_download':neutral,'services':sorted(services),'host_port':'127.0.0.1:8080','native_ingress_mib':192,'route_caps':len(mapped),'python_pins':len(locked),'npm_lock_packages':len(lock['packages']),'checked_installed':check_installed}


if __name__=='__main__':
    try:print(json.dumps(check(check_installed='--check-installed' in sys.argv[1:]),indent=2))
    except (RuntimeError,KeyError,ValueError,OSError,metadata.PackageNotFoundError) as exc:
        print(f'Pilot packaging check failed: {exc}',file=sys.stderr);sys.exit(1)
