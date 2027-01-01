"""The structural engineer and the inspector of the works: what each one reads, reviews and owes."""
import json
import sqlite3

import fitz
import ifcopenshell
import pytest

from app.api import shared_office as api
from app.core import model_merge, model_versions
from tests.test_model_merge import HOUSE, edited, raise_wall, rename, walls
from tests.test_shared_builder import answer, ask, builder, contract, deliver, reply, site, wait  # noqa: F401  Fixtures.
from tests.test_shared_client import SECRET, change, draw, owner, sheets  # noqa: F401  Fixtures.
from tests.test_shared_office import Person, client, house, team  # noqa: F401  Fixtures.


def enter(client, team, house, path, company, name):  # noqa: F811
    team['socio'].ask('PATCH', f'/{path}/projects/{house}', json={'name': company})
    invite = team['socio'].ask('POST', f'/{path}/projects/{house}/people', json={'name': name})['invite']
    return Person(client, client.post('/api/v1/shared-office/join', json={'invite': invite}).json()['key'])


@pytest.fixture
def engineer(client, team, house):  # noqa: F811
    return enter(client, team, house, 'engineer', 'Cálculo Austral', 'Elena')


@pytest.fixture
def inspector(client, team, house, builder):  # noqa: F811
    return enter(client, team, house, 'inspector', 'Inspecciones Maipo', 'Iván')


def bench(person, project, status=200):
    return person.ask('GET', f'/engineer/projects/{project}', status)


def send(person, project, status=200, **more):
    own = bench(person, project)['office']
    return person.ask('POST', f'/engineer/projects/{project}/reviews', status, json={'version': own['version'], 'changes': own['unsent'], **more})


def decide(person, side, item, ok=True, note='', status=200, **more):
    return person.ask('POST', f'/{side}/reviews/{item}/decide', status, json={'ok': ok, 'note': note, **more})


def bearing(index, value):
    """What the model declares of a wall; None leaves it unsaid."""
    def edit(f):
        for rel in walls(f)[index].IsDefinedBy:
            for p in getattr(rel.RelatingPropertyDefinition, 'HasProperties', ()):
                if p.Name == 'LoadBearing':
                    if value is None:
                        p.Name = 'Otra'
                    else:
                        p.NominalValue = f.create_entity('IfcBoolean', value)
    return edit


def test_the_model_says_what_is_structural():
    def marks(before, after):
        return {i['name']: i['structure'] for i in model_merge.compare(model_merge.read(before), model_merge.read(after))['items']}
    names = [w.Name for w in walls(ifcopenshell.file.from_string(HOUSE))]
    for value in (True, False, None):  # None: the model does not say, and that is told.
        before = edited(bearing(0, value))
        assert marks(before, edited(raise_wall(0, 3.1), before))[names[0]] is value
    assert marks(HOUSE, edited(rename('IfcWall', 0, 'Otro nombre'))) == {'Otro nombre': False}
    assert set(marks(HOUSE, edited(rename('IfcSpace', 0, 'Estudio'))).values()) == {False}


