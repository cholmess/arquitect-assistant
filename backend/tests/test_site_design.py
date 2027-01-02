"""From a lot to drawings: reading, search, measures, model and conversation."""
import io
import json
import math
import re
import zipfile
from types import SimpleNamespace as NS

import ezdxf
import ifcopenshell
import ifcopenshell.geom
import numpy as np
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.core import site_assistant, site_brief, site_design, site_lot, site_relief, site_types
from main import app

client = TestClient(app)
STREET, SIDE = {'kind': 'calle', 'width_m': 12, 'setback_m': 3}, {'kind': 'vecino', 'width_m': None, 'setback_m': None}


def brief(**more):
    return {'lot': [[0, 0], [60, 0], [60, 50], [0, 50]], 'edges': [STREET, SIDE, SIDE, SIDE], 'ground': 0, 'region': 'Valparaíso', 'limits': {'occupancy_pct': 50, 'far': 1.5},
            'programme': {'kind': 'departamentos', 'units': 32, 'unit_m2': 55, 'bedrooms': 2, 'floors_max': 4, 'parking_per_unit': 1, 'accessible_units': 2}, **more}


@pytest.fixture(scope='module')
def proposal():
    return site_design.propose(brief())


# --- plans -------------------------------------------------------------------

@pytest.mark.parametrize('bedrooms,asked', [(1, 36), (2, 45), (2, 58), (3, 70), (3, 80)])
def test_typical_dwelling_reaches_the_asked_area_without_overlaps(bedrooms, asked):
    t = site_types.dwelling(bedrooms, asked)
    assert asked - 1e-6 <= site_types.area(t)
    for accessible in (False, True):
        boxes = [Polygon([(a, b), (c, b), (c, d), (a, d)]) for _, a, b, c, d in site_types.rooms(t, accessible)]
        assert all(p.is_valid and p.area > 1 for p in boxes)
        assert unary_union(boxes).area > .995 * (sum(p.area for p in boxes) - .2)


@pytest.mark.parametrize('kind,bedrooms', [('departamentos', 1), ('departamentos', 2), ('departamentos', 3), ('casas', 2)])
def test_walls_enclose_every_named_room(kind, bedrooms):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(site_types.__file__).parent))
    import plan_trace
    from shapely.geometry import Point
    t = site_types.dwelling(bedrooms, None, kind)
    plan = site_types.building(t, 2, kind == 'departamentos', True, 1, 1)
    rooms = plan_trace.rooms(plan['walls'])
    for label in plan['labels']:
        assert sum(r.contains(Point(label['at'])) for r in rooms) == 1, label
    assert all(any(r.contains(Point(l['at'])) for l in plan['labels']) for r in rooms)
    for o in plan['openings']:
        w = plan['walls'][o['wall']]
        assert o['width'] / 2 - 1e-6 <= o['at'] <= math.dist(w['a'], w['b']) - o['width'] / 2 + 1e-6


# --- search and measures -----------------------------------------------------

def test_proposals_keep_every_distance_and_differ(proposal):
    options = proposal['options']
    assert 2 <= len(options) <= 3 and options[0]['units'] >= 32
    lot = Polygon(brief()['lot'])
    for o in options:
        assert not o['problems']
        bodies = [Polygon(b['ring']) for b in o['buildings']]
        cars = [Polygon(s['ring']) for s in o['parking']['stalls']]
        for b, shape in zip(o['buildings'], bodies):
            assert lot.contains(shape)
            for (x0, y0), (x1, y1), least in (((60, 0), (60, 50), 3), ((60, 50), (0, 50), 3), ((0, 50), (0, 0), 3), ((0, 0), (60, 0), 3)):
                asked = max(least, 4 if b['height_m'] > 7 and y1 + y0 else least)
                assert shape.distance(LineString([(x0, y0), (x1, y1)])) >= asked - .01
        solid = unary_union(bodies)
        assert all(lot.buffer(.01).contains(c) and c.intersection(solid).area < 1e-6 for c in cars)
        assert sum(c.area for c in cars) == pytest.approx(unary_union(cars).area, abs=.01) and all(c.area == pytest.approx(12.5, abs=.01) for c in cars)
        lanes = unary_union([Polygon(r) for r in o['parking']['lanes']])
        assert all(c.buffer(.1).intersects(lanes) and c.intersection(lanes).area < .4 for c in cars)
        assert not cars or lanes.buffer(.1).intersects(LineString([(0, 0), (60, 0)]))  # it opens to the street
    shapes = [sorted((b['modules'], b['floors'], round(b['angle_deg'] / 10)) for b in o['buildings']) for o in options]
    assert all(a != b for i, a in enumerate(shapes) for b in shapes[i + 1:])


