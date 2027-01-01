"""The construction company: what it got and accepted, deadlines for both, and the contract against today's drawings."""
import json
import sqlite3
from datetime import timedelta

import fitz
import ifcopenshell
import pytest

from app.api import shared_office as api
from app.core import model_versions, shared_office as core
from tests.test_model_merge import HOUSE, edited, raise_wall, rename, walls
from tests.test_shared_client import SECRET, change, draw, owner, sheets  # noqa: F401  Fixtures.
from tests.test_shared_office import Person, client, house, team  # noqa: F401  Fixtures.


def site(person, project, status=200):
    return person.ask('GET', f'/builder/projects/{project}', status)


def deliver(person, project, status=200, **more):
    own = site(person, project)['office']
    return person.ask('POST', f'/builder/projects/{project}/deliveries', status, json={'version': own['version'], 'changes': [{**u, **more} for u in own['unsent']]})


def answer(person, kind, item, ok=True, note='', status=200):
    return person.ask('POST', f'/builder/{kind}/{item}/decide', status, json={'ok': ok, 'note': note})


def ask(person, project, text, status=200, **more):
    return person.ask('POST', f'/builder/projects/{project}/questions', status, json={'text': text, **more})


def reply(person, question, text='', kind='reply', status=200, path='/builder/questions/'):
    return person.ask('POST', path + question, status, json={'kind': kind, 'text': text})


def contract(socio, builder, project, days=7):
    socio.ask('POST', f'/builder/projects/{project}/contract', json={'delivery': site(socio, project)['deliveries'][0]['id'], 'days': days})
    answer(builder, 'contracts', site(builder, project)['new_contract']['id'])


def wait(monkeypatch, days):
    day = core.today()
    monkeypatch.setattr(core, 'today', lambda: day + timedelta(days=days))


@pytest.fixture
def builder(client, team, house):  # noqa: F811
    """Pedro, from the company that builds the house."""
    team['socio'].ask('PATCH', f'/builder/projects/{house}', json={'name': 'Constructora Andes'})
    invite = team['socio'].ask('POST', f'/builder/projects/{house}/people', json={'name': 'Pedro'})['invite']
    return Person(client, client.post('/api/v1/shared-office/join', json={'invite': invite}).json()['key'])


def test_a_builder_reads_nothing_of_the_office_nor_of_the_client(team, house, builder, owner):  # noqa: F811
    socio, ana = team['socio'], team['Ana']
    pending = ana.propose(house, edited(raise_wall(0, 3.1)), 1, 'Alternativa secreta')['id']
    ana.ask('POST', f'/projects/{house}/observations', json={'text': 'Nota interna', 'owner': ana.ask('GET', '/state')['me']['id']})
    owner.ask('POST', f'/client/projects/{house}/questions', json={'text': 'Pregunta del mandante'})
    deliver(socio, house)
    ask(builder, house, 'Consulta de obra')
    other = socio.ask('POST', '/projects', json={'name': 'Otro proyecto'})['id']
    for method, path, body in (('GET', f'/projects/{house}', None), ('GET', f'/projects/{house}/versions/1', None), ('GET', f'/projects/{house}/compare?before=1&after=1', None), ('GET', f'/history?project={house}', None), ('GET', f'/proposals/{pending}/file', None),
                               ('POST', f'/proposals/{pending}/approve', {'version': 1}), ('POST', f'/projects/{house}/observations', {'text': 'x', 'owner': 'x'}), ('GET', f'/client/projects/{house}', None), ('GET', f'/client/projects/{house}/report.pdf', None), ('GET', f'/builder/projects/{other}', None),
                               ('POST', f'/client/projects/{house}/questions', {'text': 'x'}), ('POST', f'/builder/projects/{house}/deliveries', {'version': 1, 'changes': []}), ('PATCH', f'/builder/projects/{house}', {'model': True}), ('POST', f'/builder/projects/{house}/people', {'name': 'x'}), ('POST', f'/builder/projects/{house}/contract', {'delivery': 'x'})):
        builder.ask(method, path, 404, **({'json': body} if body is not None else {}))
    for path in ('/history', '/report', '/report.pdf', '/history.csv'):
        builder.ask('GET', path, 403)
    for path in ('', '/report.pdf', '/history.csv', '/drawing'):
        owner.ask('GET', f'/builder/projects/{house}{path}', 404)
    state, page = builder.ask('GET', '/state'), site(builder, house)
    seen = json.dumps([state, page], ensure_ascii=False) + builder.ask('GET', f'/builder/projects/{house}/history.csv').text
    for word in ('Alternativa', 'Nota interna', 'Pregunta del mandante', 'Marta', 'Inmobiliaria', 'Otro proyecto', 'Beto', '"unsent"', SECRET):
        assert word not in seen, word
    client_side = json.dumps([owner.ask('GET', '/state'), owner.ask('GET', f'/client/projects/{house}')], ensure_ascii=False)
    assert 'Consulta de obra' not in client_side and 'Pedro' not in client_side and 'Andes' not in client_side
    # What goes on inside does not move their counter, and the rest of the office does see the question.
    ana.propose(house, edited(raise_wall(1, 3.1)), 1, 'Otra')
    builder.ask('GET', f"/state?rev={builder.ask('GET', '/state')['rev']}", 204)
    assert [(o['owes'], o['by']) for o in ana.ask('GET', f'/projects/{house}')['observations'] if o['builder']] == [('oficina', 'constructora')]