def test_an_engineer_gets_what_touches_the_structure(monkeypatch, team, house, engineer, builder, owner):  # noqa: F811
    socio = team['socio']
    team['Ana'].ask('POST', f'/engineer/projects/{house}/reviews', 403, json={'version': 1, 'changes': []})
    send(socio, house, 422, days=3)
    assert send(socio, house) == {'number': 1}
    send(socio, house, 409)
    change(team, house, edited(raise_wall(0, 3.1)), 1, asked_by='Marta', cost='850000')
    change(team, house, edited(lambda f: (raise_wall(0, 3.1)(f), rename('IfcSpace', 0, 'Estudio')(f))), 2, title='Dormitorio a estudio')
    mine = next(p for p in socio.ask('GET', '/state')['projects'] if p['id'] == house)['engineer']
    assert mine['unsent'] == 2 and mine['touching'] == ['Muro más alto']
    assert [(u['elements'], u['unsure']) for u in bench(socio, house)['office']['unsent']] == [(1, 0), (0, 0)]
    first = bench(engineer, house)['deliveries'][0]
    own = bench(socio, house)['office']
    socio.ask('POST', f'/engineer/projects/{house}/reviews', 409, json={'version': 3, 'changes': own['unsent'][:1]})  # Nothing may be left out.
    socio.ask('POST', f'/engineer/projects/{house}/reviews', json={'version': 3, 'changes': [{**u, 'reason': ''} for u in own['unsent']]})
    decide(engineer, 'engineer', first['id'], status=409)
    page = bench(engineer, house)
    now = page['deliveries'][0]
    assert now['changes']['counts'] == {'added': 0, 'removed': 0, 'modified': 1} and now['changes']['unsure'] == 0 and [t['elements'] for t in now['told']] == [1, 0]
    assert [r['what'] for r in now['receipts']] == ['vista']
    plan = engineer.ask('GET', f"/engineer/reviews/{now['id']}/drawing")
    assert {m['guid'] for level in plan['levels'] for m in level['marks']} <= {i['guid'] for i in now['changes']['items']} and len(plan['elevations']) == 1
    engineer.ask('GET', f"/engineer/reviews/{now['id']}/model", 403)
    seen = json.dumps([page, engineer.ask('GET', '/state')], ensure_ascii=False) + engineer.ask('GET', f'/engineer/projects/{house}/history.csv').text
    for word in (SECRET, '850000', 'Andes', 'Inmobiliaria', 'Pedro', '"unsent"'):
        assert word not in seen, word
    decide(socio, 'engineer', now['id'], status=403)
    decide(engineer, 'inspector', now['id'], status=404)
    decide(engineer, 'engineer', now['id'], ok=False, note='Falta la cadena del muro')
    page = bench(engineer, house)
    assert [(q['text'], q['owes'], q['review']) for q in page['questions']] == [('Falta la cadena del muro', 'oficina', 2)]
    wait(monkeypatch, 9)
    assert sum('Venció sin respuesta la observación' in e['text'] for e in bench(engineer, house)['events']) == 1
    reply(socio, page['questions'][0]['id'], 'Va en la lámina E-02', path='/observations/')
    decide(engineer, 'engineer', now['id'], note='Con la E-02')
    both = bench(socio, house)['punctuality']
    assert both['oficina'] == {'asked': 1, 'on_time': 0, 'late': 1, 'missed': 0, 'waiting': 0, 'worst': 2} and both['calculista'] == {'asked': 1, 'on_time': 1, 'late': 0, 'missed': 0, 'waiting': 0, 'worst': 0}
    with fitz.open(stream=engineer.ask('GET', f'/engineer/projects/{house}/report.pdf').content, filetype='pdf') as pdf:
        text = ' '.join(''.join(p.get_text() for p in pdf).split())
    assert 'Revisión estructural' in text and 'Con la E-02' in text and 'No reemplaza la memoria de cálculo' in text
    with sqlite3.connect(api.office().path) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE reviews SET note='otra' WHERE number=2")


def test_silence_of_the_engineer_is_written_once_and_is_not_a_yes(monkeypatch, team, house, engineer):
    send(team['socio'], house)
    elena = bench(team['socio'], house)['people'][0]['id']
    team['socio'].ask('POST', f'/engineer/projects/{house}/questions', json={'text': '¿Qué fundación va?', 'owner': elena})
    engineer.ask('POST', f'/engineer/projects/{house}/questions', json={'text': '¿Hay mecánica de suelos?'})
    wait(monkeypatch, 8)
    for _ in range(2):
        page = bench(team['socio'], house)
    assert sum('No se da por revisada' in e['text'] for e in page['events']) == 1
    assert page['deliveries'][0]['status'] == 'open' and page['punctuality']['calculista']['missed'] == 2 and page['punctuality']['oficina']['missed'] == 1
    team['socio'].ask('PATCH', f'/engineer/projects/{house}', json={'active': False})
    bench(engineer, house, 404)
    assert engineer.ask('GET', '/state')['projects'] == []


