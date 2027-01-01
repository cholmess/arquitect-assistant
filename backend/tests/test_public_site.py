"""The gate of a published server: every route asks who is there before reading anything."""
import hashlib
import importlib
import sqlite3
import sys
import time

import pytest
from fastapi.testclient import TestClient

from app import office_admin, public_server
from app.api import shared_office as api
from app.core import public_site
from app.core.public_site import COOKIE
from tests.test_shared_office import HOUSE, Person

SITE, BASE = 'https://planos.ejemplo.cl', '/api/v1/shared-office'
KEY = 'clave del servidor'


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv(public_site.HOST, 'planos.ejemplo.cl')
    monkeypatch.setenv(api.FOLDER, str(tmp_path / 'datos' / 'oficina'))
    monkeypatch.setenv(api.SETUP, hashlib.sha256(KEY.encode()).hexdigest())
    monkeypatch.setenv('ARCHITECT_BACKUP_DIR', str(tmp_path / 'respaldos'))
    (tmp_path / 'respaldos').mkdir()
    monkeypatch.setattr(api, 'wake', lambda: None)
    api.office.cache_clear()
    before = sys.modules.pop('main', None)
    app = importlib.import_module('main').app
    sys.modules.pop('main')
    if before:
        sys.modules['main'] = before
    yield lambda: TestClient(app, base_url=SITE)
    api.office.cache_clear()


def open_office(site):
    browser = site()
    key = browser.post(BASE + '/offices', json={'name': 'Estudio Norte', 'person': 'Sofía', 'role': 'socio', 'setup': KEY}).json()['key']
    return browser, Person(browser, key), key


def api_routes():
    """Every route of the application, as its own documentation lists them."""
    import main
    return [(m.upper(), p) for p, item in main.app.openapi()['paths'].items() for m in item if p.startswith('/api/')]


def test_nothing_answers_to_a_stranger(site):
    stranger = site()
    routes = [r for r in api_routes() if r not in public_site.OPEN]
    assert len(routes) > 80
    for method, path in routes:
        r = stranger.request(method, path.replace('{', '').replace('}', ''))
        assert r.status_code == 401, (method, path, r.status_code)
    for path in ('/docs', '/openapi.json', '/', '/api/v2/server-workspaces/a'):
        assert stranger.get(path).status_code == 404
    assert stranger.get(BASE).json() == {'enabled': True, 'setup': True}
    assert stranger.post(BASE + '/offices', json={'name': 'A', 'person': 'B', 'role': 'socio', 'setup': 'otra'}).status_code == 403
    assert stranger.post(BASE + '/join', json={'invite': 'x' * 43}).status_code == 410


def test_only_https_from_its_own_address(site):
    c = site()
    for bad in ({'host': 'otro.cl'}, {'host': 'localhost'}, {'origin': 'https://otro.cl'}, {'origin': 'http://localhost:3000'}, {'origin': 'null'}, {'sec-fetch-site': 'cross-site'}, {'sec-fetch-site': 'same-site'}):
        assert c.get(BASE, headers=bad).status_code == 403, bad
    assert c.get('http://planos.ejemplo.cl' + BASE).status_code == 403
    assert c.get(BASE, headers={'origin': SITE, 'sec-fetch-site': 'same-origin', 'host': 'planos.ejemplo.cl:443'}).status_code == 200


def test_the_office_uses_the_tools_in_the_browser_where_it_entered(site):
    browser, sofia, key = open_office(site)
    tool = lambda c, **h: c.post('/api/v1/drawing-set/generate', headers=h).status_code
    assert tool(browser) == 401
    line = browser.get(BASE + '/state', headers=sofia.head).headers['set-cookie']
    assert browser.cookies[COOKIE] == key
    assert tool(browser) == 422 and tool(browser, origin='https://otro.cl') == 403  # It arrives; it lacks the file.
    # The cookie opens only the tools: shared projects want the header.
    assert browser.get(BASE + '/state').status_code == 401
    assert all(w in line for w in ('__Host-', 'Secure', 'HttpOnly', 'SameSite=Strict', 'Path=/'))
    sofia.ask('POST', '/leave')
    assert COOKIE not in browser.cookies and tool(browser) == 401
    assert tool(site(), cookie=f'{COOKIE}={key}') == 401


def test_another_company_gets_its_page_and_no_tools(site):
    _, sofia, _ = open_office(site)
    project = sofia.ask('POST', '/projects', json={'name': 'Casa', 'stage': 'Anteproyecto'})['id']
    sofia.ask('PATCH', f'/builder/projects/{project}', json={'name': 'Constructora'})
    invite = sofia.ask('POST', f'/builder/projects/{project}/people', json={'name': 'Bruno'})['invite']
    c = site()
    key = c.post(BASE + '/join', json={'invite': invite}).json()['key']
    bruno = Person(c, key)
    bruno.ask('GET', '/state')
    assert COOKIE not in c.cookies
    assert c.post('/api/v1/drawing-set/generate', headers=bruno.head).status_code == 403
    sofia.ask('PATCH', f'/builder/projects/{project}', json={'active': False})
    bruno.ask('GET', f'/builder/projects/{project}', 404)


