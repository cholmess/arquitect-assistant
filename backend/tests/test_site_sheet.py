"""The site plan against lots whose distances and height planes are known by hand."""
import csv
import io
import json
import math
import runpy
import zipfile

import ezdxf
import fitz
import numpy as np
import pytest
from shapely.geometry import Point, Polygon

from app.core import site_sheet
from app.core.drawing_set import compile_set, extract, validate_options
from test_drawing_set import HOUSE, SCRIPT, millimetres, rotated, variant

TAN70 = math.tan(math.radians(70))
LOT = [[-4, -7], [15, -7], [15, 12], [-4, 12]]
SIDES = [{'kind': 'calle', 'width_m': 12, 'setback_m': 3}, {'kind': 'vecino'}, {'kind': 'vecino'}, {'kind': 'vecino'}]
SITE = {'lot': LOT, 'edges': SIDES, 'ground': 0, 'region': 'Metropolitana', 'single_family': True}


def measured(blob, **site):
    options = validate_options({'site': {**SITE, **site}})
    return extract(blob, options)['site'], options['site']


def model(draw):
    m = runpy.run_path(str(SCRIPT))['Model']()
    draw(m)
    return m.text()


def tower(m, height=9, extra=None):
    """A plain 6 x 6 m block without openings, and a flat roof."""
    floor, roof = m.storey('Piso 1', 0), m.storey('Techo', height)
    m.box('IfcSlab', 'Radier', 0, 0, 6, 6, -.2, 0, floor)
    for x0, y0, x1, y1 in ((0, 0, 6, .2), (0, 5.8, 6, 6), (0, .2, .2, 5.8), (5.8, .2, 6, 5.8)):
        m.wall('Muro', x0, y0, x1, y1, 0, height, floor)
    m.box('IfcSpace', '1', .2, .2, 5.8, 5.8, 0, 2.5, floor, LongName='Sala')
    m.box('IfcSlab', 'Cubierta', -1, -1, 7, 7, height, height + .2, roof)
    if extra:
        extra(m, floor)


@pytest.fixture(scope='module')
def house():
    return measured(HOUSE)[0]


def test_distances_and_planes_match_the_known_house(house):
    street, east, north, west = house['edges']
    assert [b['distance_m'] for b in east['bands']] == [pytest.approx(4.6)] * 3
    assert [b['distance_m'] for b in north['bands']] == [pytest.approx(4.8), pytest.approx(4.8), pytest.approx(7.1)]
    assert west['openings']['distance_m'] == pytest.approx(4) and street['bands'][0]['distance_m'] == pytest.approx(7)
    # The ridge ends 40 cm past the wall; the plane rises from the side at ground level.
    ridge = 5.4 + math.tan(math.radians(30)) * 3.6 + .16 / math.cos(math.radians(30))
    assert east['plane']['at'][2] == pytest.approx(ridge, abs=1e-3)
    assert east['plane']['margin_m'] == pytest.approx(4.2 * TAN70 - ridge, abs=1e-3)
    # In front of a street it rises from the middle between official lines.
    assert street['plane']['distance_m'] == pytest.approx(6.5 + 6) and street['axis'][0][1] == pytest.approx(-13)
    assert house['height']['over_ground_m'] == pytest.approx(ridge + .6 - .16 / math.cos(math.radians(30)), abs=1e-3)
    assert house['height']['element']['type'] == 'IfcChimney' and house['area_m2'] == 361


@pytest.mark.parametrize('change', [rotated, millimetres])
def test_position_and_units_do_not_change_the_figures(house, change):
    a = math.radians(27)
    lot = [[100 + x * math.cos(a) - y * math.sin(a), 50 + x * math.sin(a) + y * math.cos(a)] for x, y in LOT] if change is rotated else LOT
    other, _ = measured(variant(change), lot=lot)
    for p, q in zip(house['edges'], other['edges']):
        assert [b['distance_m'] for b in q['bands']] == pytest.approx([b['distance_m'] for b in p['bands']], abs=2e-3)
        assert q['plane']['margin_m'] == pytest.approx(p['plane']['margin_m'], abs=3e-3)
        assert q['openings']['distance_m'] == pytest.approx(p['openings']['distance_m'], abs=2e-3)


def test_the_order_of_the_corners_does_not_matter(house):
    other, _ = measured(HOUSE, lot=LOT[::-1], edges=[SIDES[2], SIDES[1], SIDES[0], SIDES[3]])
    assert [e['plane']['margin_m'] for e in other['edges']] == pytest.approx([house['edges'][i]['plane']['margin_m'] for i in (2, 1, 0, 3)])


