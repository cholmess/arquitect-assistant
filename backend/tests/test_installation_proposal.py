"""Proposed installations checked by what a specialist would check: minimums, distances, slopes, continuity and honest gaps."""
import copy
import io
import json
import math
import zipfile

import fitz
import ifcopenshell
import pytest
from shapely.geometry import Point, Polygon
from test_drawing_set import HOUSE, millimetres, rotated
from test_plan_source import DWG, draft, traced
from test_specialty_set import HOUSE as EQUIPPED, old_schema

from app.core.drawing_set import validate_options
from app.core.installation_proposal import FIXTURES, NotProposed, kinds_of, propose, validate
from app.core.plan_source import build_model, read_plan
from app.core.specialty_set import compile_specialties, complete, extract

AUTO = validate_options({})
ALL = ['agua_potable', 'alcantarillado', 'gas', 'electricidad', 'climatizacion']


def proposal(blob, raw=True):
    return propose(extract(blob, AUTO, True), validate(raw), 'x', ALL)


def variant(change, blob=HOUSE):
    model = ifcopenshell.file.from_string(blob.decode())
    change(model)
    return model.to_string().encode()


def counted(items):
    out = {}
    for i in items:
        if not i.get('axis'):
            out[i['text']] = out.get(i['text'], 0) + 1
    return out


def metres(items, service):
    return sum(i['axis']['length'] for i in items if service in i['services'] and i.get('axis'))


def package(blob, options):
    z = zipfile.ZipFile(io.BytesIO(compile_specialties('casa.ifc', blob, options)))
    return z, json.loads(z.read('manifest.json'))


def one_storey(names=('Dormitorio', 'Baño', 'Cocina', 'Estar'), **more):
    """A 8 x 6 m house with two partitions, a door to each room and one window."""
    walls = [((0, 0), (8, 0)), ((8, 0), (8, 6)), ((8, 6), (0, 6)), ((0, 6), (0, 0)), ((4, 0), (4, 6)), ((0, 3), (8, 3))]
    spots = ((2, 4.5), (6, 4.5), (6, 1.5), (2, 1.5))
    level = {'name': 'Piso 1', 'walls': [{'a': list(a), 'b': list(b), 't': .15} for a, b in walls],
             'openings': [{'kind': k, 'p': p, 'width': w, 'wall': n, **({'swing': 'single'} if k == 'door' else {})} for k, p, w, n in (('door', [2, 0], .9, 0), ('door', [1, 3], .8, 5), ('door', [4, 1.5], .8, 4), ('door', [5, 3], .7, 5), ('window', [6, 0], 1.2, 0), ('window', [0, 4.5], 1.2, 3))],
             'labels': [{'name': n, 'at': list(p)} for n, p in zip(names, spots)]}
    return build_model(traced(level, **more))[0]


@pytest.fixture(scope='module')
def model():
    return extract(HOUSE, AUTO, True)


@pytest.fixture(scope='module')
def gas(model):
    return propose(model, validate(True), 'x', ALL)


@pytest.fixture(scope='module')
def sheets():
    return package(HOUSE, {'propose': True})


def test_every_room_gets_the_minimum_of_points(model, gas):
    items, report = gas
    for room in report['rooms']:
        level = next(n for n, v in enumerate(model['levels']) if v['name'] == room['level'])
        row = next(r for r in model['levels'][level]['rooms'] if r['guid'] == room['id'])
        shape = Polygon(row['polygon']).buffer(.02)
        mine = [i for i in items if i['level'] == level and 'electricidad' in i['services'] and shape.contains(Point(i['at'] if not i.get('wall') else i['wall']['at']))]
        lamps, outlets = [i for i in mine if i.get('text') == 'Centro de luz'], [i for i in mine if (i.get('text') or '').startswith('Enchufe')]
        assert len(lamps) == len([i for i in mine if i.get('text') == 'Interruptor']) == (2 if shape.area > 10.2 else 1), room
        need = 3 if 'cocina' in room['kinds'] else 2 if {'bano', 'lavadero'} <= set(room['kinds']) else 1 if 'bano' in room['kinds'] else 0 if 'circulacion' in room['kinds'] else math.ceil(shape.length / 8 - .05)
        assert len(outlets) == need, room