def test_each_delivery_says_who_got_it_and_silence_is_not_a_yes(monkeypatch, team, house, builder):
    socio = team['socio']
    team['Ana'].ask('POST', f'/builder/projects/{house}/deliveries', 403, json={'version': 1, 'changes': [{'version': 1, 'title': 'x'}]})
    assert deliver(socio, house) == {'number': 1}
    deliver(socio, house, 409)
    assert site(socio, house)['deliveries'][0]['receipts'] == []
    builder.ask('GET', '/state')
    assert site(socio, house)['deliveries'][0]['receipts'] == []
    site(builder, house)
    first = site(builder, house)['deliveries'][0]
    assert [(r['who'], r['what']) for r in first['receipts']] == [('Pedro', 'vista')]
    monkeypatch.setattr(model_versions, 'plans_pdf', lambda blob: b'%PDF')
    builder.ask('GET', f"/builder/deliveries/{first['id']}/plans.pdf")
    builder.ask('GET', f"/builder/deliveries/{first['id']}/model", 403)
    socio.ask('PATCH', f'/builder/projects/{house}', json={'model': True})
    assert b'ISO-10303' in builder.ask('GET', f"/builder/deliveries/{first['id']}/model").content
    assert [r['what'] for r in site(socio, house)['deliveries'][0]['receipts']] == ['vista', 'planos', 'modelo']
    answer(socio, 'deliveries', first['id'], status=403)
    wait(monkeypatch, 8)
    page = site(builder, house)
    assert page['deliveries'][0]['status'] == 'open' and page['deliveries'][0]['days_late'] == 1 and page['punctuality']['constructora']['missed'] == 1
    site(builder, house)
    assert sum('Venció sin respuesta la entrega 1' in e['text'] for e in site(builder, house)['events']) == 1
    # A new delivery replaces it: the old one can no longer be answered by mistake.
    change(team, house, edited(raise_wall(0, 3.1)), 1)
    deliver(socio, house, reason='')
    answer(builder, 'deliveries', first['id'], status=409)
    second = site(builder, house)['deliveries'][0]
    answer(builder, 'deliveries', second['id'], ok=False, status=422)
    answer(builder, 'deliveries', second['id'], ok=False, note='El muro topa con la viga')
    page = site(builder, house)
    assert page['deliveries'][0]['status'] == 'objected' and [(q['text'], q['owes'], q['delivery']) for q in page['questions']] == [('El muro topa con la viga', 'oficina', 2)]
    answer(builder, 'deliveries', second['id'], ok=False, note='De nuevo', status=409)
    wait(monkeypatch, 20)
    answer(builder, 'deliveries', second['id'])
    page = site(builder, house)
    # The objection came in time, and accepting it later does not turn it into a delay.
    assert page['deliveries'][0]['status'] == 'accepted' and page['punctuality']['constructora'] == {'asked': 2, 'on_time': 1, 'late': 0, 'missed': 1, 'waiting': 0, 'worst': 1}
    assert page['punctuality']['oficina']['missed'] == 1
    with sqlite3.connect(api.office().path) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE builder_deliveries SET note='otra' WHERE number=2")