def test_same_brief_gives_the_same_proposals(proposal):
    assert json.dumps(site_design.propose(brief()), sort_keys=True) == json.dumps(proposal, sort_keys=True)


def test_what_is_not_reached_is_said():
    got = site_design.propose(brief(programme={**brief()['programme'], 'units': 400, 'parking_per_unit': 2}))
    rows = {r['key']: r for r in got['options'][0]['rows']}
    assert rows['units']['ok'] is False and rows['parking']['ok'] is False and rows['far']['ok'] is True


def test_height_plane_follows_the_ground():
    flat = site_design.Lot(site_design.validate(brief()))
    slope = site_design.Lot(site_design.validate(brief(lot=[[0, 0, 0], [60, 0, 0], [60, 50, 8], [0, 50, 8]], ground='vertices')))
    b = [{'x': 30, 'y': 30, 'angle_deg': 0, 'modules': 1, 'floors': 4}]
    assert slope.need(1, 10.4, 4.)> flat.need(1, 10.4, 0.)
    told = site_design.measure(slope, site_design.clean(b, slope))
    assert told['buildings'][0]['drop_m'] > 1 and any(r['key'] == 'slope' for r in told['rows'])


def test_moving_a_building_out_is_reported(proposal):
    keys = ('x', 'y', 'angle_deg', 'modules', 'floors')
    moved = [{k: b[k] for k in keys} for b in proposal['options'][0]['buildings']]
    moved[0]['x'] += 40
    told = site_design.evaluate(brief(), moved)
    assert told['problems'] and any(r['key'] == 'distance' and r['ok'] is False for r in told['rows'])


def test_no_street_means_no_parking():
    lot = site_design.Lot(site_design.validate(brief(edges=[SIDE] * 4)))
    assert site_design.parking(lot, [])['stalls'] == []


@pytest.mark.parametrize('change', [{'lot': None}, {'edges': []}, {'programme': {'kind': 'torre'}}, {'programme': {'units': 0}}, {'programme': {'floors_min': 5, 'floors_max': 3}}, {'otro': 1}])
def test_wrong_briefs_are_explained(change):
    with pytest.raises(ValueError):
        site_design.propose(brief(**change))


def test_model_has_the_dwellings_and_stands_where_it_was_placed(proposal):
    option = proposal['options'][0]
    made = site_design.model(brief(), option['buildings'] and [{k: b[k] for k in ('x', 'y', 'angle_deg', 'modules', 'floors')} for b in option['buildings']], 0, 'Prueba')
    f = ifcopenshell.file.from_string(made['ifc'])
    b = option['buildings'][0]
    names = {s.Name for s in f.by_type('IfcSpace') if s.LongName.startswith('Baño')}
    assert len(names) == b['units'] and len(f.by_type('IfcBuildingStorey')) == b['floors'] + 1
    assert len([s for s in f.by_type('IfcStair') if s.Name.startswith('Escalera')]) == 2 * b['modules'] * (b['floors'] - 1)
    shape = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(USE_WORLD_COORDS=True), next(s for s in f.by_type('IfcSlab') if s.Name == 'Radier'))
    geometry = shape.geometry
    points = list(zip(geometry.verts[::3], geometry.verts[1::3]))
    ring = Polygon(b['ring']).buffer(.02)
    assert all(ring.contains(Polygon([(x - .001, y - .001), (x + .001, y - .001), (x, y + .001)])) for x, y in points)
    assert made['site']['areas'] and made['ifc'] == site_design.model(brief(), option['buildings'], 0, 'Prueba')['ifc']


# --- lot ---------------------------------------------------------------------

def test_survey_table_with_decimal_commas_and_far_coordinates():
    got = site_lot.read('V1 250.100,50; 6.340.200,10; 12,5\nV2 250.130,50; 6.340.200,10; 13\nV3 250.130,50; 6.340.240,10; 14\nV4 250.100,50; 6.340.240,10; 14')
    assert Polygon([p[:2] for p in got['shapes'][0]]).area == pytest.approx(1200) and got['shapes'][0][0][2] == 12.5 and got['notes']


