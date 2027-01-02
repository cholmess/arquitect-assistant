"""The same lot with the plans and details of each office."""
import math

import ifcopenshell
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point

from app.core import plan_trace, site_brief, site_design, site_plans, site_types
from main import app
from tests.test_site_design import SIDE, STREET, brief

client = TestClient(app)
ROOMS = [{'name': 'Estar', 'at': [2, 1]}, {'name': 'Dormitorio 1', 'at': [2, 5]}, {'name': 'Dormitorio 2', 'at': [6, 5]}, {'name': 'Cocina', 'at': [6, 1]}]


def flat_plan(**more):
    """8 x 6.5 m: windows on one side, door on the left, far from it. Its bedrooms have doors to a terrace."""
    walls = [([0, 0], [8, 0], .2), ([8, 0], [8, 6.5], .2), ([8, 6.5], [0, 6.5], .2), ([0, 6.5], [0, 0], .2), ([0, 3.4], [8, 3.4], .1), ([4, 0], [4, 6.5], .1)]
    openings = [{'kind': 'door', 'p': [0, 5.5], 'width': .9, 'wall': 3, 'swing': 'single', 'hinge': 'b', 'side': 1}, {'kind': 'window', 'p': [2, 0], 'width': 1.6, 'wall': 0},
                {'kind': 'door', 'p': [6, 0], 'width': 1.4, 'wall': 0, 'swing': None}, {'kind': 'door', 'p': [1.5, 3.4], 'width': .8, 'wall': 4, 'swing': 'single', 'hinge': 'a', 'side': -1}]
    return {'walls': [{'a': a, 'b': b, 't': t} for a, b, t in walls], 'openings': openings, 'labels': ROOMS, **more}


def house_plan():
    """A narrow house, 5 x 9 m, the opposite of the starting one."""
    walls = [([0, 0], [5, 0], .2), ([5, 0], [5, 9], .2), ([5, 9], [0, 9], .2), ([0, 9], [0, 0], .2), ([0, 4], [5, 4], .1), ([2.5, 4], [2.5, 9], .1)]
    openings = [{'kind': 'door', 'p': [1, 0], 'width': .9, 'wall': 0, 'swing': 'single', 'hinge': 'a', 'side': 1}, {'kind': 'window', 'p': [3.4, 0], 'width': 2., 'wall': 0},
                {'kind': 'window', 'p': [1.2, 9], 'width': 1.5, 'wall': 2, 'sill': .5}, {'kind': 'window', 'p': [3.8, 9], 'width': 1.5, 'wall': 2}]
    return {'walls': [{'a': a, 'b': b, 't': t} for a, b, t in walls], 'openings': openings, 'labels': [{'name': 'Estar', 'at': [2, 2]}, {'name': 'Dormitorio 1', 'at': [1, 6]}, {'name': 'DORMITORIO 2', 'at': [4, 6]}]}


def style(kind='departamentos', drawing=None, **details):
    plan = {'name': 'Tipo Norte', 'kind': kind, 'bedrooms': 2, 'drawing': site_plans.oriented(drawing or flat_plan(), kind)}
    return {'plans': [plan], 'details': details}


def turned(d, angle, mirror):
    a = math.radians(angle)
    return site_plans.moved(site_plans.checked(d), lambda p: [(-p[0] if mirror else p[0]) * math.cos(a) - p[1] * math.sin(a) + 31.5, (-p[0] if mirror else p[0]) * math.sin(a) + p[1] * math.cos(a) - 12])


@pytest.mark.parametrize('angle', [0, 90, 180, 217])
@pytest.mark.parametrize('mirror', [False, True])
def test_a_drawn_plan_reads_the_same_however_it_was_drawn(angle, mirror):
    got = site_plans.resolve(site_plans.oriented(turned(flat_plan(), angle, mirror), 'departamentos'), 'departamentos')
    assert (round(got['length'], 2), round(got['depth'], 2), got['bedrooms'], len(got['rooms'])) == (8, 6.5, 2, 4)
    door = next(o for o in got['openings'] if o['on'] == 'left')
    assert door['p'] == pytest.approx([0, 5.5], abs=.01)
    original = site_plans.resolve(site_plans.checked(flat_plan()), 'departamentos')
    for one, other in zip(original['openings'], got['openings']):
        assert one['on'] == other['on'] and one['hinge_at'] == pytest.approx(other['hinge_at'], abs=.01) and one['opens_to'] == pytest.approx(other['opens_to'], abs=.01)