def test_each_height_band_has_its_own_minimum():
    site, options = measured(model(tower), lot=[[-2, -20], [30, -20], [30, 30], [-2, 30]], single_family=False)
    west = site['edges'][3]
    assert west['openings'] is None  # a blank wall
    sums = site_sheet.figures(site, options, {'floors': [{'gross_m2': 36}], 'gross_m2': 36})
    rows = sums['sides'][3]['rows']
    assert [(r['required'], r['measured'], r['difference']) for r in rows[:3]] == [(1.4, 2, .6), (2.5, 2, -.5), (4, 2, -2)]
    # The overhang of the roof is left out of distances but not of the height plane.
    assert rows[3]['difference'] == pytest.approx(1 * TAN70 - 9.2, abs=1e-3)
    assert sums['whole'][1]['measured'] == pytest.approx(36 / 1600 * 100, abs=.01)


def test_openings_balconies_high_sills_and_fences():
    lot = [[-2, -20], [30, -20], [30, 30], [-2, 30]]

    def openings(m, floor):
        m.wall('Alta', -.5, 1, -.3, 5, 0, 3, floor, [('window', 1, 2, 2.0, 2.6)])
        m.box('IfcWall', 'Cierro', -2.1, -20, -1.95, 30, 0, 2.2, floor)
    site, _ = measured(model(lambda m: tower(m, extra=openings)), lot=lot)
    assert site['edges'][3]['openings'] is None and [f['name'] for f in site['fences']] == ['Cierro']
    assert site['edges'][3]['bands'][0]['distance_m'] == pytest.approx(1.5)

    def balcony(m, floor):
        m.box('IfcRailing', 'Baranda', -1.2, 1, -1.15, 5, 3, 4, floor)
    site, _ = measured(model(lambda m: tower(m, extra=balcony)), lot=lot)
    assert site['edges'][3]['openings']['distance_m'] == pytest.approx(.8)
    assert site['edges'][1]['openings'] is None

    def window(m, floor):
        m.wall('Fachada', -.5, 1, -.3, 5, 0, 3, floor, [('window', 1, 2, 1.0, 2.0)])
    site, _ = measured(model(lambda m: tower(m, extra=window)), lot=lot)
    assert site['edges'][3]['openings']['distance_m'] == pytest.approx(1.5)
    assert site['edges'][1]['openings'] is None  # it looks the other way


def test_sloping_ground_and_an_inner_corner_agree_with_a_direct_search():
    """Every sampled point of the house, against every point of the boundary."""
    lot = [[-3, -6, 0], [13, -8, -.6], [12.6, 11, .4], [6, 8.2, .6], [-1.2, 10, .8]]
    site, _ = measured(HOUSE, lot=lot, edges=[{'kind': 'vecino'}] * 5, ground='vertices')
    ridge = 5.4 + math.tan(math.radians(30)) * 3.6 + .16 / math.cos(math.radians(30))
    slope, t = math.tan(math.radians(30)), .16 / math.cos(math.radians(30))
    roof = [(x, y, ridge - slope * abs(y - 3.6)) for x in np.linspace(-.4, 10.8, 113) for y in np.linspace(-.5, 7.7, 83)]
    chimney = [(x, y, ridge - t + .6) for x in (.35, .95) for y in (4.3, 4.9)]
    for i, edge in enumerate(site['edges']):
        a, b = np.array(lot[i], float), np.array(lot[(i + 1) % 5], float)
        best = math.inf
        for x, y, z in roof + chimney:
            s = min(1, max(0, (np.array([x, y]) - a[:2]) @ (b - a)[:2] / ((b - a)[:2] @ (b - a)[:2])))
            foot = a + s * (b - a)
            best = min(best, foot[2] + TAN70 * math.dist((x, y), foot[:2]) - z)
        assert edge['plane']['margin_m'] == pytest.approx(best, abs=.06), i


def test_two_streets_meet_at_the_crossing_of_their_axes():
    site, _ = measured(HOUSE, edges=[{'kind': 'calle', 'width_m': 12}, {'kind': 'calle', 'width_m': 10}, {'kind': 'vecino'}, {'kind': 'vecino'}])
    assert site['edges'][0]['axis'][1] == pytest.approx([20, -13]) and site['edges'][1]['axis'][0] == pytest.approx([20, -13])