def test_four_lengths_and_area_leave_two_shapes_with_those_measures():
    got = site_lot.read('Norte 24,50 m con lote 8; Sur 22,10 m con calle Los Aromos; Oriente 30 m con lote 10; Poniente 31,20 m con lote 6. Superficie 700 m²')
    assert len(got['shapes']) == 2 and [e['kind'] for e in got['edges']] == ['calle', 'vecino', 'vecino', 'vecino']
    for ring in got['shapes']:
        assert Polygon(ring).area == pytest.approx(700, abs=1)
        assert [round(math.dist(a, b), 1) for a, b in zip(ring, ring[1:] + ring[:1])] == [22.1, 30, 24.5, 31.2]


@pytest.mark.parametrize('text', ['Norte 10 m; Sur 11 m; Oriente 20 m; Poniente 25 m', 'Norte en línea quebrada de 10 m y 5 m; Sur 3 m; Oriente 10 m; Poniente 12 m, superficie 100 m2',
                                  'Norte 10 m; Sur 10 m; Oriente 10 m; Poniente 10 m; superficie 500 m²'])
def test_lengths_that_do_not_fix_a_shape_ask_for_more(text):
    with pytest.raises(ValueError):
        site_lot.read(text)


def drawing():
    doc = ezdxf.new('R2010')
    doc.header['$INSUNITS'] = 6
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (200, 0), (200, 150), (0, 150)], close=True, dxfattribs={'layer': 'MARCO'})
    m.add_lwpolyline([(50, 50), (110, 50), (110, 100), (50, 100)], close=True, dxfattribs={'layer': 'DESLINDE'})
    for x, y, z in ((50, 50, 10), (110, 50, 11), (110, 100, 14), (50, 100, 13)):
        m.add_point((x, y, z))
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode()


def test_drawing_offers_the_named_boundary_first_with_its_levels():
    got = client.post('/api/v1/site-design/read', files={'file': ('loteo.dxf', drawing())})
    assert got.status_code == 200, got.text
    lot = got.json()['lots'][0]
    assert lot['layer'] == 'DESLINDE' and lot['area_m2'] == 3000 and sorted(round(p[2]) for p in lot['points']) == [10, 11, 13, 14]


# --- reading and conversation --------------------------------------------------

WORDS = 'Concurso en Viña del Mar: 120 departamentos de 58 m² útiles, de 5 a 8 pisos, sin ascensor, 1 estacionamiento por vivienda y 6 viviendas para movilidad reducida. Ocupación de suelo 0,6, constructibilidad 2,00, densidad 434 viv/ha, antejardín 3 m.'


def test_programme_and_rules_are_read_with_their_words():
    got = site_brief.read(WORDS)
    b = got['brief']
    assert b['programme'] == {'kind': 'departamentos', 'units': 120, 'unit_m2': 58., 'floors_min': 5, 'floors_max': 8, 'lift': False, 'parking_per_unit': 1., 'accessible_units': 6}
    assert b['limits'] == {'far': 2., 'occupancy_pct': 60.} and b['density_viv_ha'] == 434 and b['region'] == 'Valparaíso'
    assert all(f['quote'] for f in got['found']) and got['missing'][0]['key'] == 'lot'


def talk(*texts):
    messages, brief_, options, chosen, out = [], {}, [], None, None
    for text in texts:
        messages.append({'role': 'user', 'text': text})
        got = client.post('/api/v1/site-design/chat', json={'messages': messages, 'brief': brief_, 'options': options, 'chosen': chosen})
        assert got.status_code == 200, got.text
        out = got.json()
        messages.append({'role': 'assistant', 'text': out['reply']})
        brief_, chosen = out['brief'], out['chosen']
        options = out['options'] or options
    return out