def test_no_outlet_or_switch_near_the_shower_or_the_gas(gas):
    items, _ = gas
    points = [i for i in items if i.get('wall') and i.get('text') in ('Enchufe doble', 'Enchufe doble 10/16 A', 'Interruptor', 'Tablero de distribución')]
    for shower in (i for i in items if i.get('text') == 'Ducha'):
        shape = Polygon(shower['shape'][0][0])
        assert all(p['level'] != shower['level'] or shape.distance(Point(p['wall']['at'])) >= .6 for p in points)
    valves = [i for i in items if i.get('text') == 'Llave de paso de gas']
    assert valves and all(p['level'] != v['level'] or math.dist(p['wall']['at'], v['at']) >= .5 for p in points for v in valves if p['level'] == v['level'])


def test_board_respects_its_limits(gas):
    board = gas[1]['board']
    assert len(board['circuits']) >= 3 and sum(c['count'] for c in board['circuits']) == sum(1 for i in gas[0] if i.get('text') in ('Centro de luz', 'Enchufe doble', 'Enchufe doble 10/16 A', 'Punto de clima'))
    for c in board['circuits']:
        assert c['watts'] is None or c['watts'] <= .9 * c['breaker'] * 220
        assert (c['breaker'], c['wire']) in ((10, 1.5), (16, 2.5))
    assert all(len(r['circuits']) <= 3 and sum(c['breaker'] for c in board['circuits'] if c['code'] in r['circuits']) <= r['amps'] for r in board['residuals'])
    assert board['undefined'] == 1  # the air conditioning has no known load


def test_drains_fall_to_the_chamber_without_a_step(gas):
    items, _ = gas
    drains = [i['axis'] for i in items if i['services'] == ['alcantarillado'] and i.get('axis')]
    chamber = next(i for i in items if i.get('text') == 'Cámara de inspección')
    for d in drains:
        flat = math.dist(d['a'][:2], d['b'][:2])
        if flat > .01:
            assert .03 - 2e-3 <= (d['a'][2] - d['b'][2]) / flat <= .15
            # It ends where another one begins, in the same place and height, or reaches the chamber.
            assert math.dist(d['b'][:2], chamber['at']) < .02 or any(math.dist(d['b'], other['a']) < .02 or other['vertical'] and math.dist(d['b'][:2], other['a'][:2]) < .02 or on(d['b'], other) for other in drains if other is not d), d
    assert all(i['nominal'] == 110 for i in items if i.get('family') == 'Bajada de alcantarillado')


def on(p, axis):
    size = math.dist(axis['a'], axis['b'])
    return abs(math.dist(p, axis['a']) + math.dist(p, axis['b']) - size) < .01


def test_pipes_never_shrink_towards_the_source(gas):
    for service in ('agua_fria', 'agua_caliente'):
        runs = [i for i in gas[0] if i['services'] == [service] and i.get('axis') and not i['axis']['vertical']]
        assert runs and min(i['nominal'] for i in runs) >= 13
        for far in runs:
            near = [o for o in runs if o is not far and math.dist(o['axis']['a'], far['axis']['b']) < .01]
            assert all(o['nominal'] >= far['nominal'] for o in near)


@pytest.mark.parametrize('change', [millimetres, rotated])
def test_units_and_rotation_do_not_change_the_proposal(gas, change):
    items, report = proposal(variant(change))
    assert counted(items) == counted(gas[0]) and report['board'] == gas[1]['board']
    for service in ('agua_fria', 'alcantarillado', 'electricidad', 'gas'):
        assert metres(items, service) == pytest.approx(metres(gas[0], service), rel=.02)