@pytest.mark.parametrize('kind,drawing', [('departamentos', flat_plan()), ('casas', house_plan())])
def test_every_copy_keeps_its_rooms_doors_and_windows(kind, drawing):
    s = site_types.clean_style(style(kind, drawing))
    t = site_types.dwelling(2, 90, kind, s)
    plan = site_types.building(t, 2, False, True, 1)
    rooms = plan_trace.rooms(plan['walls'])
    copies = 2 if kind == 'casas' else 8
    for label in plan['labels']:
        assert sum(r.contains(Point(label['at'])) for r in rooms) == 1, label
    assert len(rooms) == copies * len(drawing['labels']) + (2 if kind != 'casas' else 0)
    own = len(plan['openings']) - (4 if kind != 'casas' else 0)
    assert own == copies * len(drawing['openings'])
    for o in plan['openings']:
        w = plan['walls'][o['wall']]
        assert o['width'] / 2 <= o['at'] <= math.dist(w['a'], w['b']) - o['width'] / 2 and o['sill'] < o['head'] <= t['d']['clear_m']
    # Every entrance opens into its dwelling, in the four positions around the stair.
    if kind == 'departamentos':
        assert len(plan['balconies']) == 8
        for o in plan['openings']:
            w = plan['walls'][o['wall']]
            if o['kind'] == 'door' and w['t'] == .15 and abs(w['a'][0] - w['b'][0]) < 1e-6:
                u = [(w['b'][i] - w['a'][i]) / math.dist(w['a'], w['b']) for i in (0, 1)]
                spot = Point([w['a'][i] + u[i] * o['at'] + [-u[1], u[0]][i] * o['side'] * .6 for i in (0, 1)])
                room = next(r for r in rooms if r.contains(spot))
                assert any(room.contains(Point(l['at'])) and 'Dormitorio 1' == l['room'] for l in plan['labels'])


def test_a_plan_that_cannot_be_repeated_says_why():
    bad = flat_plan()
    bad['openings'] = bad['openings'] + [{'kind': 'window', 'p': [8, 2], 'width': 1, 'wall': 1}]
    with pytest.raises(ValueError, match='una sola fachada'):
        site_plans.oriented(bad, 'departamentos')
    with pytest.raises(ValueError, match='rectángulo cerrado'):
        site_plans.oriented({**flat_plan(), 'walls': flat_plan()['walls'][:3] + flat_plan()['walls'][4:], 'openings': []}, 'departamentos')
    with pytest.raises(ValueError, match='nombre de cada recinto'):
        site_plans.oriented(flat_plan(labels=[{'name': 'Estar', 'at': [2, 1]}]), 'departamentos')
    near = flat_plan()
    near['openings'][0]['p'] = [0, 1.5]
    near = site_types.dwelling(2, None, 'departamentos', style(drawing=near))
    with pytest.raises(ValueError, match='topa con la escalera'):
        site_types.building(near, 1, False, True, 0)
    for raw in ({'walls': 'x'}, {'walls': [{'a': [0, float('nan')], 'b': [1, 1], 't': .1}]}, {'walls': [{'a': [0, 0], 'b': [1e9, 1], 't': .1}]}, None):
        with pytest.raises(ValueError):
            site_plans.checked(raw)


@pytest.mark.parametrize('bedrooms', [1, 2, 3])
@pytest.mark.parametrize('end', ['low', 'high'])
def test_the_measures_of_an_office_always_make_a_plan(bedrooms, end):
    pick = 2 if end == 'low' else 3
    size = lambda key: site_types.PLAN[key][1 if end == 'low' else 2]
    s = site_types.clean_style({'plans': [{'name': '', 'kind': k, 'bedrooms': bedrooms, 'living_m': size('living_m'), 'beds_m': [size('beds_m')] * bedrooms, 'depth_m': size('depth_m')} for k in site_design.KINDS],
                                'details': {k: v[pick] for k, v in site_types.DETAILS.items()}})
    for kind in site_design.KINDS:
        t = site_types.dwelling(bedrooms, None, kind, s)
        for accessible in (0, 1):
            plan = site_types.building(t, 1, False, True, 1, accessible)
            rooms = plan_trace.rooms(plan['walls'])
            assert all(sum(r.contains(Point(l['at'])) for r in rooms) == 1 for l in plan['labels'])
            for o in plan['openings']:
                w = plan['walls'][o['wall']]
                assert o['width'] / 2 <= o['at'] + 1e-6 <= math.dist(w['a'], w['b']) - o['width'] / 2 + 2e-6 and o['head'] - o['sill'] >= .3
        for run in plan['stairs']:
            steps = sum(f['risers'] for f in run)
            assert .13 <= t['floor'] / steps <= .18 and min(f['b'][1] for f in run) > 0


