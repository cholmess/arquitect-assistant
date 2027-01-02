"""The client of a project: sees only what was presented, decides, and compares payments with it."""
import json
import sqlite3
from datetime import timedelta

import fitz
import pytest

from app.api import shared_office as api
from app.core import model_versions, shared_client, shared_office as core
from tests.test_model_merge import HOUSE, edited, raise_wall, rename
from tests.test_shared_office import Person, client, house, team  # noqa: F401  Fixtures.

SECRET = 'Margen interno 18 por ciento'


def sheets(*families, proposed=(), gross=100.0):
    return {'sheets': [{'code': f'{f[:2].upper()}-01', 'title': f, 'sha': f, 'family': f, 'proposed': f in proposed} for f in families], 'areas': {'gross_m2': gross, 'floors': []}}


def draw(monkeypatch, value):
    monkeypatch.setattr(model_versions, 'sheets', lambda blob: value)
    api._drawing.acquire()
    api._draw()


def view(person, project, status=200):
    return person.ask('GET', f'/client/projects/{project}', status)


def deliver(person, project, status=200, **more):
    own = view(person, project)['office']
    changes = [{**u, **more.get('with_', {})} for u in own['unsent']]
    return person.ask('POST', f'/client/projects/{project}/deliveries', status, json={'version': own['version'], 'message': more.get('message', ''), 'changes': changes})


def decide(person, kind, item, ok=True, note='', status=200, **more):
    return person.ask('POST', f'/client/{kind}/{item}/decide', status, json={'ok': ok, 'note': note, **more})


@pytest.fixture
def owner(client, team, house):  # noqa: F811
    """Marta, from the company that pays for the house."""
    team['socio'].ask('PATCH', f'/client/projects/{house}', json={'name': 'Inmobiliaria Sur'})
    invite = team['socio'].ask('POST', f'/client/projects/{house}/people', json={'name': 'Marta'})['invite']
    return Person(client, client.post('/api/v1/shared-office/join', json={'invite': invite}).json()['key'])


def change(team, house, text, version, title='Muro más alto', **told):
    """A change approved inside the office."""
    made = team['Ana'].ask('POST', f'/models/{house}', files={'file': ('m.ifc', text)}, data={'base': str(version), 'title': title, 'reason': SECRET, **told})['id']
    team['socio'].approve(made, version)


def test_a_client_reads_nothing_of_the_office(client, team, house, owner):  # noqa: F811
    socio, ana = team['socio'], team['Ana']
    pending = ana.propose(house, edited(raise_wall(0, 3.1)), 1, 'Alternativa secreta')['id']
    ana.ask('POST', f'/projects/{house}/observations', json={'text': 'Nota interna', 'owner': ana.ask('GET', '/state')['me']['id']})
    other = socio.ask('POST', '/projects', json={'name': 'Proyecto de otro mandante'})['id']
    people = {m['name']: m['id'] for m in socio.ask('GET', '/state')['members']}
    assert 'Marta' not in people
    for method, path, body in (('GET', f'/projects/{house}', None), ('GET', f'/projects/{house}/versions/1', None), ('GET', f'/projects/{house}/compare?before=1&after=1', None), ('GET', f'/projects/{house}/plan?before=1&after=1', None),
                               ('GET', f'/history?project={house}', None), ('GET', f'/history.csv?project={house}', None), ('GET', f'/proposals/{pending}/file', None), ('GET', f'/proposals/{pending}/plan', None), ('POST', f'/proposals/{pending}/preview', {}),
                               ('POST', f'/proposals/{pending}/approve', {'version': 1}), ('POST', f'/proposals/{pending}/reject', {'note': 'x'}), ('POST', f'/proposals/{pending}/withdraw', {}), ('PATCH', f'/projects/{house}', {'name': 'x'}),
                               ('POST', f'/projects/{house}/restore', {'number': 1, 'version': 1, 'note': 'x'}), ('POST', f'/projects/{house}/observations', {'text': 'x', 'owner': people['Ana']}), ('GET', f'/client/projects/{other}', None)):
        owner.ask(method, path, 404, **({'json': body} if body is not None else {}))
    for method, path, body in (('GET', '/history', None), ('GET', '/history.csv', None), ('GET', '/report', None), ('GET', '/report.pdf', None), ('POST', '/members', {'name': 'x', 'role': 'socio'}), ('POST', '/projects', {'name': 'x'}),
                               ('PATCH', f"/members/{people['Ana']}", {'active': False}), ('POST', f"/members/{people['Ana']}/link", {})):
        owner.ask(method, path, 403, **({'json': body} if body is not None else {}))
    owner.propose(house, HOUSE, 1, status=404)
    for path in ('', '/people', '/deliveries', '/plan', '/papers', '/payments'):
        assert owner.ask('PATCH' if not path else 'POST', f'/client/projects/{house}{path}', 404, json={'name': 'x', 'currency': 'CLP', 'milestones': [{'title': 'x', 'amount': 1}], 'changes': [], 'amount': 1})
    state, page = owner.ask('GET', '/state'), view(owner, house)
    seen = json.dumps([state, page], ensure_ascii=False)
    assert page['deliveries'] == [] and [p['name'] for p in state['projects']] == ['Casa Los Robles']
    for word in ('Alternativa', 'Nota interna', 'otro mandante', 'Ana', 'Beto', 'Gerardo', '"unsent"', SECRET):
        assert word not in seen, word
    # What goes on inside does not even move the client's counter.
    ana.propose(house, edited(raise_wall(1, 3.1)), 1, 'Otra')
    assert owner.ask('GET', f"/state?rev={state['rev']}", 204).content == b''