def test_refuses_to_start_half_configured(monkeypatch):
    good = {public_site.HOST: 'planos.ejemplo.cl', api.FOLDER: '/datos/oficina', api.SETUP: 'a' * 64, 'ARCHITECT_WORKSPACE_SERVER_ENABLED': 'false'}

    def start(**change):
        env = {**good, **change}
        monkeypatch.setenv(public_site.HOST, env[public_site.HOST])
        public_server.validate(env)
    start()
    for change in ({public_site.HOST: ''}, {public_site.HOST: 'https://planos.cl'}, {public_site.HOST: 'localhost'}, {api.FOLDER: 'datos'}, {api.SETUP: ''}, {api.SETUP: KEY},
                   {'ARCHITECT_WORKSPACE_V2_SERVER_ENABLED': 'true'}, {'ARCHITECT_PLUS_ENABLED': 'true'}, {'ARCHITECT_LARGE_IFC_TOKEN_SHA256': 'a'}):
        with pytest.raises(ValueError):
            start(**change)


def test_a_copy_restores_the_whole_office(site, tmp_path, monkeypatch, capsys):
    _, sofia, key = open_office(site)
    project = sofia.ask('POST', '/projects', json={'name': 'Casa', 'stage': 'Anteproyecto'})['id']
    sofia.propose(project, HOUSE, 0)
    copy, found = office_admin.backup()
    assert found == {'oficinas': 1, 'modelos': 1} and copy.stat().st_mode & 0o077 == 0 and office_admin.current()
    assert office_admin.main(['restaurar', str(copy)]) == 1  # Never over existing data.
    monkeypatch.setenv(api.FOLDER, str(tmp_path / 'nuevo' / 'oficina'))
    assert office_admin.main(['restaurar', str(copy)]) == 0
    api.office.cache_clear()
    assert [p['name'] for p in sofia.ask('GET', '/state')['projects']] == ['Casa']
    assert sofia.ask('GET', '/history')['intact']


def test_damaged_copies_and_old_ones_are_noticed(site, tmp_path, monkeypatch):
    _, sofia, _ = open_office(site)
    project = sofia.ask('POST', '/projects', json={'name': 'Casa', 'stage': 'Anteproyecto'})['id']
    sofia.propose(project, HOUSE, 0)
    copy, _ = office_admin.backup()
    for n, change in enumerate(("UPDATE models SET data=x'789c030000000001'", "DROP TRIGGER events_fixed; UPDATE events SET who='Otro'")):
        bad = tmp_path / f'mala{n}.sqlite'
        bad.write_bytes(copy.read_bytes())
        db = sqlite3.connect(bad)
        db.executescript(change)
        db.close()
        with pytest.raises(ValueError):
            office_admin.check(bad)
    assert office_admin.main(['revisar', str(tmp_path / 'no-existe')]) == 1
    later = time.time() + 27 * 3600
    monkeypatch.setattr(office_admin.time, 'time', lambda: later)
    assert not office_admin.current()
    monkeypatch.undo()


def test_keeps_the_last_copies_and_never_fills_the_disk(site, tmp_path, monkeypatch):
    open_office(site)
    for day in range(1, 20):
        (tmp_path / 'respaldos' / f'oficina-202601{day:02}-000000.sqlite').write_bytes(b'')
    office_admin.backup()
    left = office_admin.copies(tmp_path / 'respaldos')
    assert len(left) == office_admin.KEEP and left[-1].stat().st_size
    monkeypatch.setattr(office_admin.shutil, 'disk_usage', lambda _: type('U', (), {'free': 10 ** 6}))
    with pytest.raises(ValueError):
        office_admin.backup()
    assert office_admin.copies(tmp_path / 'respaldos') == left


def test_whoever_runs_the_server_recovers_a_lost_access(site, capsys):
    browser, sofia, _ = open_office(site)
    ana = sofia.ask('POST', '/members', json={'name': 'Ana', 'role': 'arquitecto'})
    assert office_admin.main(['personas']) == 0
    listed = capsys.readouterr().out
    assert 'Sofía' in listed and 'Ana' not in listed
    assert office_admin.main(['enlace', listed.split(' | ')[0]]) == 0
    url = capsys.readouterr().out.strip()
    assert url.startswith(SITE + '/oficina#entrar=')
    assert site().post(BASE + '/join', json={'invite': url.split('=')[1]}).status_code == 200
    found = sofia.ask('GET', '/history')
    assert found['intact'] and any('Quien administra el servidor' in e['text'] for e in found['events'])
    assert office_admin.main(['enlace', 'nadie']) == 1 and ana