def test_starting_measures_are_the_ones_of_always():
    t = site_types.dwelling(2)
    assert (t['floor'], t['d']['clear_m'], site_types.height(t, 4)) == (2.6, 2.45, 10.4)
    assert [f['risers'] for f in site_types.building(t, 1, False, True, 0)['stairs'][0]] == [8, 7]


@pytest.mark.parametrize('wrong', [{'details': {'sill_m': 9}}, {'details': {'otro': 1}}, {'details': {'clear_m': True}}, {'plans': [{'kind': 'casas', 'bedrooms': 2, 'living_m': 3.5, 'beds_m': [3], 'depth_m': 7}]}, {'plans': {'a': 1}}, {'x': 1}, [1]])
def test_bad_measures_are_refused(wrong):
    with pytest.raises(ValueError):
        site_types.clean_style(wrong)


def test_two_offices_two_projects_on_the_same_lot():
    """Same lot, same programme: what comes out is recognisably of each office."""
    lot = {'lot': [[0, 0], [40, 0], [40, 30], [0, 30]], 'edges': [STREET, SIDE, SIDE, SIDE], 'limits': {}, 'programme': {'kind': 'casas', 'units': 4, 'bedrooms': 2}}
    found = {}
    for name, own in (('norte', style('casas', house_plan(), clear_m=2.7, slope_pct=60)), ('sur', {'details': {'sill_m': .6, 'slope_pct': 15}})):
        b = brief(**lot, style=own)
        got = site_design.propose(b)
        option = got['options'][0]
        made = site_design.model(b, [{k: v[k] for k in ('x', 'y', 'angle_deg', 'modules', 'floors')} for v in option['buildings']], 0)
        f = ifcopenshell.file.from_string(made['ifc'])
        assert not made['warnings']
        found[name] = {'type': got['type'], 'height': option['buildings'][0]['height_m'], 'notes': ' '.join(got['notes']), 'units': option['units'], 'problems': option['problems'], 'rooms': sorted({s.LongName for s in f.by_type('IfcSpace')}),
                       'windows': len(f.by_type('IfcWindow')) / (option['buildings'][0]['units']), 'text': str([p.NominalValue.wrappedValue for p in f.by_type('IfcPropertySingleValue') if p.NominalValue])}
    north, south = found['norte'], found['sur']
    assert north['units'] == south['units'] == 4 and not north['problems'] + south['problems']
    assert (north['type']['length_m'], north['type']['depth_m']) == (5, 9) and south['type']['length_m'] > 9
    assert north['height'] > south['height'] + 1 and north['rooms'] != south['rooms'] and north['windows'] == 3
    assert 'Tipo Norte' in north['notes'] and 'Tipo Norte' in north['text'] and 'antepecho de ventanas, 0,60 m' in south['notes'] and 'Tipo Norte' not in str(south)


def test_flats_with_a_drawn_plan_become_a_model():
    b = brief(style=style(clear_m=2.5))
    got = site_design.propose(b)
    row = {r['key']: r for r in got['options'][0]['rows']}
    assert row['unit_m2']['got'] == '48,4 m²' and row['unit_m2']['ok'] is False  # told, not stretched
    assert row['accessible']['ok'] is None and 'variante accesible' in row['accessible']['note']
    one = {k: got['options'][0]['buildings'][0][k] for k in ('x', 'y', 'angle_deg')}
    made = site_design.model(b, [{**one, 'modules': 1, 'floors': 2}], 0)
    f = ifcopenshell.file.from_string(made['ifc'])
    assert len([s for s in f.by_type('IfcSpace') if s.LongName == 'Dormitorio 2']) == 8 and len([s for s in f.by_type('IfcSlab') if s.Name == 'Terraza']) == 4


def test_details_said_in_words_reach_the_plan():
    got = site_brief.read('Altura libre de 2,60 m, antepecho de 1 m y pasillos de 1,20 m.', {'style': {'plans': [], 'details': {'eave_m': .5}}})
    assert got['brief']['style']['details'] == {'eave_m': .5, 'clear_m': 2.6, 'sill_m': 1, 'corridor_m': 1.2}
    assert {f['key']: f['shown'] for f in got['found']}['sill_m'] == '1 m'
    r = client.post('/api/v1/site-design/evaluate', json={'brief': brief(style={'details': {'sill_m': 3}}), 'buildings': [{'x': 20, 'y': 20, 'angle_deg': 0, 'modules': 1, 'floors': 1}]})
    assert r.status_code == 422 and 'Antepecho' in r.json()['detail']