def test_each_change_is_presented_and_gets_an_answer(team, house, owner):
    socio = team['socio']
    team['Ana'].ask('POST', f'/client/projects/{house}/deliveries', 403, json={'version': 1, 'changes': [{'version': 1, 'title': 'x'}]})
    assert deliver(socio, house, message='El anteproyecto completo') == {'number': 1}
    first = view(owner, house)
    assert [c['title'] for c in first['deliveries'][0]['changes']] == ['Primera entrega'] and [w['kind'] for w in first['waiting']] == ['change']
    decide(owner, 'changes', first['waiting'][0]['id'])
    change(team, house, edited(raise_wall(0, 3.1)), 1, asked_by='Marta', cost='850000', delay='5')
    change(team, house, edited(lambda f: [step(f) for step in (raise_wall(0, 3.1), rename('IfcSpace', 0, 'Estudio'))]), 2, 'Dormitorio a estudio')
    assert len(view(owner, house)['deliveries']) == 1 and socio.ask('GET', '/state')['projects'][0]['client'] == {'company': 'Inmobiliaria Sur', 'open': 0, 'objected': 0, 'unsent': 2}
    unsent = view(socio, house)['office']['unsent']
    assert [(u['version'], u['asked_by'], u['cost'], u['delay']) for u in unsent] == [(2, 'Marta', 850000, 5), (3, '', None, None)]
    # A change cannot be left out of the delivery.
    socio.ask('POST', f'/client/projects/{house}/deliveries', 409, json={'version': 3, 'changes': unsent[1:]})
    assert deliver(socio, house, with_={'reason': 'Más luz'}) == {'number': 2}
    deliver(socio, house, 409)
    page = view(owner, house)
    told = page['deliveries'][0]
    assert told['diff']['counts']['modified'] == 2 and SECRET not in json.dumps(page) and [c['title'] for c in told['changes']] == ['Muro más alto', 'Dormitorio a estudio']
    wall, room = (c['id'] for c in told['changes'])
    assert any('no dice' in a for a in page['alerts'])
    decide(socio, 'changes', wall, status=403)
    decide(owner, 'changes', wall)
    decide(owner, 'changes', wall, ok=False, note='Me arrepentí', status=409)
    decide(owner, 'changes', room, ok=False, status=422)
    decide(owner, 'changes', room, ok=False, note='Necesito los dos dormitorios')
    assert view(owner, house)['accepted'] == {'changes': 1, 'priced': 1, 'cost': 850000, 'delay': 5}
    owner.ask('POST', f'/client/changes/{room}/again', 404, json={'title': 'x', 'answer': 'x'})
    socio.ask('POST', f'/client/changes/{room}/again', json={'title': 'Estudio con clóset', 'answer': 'Sirve también de dormitorio', 'cost': 0, 'delay': 0})
    socio.ask('POST', f'/client/changes/{room}/again', 409, json={'title': 'Otra vez', 'answer': 'x'})
    again = view(owner, house)['deliveries'][0]['changes'][2]
    decide(owner, 'changes', again['id'])
    page = view(owner, house)
    assert page['accepted']['changes'] == 2 and page['waiting'] == [] and page['intact']
    told = ' '.join(e['text'] for e in page['events'])
    assert 'Marta objetó «Dormitorio a estudio». Motivo: Necesito los dos dormitorios' in told and '«Muro más alto» ($850.000, +5 días)' in told
    assert {**view(socio, house), 'office': 0} == {**page, 'office': 0}


