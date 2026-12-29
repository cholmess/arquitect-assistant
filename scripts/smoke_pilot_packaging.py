"""Local pilot smoke with bundled synthetic files; never starts a server.
Default: real backend ASGI app in process (no socket), optional --compose checks
an ALREADY RUNNING proxy at the fixed loopback URL. No external traffic.
"""
import argparse
import asyncio
import hashlib
import io
import json
from pathlib import Path
import re
import socket
import sys
import time
import zipfile

import httpx

ROOT=Path(__file__).resolve().parents[1]
MIB=1024*1024
PUBLIC=ROOT/'frontend/public'
DEMO='/examples/release-office-demo/'
LOOPBACK='http://127.0.0.1:8080'


def built_spa():
    root=ROOT/'frontend/build'
    html=(root/'index.html').read_text()
    scripts=re.findall(r'<script[^>]+src="(/[^"]+)"[^>]*></script>',html)
    assert scripts and all((root/path.lstrip('/')).is_file() for path in scripts)
    assert len(re.findall(r'<script\b',html))==len(scripts),'Unexpected inline script conflicts with pilot CSP.'
    assert not list(root.rglob('*.map')),'Unexpected source maps in pilot build.'
    for filename in ('configuration.json','demo-equipos.xlsx','demo-eett.docx','demo-equipos.dxf','demo-presupuesto.csv'):
        rel=Path(DEMO.lstrip('/'))/filename;assert (root/rel).read_bytes()==(PUBLIC/rel).read_bytes()
    return {'external_scripts':len(scripts),'inline_scripts':0,'source_maps':0,'synthetic_demo_assets_byte_exact':5}


def proxy_declared_oversize():
    # Send only headers, expect nginx's early 413; don't transmit 192 MiB or
    # rely on an HTTP client that insists on the declared body being present.
    with socket.create_connection(('127.0.0.1',8080),timeout=5) as sock:
        sock.sendall(b'POST /api/v1/plan-compiler/native-reissue/preview HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nConnection: close\r\nContent-Type: multipart/form-data; boundary=pilot\r\nContent-Length: 201326593\r\n\r\n')
        first=sock.recv(4096).split(b'\r\n',1)[0]
        assert b' 413 ' in first,first
    return 413


async def await_loopback_ready(client, seconds=20):
    """Allow bounded host port publication readiness, not skipped HTTP checks."""
    deadline=time.monotonic()+seconds
    last='no attempt'
    while True:
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise RuntimeError(f'Host loopback health not ready at {LOOPBACK} after {seconds}s ({last}).')
        try:
            r=await asyncio.wait_for(client.get('/health',timeout=min(2,remaining)),timeout=min(2,remaining))
            if r.status_code==200 and r.json().get('status')=='healthy':
                return r
            last=f'HTTP {r.status_code} without healthy status'
        except (httpx.TransportError,asyncio.TimeoutError,ValueError,AttributeError) as exc:
            last=type(exc).__name__
        await asyncio.sleep(min(.5,max(0,deadline-time.monotonic())))


async def smoke(use_proxy=False):
    if use_proxy:
        client=httpx.AsyncClient(base_url=LOOPBACK,trust_env=False,timeout=30,follow_redirects=False)
    else:
        sys.path.insert(0,str(ROOT/'backend'))
        from main import app
        client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://asgi-local-pilot',trust_env=False,timeout=30)
    async with client:
        health=await await_loopback_ready(client) if use_proxy else await client.get('/health')
        assert health.status_code==200 and health.json()['status']=='healthy'
        remote=await client.get('/api/v1/server-workspaces/pilot');assert remote.status_code==404
        if use_proxy:
            home=await client.get('/');deep=await client.get('/proyectos')
            assert home.status_code==deep.status_code==200 and home.content==deep.content
            assert home.headers.get('content-security-policy') and home.headers.get('cache-control')=='no-store'
            assert (await client.get('/health',headers={'Host':'not-local.invalid:8080'})).status_code==403
            assert (await client.get('/health',headers={'Origin':'https://not-local.invalid'})).status_code==403
            assert (await client.get('/health',headers={'Sec-Fetch-Site':'cross-site'})).status_code==403
            assert 'access-control-allow-origin' not in (await client.get('/health',headers={'Origin':LOOPBACK})).headers
            oversize=proxy_declared_oversize()
        else:
            r=await client.post('/api/v1/plan-compiler/native-reissue/preview',headers={'Content-Length':str(192*MIB+1),'Content-Type':'multipart/form-data; boundary=pilot'},content=b'')
            assert r.status_code==413,r.text;oversize=r.status_code
        async def asset(name):
            if use_proxy:
                r=await client.get(DEMO+name);assert r.status_code==200;return r.content
            return (PUBLIC/DEMO.strip('/')/name).read_bytes()
        cfg=json.loads(await asset('configuration.json'))
        for change in cfg['contract']['changes']:change['required_roles'].append('native_dxf')
        cfg['mappings']['demo-equipos.dxf']={'role':'native_dxf','layout':'Model','block':'DEMO_EQUIPMENT','id_tag':'ID','aliases':{},
            'fields':{c['field']:{'attribute_tag':'MODEL','unit_tag':'UNIT'} for c in cfg['contract']['changes']}}
        docs=[('files',(name,await asset(name),'application/octet-stream')) for name in cfg['mappings']]
        form={'contract':json.dumps(cfg['contract']),'mappings':json.dumps(cfg['mappings'])}
        preview=await client.post('/api/v1/release-closure/preview',files=docs,data=form)
        assert preview.status_code==200,preview.text
        result=preview.json();assert not result['blockers'] and len(result['proposals'])==4,result
        approval={'preview_sha256':result['preview_sha256'],'approved_proposal_ids':[p['proposal_id'] for p in result['proposals']]}
        exported=await client.post('/api/v1/release-closure/export',files=docs,data={**form,'confirmation':json.dumps(approval)})
        assert exported.status_code==200,exported.text
        with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
            evidence=json.loads(z.read('closure-evidence.json'))
            for name,entry in evidence['outputs'].items():assert hashlib.sha256(z.read('copies/'+name)).hexdigest()==entry['sha256']
            assert not evidence['verification']['blockers'] and not evidence['verification']['proposals']
        assert (await client.get('/health')).status_code==200
        return {'mode':'actual loopback proxy' if use_proxy else 'in-process ASGI; no Docker/proxy',
                'health':health.status_code,'workspace_disabled':remote.status_code,'native_declared_oversize':oversize,
                'synthetic_csv_xlsx_docx_dxf_verified_outputs':len(evidence['outputs']),'exact_verified_proposals':len(result['proposals'])}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--compose',action='store_true',help='Explicitly test already-running loopback pilot; never launches it.');p.add_argument('--check-build',action='store_true')
    a=p.parse_args();report=asyncio.run(smoke(a.compose))
    if a.check_build:report['spa_build']=built_spa()
    print(json.dumps(report,indent=2))