def test_all_electric_house_has_no_gas():
    items, report = proposal(HOUSE, {'energy': 'electric'})
    assert report['families'] == [f for f in ALL if f != 'gas'] and not any('gas' in i['services'] for i in items)
    assert {'Cocina eléctrica', 'Termo eléctrico', 'Punto de termo', 'Punto de cocina eléctrica'} <= set(counted(items))
    assert sum(c['watts'] is None for c in report['board']['circuits']) == 3


def test_fixtures_of_the_model_are_kept_where_the_architect_put_them():
    items, report = proposal(EQUIPPED)
    given = [i for i in items if i.get('given')]
    assert given and len({i['guid'] for i in given}) == len(given) and report['placed_fixtures'] < 10


def test_only_missing_installations_are_proposed():
    def without_gas(m):
        for system in m.by_type('IfcDistributionSystem'):
            if system.Name == 'Gas':
                for item in [o for rel in system.IsGroupedBy for o in rel.RelatedObjects]:
                    m.remove(item)
    z, manifest = package(variant(without_gas, EQUIPPED), {'propose': True})
    assert manifest['proposal']['families'] == ['gas']
    assert {s['specialty'] for s in manifest['sheets'] if s['proposed']} == {'gas'}
    assert all(('propuesta' in s['title']) == s['proposed'] for s in manifest['sheets'])
    _, whole = package(EQUIPPED, {'propose': True})
    assert whole['proposal'] == {'families': [], 'reason': 'El modelo ya trae todas las instalaciones.'}


def test_a_model_from_a_dwg_says_what_is_assumed():
    ifc = build_model(draft(read_plan(DWG, {})))[0]
    z, manifest = package(ifc, {'propose': {'energy': 'electric'}})
    with fitz.open(stream=z.read('especialidades.pdf'), filetype='pdf') as pdf:
        text = ' '.join(pdf[0].get_text().split())
    assert 'PROPUESTA AUTOMÁTICA PARA REVISAR' in text and 'SUPUESTO, SIN CONFIRMAR' in text
    assert {s['specialty'] for s in manifest['sheets']} == set(manifest['proposal']['families'])


def test_a_traced_single_storey_house():
    items, report = proposal(one_storey())
    assert report['families'] == ALL and {'Inodoro', 'Ducha', 'Lavamanos', 'Lavaplatos', 'Calefón', 'Cámara de inspección'} <= set(counted(items))
    assert any(i['services'] == ['ventilacion_sanitaria'] for i in items)  # no shaft above, so the toilet is vented on its own


def test_rooms_are_read_by_name_or_told():
    assert kinds_of('Baño suite') == {'bano'} and kinds_of('Estar comedor cocina') == {'estar', 'cocina'} and kinds_of('Baño y lavadero') == {'bano', 'lavadero'}
    assert kinds_of('Hall dormitorios') == {'circulacion'} and kinds_of('Recinto 4') == set()
    plain = one_storey(('R1', 'R2', 'R3', 'R4'))
    with pytest.raises(NotProposed, match='viviendas'):
        proposal(plain)
    with pytest.raises(ValueError, match='viviendas'):
        compile_specialties('casa.ifc', plain, {'propose': True})
    rooms = {r['name']: r['guid'] for v in extract(plain, AUTO, True)['levels'] for r in v['rooms']}
    told = {rooms[n]: k for n, k in rooms_told(rooms)}
    items, report = proposal(plain, {'rooms': told})
    assert report['families'] == ALL and all(r['chosen'] for r in report['rooms'])


def rooms_told(rooms):
    return zip(sorted(rooms), ('dormitorio', 'bano', 'cocina', 'estar'))


