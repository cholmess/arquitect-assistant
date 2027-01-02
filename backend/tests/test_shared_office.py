import io
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import fitz
import ifcopenshell
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import shared_office as api
from app.core import model_versions, sheet_print, shared_office as core
from app.core.ifc_runtime import IFCWorkerError
from app.core.local_browser_origin import LocalBrowserOriginMiddleware
from tests.test_model_merge import HOUSE, doors, edited, raise_wall, rename, walls


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv(api.FOLDER, str(tmp_path / 'oficina'))
    monkeypatch.delenv(api.SETUP, raising=False)
    monkeypatch.setattr(api, 'wake', lambda: None)
    api.office.cache_clear()
    app = FastAPI()
    app.add_middleware(LocalBrowserOriginMiddleware)
    assert api.mount(app)
    yield TestClient(app, base_url='http://localhost')
    api.office.cache_clear()


class Person:
    def __init__(self, client, key):
        self.client, self.head = client, {'Authorization': f'Bearer {key}'}

    def ask(self, method, path, status=200, **kwargs):
        r = self.client.request(method, '/api/v1/shared-office' + path, headers={**self.head, **kwargs.pop('headers', {})}, **kwargs)
        assert r.status_code == status, (r.status_code, r.text[:400])
        return r.json() if 'json' in r.headers.get('content-type', '') else r

    def propose(self, project, text, base, title='Cambio', status=200):
        return self.ask('POST', f'/models/{project}', status, files={'file': ('m.ifc', text)}, data={'base': str(base), 'title': title, 'reason': 'Lo pidió el cliente'})

    def approve(self, proposal, version, status=200, **more):
        return self.ask('POST', f'/proposals/{proposal}/approve', status, json={'version': version, **more})


@pytest.fixture
def team(client):
    key = client.post('/api/v1/shared-office/offices', json={'name': 'Estudio Norte', 'person': 'Sofía', 'role': 'socio'}).json()['key']
    people = {'socio': Person(client, key)}
    for name, role in (('Ana', 'arquitecto'), ('Beto', 'arquitecto'), ('Gerardo', 'gerencia')):
        invite = people['socio'].ask('POST', '/members', json={'name': name, 'role': role})['invite']
        people[name] = Person(client, client.post('/api/v1/shared-office/join', json={'invite': invite}).json()['key'])
    return people


@pytest.fixture
def house(team):
    project = team['socio'].ask('POST', '/projects', json={'name': 'Casa Los Robles', 'due_title': 'Ingreso a la DOM', 'due_date': '2020-01-15'})['id']
    first = team['socio'].propose(project, HOUSE, 0, 'Modelo inicial')['id']
    assert team['socio'].approve(first, 0) == {'version': 1}
    return project


def test_off_unless_a_folder_is_named(monkeypatch):
    monkeypatch.delenv(api.FOLDER, raising=False)
    app = FastAPI()
    assert api.mount(app) is False
    with TestClient(app, base_url='http://localhost') as c:
        assert c.get('/api/v1/shared-office').json() == {'enabled': False, 'setup': False}
        assert c.post('/api/v1/shared-office/offices', json={}).status_code in (404, 405)