def test_terrain_of_the_model_is_read_and_offered():
    def ground(ifc):
        site = ifc.by_type('IfcSite')[0]
        faces = [ifc.createIfcFace([ifc.createIfcFaceOuterBound(ifc.createIfcPolyLoop([ifc.createIfcCartesianPoint(tuple(map(float, p))) for p in f]), True)])
                 for f in (((-4, -7, 0), (15, -7, 0), (15, 12, 1)), ((-4, -7, 0), (15, 12, 1), (-4, 12, 1)))]
        shell = ifc.createIfcShellBasedSurfaceModel([ifc.createIfcOpenShell(faces)])
        context = ifc.by_type('IfcGeometricRepresentationContext', include_subtypes=False)[0]
        site.Representation = ifc.createIfcProductDefinitionShape(None, None, [ifc.createIfcShapeRepresentation(context, 'Body', 'SurfaceModel', [shell])])
        site.ObjectPlacement = ifc.createIfcLocalPlacement(None, ifc.createIfcAxis2Placement3D(ifc.createIfcCartesianPoint((0., 0., 0.))))
    blob = variant(ground)
    plain = extract(blob, validate_options({}))
    assert Polygon(plain['terrain']['outline']).equals(Polygon(LOT)) and plain['site'] is None
    site, _ = measured(blob, ground='model')
    assert site['edges'][2]['plane']['foot_z'] == pytest.approx(1, abs=.01) and site['edges'][0]['plane']['foot_z'] == pytest.approx(0, abs=.01)
    assert site['edges'][2]['plane']['margin_m'] == pytest.approx(1 + 4.3 * TAN70 - 5.2961, abs=.01)


def test_what_was_not_declared_is_said_and_never_assumed():
    site, options = measured(HOUSE, region=None, edges=[{'kind': 'calle'}, {'kind': 'adosado'}, {'kind': 'vecino', 'setback_m': 5}, {'kind': 'calle_abierta'}])
    sides = site_sheet.figures(site, options, {'floors': [], 'gross_m2': None})['sides']
    assert all(e['plane'] is None for e in site['edges']) and site['profiles'] == []
    assert sides[0]['notes'] == ['Rasante sin evaluar: falta el ángulo'] and sides[0]['rows'][0]['required'] is None
    assert 'no se evalúa' in sides[1]['notes'][0] and 'Sin rasante' in sides[3]['notes'][0]
    assert {(r['required'], r['origin']) for r in sides[2]['rows']} == {(5, 'Declarado')}
    site, options = measured(HOUSE, edges=[{'kind': 'calle', 'width_m': 101}, {'kind': 'calle'}, {'kind': 'area_verde'}, {'kind': 'vecino'}])
    sides = site_sheet.figures(site, options, {'floors': [], 'gross_m2': None})['sides']
    assert [bool(e['plane']) for e in site['edges']] == [False, False, True, True]
    assert 'Sin rasante' in sides[0]['notes'][0] and 'falta el ancho' in sides[1]['notes'][0]


def test_building_past_the_boundary_is_said():
    site, options = measured(HOUSE, lot=[[1, -7], [15, -7], [15, 12], [1, 12]])
    side = site_sheet.figures(site, options, {'floors': [], 'gross_m2': None})['sides'][3]
    assert side['notes'] == ['El edificio sobrepasa este lado en 1,00 m'] and side['rows'][0]['difference'] < 0


@pytest.mark.parametrize('change,message', [
    ({'lot': LOT[:2]}, 'entre 3 y 40'), ({'lot': [LOT[0], LOT[2], LOT[1], LOT[3]]}, 'Revisa su orden'), ({'ground': None}, 'suelo natural'), ({'ground': 'vertices'}, 'su nivel'),
    ({'edges': SIDES[:3]}, 'cada lado'), ({'edges': [{'kind': 'mar'}] * 4}, 'lado 1-2'), ({'edges': [{'kind': 'vecino', 'width_m': 5}] * 4}, 'ancho entre líneas'),
    ({'angle_deg': 90}, 'entre 1 y 89'), ({'region': 'Marte'}, 'Región'), ({'limits': {'occupancy_pct': 101}}, 'plan regulador'), ({'accesses': [{'edge': 1, 'at_m': 2, 'kind': 'peatonal'}]}, 'da a la calle'),
    ({'lot': [[float('nan'), 0], *LOT[1:]]}, 'coordenadas'), ({'other': 1}, 'no válidos')])
def test_bad_declarations_are_explained(change, message):
    with pytest.raises(ValueError, match=message):
        site_sheet.validate({**SITE, **change})


@pytest.mark.parametrize('change,message', [({'lot': [[x + 500, y] for x, y in LOT]}, 'fuera del terreno'), ({'ground': 'model'}, 'no trae un terreno')])
def test_problems_found_in_the_model_are_explained(change, message):
    with pytest.raises(ValueError, match=message):
        measured(HOUSE, **change)


