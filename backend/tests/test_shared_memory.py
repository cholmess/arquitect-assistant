"""The memory of an office: what it keeps, what it asks, and that it stays at home."""
import json

from app.core import site_types
from tests.test_office_style import flat_plan, house_plan, turned
from tests.test_shared_office import Person, client, house, team  # noqa: F401
from tests.test_model_merge import edited, raise_wall

PLAN = {'name': 'Casa Roble', 'kind': 'casas', 'bedrooms': 2, 'living_m': 4.2, 'beds_m': [3.1, 2.9], 'depth_m': 7}


def test_plans_details_and_corrections_are_kept_changed_and_erased(team):
    ana, boss = team['Ana'], team['Gerardo']
    plan = ana.ask('POST', '/memory', json={'kind': 'planta', 'plan': PLAN})['id']
    ana.ask('POST', '/memory', json={'kind': 'detalle', 'key': 'sill_m', 'value': 1})
    lesson = team['socio'].ask('POST', '/memory', json={'kind': 'correccion', 'text': 'Acotar los vanos desde el eje del muro.'})['id']
    got = boss.ask('GET', '/memory')
    assert got['plans'][0]['living_m'] == 4.2 and got['plans'][0]['view']['depth_m'] == 7 and len(got['plans'][0]['view']['rooms']) > 5
    assert got['details']['sill_m']['value'] == 1 and got['details']['sill_m']['who'] == 'Ana' and not got['can']
    assert boss.ask('GET', '/state')['memory'] == {'lessons': [{'id': lesson, 'text': 'Acotar los vanos desde el eje del muro.'}], 'suggestions': 0}
    for method, path, sent in (('POST', '/memory', {'kind': 'detalle', 'key': 'sill_m', 'value': 1.1}), ('DELETE', f'/memory/{plan}', None), ('POST', '/memory/seen', {'work': 'a' * 12, 'style': {}})):
        boss.ask(method, path, 403, json=sent)
    ana.ask('POST', '/memory', json={'kind': 'planta', 'id': plan, 'plan': {**PLAN, 'depth_m': 7.5}})
    assert [p['depth_m'] for p in ana.ask('GET', '/memory')['plans']] == [7.5]
    assert 'ya tiene una planta' in ana.ask('POST', '/memory', 409, json={'kind': 'planta', 'plan': PLAN})['detail']
    kept = ana.ask('GET', '/memory.json').json()
    assert kept['oficina'] == 'Estudio Norte' and kept['plantas'][0]['name'] == 'Casa Roble' and kept['detalles'][0]['value'] == 1 and kept['correcciones'][0]['who'] == 'Sofía'
    ana.ask('DELETE', f'/memory/{plan}')
    ana.ask('DELETE', f'/memory/{plan}', 404)
    assert not ana.ask('GET', '/memory')['plans']
    told = boss.ask('GET', '/history')
    assert told['intact'] and told['events'][0]['text'] == 'Ana borró de la memoria de la oficina: la planta «Casa Roble».'


def test_a_drawn_plan_is_turned_and_kept(team):
    sent = {'kind': 'planta', 'orient': True, 'plan': {'name': 'Tipo D2', 'kind': 'departamentos', 'drawing': turned(flat_plan(), 90, True)}}
    team['Ana'].ask('POST', '/memory', json=sent)
    plan = team['Ana'].ask('GET', '/memory')['plans'][0]
    assert plan['bedrooms'] == 2 and (plan['view']['length_m'], plan['view']['depth_m']) == (8, 6.5)
    site_types.clean_style({'plans': [{k: plan[k] for k in ('name', 'kind', 'bedrooms', 'drawing')}]})
    assert 'costados' in team['Ana'].ask('POST', '/memory', 422, json={**sent, 'plan': {**sent['plan'], 'name': 'Casa', 'kind': 'casas'}})['detail']


def test_one_office_never_reaches_the_memory_of_another(team, client):  # noqa: F811
    ana = team['Ana']
    ids = [ana.ask('POST', '/memory', json=j)['id'] for j in ({'kind': 'planta', 'plan': PLAN}, {'kind': 'detalle', 'key': 'sill_m', 'value': 1.2}, {'kind': 'correccion', 'text': 'Cotas al eje'})]
    for work in ('encargo-0001', 'encargo-0002'):
        ana.ask('POST', '/memory/seen', json={'work': work, 'style': {'details': {'clear_m': 2.7}}})
    other = Person(client, client.post('/api/v1/shared-office/offices', json={'name': 'Estudio Sur', 'person': 'Raúl', 'role': 'socio'}).json()['key'])
    empty = other.ask('GET', '/memory')
    assert not (empty['plans'] or empty['details'] or empty['lessons'] or empty['suggestions'])
    for item in ids:
        other.ask('DELETE', f'/memory/{item}', 404)
    other.ask('POST', '/memory', 404, json={'kind': 'planta', 'id': ids[0], 'plan': {**PLAN, 'name': 'Robada'}})
    other.ask('POST', '/memory/seen', json={'work': 'encargo-0001', 'style': {}})  # the same name of work
    other.ask('POST', '/memory', json={'kind': 'detalle', 'key': 'sill_m', 'value': .5})
    mine = ana.ask('GET', '/memory')
    assert mine['details']['sill_m']['value'] == 1.2 and mine['plans'][0]['name'] == 'Casa Roble' and mine['suggestions'][0]['value'] == 2.7
    assert 'Roble' not in json.dumps([other.ask('GET', p) for p in ('/memory', '/history', '/state')], ensure_ascii=False) + other.ask('GET', '/memory.json').text
    assert client.get('/api/v1/shared-office/memory').status_code == 401