def test_two_architects_at_once_and_one_approved_history(team, house):
    ana, beto, socio = team['Ana'], team['Beto'], team['socio']
    a = ana.propose(house, edited(raise_wall(0, 3.1)), 1, 'Muro más alto')['id']
    b = beto.propose(house, edited(rename('IfcSpace', 0, 'Estudio')), 1, 'Dormitorio pasa a estudio')['id']
    assert ana.approve(a, 1, 403)['detail'].startswith('Sólo un socio')
    socio.approve(a, 1)
    assert socio.approve(b, 1, 409)['detail'].startswith('Mientras revisabas')
    assert socio.ask('POST', f'/proposals/{b}/preview')['state'] == 'joined'
    assert socio.approve(b, 2) == {'version': 3}
    f = ifcopenshell.file.from_string(beto.ask('GET', f'/projects/{house}/versions/3').text)
    assert walls(f)[0].Representation.Representations[0].Items[0].Depth == 3.1
    assert 'Estudio' in {s.Name for s in f.by_type('IfcSpace')}
    detail = socio.ask('GET', f'/projects/{house}')
    assert [(v['number'], v['author'], v['approver']) for v in detail['versions']] == [(3, 'Beto', 'Sofía'), (2, 'Ana', 'Sofía'), (1, 'Sofía', 'Sofía')]
    # The version tells what this proposal changed, not what came before.
    assert detail['versions'][0]['changes']['counts'] == {'added': 0, 'removed': 0, 'modified': 1}
    told = socio.ask('GET', f'/history?project={house}')
    assert told['intact'] and [e['action'] for e in told['events']][:3] == ['version.received', 'proposal.approved', 'proposal.approved']
    assert told['events'][1]['data']['joined'] is True and told['events'][1]['data']['author'] == 'Beto'


def test_same_wall_twice_needs_a_decision(team, house):
    ana, beto, socio = team['Ana'], team['Beto'], team['socio']
    a = ana.propose(house, edited(raise_wall(0, 3.1)), 1)['id']
    b = beto.propose(house, edited(raise_wall(0, 2.1)), 1)['id']
    overlaps = {p['id']: p['overlaps'] for p in socio.ask('GET', f'/projects/{house}')['proposals']}
    assert overlaps[a] == [{'number': 3, 'author': 'Beto', 'elements': 1}] and overlaps[b][0]['author'] == 'Ana'
    socio.approve(a, 1)
    conflict = socio.approve(b, 2, 409)['conflicts'][0]
    assert conflict['kind'] == 'Muro' and conflict['conflict'] == 'both_changed'
    assert beto.ask('GET', f'/proposals/{b}/file?updated=true', 409)
    socio.approve(b, 2, choices={conflict['guid']: 'proposal'}, note='Manda la altura de Beto')
    f = ifcopenshell.file.from_string(socio.ask('GET', f'/projects/{house}/versions/3').text)
    assert walls(f)[0].Representation.Representations[0].Items[0].Depth == 2.1
    settled = next(e for e in socio.ask('GET', '/history')['events'] if e['action'] == 'proposal.approved')['data']
    assert settled['settled'][0]['choice'] == 'proposal' and settled['note'] == 'Manda la altura de Beto'


def test_two_approvals_at_the_same_time_make_one_version(team, house):
    ids = [team['Ana'].propose(house, edited(raise_wall(i, 3.1)), 1)['id'] for i in (0, 1)]
    api.office()
    gate = threading.Barrier(2)

    def go(proposal):
        gate.wait()
        try:
            return api.office().approve(api.office().who(team['socio'].head['Authorization'][7:]), proposal, 1, {}, '')
        except core.OfficeError as exc:
            return exc.status
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(go, ids)) == [2, 409]


def test_each_role_sees_and_does_its_part(team, house):
    ana, manager, socio = team['Ana'], team['Gerardo'], team['socio']
    state = manager.ask('GET', '/state')
    project = state['projects'][0]
    assert project['days_late'] > 2000 and project['version'] == 1 and state['me']['can'] == ['bill', 'comment', 'deliver', 'documents', 'manage', 'people', 'report', 'view']
    manager.ask('GET', f'/projects/{house}/versions/1', 403)
    manager.propose(house, HOUSE, 1, status=403)
    ana.ask('GET', '/report', 403)
    ana.ask('POST', '/members', 403, json={'name': 'X', 'role': 'socio'})
    ana.ask('PATCH', f'/projects/{house}', 403, json={'stage': 'Obra'})
    # In charge of this project, she approves and manages it; not the others.
    me = ana.ask('GET', '/state')['me']['id']
    manager.ask('PATCH', f'/projects/{house}', json={'lead': me})
    assert ana.approve(ana.propose(house, edited(raise_wall(0, 3.1)), 1)['id'], 1) == {'version': 2}
    assert next(e for e in socio.ask('GET', '/history')['events'] if e['action'] == 'proposal.approved')['data']['own'] is True
    other = socio.ask('POST', '/projects', json={'name': 'Otro'})['id']
    ana.ask('PATCH', f'/projects/{other}', 403, json={'stage': 'Obra'})