def test_guided_conversation_waits_for_the_architect(monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    assert client.get('/api/v1/site-design/assistant').json() == {'ai': False}
    first = 'Quiero 16 departamentos de 2 dormitorios, máximo 4 pisos, un estacionamiento por departamento'
    lot = 'Terreno de 45 x 45 m en Valparaíso'
    assert 'terreno' in talk(first)['reply']
    asked = talk(first, lot)
    assert asked['options'] and asked['chosen'] is None and 'Elige' in asked['reply']
    early = talk(first, lot, 'genera los planos')
    assert early['action'] is None and 'elige' in early['reply']
    done = talk(first, lot, 'me quedo con la 1', 'genera los planos')
    assert done['chosen'] == 0 and done['action'] == 'draw'


def block(kind, **more):
    return NS(type=kind, **more)


class Fake:
    """Plays a fixed script and keeps what it was sent."""
    def __init__(self, *script):
        self.script, self.sent = list(script), []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        self.sent.append({**kw, 'messages': list(kw['messages'])})
        reason, content = self.script.pop(0)
        return NS(stop_reason=reason, content=content)


def session(text, **more):
    return site_assistant.state({'messages': [{'role': 'user', 'text': text}], 'brief': brief(), **more})


def test_agent_uses_the_engine_and_cannot_choose_alone():
    fake = Fake(('tool_use', [block('tool_use', id='a', name='calcular_propuestas', input={})]),
                ('tool_use', [block('tool_use', id='b', name='elegir_propuesta', input={'propuesta': 1, 'palabras': 'elijo la primera'}), block('tool_use', id='c', name='dibujar_planos', input={'palabras': 'dibuja'})]),
                ('end_turn', [block('text', text='¿Cuál prefieres?')]))
    out = site_assistant.agent(session('¿Qué cabe en este terreno?'), fake)
    assert out['options'] and out['chosen'] is None and out['action'] is None and out['reply'] == '¿Cuál prefieres?'
    results = fake.sent[2]['messages'][-1]['content']
    assert [r['is_error'] for r in results] == [True, True]
    assert fake.sent[0]['model'] == 'claude-opus-5-6' and all(t['strict'] for t in fake.sent[0]['tools'])


def test_agent_follows_the_words_of_the_architect(proposal):
    fake = Fake(('tool_use', [block('tool_use', id='a', name='elegir_propuesta', input={'propuesta': 2, 'palabras': 'la segunda'}), block('tool_use', id='b', name='dibujar_planos', input={'palabras': 'dibuja los planos'})]),
                ('end_turn', [block('text', text='Listo.')]))
    out = site_assistant.agent(session('Me gusta la segunda, dibuja los planos', options=proposal['options']), fake)
    assert out['chosen'] == 1 and out['action'] == 'draw'


@pytest.mark.parametrize('reason', ['refusal', 'max_tokens'])
def test_agent_runs_no_tool_of_an_unfinished_answer(reason):
    fake = Fake((reason, [block('tool_use', id='a', name='calcular_propuestas', input={})]))
    out = site_assistant.agent(session('hola'), fake)
    assert out['options'] is None and out['reply']


def test_agent_saves_data_and_drops_old_proposals(proposal):
    none = {k: None for k in site_assistant.TOOLS[0]['input_schema']['required']}
    fake = Fake(('schema_enforcement_failed', []), ('tool_use', [block('tool_use', id='a', name='guardar_datos', input={**none, 'pisos_max': 3, 'viviendas': 20})]), ('end_turn', [block('text', text='Anotado.')]))
    out = site_assistant.agent(session('mejor 20 viviendas en 3 pisos', options=proposal['options'], chosen=0), fake)
    assert out['brief']['programme']['floors_max'] == 3 and out['brief']['programme']['units'] == 20 and out['chosen'] is None and len(out['found']) == 2


def test_without_connection_the_rules_answer(monkeypatch):
    import anthropic
    import httpx
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'prueba')

    def down(s):
        raise anthropic.APIConnectionError(request=httpx.Request('POST', 'https://example.invalid'))
    monkeypatch.setattr(site_assistant, 'agent', down)
    out = site_assistant.answer({'messages': [{'role': 'user', 'text': '20 casas'}]})
    assert out['brief']['programme']['units'] == 20 and out['mode'] == 'guiado' and 'conexión' in out['reply']


@pytest.mark.parametrize('body', [{}, {'messages': []}, {'messages': [{'role': 'user', 'text': 'x'}], 'options': [{}]}, {'messages': [{'role': 'user', 'text': 'x'}], 'chosen': 2}, {'messages': [{'role': 'user', 'text': 'x'}], 'brief': {'edges': ['a']}}])
def test_broken_requests_are_rejected(body):
    assert client.post('/api/v1/site-design/chat', json=body).status_code == 422