def test_nobody_from_another_company_sees_it(team, house):  # noqa: F811
    socio = team['socio']
    socio.ask('POST', '/memory', json={'kind': 'correccion', 'text': 'Secreto de la oficina'})
    socio.ask('PATCH', f'/client/projects/{house}', json={'name': 'Familia Pérez'})
    invite = socio.ask('POST', f'/client/projects/{house}/people', json={'name': 'Marta'})['invite']
    marta = Person(socio.client, socio.client.post('/api/v1/shared-office/join', json={'invite': invite}).json()['key'])
    marta.ask('GET', '/memory', 403)
    marta.ask('GET', '/memory.json', 403)
    marta.ask('POST', '/memory', 403, json={'kind': 'correccion', 'text': 'x y z'})
    assert 'Secreto' not in json.dumps(marta.ask('GET', '/state'), ensure_ascii=False)


def test_a_correction_repeated_in_two_works_is_asked_and_never_kept_alone(team):
    ana, beto = team['Ana'], team['Beto']
    saw = lambda who, work, **style: who.ask('POST', '/memory/seen', json={'work': work, 'style': style})['suggestions']
    own = {k: v for k, v in PLAN.items() if k != 'name'}
    assert saw(ana, 'encargo-0001', details={'sill_m': 1.0, 'clear_m': 2.45}, plans=[own]) == []
    assert saw(ana, 'encargo-0001', details={'sill_m': 1.0}, plans=[own]) == []  # drawn twice, one work
    got = saw(beto, 'encargo-0002', details={'sill_m': 1.0}, plans=[own])
    assert [(s['kind'], s['times'], s['who']) for s in got] == [('detalle', 2, ['Ana', 'Beto']), ('planta', 2, ['Ana', 'Beto'])]
    assert got[0]['text'] == 'Antepecho de ventanas, 1 m' and got[0]['before'] == .9 and not ana.ask('GET', '/memory')['details']
    ana.ask('POST', '/memory', json={'kind': 'detalle', 'key': 'sill_m', 'value': 1.0})
    ana.ask('POST', '/memory/decline', json={'key': got[1]['key'], 'value': got[1]['value']})
    assert not ana.ask('GET', '/memory')['suggestions'] and ana.ask('GET', '/state')['memory']['suggestions'] == 0
    # With it in memory, going back to the starting value is now the correction.
    saw(ana, 'encargo-0003', details={'sill_m': .9})
    assert [s['value'] for s in saw(ana, 'encargo-0004', details={'sill_m': .9})] == [.9]
    # Erased, it is not asked again at once.
    ana.ask('DELETE', '/memory/' + ana.ask('GET', '/memory')['details']['sill_m']['id'])
    assert not ana.ask('GET', '/memory')['suggestions']
    ana.ask('POST', '/memory/seen', 422, json={'work': '../x', 'style': {}})
    ana.ask('POST', '/memory/seen', 422, json={'work': 'encargo-0009', 'style': {'details': {'sill_m': 99}}})


def test_the_same_remark_on_two_proposals_becomes_a_suggestion(team, house):  # noqa: F811
    ana, socio = team['Ana'], team['socio']
    first = ana.propose(house, edited(raise_wall(0, 3.1)), 1, 'Muro')['id']
    second = ana.propose(house, edited(raise_wall(1, 3.1)), 1, 'Otro muro')['id']
    socio.ask('POST', f'/projects/{house}/observations', json={'text': 'Faltan las cotas de los vanos en los baños', 'proposal': first})
    socio.ask('POST', f'/projects/{house}/observations', json={'text': '¿Y las cotas de vanos del baño?', 'proposal': first})
    assert not ana.ask('GET', '/memory')['suggestions']  # the same proposal twice
    socio.ask('POST', f'/proposals/{second}/reject', json={'note': 'Otra vez falta la cota del vano en baños'})
    got = ana.ask('GET', '/memory')['suggestions']
    assert [(s['kind'], s['times']) for s in got] == [('correccion', 2)]
    ana.ask('POST', '/memory', json={'kind': 'correccion', 'text': 'Acotar los vanos de los baños'})
    assert not ana.ask('GET', '/memory')['suggestions']
    ana.ask('DELETE', '/memory/' + ana.ask('GET', '/memory')['lessons'][0]['id'])
    assert not ana.ask('GET', '/memory')['suggestions']