def test_access_ends_at_once_and_links_work_once(client, team):
    socio, ana = team['socio'], team['Ana']
    members = {m['name']: m['id'] for m in socio.ask('GET', '/state')['members']}
    link = ana.ask('POST', f"/members/{members['Ana']}/link")['invite']
    ana.ask('POST', f"/members/{members['Beto']}/link", 403)
    assert client.post('/api/v1/shared-office/join', json={'invite': link}).status_code == 200
    assert client.post('/api/v1/shared-office/join', json={'invite': link}).status_code == 410
    socio.ask('PATCH', f"/members/{members['Ana']}", json={'active': False})
    ana.ask('GET', '/state', 401)
    socio.ask('PATCH', f"/members/{members['Gerardo']}", json={'role': 'arquitecto'})
    assert 'al menos un socio' in socio.ask('PATCH', f"/members/{members['Sofía']}", 422, json={'active': False})['detail']
    assert client.get('/api/v1/shared-office/state').status_code == 401


def test_another_office_sees_nothing(client, team, house):
    key = client.post('/api/v1/shared-office/offices', json={'name': 'Otra', 'person': 'Otto', 'role': 'socio'}).json()['key']
    otto = Person(client, key)
    proposal = team['Ana'].propose(house, edited(raise_wall(0, 3.1)), 1)['id']
    ana = next(m['id'] for m in team['socio'].ask('GET', '/state')['members'] if m['name'] == 'Ana')
    assert otto.ask('GET', '/state')['projects'] == [] and len(otto.ask('GET', '/history')['events']) == 1
    for method, path, body in (('GET', f'/projects/{house}', None), ('GET', f'/projects/{house}/versions/1', None), ('GET', f'/history?project={house}', None), ('GET', f'/projects/{house}/compare?before=1&after=1', None),
                               ('GET', f'/proposals/{proposal}/file', None), ('POST', f'/proposals/{proposal}/approve', {'version': 1}), ('POST', f'/proposals/{proposal}/preview', None),
                               ('POST', f'/members/{ana}/link', None), ('PATCH', f'/members/{ana}', {'active': False}), ('PATCH', f'/projects/{house}', {'name': 'x'})):
        otto.ask(method, path, 404, **({'json': body} if body else {}))


def test_history_cannot_be_changed_and_tampering_shows(team, house):
    path = api.office().path
    db = sqlite3.connect(path)
    for statement in ("UPDATE events SET who='Nadie'", 'DELETE FROM events', "UPDATE versions SET author='x'", 'DELETE FROM versions'):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)
    db.execute('DROP TRIGGER events_fixed')
    db.execute("UPDATE events SET who='Nadie' WHERE action='project.created'")
    db.commit()
    assert team['socio'].ask('GET', '/history')['intact'] is False
    assert b'%PDF' in team['socio'].ask('GET', '/report.pdf').content


def test_going_back_is_a_new_version(team, house):
    socio = team['socio']
    socio.approve(team['Ana'].propose(house, edited(raise_wall(0, 3.1)), 1)['id'], 1)
    socio.ask('POST', f'/projects/{house}/restore', 422, json={'number': 1, 'version': 2, 'note': ''})
    assert socio.ask('POST', f'/projects/{house}/restore', json={'number': 1, 'version': 2, 'note': 'El cliente se arrepintió'}) == {'version': 3}
    versions = socio.ask('GET', f'/projects/{house}')['versions']
    assert len(versions) == 3 and versions[0]['sha256'] == versions[2]['sha256']
    compared = socio.ask('GET', f'/projects/{house}/compare?before=1&after=2')
    assert compared['counts'] == {'added': 0, 'removed': 0, 'modified': 1} and compared['sheets'] is None