def test_a_house_type_says_when_the_floors_asked_are_not_met():
    raw = {'lot': [[0, 0], [40, 0], [40, 30], [0, 30]], 'edges': [{'kind': 'calle', 'width_m': 12, 'setback_m': 3}] + [{'kind': 'vecino'}] * 3, 'region': 'Valparaíso',
           'programme': {'kind': 'casas', 'units': 2, 'floors_min': 2, 'floors_max': 2, 'bedrooms': 3}}
    rows = {r['key']: r for r in site_design.propose(raw)['options'][0]['rows']}
    assert rows['floors']['asked'] == '2' and rows['floors']['got'] == '1' and rows['floors']['ok'] is False
    raw['programme'].update(floors_min=None, floors_max=None)
    assert {r['key']: r for r in site_design.propose(raw)['options'][0]['rows']}['floors']['ok'] is None


def test_houses_keep_the_distance_of_their_gable():
    raw = {'lot': [[0, 0], [40, 0], [40, 30], [0, 30]], 'edges': [{'kind': 'calle', 'width_m': 12, 'setback_m': 3}] + [{'kind': 'vecino'}] * 3, 'region': 'Valparaíso', 'programme': {'kind': 'casas', 'units': 4, 'bedrooms': 3}}
    for option in site_design.propose(raw)['options']:
        for b in option['buildings']:
            assert min(min(40 - x, 30 - y, x) for x, y in b['ring']) >= 2.49 and not b['issues']
    tight = site_design.evaluate(raw, [{'x': 30, 'y': 16, 'angle_deg': 90, 'modules': 2, 'floors': 1}])
    assert '2,50 m' in ' '.join(tight['buildings'][0]['issues'])


def test_a_union_that_defeats_the_exact_method_is_still_drawn(monkeypatch):
    import shapely
    from app.core import site_geometry
    exact = shapely.union_all

    def brittle(shapes, grid_size=None, **more):
        if grid_size is None:
            raise shapely.errors.GEOSException('TopologyException')
        return exact(shapes, grid_size=grid_size, **more)
    monkeypatch.setattr(site_geometry.shapely, 'union_all', brittle)
    assert site_geometry.merged([shapely.box(0, 0, 1, 1), shapely.box(1, 0, 2, 1)]).area == pytest.approx(2)


# --- slopes --------------------------------------------------------------------

def sloping(pct, **more):
    lot = [[x, y, round(pct / 100 * y, 3)] for x, y in ((0, 0), (60, 0), (60, 60), (0, 60))]
    return {'lot': lot, 'ground': 'vertices', 'edges': [{'kind': 'calle', 'width_m': 12, 'setback_m': 3}] + [{'kind': 'vecino'}] * 3, 'region': 'Valparaíso',
            'programme': {'kind': 'departamentos', 'units': 32, 'bedrooms': 2, 'floors_max': 4, 'parking_per_unit': 1, 'accessible_units': 2}, **more}


def test_buildings_follow_the_slope_and_tell_their_earthwork():
    got = site_design.propose(sloping(12))
    for option in got['options']:
        rows = {r['key']: r for r in option['rows']}
        assert all(b['drop_m'] <= site_design.DROP + .01 and b['level_m'] == pytest.approx(.12 * np.mean([y for _, y in b['ring']]), abs=.02) for b in option['buildings'])
        assert {'slope', 'earth', 'cars_slope'} <= set(rows)
    assert 'interpoló' in ' '.join(got['notes'])
    steep = site_design.propose(sloping(18))
    assert all(o['parking']['total'] == 0 for o in steep['options']) and 'supera 15 %' in ' '.join(steep['notes'])


