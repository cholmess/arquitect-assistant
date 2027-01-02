"""One list of projects: what was only in a browser joins the office with its history."""
import copy
import json
from pathlib import Path

import pytest

from tests.test_shared_office import Person, client, team  # noqa: F401

KEPT = json.loads(json.loads((Path(__file__).parent / 'fixtures/workspace_extensions_v2.json').read_bytes())['portableJson'])


def alone(index=0):
    """One project as the browser sends it."""
    dossier = copy.deepcopy(KEPT['workspace']['projects'][index])
    return {'schema': KEPT['schema'], 'workspace': {**KEPT['workspace'], 'projects': [dossier], 'selectedId': None},
            'extensions': [copy.deepcopy(e) for e in KEPT['extensions'] if e['project']['id'] == dossier['project']['id']]}


def edited(body, actor, owner='Estudio'):
    body = copy.deepcopy(body)
    d = body['workspace']['projects'][0]
    before = {k: d['project'][k] for k in ('name', 'code', 'owner', 'dueDate')}
    at = '2027-01-02T12:00:00.000Z'
    d['project'].update(owner=owner, updatedAt=at)
    d['history'].append({'seq': len(d['history']) + 1, 'at': at, 'actor': actor, 'type': 'project_edited', 'itemId': None,
                         'details': {'summary': 'Cambio de responsable', 'data': {'before': before, 'after': {**before, 'owner': owner}}}})
    return body


def started(actor):
    """A list that was born in the office."""
    body = alone()
    d = body['workspace']['projects'][0]
    first = d['history'][0]
    from app.core.workspace_snapshot_schema import SEEDS
    seed = SEEDS['templates'][first['details']['data']['template']]
    first['actor'] = actor
    d.update(history=[first], items=copy.deepcopy(seed['items']), activeDisciplines=list(seed['activeDisciplines']))
    d['project'] = {**{k: v for k, v in first['details']['data'].items()}, 'id': 'nuevo', 'createdAt': first['at'], 'updatedAt': first['at'], 'archivedAt': None}
    first['details']['data']['id'] = 'nuevo'
    return {**body, 'extensions': []}


def shown(person, project):
    return next(p for p in person.ask('GET', '/state')['projects'] if p['id'] == project)


def test_a_project_of_one_browser_joins_the_office_whole_and_once(team):
    body = alone()
    own = body['workspace']['projects'][0]
    made = team['socio'].ask('POST', '/documents', json={'body': body})['id']
    kept = team['Ana'].ask('GET', f'/projects/{made}/documents')
    assert kept == {'rev': 1, 'body': body} and body['extensions']
    row = shown(team['Ana'], made)
    assert row['name'] == own['project']['name'] and row['due_date'] == (own['project']['dueDate'] or None)
    assert row['documents']['origin'] == f"{own['project']['id']}|{own['project']['createdAt']}" and row['documents']['origin_events'] == len(own['history']) + len(body['extensions'][0]['events'])
    again = team['Gerardo'].ask('POST', '/documents', 409, json={'body': body})
    assert again['project'] == made
    assert len(team['socio'].ask('GET', '/state')['projects']) == 1
    told = team['socio'].ask('GET', '/history')
    assert told['intact'] and 'que tenía en su navegador desde' in told['events'][0]['text']


def test_an_architect_joins_theirs_to_a_shared_project_but_does_not_create_one(team):
    team['Ana'].ask('POST', '/documents', 403, json={'body': alone()})
    project = team['socio'].ask('POST', '/projects', json={'name': 'Casa Los Robles'})['id']
    assert shown(team['Ana'], project)['documents'] is None
    assert team['Ana'].ask('POST', '/documents', json={'body': alone(), 'project': project}) == {'id': project}
    assert shown(team['Ana'], project)['name'] == 'Casa Los Robles'
    other = alone(1) if len(KEPT['workspace']['projects']) > 1 else started('Beto')
    team['Beto'].ask('POST', '/documents', 409, json={'body': other, 'project': project})