def plan_of(amount=4_000_000, **more):
    return {'currency': 'CLP', 'milestones': [{'title': 'Anteproyecto', 'amount': amount, 'needs': [{'kind': 'sheets', 'family': 'plan'}, {'kind': 'sheets', 'family': 'section'}, {'kind': 'sheets', 'family': 'alcantarillado'}]},
                                              {'title': 'Permiso', 'amount': 6_000_000, 'needs': [{'kind': 'paper', 'title': 'Resolución del permiso'}]}], **more}


def test_a_payment_is_compared_with_what_was_delivered(team, house, owner, monkeypatch):
    socio, ana = team['socio'], team['Ana']
    socio.ask('POST', f'/client/projects/{house}/plan', json=plan_of())
    for person in (ana, team['Beto']):
        page = view(person, house)
        assert page['payments'] is None and page['new_plan'] is None and not any('plan' in e['text'] for e in page['events'])
        assert not any(e['action'].startswith('client.plan') for e in person.ask('GET', f'/history?project={house}')['events'])
    ana.ask('POST', f'/client/projects/{house}/plan', 403, json=plan_of())
    socio.ask('POST', f'/client/projects/{house}/payments', 409, json={'milestone': 'x', 'amount': 1})
    decide(owner, 'plans', view(owner, house)['new_plan']['id'])
    first, second = view(owner, house)['plan']['milestones']
    charge = lambda status=200, **v: socio.ask('POST', f'/client/projects/{house}/payments', status, json=v)
    charge(milestone=first['id'], amount=4_000_000)
    texts = lambda p: [(c['ok'], c['text']) for c in p['checks']]
    assert texts(view(owner, house)['payments'][0])[0] == (False, 'Plantas: todavía no hay ninguna entrega.')
    deliver(socio, house)
    assert texts(view(owner, house)['payments'][0])[0][0] is None  # Not drawn yet: it can't be told.
    draw(monkeypatch, sheets('plan', 'section', 'alcantarillado', proposed=('alcantarillado',)))
    pay = view(owner, house)['payments'][0]
    assert texts(pay) == [(True, 'Plantas: en la entrega 1 (PL-01).'), (True, 'Cortes: en la entrega 1 (SE-01).'), (False, 'Alcantarillado: la entrega 1 no trae láminas. Lo que se ve es una propuesta automática, no un proyecto.'),
                          (False, 'Hay 1 cambio sin visto bueno.'), (True, 'Cobra $4.000.000 de los $4.000.000 acordados.')]
    assert [c.get('kind') for c in pay['checks']] == ['sheets', 'sheets', 'sheets', None, None]  # Only looked for, which the page and the report say.
    missing = [c['text'] for c in pay['checks'] if c['ok'] is not True]
    decide(owner, 'payments', pay['id'], status=409)  # Agreeing with something missing takes saying so.
    decide(owner, 'payments', pay['id'], ok=False, note='Falta el alcantarillado')
    charge(milestone=first['id'], amount=3_000_000)
    charge(milestone=first['id'], amount=2_000_000)
    over, half = view(owner, house)['payments'][:2]
    assert texts(over)[-1] == (False, 'Cobra $5.000.000, más que los $4.000.000 acordados. Suma los cobros anteriores por lo mismo.')
    decide(owner, 'payments', half['id'], missing=missing)
    owner.ask('POST', f"/client/payments/{half['id']}/paid", 422, json={'on': (core.today() + timedelta(days=1)).isoformat()})
    socio.ask('POST', f"/client/payments/{half['id']}/paid", 403, json={'on': core.today().isoformat()})
    owner.ask('POST', f"/client/payments/{half['id']}/paid", json={'on': core.today().isoformat()})
    page = view(owner, house)
    assert page['paid']['CLP'] == 3_000_000 and page['plan']['milestones'][0]['paid'] == 3_000_000
    assert any('Lo aceptó aunque faltaba' in e['text'] and 'propuesta automática' in e['text'] for e in page['events'])
    # A paid stage can't be rewritten, and a document counts only once its receipt is confirmed.
    plan = {'currency': 'CLP', 'milestones': [{**first, 'amount': 9_000_000}, second]}
    plan['milestones'] = [{k: m[k] for k in ('id', 'title', 'amount')} | {'needs': [{k: x[k] for k in ('kind', 'id', 'family', 'title') if k in x} for x in m['needs']]} for m in plan['milestones']]
    socio.ask('POST', f'/client/projects/{house}/plan', 409, json=plan)
    need = second['needs'][0]['id']
    socio.ask('POST', f'/client/projects/{house}/papers', json={'need': need, 'note': 'Enviado por correo'})
    charge(milestone=second['id'], amount=6_000_000)
    assert view(owner, house)['payments'][0]['checks'][0]['ok'] is None
    owner.ask('POST', f'/client/projects/{house}/papers/received', json={'need': need})
    assert all(c['ok'] for c in view(owner, house)['payments'][0]['checks'])
    plan['milestones'][0]['amount'] = 4_000_000
    plan['milestones'][1]['needs'][0]['title'] = 'Otra cosa'
    socio.ask('POST', f'/client/projects/{house}/plan', json=plan)
    page = view(owner, house)
    assert page['new_plan']['milestones'][0]['id'] == first['id'] and page['new_plan']['milestones'][1]['needs'][0]['received'] is False and page['plan']['milestones'][1]['needs'][0]['received'] is True
    with fitz.open(stream=owner.ask('GET', f'/client/projects/{house}/report.pdf').content, filetype='pdf') as pdf:
        text = ' '.join(''.join(p.get_text() for p in pdf).split())
    assert 'Inmobiliaria Sur' in text and 'Plan de pagos: $10.000.000' in text and 'huellas del historial coinciden' in text
    assert 'Marta registró que pagó' in owner.ask('GET', f'/client/projects/{house}/history.csv').content.decode('utf-8-sig')