def test_proposals_are_checked_before_they_are_kept(team, house):
    ana = team['Ana']
    assert 'igual a la versión 1' in ana.propose(house, HOUSE, 1, status=422)['detail']
    assert ana.propose(house, 'no es un modelo', 1, status=422)['detail'] == 'No se pudo leer el archivo IFC.'
    ana.propose(house, HOUSE, 7, status=422)
    ana.ask('POST', f'/models/{house}', 422, files={'file': ('m.ifc', HOUSE)}, data={'base': '1', 'title': 'x', 'reason': ' '})
    mine = ana.propose(house, edited(raise_wall(0, 3.1)), 1)['id']
    team['Beto'].ask('POST', f'/proposals/{mine}/withdraw', 403)
    ana.ask('POST', f'/proposals/{mine}/withdraw')
    team['socio'].approve(mine, 1, 409)
    other = ana.propose(house, edited(raise_wall(0, 3.1)), 1)['id']
    team['socio'].ask('POST', f'/proposals/{other}/reject', 422, json={'note': ''})
    team['socio'].ask('POST', f'/proposals/{other}/reject', json={'note': 'Falta el cálculo'})


def test_who_asked_and_what_it_costs_stay_with_the_change(team, house):
    ana, sofia = team['Ana'], team['socio']
    send = lambda text, status=200, **more: ana.ask('POST', f'/models/{house}', status, files={'file': ('m.ifc', text)}, data={'base': '1', 'title': 'Muro', 'reason': 'Más luz', **more})
    send(edited(raise_wall(0, 2.4)), 422, cost='muchos')
    send(edited(raise_wall(0, 2.4)), 422, delay='9999')
    proposal = send(edited(raise_wall(0, 2.4)), asked_by='Mandante', cost='1240000', delay='5')['id']
    assert sofia.ask('GET', '/state')['projects'][0]['approved'] == {'changes': 0, 'priced': 0, 'cost': 0, 'delay': 0}
    sofia.approve(proposal, 1)
    version = sofia.ask('GET', f'/projects/{house}')['versions'][0]
    assert (version['asked_by'], version['cost'], version['delay'], version['reason']) == ('Mandante', 1240000, 5, 'Más luz')
    assert sofia.ask('GET', '/state')['projects'][0]['approved'] == {'changes': 1, 'priced': 1, 'cost': 1240000, 'delay': 5}
    assert 'Lo pidió: Mandante. Costo declarado: $1.240.000. Plazo: +5 días.' in sofia.ask('GET', '/history')['events'][0]['text']


def test_the_change_is_drawn_for_whoever_may_see_the_project(client, team, house):
    proposal = team['Ana'].propose(house, edited(raise_wall(0, 2.4)), 1)['id']
    drawn = team['Gerardo'].ask('GET', f'/proposals/{proposal}/plan')
    assert [l['name'] for l in drawn['levels']] and any(l['marks'] for l in drawn['levels'])
    team['socio'].approve(proposal, 1)
    assert team['Gerardo'].ask('GET', f'/projects/{house}/plan?before=1&after=2') == drawn
    team['socio'].ask('GET', f'/projects/{house}/plan?before=1&after=9', 404)
    other = client.post('/api/v1/shared-office/offices', json={'name': 'Otra', 'person': 'Zoe', 'role': 'socio'}).json()['key']
    Person(client, other).ask('GET', f'/proposals/{proposal}/plan', 404)


def test_an_office_from_before_these_fields_still_opens(tmp_path):
    folder = tmp_path / 'vieja'
    core.Office(folder)
    with sqlite3.connect(folder / 'oficina.sqlite') as db:
        for column in ('asked_by', 'cost', 'delay'):
            db.execute(f'ALTER TABLE proposals DROP COLUMN {column}')
    core.Office(folder)
    with sqlite3.connect(folder / 'oficina.sqlite') as db:
        assert {'asked_by', 'cost', 'delay'} <= {c[1] for c in db.execute('PRAGMA table_info(proposals)')}