def test_questions_have_the_same_deadline_for_both(monkeypatch, team, house, builder):
    socio, ana = team['socio'], team['Ana']
    deliver(socio, house)
    pedro = site(socio, house)['people'][0]['id']
    contract(socio, builder, house, days=5)
    ask(builder, house, '¿Qué baranda va?', 422, days=4)
    ask(socio, house, '¿Cuándo hormigonan?', 422, owner=pedro, days=4)
    ask(socio, house, '¿Cuándo hormigonan?', 422)
    ask(ana, house, 'x', 403, owner=pedro)
    mine, theirs = ask(builder, house, '¿Qué baranda va?')['id'], ask(socio, house, '¿Cuándo hormigonan?', owner=pedro, days=10)['id']
    assert [w['kind'] for w in site(builder, house)['waiting']] == ['delivery', 'question']
    # Nobody closes what the other side asked.
    reply(builder, theirs, kind='close', status=403)
    reply(socio, mine, kind='close', status=403, path='/observations/')
    wait(monkeypatch, 7)
    expired = [e['text'] for e in site(builder, house)['events'] if 'Venció sin respuesta la observación' in e['text']]
    assert len(expired) == 1 and '¿Qué baranda va?' in expired[0]
    assert [o['text'] for o in team['Gerardo'].ask('GET', '/report')['unanswered'] if o['days_late'] > 0] == ['¿Qué baranda va?']
    reply(ana, mine, 'La del detalle 4', path='/observations/')
    reply(builder, theirs, 'El lunes')
    both = site(builder, house)['punctuality']
    assert both['oficina'] == {'asked': 1, 'on_time': 0, 'late': 1, 'missed': 0, 'waiting': 0, 'worst': 2} and both['constructora']['on_time'] == 2
    reply(builder, mine, 'Falta la altura', kind='again')
    assert site(builder, house)['punctuality']['oficina'] == {'asked': 2, 'on_time': 0, 'late': 1, 'missed': 0, 'waiting': 1, 'worst': 2}