def test_an_extra_charge_needs_an_approved_change(team, house, owner):
    socio = team['socio']
    deliver(socio, house)
    change(team, house, edited(raise_wall(0, 3.1)), 1, cost='850000')
    deliver(socio, house)
    item = view(owner, house)['deliveries'][0]['changes'][0]['id']
    charge = lambda amount: socio.ask('POST', f'/client/projects/{house}/payments', json={'change': item, 'amount': amount})
    charge(900_000)
    found = [(c['ok'], c['text']) for c in view(owner, house)['payments'][0]['checks']]
    assert found == [(False, 'El cambio todavía no tiene visto bueno.'), (False, 'Cobra $900.000, pero el cambio se presentó por $850.000.')]
    socio.ask('POST', f"/client/payments/{view(socio, house)['payments'][0]['id']}/withdraw")
    decide(owner, 'changes', item)
    charge(850_000)
    pay = view(owner, house)['payments'][0]
    assert all(c['ok'] for c in pay['checks'])
    decide(owner, 'payments', pay['id'])


def test_questions_have_a_deadline_and_stay_apart(team, house, owner, monkeypatch):
    socio = team['socio']
    team['Ana'].ask('POST', f'/projects/{house}/observations', json={'text': 'Nota interna', 'owner': team['Ana'].ask('GET', '/state')['me']['id']})
    question = owner.ask('POST', f'/client/projects/{house}/questions', json={'text': '¿Cabe un piano?', 'days': 7})['id']
    assert [q['text'] for q in view(owner, house)['questions']] == ['¿Cabe un piano?']
    day = core.today()
    for module in (core, shared_client):
        monkeypatch.setattr(module, 'today', lambda: day + timedelta(days=10))
    page = view(owner, house)
    assert page['questions'][0]['days_late'] == 3 and 'La oficina no respondió a tiempo 1 pregunta.' in page['alerts'] and 'Nota interna' not in json.dumps(page)
    assert any('Venció sin respuesta' in e['text'] for e in page['events'])
    socio.ask('POST', f'/observations/{question}', 403, json={'kind': 'close', 'text': ''})
    team['Beto'].ask('POST', f'/observations/{question}', json={'kind': 'reply', 'text': 'Sí, junto a la ventana.'})
    assert view(owner, house)['questions'][0]['status'] == 'answered'
    owner.ask('POST', f'/client/questions/{question}', json={'kind': 'close'})
    inside = next(o['id'] for o in socio.ask('GET', f'/projects/{house}')['observations'] if not o['client'])
    owner.ask('POST', f'/client/questions/{inside}', 404, json={'kind': 'reply', 'text': 'x'})
    owner.ask('POST', f'/observations/{inside}', 404, json={'kind': 'reply', 'text': 'x'})