def test_report_and_csv(team, house):
    team['Ana'].propose(house, edited(rename('IfcWall', 0, 'x')), 1, '=1+1 muro')
    manager = team['Gerardo']
    report = manager.ask('GET', '/report?days=30')
    assert report['late'] == [house] and [w['author'] for w in report['waiting']] == ['Ana'] and report['approved'] == 1 and report['intact']
    with fitz.open(stream=manager.ask('GET', '/report.pdf?days=30').content, filetype='pdf') as pdf:
        text = ' '.join(''.join(p.get_text() for p in pdf).split())
    assert 'Casa Los Robles' in text and 'Atrasada' in text and '=1+1 muro' in text and 'huellas del historial coinciden' in text
    csv = manager.ask('GET', '/history.csv').content.decode('utf-8-sig')
    assert 'Sofía aprobó su propia propuesta' in csv and csv.count('\n') > 8


def test_sheets_that_a_change_affects(team, house, monkeypatch):
    drawn = lambda *codes: {'sheets': [{'code': c, 'title': c, 'sha': s} for c, s in codes]}
    team['Ana'].propose(house, edited(raise_wall(0, 3.1)), 1)
    fake = iter([drawn(('A-01', '2'), ('A-02', '1'), ('A-09', '1')), drawn(('A-01', '1'), ('A-02', '1'), ('A-03', '1'))])
    monkeypatch.setattr(model_versions, 'sheets', lambda blob: next(fake))
    assert team['Ana'].ask('GET', f'/projects/{house}')['proposals'][0]['sheets'] is None
    before = team['Ana'].ask('GET', '/state')['rev']
    api._drawing.acquire()
    api._draw()
    sheets = team['Ana'].ask('GET', f'/projects/{house}')['proposals'][0]['sheets']
    assert [[s['code'] for s in sheets[k]] for k in ('changed', 'added', 'gone')] == [['A-01'], ['A-09'], ['A-03']] and sheets['same'] == 1
    assert team['Ana'].ask('GET', f'/state?rev={before}')['rev'] > before
    now = team['Ana'].ask('GET', '/state')['rev']
    assert team['Ana'].ask('GET', f'/state?rev={now}', 204).content == b''


def test_fingerprints_of_another_kind_are_drawn_again(tmp_path):
    folder = tmp_path / 'oficina'
    office = core.Office(folder)
    socio = office.who(office.create('Estudio', 'Sofía', 'socio'))
    project = office.create_project(socio, {'name': 'Casa'})
    office.approve(socio, office.propose(socio, project, 0, 'Inicial', 'Anteproyecto', HOUSE.encode()), 0, {}, '')
    kept = {'sheets': [], 'areas': None, 'failed': {}, 'print': sheet_print.KIND}
    for sheets, again in ({'sheets': [], 'areas': None}, True), ({**kept, 'failed': {'especialidades': 'x'}}, True), ({'error': 'x', 'print': sheet_print.KIND}, True), (kept, False):
        office.drawn(*office.undrawn()[:2], sheets)
        assert office.undrawn() is None
        office = core.Office(folder)
        assert (office.undrawn() is not None) == again


def test_only_this_computer_or_https_from_its_own_site(client, monkeypatch):
    make = lambda **h: client.post(h.pop('url', 'http://localhost') + '/api/v1/shared-office/offices', json={'name': 'A', 'person': 'B', 'role': 'socio', 'setup': h.pop('setup', None)}, headers=h).status_code
    assert make() == 200 and make(origin='http://localhost:3000') == 200
    assert make(origin='https://otro.cl') == 403 and make(url='http://oficina.cl') == 403
    assert make(url='https://oficina.cl') == 403  # No setup key: nobody creates offices from outside.
    assert make(**{'x-forwarded-for': '1.2.3.4'}) == 403
    monkeypatch.setenv(api.SETUP, core.key_hash('clave del servidor'))
    assert make() == 403 and make(url='https://oficina.cl', setup='clave del servidor', origin='https://oficina.cl') == 200
    assert make(url='https://oficina.cl', setup='clave del servidor', origin='https://otro.cl') == 403