def test_the_contract_against_what_is_built_today(monkeypatch, team, house, builder, owner):  # noqa: F811
    socio = team['socio']
    draw(monkeypatch, sheets('plan', gross=100.0))
    deliver(socio, house)
    assert site(builder, house)['comparison'] is None
    delivery = site(socio, house)['deliveries'][0]['id']
    team['Ana'].ask('POST', f'/builder/projects/{house}/contract', 403, json={'delivery': delivery})
    socio.ask('POST', f'/builder/projects/{house}/contract', json={'delivery': delivery})
    answer(socio, 'contracts', site(socio, house)['new_contract']['id'], status=403)
    assert site(builder, house)['comparison'] is None  # Proposing it is not agreeing.
    answer(builder, 'contracts', site(builder, house)['new_contract']['id'])
    assert site(builder, house)['comparison']['verdict'] == 'La entrega 1 es el plano contratado.'
    # The client gets a version at a time and approves only one of them.
    socio.ask('POST', f'/client/projects/{house}/deliveries', json={'version': 1, 'changes': socio.ask('GET', f'/client/projects/{house}')['office']['unsent']})
    height = walls(ifcopenshell.file.from_string(HOUSE))[0].Representation.Representations[0].Items[0].Depth
    steps = [raise_wall(0, height + 1)], [raise_wall(0, height + 1), rename('IfcSpace', 0, 'Estudio')], [raise_wall(0, height), rename('IfcSpace', 0, 'Estudio')]
    for version, (made, title, who) in enumerate(zip(steps, ('Muro más alto', 'Dormitorio a estudio', 'Muro como estaba'), ('Marta', '', 'Constructora Andes')), 1):
        change(team, house, edited(lambda f: [s(f) for s in made]), version, title, asked_by=who, cost='850000')
        if version == 2:
            socio.ask('POST', f'/client/projects/{house}/deliveries', json={'version': 3, 'changes': socio.ask('GET', f'/client/projects/{house}')['office']['unsent']})
            made = owner.ask('GET', f'/client/projects/{house}')['deliveries'][0]['changes']
            owner.ask('POST', f"/client/changes/{made[1]['id']}/decide", json={'ok': True})
            deliver(socio, house, reason='')
            assert site(builder, house)['comparison']['state'] == 'pending'
            draw(monkeypatch, sheets('plan', gross=102.1))
            found = site(builder, house)['comparison']
            assert found['state'] == 'ready' and found['counts']['modified'] == 2 and found['gross'] == {'before': 100.0, 'after': 102.1}
            assert 'pasa de 100 a 102,1 m²' in found['verdict']
            wall = next(q for q in found['quantities'] if q['kind'] == 'Muros')
            assert wall['diff'] > 1 and [q['kind'] for q in found['changes'][0]['quantities']] == ['Muros'] and found['changes'][1]['quantities'] == []
            facts = [{f['what']: f['text'] for f in c['facts']} for c in found['changes']]
            assert facts[0]['Lo pidió'] == 'Marta, según declaró la oficina.' and facts[1]['Lo pidió'] == 'La oficina no declaró quién lo pidió.'
            assert 'No hay visto bueno del mandante' in facts[0]['Lo aprobó'] and 'Marta, por el mandante' in facts[1]['Lo aprobó']
            assert 'puede responder hasta' in facts[0]['Entrega']
            # The price that the office told the client is not for whoever builds.
            assert '850000' not in json.dumps(site(builder, house)) and SECRET not in json.dumps(site(builder, house))
            assert builder.ask('GET', f'/builder/projects/{house}/drawing')['levels']
    deliver(socio, house, reason='')
    draw(monkeypatch, sheets('plan', gross=102.1))
    found = site(builder, house)['comparison']
    assert [c['undone'] for c in found['changes']] == [True, False, True] and found['quantities'] == [] and found['counts']['modified'] == 1
    with fitz.open(stream=builder.ask('GET', f'/builder/projects/{house}/report.pdf').content, filetype='pdf') as pdf:
        text = ' '.join(''.join(p.get_text() for p in pdf).split())
    assert 'Superficie edificada' in text and 'Se deshizo después' in text and 'No dice de quién es la responsabilidad' in text
    # Both read the same comparison, and so does the client, with what was never put to them.
    assert site(socio, house)['comparison'] == found
    theirs = owner.ask('GET', f'/client/projects/{house}')
    assert theirs['works']['comparison'] == found and theirs['works']['unapproved'] == ['Muro más alto', 'Muro como estaba']
    assert theirs['alerts'][-1] == 'Desde el contrato, Constructora Andes recibió 2 cambios sin tu visto bueno: Muro más alto, Muro como estaba.'
    assert owner.ask('GET', f'/client/projects/{house}/drawing')['levels']
    builder.ask('GET', f'/client/projects/{house}/drawing', 404)
    owner.ask('GET', f'/builder/projects/{house}/drawing', 404)
    with fitz.open(stream=owner.ask('GET', f'/client/projects/{house}/report.pdf').content, filetype='pdf') as pdf:
        assert 'Lo contratado con Constructora Andes' in ' '.join(''.join(p.get_text() for p in pdf).split())
    # Their page is asked for again when the builder answers, and not when the builder asks the office something.
    rev = owner.ask('GET', '/state')['rev']
    ask(builder, house, 'Consulta de obra')
    owner.ask('GET', f'/state?rev={rev}', 204)
    answer(builder, 'deliveries', site(builder, house)['deliveries'][0]['id'])
    assert owner.ask('GET', f'/state?rev={rev}')['rev'] != rev
    assert 'Consulta de obra' not in json.dumps(owner.ask('GET', f'/client/projects/{house}'), ensure_ascii=False)


def test_the_agreed_drawings_change_only_when_both_agree(team, house, builder):
    socio = team['socio']
    deliver(socio, house)
    contract(socio, builder, house)
    first = site(builder, house)
    socio.ask('POST', f'/builder/projects/{house}/contract', 409, json={'delivery': first['contract']['delivery_id'], 'days': 7})
    socio.ask('POST', f'/builder/projects/{house}/contract', json={'delivery': first['contract']['delivery_id'], 'days': 3})
    assert site(builder, house)['days'] == 7
    answer(builder, 'contracts', site(builder, house)['new_contract']['id'], ok=False, note='Tres días no alcanzan')
    page = site(builder, house)
    assert page['days'] == 7 and page['contract']['id'] == first['contract']['id'] and page['new_contract']['note'] == 'Tres días no alcanzan'
    socio.ask('PATCH', f'/builder/projects/{house}', 409, json={'name': 'Otra constructora'})
    socio.ask('PATCH', f'/builder/projects/{house}', json={'active': False})
    site(builder, house, 404)
    assert builder.ask('GET', '/state')['projects'] == []


def test_measures_come_from_the_geometry():
    found = model_versions.quantities(HOUSE.encode())
    f = ifcopenshell.file.from_string(HOUSE)
    wall = next(w for w in f.by_type('IfcWall') if w.Name == 'Muro norte P2')
    kind, unit, value = found[wall.GlobalId]
    assert (kind, unit) == ('Muros', 'm²') and 15 < value < 25
    assert sum(v[0] == 'Puertas' for v in found.values()) == len(f.by_type('IfcDoor'))
