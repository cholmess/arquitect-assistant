import json
import pytest
from fastapi.testclient import TestClient
from app.core import document_review_declarations as core,release_review_package as package,release_ledger as ledger,issue_gate,cad_execution
from tests.test_release_review_package import inputs

@pytest.fixture(scope='module')
def archive():return package.build(*inputs()[0])

def completed(a):
    t=core.archive_template(a)
    for r in t['rows']:
        r.update(reviewer_declared='Synthetic reviewer',date_declared='2026-12-29',decision='pending',note='Pending human review',evidence_ref_declared='Notebook row 1',evidence_locators_declared=r['source_locators'][:1])
    return core.canonical(t)

def test_actual_archive_worker_and_exact_declaration_hash(archive,monkeypatch):
    from main import app
    d=completed(archive);expected=core.archive_build(archive,d)
    monkeypatch.setattr(core,'archive_template',lambda *a:pytest.fail('parsed in web process'))
    monkeypatch.setattr(core,'archive_build',lambda *a:pytest.fail('parsed in web process'))
    c=TestClient(app);p='/api/v1/release-ledger/document-review-'
    r=c.post(p+'template',files={'archive':('review.zip',archive)});assert r.status_code==200,r.text[:200]
    assert r.json()['baseline']['review_archive']['archive_sha256']==ledger.closure.sha(archive)
    assert r.headers['cache-control']=='no-store'
    r=c.post(p+'build',files={'archive':('review.zip',archive),'declarations':('decl.json',d)});assert r.status_code==200,r.text[:200]
    assert r.json()==expected and r.json()['professional_approval'] is False
    for path,files in [('template',[('archive',('review.zip',archive)),('archive',('other.zip',archive))]),('build',[('archive',('review.zip',archive)),('declarations',('decl.json',d)),('extra',('x',b'x'))])]:
        assert c.post(p+path,files=files).status_code==422

def test_stale_archive_and_tampering_rejected(archive):
    d=completed(archive);other=package.build(*inputs()[0]);assert other!=archive
    with pytest.raises(ValueError):core.archive_build(other,d)
    with pytest.raises(ValueError):core.archive_template(archive+b'\n')
    dec=json.loads(d);dec['baseline']['review_archive']['archive_sha256']='0'*64
    with pytest.raises(ValueError):core.archive_build(archive,core.canonical(dec))
    c,g,r,m,_=inputs()[0];blocked=package.build(*inputs((c,g,r,m.replace(b'A101,B',b'A101,A')))[0])
    with pytest.raises(ValueError):core.archive_template(blocked)

def test_route_caps_narrow_and_transport_limits():
    from app.core.upload_admission import ROUTE_LIMITS,MIB
    assert ROUTE_LIMITS['/api/v1/release-ledger/document-review-template']==43*MIB
    assert ROUTE_LIMITS['/api/v1/release-ledger/document-review-build']==45*MIB
    assert ROUTE_LIMITS['/api/v1/release-ledger/review-archive-replay']==43*MIB
    assert cad_execution.ledger_limits('document_review_build')==(42*MIB,2*MIB)
    with pytest.raises(ValueError):cad_execution.run('document_review_build',{},[b'x',b'x'*(2*MIB+1)])


def test_pilot_route_body_cap_precedence_matches_admission():
    import re
    from pathlib import Path
    config=(Path(__file__).resolve().parents[2]/"deploy/pilot/nginx.conf").read_text()
    routes=re.findall(r"location ~ (\S+) \{ client_max_body_size (\d+)m;",config)
    for endpoint,limit in (("document-review-template",43),("document-review-build",45),("review-archive-replay",43),("build",30)):
        path="/api/v1/release-ledger/"+endpoint
        assert next(int(cap) for pattern,cap in routes if re.search(pattern,path))==limit