def test_two_people_never_overwrite_each_other(team):
    project = team['socio'].ask('POST', '/documents', json={'body': alone()})['id']
    path = f'/projects/{project}/documents'
    assert team['Ana'].ask('PUT', path, json={'rev': 1, 'body': edited(alone(), 'Ana')}) == {'rev': 2}
    team['Beto'].ask('PUT', path, 409, json={'rev': 1, 'body': edited(alone(), 'Beto', 'Otro')})
    # Knowing the revision is not enough: what Ana saved has to be there.
    team['Beto'].ask('PUT', path, 409, json={'rev': 2, 'body': edited(alone(), 'Beto', 'Otro')})
    both = edited(edited(alone(), 'Ana'), 'Beto', 'Otro')
    assert team['Beto'].ask('PUT', path, json={'rev': 2, 'body': both}) == {'rev': 3}
    assert team['Ana'].ask('GET', path)['body'] == both
    assert 'Beto actualizó los datos de la lista' in team['socio'].ask('GET', '/history')['events'][0]['text']


def test_every_change_is_signed_by_whoever_saves_it(team):
    project = team['socio'].ask('POST', '/documents', json={'body': alone()})['id']
    team['Ana'].ask('PUT', f'/projects/{project}/documents', 422, json={'rev': 1, 'body': edited(alone(), 'Sofía')})
    empty = team['socio'].ask('POST', '/projects', json={'name': 'Nuevo'})['id']
    team['Ana'].ask('PUT', f'/projects/{empty}/documents', 422, json={'rev': 0, 'body': started('Sofía')})
    assert team['Ana'].ask('PUT', f'/projects/{empty}/documents', json={'rev': 0, 'body': started('Ana')}) == {'rev': 1}
    found = shown(team['Ana'], empty)['documents']
    assert found['reviewed'] == 0 and found['required'] > 0


@pytest.mark.parametrize('spoil', [
    lambda b: b['workspace']['projects'][0]['items'][0].update(status='submitted'),
    lambda b: b['workspace']['projects'][0]['history'].pop(),
    lambda b: b['workspace'].update(projects=[]),
    lambda b: b.update(extensions=[{}]),
    lambda b: b.update(schema='project-workspace/v1'),
])
def test_a_list_that_does_not_replay_is_refused(team, spoil):
    body = alone()
    spoil(body)
    team['socio'].ask('POST', '/documents', 422, json={'body': body})
    assert team['socio'].ask('GET', '/state')['projects'] == []


def test_an_archived_project_keeps_its_list_and_takes_no_changes(team):
    project = team['socio'].ask('POST', '/documents', json={'body': alone()})['id']
    team['socio'].ask('PATCH', f'/projects/{project}', json={'archived': True})
    team['Ana'].ask('PUT', f'/projects/{project}/documents', 409, json={'rev': 1, 'body': edited(alone(), 'Ana')})
    assert team['Ana'].ask('GET', f'/projects/{project}/documents')['rev'] == 1


def test_other_companies_and_strangers_see_nothing_of_it(team, client):
    project = team['socio'].ask('POST', '/documents', json={'body': alone()})['id']
    team['socio'].ask('PATCH', f'/client/projects/{project}', json={'name': 'Familia Rojas'})
    invite = team['socio'].ask('POST', f'/client/projects/{project}/people', json={'name': 'Marta'})['invite']
    marta = Person(client, client.post('/api/v1/shared-office/join', json={'invite': invite}).json()['key'])
    marta.ask('GET', f'/projects/{project}/documents', 404)
    marta.ask('PUT', f'/projects/{project}/documents', 404, json={'rev': 1, 'body': edited(alone(), 'Marta')})
    marta.ask('POST', '/documents', 403, json={'body': alone()})
    seen = json.dumps(marta.ask('GET', '/state'))
    assert 'documents' not in seen and 'navegador' not in seen
    assert client.get(f'/api/v1/shared-office/projects/{project}/documents').status_code == 401