def test_busy_engine_is_said_plainly(team, house, monkeypatch):
    def busy(*a):
        raise ValueError('Motor IFC ocupado')
    monkeypatch.setattr(model_versions, 'run_json_worker', busy)
    assert 'ocupado' in team['Ana'].propose(house, edited(raise_wall(0, 3.1)), 1, status=503)['detail']

    def dead(*a):
        raise IFCWorkerError('x', 'wall_timeout')
    monkeypatch.setattr(model_versions, 'run_json_worker', dead)
    assert 'demasiado grande' in team['Ana'].propose(house, edited(raise_wall(0, 3.1)), 1, status=422)['detail']


def test_an_observation_nobody_answers_is_written_down(team, house, monkeypatch):
    ana, beto, manager, socio = team['Ana'], team['Beto'], team['Gerardo'], team['socio']
    proposal = ana.propose(house, edited(raise_wall(0, 3.1)), 1, 'Muro más alto')['id']
    start = core.today()
    seen = beto.ask('POST', f'/projects/{house}/observations', json={'text': 'No coincide con el cálculo', 'proposal': proposal})['id']
    beto.ask('POST', f'/projects/{house}/observations', 422, json={'text': 'x', 'proposal': proposal, 'days': 0})
    other = beto.ask('POST', f'/projects/{house}/observations', json={'text': 'Falta la puerta', 'proposal': proposal, 'days': 30})['id']
    actions = lambda: [e['action'] for e in manager.ask('GET', '/history')['events']]
    move = lambda days: monkeypatch.setattr(core, 'today', lambda: start + core.timedelta(days=days))
    move(7)
    assert 'observation.expired' not in actions()
    move(9)
    assert actions().count('observation.expired') == 1 and actions().count('observation.expired') == 1
    report = manager.ask('GET', '/report')
    assert [(o['owner'], o['days_late']) for o in report['unanswered']] == [('Ana', 2), ('Ana', -21)] and report['expired'] == 1
    with fitz.open(stream=manager.ask('GET', '/report.pdf').content, filetype='pdf') as pdf:
        text = ' '.join(''.join(p.get_text() for p in pdf).split())
    assert 'Observaciones sin responder' in text and 'hace 2 días' in text and 'Venció sin respuesta la observación 1 de Beto' in text
    # A comment of somebody else is no answer; hers is, late, and the missed deadline stays written.
    socio.ask('POST', f'/observations/{seen}', json={'kind': 'reply', 'text': 'Ana, por favor responde'})
    assert ana.ask('GET', f'/projects/{house}')['observations'][0]['status'] == 'open'
    ana.ask('POST', f'/observations/{seen}', json={'kind': 'reply', 'text': 'Corregido con el calculista'})
    last = manager.ask('GET', '/history')
    assert [r['days_late'] for o in ana.ask('GET', f'/projects/{house}')['observations'] for r in o['replies'] if r['kind'] == 'answered'] == [2]
    assert last['events'][0]['data']['days_late'] == 2 and 'observation.expired' in [e['action'] for e in last['events']] and last['intact']
    ana.ask('POST', f'/observations/{seen}', 403, json={'kind': 'close', 'text': ''})
    beto.ask('POST', f'/observations/{seen}', json={'kind': 'again', 'text': 'Falta adjuntar el plano'})
    move(17)
    assert actions().count('observation.expired') == 2
    beto.ask('POST', f'/observations/{seen}', json={'kind': 'close', 'text': ''})
    beto.ask('POST', f'/observations/{seen}', 409, json={'kind': 'reply', 'text': 'tarde'})
    socio.approve(proposal, 1)
    assert manager.ask('GET', '/history')['events'][0]['data']['unanswered'] == 1
    assert other in {o['id'] for o in manager.ask('GET', '/state')['projects'][0]['observations']}
    db = sqlite3.connect(api.office().path)
    for statement in ('DELETE FROM observations', "UPDATE observations SET text='x'", 'DELETE FROM replies'):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)