def test_cut_and_fill_balance_at_the_natural_level_and_change_with_the_chosen_one():
    raw = sloping(10)
    b = {k: v for k, v in site_design.propose(raw)['options'][0]['buildings'][0].items() if k in ('x', 'y', 'angle_deg', 'modules', 'floors')}
    cut, fill = (float(v) for v in re.match(r'([\d.]+) y ([\d.]+)', {r['key']: r for r in site_design.evaluate(raw, [b])['rows']}['earth']['got']).groups())
    assert cut == pytest.approx(fill, abs=2) and cut > 5
    own = site_design.evaluate(raw, [{**b, 'own_level_m': .1 * b['y'] + 3}])
    assert own['buildings'][0]['level_m'] == pytest.approx(.1 * b['y'] + 3, abs=.01)
    assert {r['key']: r for r in own['rows']}['earth']['got'].startswith('0 y ')
    with pytest.raises(ValueError, match='15 m'):
        site_design.evaluate(raw, [{**b, 'own_level_m': 90}])


def test_points_inside_the_lot_shape_the_ground():
    raw = sloping(0, relief=[[30, 30, 6.], [30, 45, 3.]], relief_kind='topografia')
    lot = site_design.Lot(site_design.validate(raw))
    assert float(lot.z(np.array([[30, 30]]))[0]) == pytest.approx(6) and float(lot.z(np.array([[1, 1]]))[0]) < 1
    told = site_relief.describe([p[:2] for p in raw['lot']], [0] * 4, raw['relief'])
    assert told['high_m'] == pytest.approx(6, abs=.5) and {c['z'] for c in told['contours']} >= {1., 2., 3.}
    with pytest.raises(ValueError):
        site_design.validate(sloping(0, relief=[[0, 0]]))


def test_survey_in_a_drawing_brings_its_contour_lines():
    doc = ezdxf.new('R2010')
    doc.units = 6
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (60, 0), (60, 50), (0, 50)], close=True, dxfattribs={'layer': 'DESLINDE'})
    for n in range(-1, 7):  # one metre every ten, rising to the north
        m.add_lwpolyline([(-20, 10 * n), (80, 10 * n)], dxfattribs={'layer': 'CURVAS', 'elevation': 100 + n})
    out = io.StringIO()
    doc.write(out)
    got = client.post('/api/v1/site-design/read', files={'file': ('topografia.dxf', out.getvalue().encode())}).json()
    lot = next(o for o in got['lots'] if o['layer'] == 'DESLINDE')
    for x, y, z in lot['points']:
        assert z == pytest.approx(100 + y / 10, abs=.05)
    assert 3 < len(lot['relief']) <= site_relief.MAX_POINTS
    told = client.post('/api/v1/site-design/relief', json={'brief': {'lot': lot['points'], 'relief': lot['relief'], 'ground': 'vertices', 'edges': [{'kind': 'vecino'}] * 4}}).json()
    assert told['slope_pct'] == pytest.approx(10, abs=.6) and told['contours']


def test_public_heights_are_read_at_the_right_place():
    lat, lon = site_relief.geographic(262000, 6344000, 19)
    assert (lat, lon) == (pytest.approx(-33.01649, abs=1e-4), pytest.approx(-71.54788, abs=1e-4))
    asked = []

    def fetch(x, y):  # rises one metre per pixel to the south
        asked.append((x, y))
        return np.arange(256.)[:, None] + 256 * (y - 9700) + np.zeros((256, 256))
    got = site_relief.estimate([[0, 0], [60, 0], [60, 50], [0, 50]], -33.0165, -71.5479, fetch=fetch)
    size = 156543.03 * np.cos(np.radians(33.0165)) / 2 ** 14
    assert got['lot'][0][2] - got['lot'][3][2] == pytest.approx(50 / size, abs=.1) and asked[0][0] == 4935
    for bad in ((-33.0, None), (51.5, -.1)):
        with pytest.raises(ValueError, match='latitud'):
            site_relief.estimate([[0, 0], [60, 0], [60, 50]], *bad)


def test_slope_reaches_the_drawing_of_the_building():
    raw = sloping(0, relief=[[30, 30, 2.]], relief_kind='estimado')
    b = {k: v for k, v in site_design.propose(raw)['options'][0]['buildings'][0].items() if k in ('x', 'y', 'angle_deg', 'modules', 'floors')}
    made = site_design.draft(raw, [b], 0, 'Prueba')
    assert made['site']['relief'] == [[30., 30., 2.]] and 'no reemplaza' in made['draft']['basis'][-1]['text']