def test_the_office_cannot_sign_for_the_client(client, team, house, owner):  # noqa: F811
    socio = team['socio']
    marta = socio.ask('GET', '/state')['clients'][0]
    assert marta['name'] == 'Marta' and marta['company'] == 'Inmobiliaria Sur'
    socio.ask('POST', f"/members/{marta['id']}/link", 409)
    socio.ask('PATCH', f"/members/{marta['id']}", 422, json={'role': 'socio'})
    second = owner.ask('POST', f"/members/{marta['id']}/link")['invite']
    assert client.post('/api/v1/shared-office/join', json={'invite': second}).status_code == 200
    assert sum('entró desde un equipo nuevo' in e['text'] for e in view(owner, house)['events']) == 2
    lead = {'lead': marta['id']}
    socio.ask('PATCH', f'/projects/{house}', 422, json=lead)
    db = sqlite3.connect(api.office().path, isolation_level=None)
    deliver(socio, house)
    decide(owner, 'changes', view(owner, house)['waiting'][0]['id'])
    for statement in ("UPDATE client_changes SET note='x'", 'DELETE FROM client_changes', "UPDATE client_deliveries SET message='x'"):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)
    socio.ask('PATCH', f'/client/projects/{house}', 409, json={'name': 'Otra inmobiliaria'})
    socio.ask('PATCH', f'/client/projects/{house}', json={'active': False})
    view(owner, house, 404)
    assert owner.ask('GET', '/state')['projects'] == []


def test_plans_and_model_only_when_shared(team, house, owner, monkeypatch):
    socio = team['socio']
    deliver(socio, house)
    change(team, house, edited(raise_wall(0, 3.1)), 1)
    deliver(socio, house)
    last, first = (d['id'] for d in view(owner, house)['deliveries'])
    owner.ask('GET', f'/client/deliveries/{last}/model', 403)
    socio.ask('PATCH', f'/client/projects/{house}', json={'model': True})
    assert owner.ask('GET', f'/client/deliveries/{last}/model').text == edited(raise_wall(0, 3.1))
    monkeypatch.setattr(model_versions, 'plans_pdf', lambda blob: b'%PDF')
    for _ in range(2):
        owner.ask('GET', f'/client/deliveries/{last}/plans.pdf')
    assert sum('abrió los planos de la entrega 2' in e['text'] for e in view(socio, house)['events']) == 1
    assert owner.ask('GET', f'/client/deliveries/{last}/drawing')
    owner.ask('GET', f'/client/deliveries/{first}/drawing', 404)
    # Each change is drawn against the version just before it, only for whoever sees the project.
    shown = view(owner, house)['deliveries']
    told, start = shown[0]['changes'][0], shown[-1]['changes'][0]
    assert told['drawn'] and not start['drawn']
    drawing = owner.ask('GET', f"/client/changes/{told['id']}/drawing")
    assert drawing['levels'] and drawing['items']
    owner.ask('GET', f"/client/changes/{start['id']}/drawing", 404)
    owner.ask('GET', '/client/changes/otro/drawing', 404)


def test_what_could_not_be_drawn_is_not_told_as_missing():
    last = {'number': 2}
    state = lambda family, failed: shared_client.ProjectOffice._need_state({'kind': 'sheets', 'family': family}, {'last': last, 'papers': {}, 'drawn': {**sheets('plan'), 'failed': failed}})
    assert state('electricidad', {})['ok'] is False and state('plan', {})['ok'] is True
    lost = state('electricidad', {'especialidades': 'x'})
    assert lost['ok'] is None and 'no se sabe si trae láminas' in lost['text']
    assert state('plan', {'especialidades': 'x'})['ok'] is True and state('section', {'arquitectura': 'x'})['ok'] is None