def test_other_buildings_are_refused():
    with pytest.raises(NotProposed, match='viviendas'):
        proposal(one_storey(('Oficina', 'Baño', 'Sala de reuniones', 'Bodega')))
    with pytest.raises(NotProposed, match='2 cocinas'):
        proposal(one_storey(('Dormitorio', 'Cocina 1', 'Cocina 2', 'Estar')))


def test_specialist_receives_the_same_installation_in_ifc(sheets):
    z, manifest = sheets
    blob = z.read('instalaciones-propuestas.ifc')
    model = ifcopenshell.file.from_string(blob.decode())
    assert model.schema == 'IFC4' and not model.by_type('IfcWall')
    assert all(e.Description == 'Propuesta automática para revisar' for e in model.by_type('IfcDistributionElement'))
    back, report = package(blob, {})
    assert report['unclassified_elements'] == 0 and not report['omitted_elements']
    source, again = extract(HOUSE, AUTO, True), extract(blob, AUTO)
    complete(source, validate(True), manifest['input_sha256'] if 'input_sha256' in manifest else '')
    for service in ('agua_fria', 'agua_caliente', 'alcantarillado', 'electricidad', 'gas'):
        assert metres(again['items'], service) == pytest.approx(metres(source['items'], service), abs=.05)


def test_sheets_carry_the_warning_the_load_table_and_the_diagram(sheets):
    z, manifest = sheets
    assert all(s['proposed'] and s['title'].endswith('propuesta') for s in manifest['sheets']) and len(manifest['sheets']) == 12
    with fitz.open(stream=z.read('especialidades.pdf'), filetype='pdf') as pdf:
        pages = [' '.join(p.get_text().split()) for p in pdf]
    assert all('PROPUESTA AUTOMÁTICA PARA REVISAR' in t for t in pages)
    board = next(t for t in pages if 'Diagrama unilineal' in t)
    assert all(c['code'] in board for c in manifest['proposal']['board']['circuits']) and '5800' in board
    assert package(HOUSE, {'propose': True})[0].read('instalaciones-propuestas.ifc') == z.read('instalaciones-propuestas.ifc')


def test_without_asking_nothing_is_proposed():
    for options in ({}, {'propose': False}):
        with pytest.raises(ValueError, match='sólo trae arquitectura'):
            compile_specialties('casa.ifc', HOUSE, options)


@pytest.mark.parametrize('raw', [1, 'gas', {'energy': 'lena'}, {'rooms': {'a': 'sauna'}}, {'rooms': []}, {'otra': 1}, {'rooms': {'a': ['cocina']}}])
def test_wrong_options_are_refused(raw):
    with pytest.raises(ValueError, match='no válidas'):
        compile_specialties('casa.ifc', HOUSE, {'propose': raw})


def test_kitchen_outlets_of_an_open_room_stay_by_the_sink():
    """Found with a real lot: the sofa of a living room with kitchen was taken for a counter."""
    def open_plan(model):
        next(s for s in model.by_type('IfcSpace') if s.Name == '101').LongName = 'Estar, comedor y cocina'
        next(s for s in model.by_type('IfcSpace') if s.Name == '102').LongName = 'Estudio'
        sink = next(i for i in model.by_type('IfcSanitaryTerminal') if i.Name == 'Lavamanos')
        sink.Name = 'Lavaplatos'
        points = sink.Representation.Representations[0].Items[0].SweptArea.OuterCurve.Points
        # To the free north wall of the living room, across the room from the sofa.
        corners = [(4.6, 6.5), (5.2, 6.5), (5.2, 7.), (4.6, 7.)]
        for p, c in zip(points, [*corners, corners[0]]):
            p.Coordinates = c
    items, _ = proposal(variant(open_plan))
    outlets = [i['at'] for i in items if i.get('text') == 'Enchufe doble 10/16 A' and i['level'] == 0 and i['at'][0] < 6.3]
    assert len(outlets) == 3 and all(math.dist(p, (4.9, 6.75)) < 2.2 for p in outlets), outlets