def test_a_slope_told_in_words_goes_down_where_it_says():
    got = site_brief.read('Terreno de 60 x 50 m en Viña del Mar, con una pendiente de 12 % que baja hacia el poniente. 32 departamentos.')
    z = {(p[0], p[1]): p[2] for p in got['brief']['lot']}
    assert got['brief']['relief_kind'] == 'declarado' and max(z.values()) == pytest.approx(7.2) and min(z, key=z.get)[0] == 0
    up = site_brief.read('El terreno tiene 10% de pendiente y sube hacia el norte.')['brief']
    assert up['slope'] == [10., 'sur'] and site_brief.read('Terreno de 60 x 50 m.', up)['brief']['relief_kind'] == 'declarado'
    assert 'slope' not in site_brief.read('La ruta accesible tendrá una pendiente de 8 % como máximo.')['brief']


def test_a_survey_in_utm_keeps_its_points_around_the_lot():
    away = [262000, 6343000]
    seen = []
    def fetch(x, y):
        seen.append((x, y))
        return np.full((256, 256), 80.)
    got = site_relief.estimate([[0, 0], [60, 0], [60, 50], [0, 50]], zone=19, fetch=fetch, away=away)
    assert got['lot'][0] == [0., 0., 80.] and seen
    with pytest.raises(ValueError, match='UTM'):
        site_relief.estimate([[0, 0], [60, 0], [60, 50], [0, 50]], zone=19, fetch=fetch)


def test_a_drawing_in_utm_brings_its_lot_and_relief_to_the_same_origin():
    doc = ezdxf.new(units=6)
    m, x, y = doc.modelspace(), 262000, 6343000
    m.add_lwpolyline([(x, y), (x + 60, y), (x + 60, y + 50), (x, y + 50)], close=True, dxfattribs={'layer': 'DESLINDE'})
    for i in range(-2, 13):
        m.add_lwpolyline([(x - 20, y + 5 * i), (x + 30, y + 5 * i + 2), (x + 80, y + 5 * i)], dxfattribs={'layer': 'CURVAS', 'elevation': 40 + i})
    stream = io.StringIO()
    doc.write(stream)
    with TestClient(app) as client:
        lot = client.post('/api/v1/site-design/read', files={'file': ('topo.dxf', stream.getvalue().encode())}).json()['lots'][0]
    assert lot['away'] == [x, y] and lot['relief'] and all(-60 < px < 120 and -60 < py < 110 for px, py, _ in lot['relief'])


def earth(altitude, tag='Polygon'):
    ring = [(-71.5500, -33.0150), (-71.5494, -33.0150), (-71.5494, -33.0145), (-71.5500, -33.0145), (-71.5500, -33.0150)]
    at = ' '.join(f'{x},{y},{altitude(y)}' for x, y in ring)
    body = f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{at}</coordinates></LinearRing></outerBoundaryIs></Polygon>' if tag == 'Polygon' else f'<LineString><coordinates>{at}</coordinates></LineString>'
    return f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Mi terreno</name>{body}</Placemark></Document></kml>'.encode()


def test_a_lot_drawn_in_google_earth_brings_its_shape_and_place_and_rarely_its_heights():
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w') as z:
        z.writestr('doc.kml', earth(lambda y: 0))
    with TestClient(app) as client:
        read = lambda name, blob: client.post('/api/v1/site-design/read', files={'file': (name, blob)})
        for name, blob in (('lote.kml', earth(lambda y: 0)), ('lote.kmz', packed.getvalue()), ('lote.kml', earth(lambda y: 0, 'LineString'))):
            got = read(name, blob).json()
            lot = got['lots'][0]
            assert got['earth'] and got['levels'] == 0 and len(lot['points'][0]) == 2 and lot['layer'] == 'Mi terreno'
            assert lot['place'] == {'latitude': -33.01475, 'longitude': -71.5497}
            width, height = np.ptp(np.array(lot['points']), axis=0)
            assert width == pytest.approx(56.06, abs=.05) and height == pytest.approx(55.46, abs=.05)
        high = read('gps.kml', earth(lambda y: 40 + (y + 33.0150) * 10000)).json()['lots'][0]
        assert sorted({p[2] for p in high['points']}) == [40., 45.] and high['relief']
        assert read('x.kml', b'<!DOCTYPE a [<!ENTITY b "c">]><kml>&b;</kml>').status_code == 422
        assert read('x.kmz', b'PK no es').status_code == 422
        assert 'polígono' in read('x.kml', b'<kml></kml>').json()['detail']