def test_sheets_measure_the_lot_on_paper_and_in_dxf():
    site = {**SITE, 'accesses': [{'edge': 0, 'at_m': 11, 'kind': 'peatonal'}], 'limits': {'height_m': 7}, 'source': 'CIP 12'}
    package = zipfile.ZipFile(io.BytesIO(compile_set('casa.ifc', HOUSE, {'site': site})))
    manifest = json.loads(package.read('manifest.json'))
    assert [s['title'] for s in manifest['sheets'][:3]] == ['Emplazamiento', 'Rasantes y distanciamientos', 'Planta Primer piso']
    assert manifest['site']['zoning_compliance_verified'] is False and manifest['site']['whole'][3]['difference'] < 0
    rows = list(csv.reader(io.StringIO(package.read('distanciamientos-y-rasantes.csv').decode('utf-8-sig')), delimiter=';'))
    assert ['2 a 3', 'Vecino', 'Sobre 7 m', '4,00', 'OGUC 2.6.3', '4,60', '0,60', 'Tímpano oriente'] in rows
    with fitz.open(stream=package.read('juego-completo.pdf')) as pdf:
        words = pdf[0].get_text()
        assert all(w in words for w in ('Acceso peatonal', '19,00', '4,60', 'No acredita cumplimiento normativo.', 'Fuente: CIP 12.')) and '?' not in words
        # 1:100: the 19 m sides are 190 mm on paper.
        sides = [i for d in pdf[0].get_drawings() if d['width'] and abs(d['width'] - .5 * 72 / 25.4) < .01 for i in d['items'] if i[0] == 'l']
        assert max(math.dist(i[1], i[2]) for i in sides) * 25.4 / 72 == pytest.approx(190, abs=.05)
    doc = ezdxf.read(io.StringIO(package.read(manifest['sheets'][0]['dxf']).decode()))
    assert not doc.audit().errors
    lines = [e for e in doc.modelspace().query('LINE') if e.dxf.layer == 'A-DESLINDE']
    assert sorted(round(e.dxf.start.distance(e.dxf.end), 3) for e in lines) == [19] * 3
    assert {round(d.get_measurement(), 2) for d in doc.modelspace().query('DIMENSION')} >= {19, 4.6, 4.8, 4, 7, 12}


def test_without_a_lot_the_set_is_the_same_and_the_form_gets_its_data():
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(compile_set('casa.ifc', HOUSE, {}))).read('manifest.json'))
    assert manifest['site'] is None and manifest['sheets'][0]['title'] == 'Planta Primer piso'
    context = manifest['site_context']
    assert context['walls_box'] == [0, 0, 10.4, 7.2] and context['terrain'] is None and Polygon(context['building'][0]).contains(Point(5, 3))


def test_a_curved_street_is_one_front():
    """Found with a real lot whose streets come as 17 short sides."""
    arc = [[20 * math.cos(a), 20 * math.sin(a)] for a in (math.radians(d) for d in range(-90, 1, 15))]  # seven corners
    lot = [*arc, [20, 20], [0, 20]]
    row = {'kind': 'calle', 'width_m': 12, 'setback_m': 3}
    edges = [row] * 6 + [{'kind': 'vecino', 'width_m': None, 'setback_m': None}] * 3
    runs = site_sheet.bends({'lot': lot}, {'edges': edges})
    assert sorted(map(sorted, runs)) == [[0, 1, 2, 3, 4, 5], [6], [7], [8]]
    # Two streets at a corner stay two fronts, and so do different declared figures.
    assert len(site_sheet.bends({'lot': LOT}, {'edges': [row, row, *edges[-2:]]})) == 4
    edges[3] = {**row, 'setback_m': 5}
    assert len(site_sheet.bends({'lot': lot}, {'edges': edges})) == 6


def test_cut_outlines_that_cross_themselves_are_repaired():
    from app.core.drawing_plan_geometry import sound
    square, crossed = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]), Polygon([(0, 0), (2, 0), (2, 1), (1, -1e-6), (0, 1)])
    assert sound(square) == [square] and not crossed.is_valid
    assert all(p.is_valid for p in sound(crossed)) and sum(p.area for p in sound(crossed)) == pytest.approx(1, abs=1e-4)


def test_a_room_turned_on_the_sheet_gets_no_false_width():
    from app.core.drawing_dimensions import inside
    room = lambda turn: {'name': 'Sala', 'area_m2': 12, 'polygon': [(x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)) for x, y in ((0, 0), (4, 0), (4, 3), (0, 3))]}
    wall = lambda r: Polygon(r['polygon']).buffer(.2, join_style='mitre').difference(Polygon(r['polygon']))
    straight, turned = room(0), room(math.radians(25))
    width = lambda text, size: len(text) * size * .5
    dims, lost = inside([straight], wall(straight), [], [], .05, width)
    assert sorted(round(d['b'] - d['a'], 2) for d in dims) == [3, 4] and not lost
    assert inside([turned], wall(turned), [], [], .05, width) == ([], ['Sala'])