def test_an_inspector_reads_the_works_and_decides_nothing_for_others(monkeypatch, client, team, house, builder, inspector, engineer, owner):  # noqa: F811
    socio = team['socio']
    draw(monkeypatch, sheets('plan'))
    deliver(socio, house)
    contract(socio, builder, house)
    page = site(inspector, house)
    first = page['deliveries'][0]
    assert first['review']['status'] == 'open' and [w['kind'] for w in page['inspector']['waiting']] == ['review'] and {r['who'] for r in first['receipts']} == {'Pedro'}  # Only the builder's.
    for kind, item in (('deliveries', first['id']), ('contracts', page['contract']['id'])):
        answer(inspector, kind, item, status=403)
    decide(builder, 'inspector', first['review']['id'], status=403)
    for person in (builder, owner, engineer):
        decide(person, 'inspector', first['review']['id'], status=403 if person is builder else 404)
    for path in (f'/projects/{house}', f'/client/projects/{house}', f'/engineer/projects/{house}'):
        inspector.ask('GET', path, 404)
    for method, path in (('PATCH', f'/builder/projects/{house}'), ('POST', f'/builder/projects/{house}/deliveries'), ('POST', f'/builder/projects/{house}/contract'), ('PATCH', f'/inspector/projects/{house}'), ('POST', f'/inspector/projects/{house}/people')):
        inspector.ask(method, path, 404, json={'name': 'x', 'version': 1, 'changes': [], 'delivery': first['id']})
    inspector.ask('GET', f"/builder/deliveries/{first['id']}/model", 403)
    socio.ask('PATCH', f'/inspector/projects/{house}', json={'model': True})
    assert b'ISO-10303' in inspector.ask('GET', f"/builder/deliveries/{first['id']}/model").content
    builder.ask('GET', f"/builder/deliveries/{first['id']}/model", 403)
    # An observation goes to whoever must answer it, and only they answer it.
    pedro, ivan = page['people'][0]['id'], page['inspector']['people'][0]['id']
    decide(inspector, 'inspector', first['review']['id'], ok=False, note='Enfierradura sin recubrimiento', owner=pedro)
    theirs = site(builder, house)['questions'][0]
    assert (theirs['by'], theirs['owes']) == ('ito', 'constructora') and [w['kind'] for w in site(builder, house)['waiting']] == ['delivery', 'question']
    reply(socio, theirs['id'], kind='close', status=403, path='/observations/')
    reply(socio, theirs['id'], 'Lo vemos en obra', path='/observations/')
    assert site(inspector, house)['questions'][0]['status'] == 'open'
    reply(builder, theirs['id'], 'Se corrigió')
    reply(inspector, theirs['id'], kind='close')
    ask(inspector, house, '¿Qué hormigón va?')
    ask(builder, house, '¿Cuándo vienes a recibir la losa?', owner=ivan)
    ask(builder, house, 'x', 422, owner=pedro)
    assert sorted((q['by'], q['owes']) for q in site(socio, house)['questions'] if q['status'] == 'open') == [('constructora', 'ito'), ('ito', 'oficina')]
    decide(inspector, 'inspector', first['review']['id'])
    wait(monkeypatch, 8)
    late = site(builder, house)['punctuality']
    assert late['ito'] == {'asked': 2, 'on_time': 1, 'late': 0, 'missed': 1, 'waiting': 0, 'worst': 1} and late['oficina']['missed'] == 1
    assert site(builder, house) == {**site(inspector, house)}
    # Each delivery asks for a new review, and its silence is written once.
    change(team, house, edited(raise_wall(0, 3.1)), 1)
    deliver(socio, house, reason='')
    assert [d['review']['status'] for d in site(inspector, house)['deliveries']] == ['open', 'accepted']
    wait(monkeypatch, 8)
    site(inspector, house)
    assert sum('debía revisarla' in e['text'] for e in site(inspector, house)['events']) == 1
    monkeypatch.setattr(model_versions, 'plans_pdf', lambda blob: b'%PDF')
    with fitz.open(stream=inspector.ask('GET', f'/builder/projects/{house}/report.pdf').content, filetype='pdf') as pdf:
        assert 'Inspecciones Maipo (ITO)' in ' '.join(''.join(p.get_text() for p in pdf).split())
    assert [m['name'] for m in socio.ask('GET', '/state')['inspectors']] == ['Iván'] and 'Iván' not in json.dumps(owner.ask('GET', f'/client/projects/{house}'), ensure_ascii=False)
    socio.ask('PATCH', f'/builder/projects/{house}', json={'active': False})
    site(inspector, house, 404)


def test_there_is_no_inspector_without_a_builder(team, house):
    team['socio'].ask('PATCH', f'/inspector/projects/{house}', 409, json={'name': 'Inspecciones Maipo'})
    team['Ana'].ask('PATCH', f'/engineer/projects/{house}', 403, json={'name': 'Cálculo Austral'})
