"""The whole architecture set, from one IFC, checked against known dimensions."""
import csv
import io
import json
import math
import runpy
import sys
import zipfile
from pathlib import Path

import ezdxf
import fitz
import httpx
import ifcopenshell
import pytest
from shapely.geometry import Polygon

from app.core.drawing_areas import schedule
from app.core.drawing_dimensions import chain, sidestep
from app.core.drawing_set import compile_set, extract, validate_options
from main import app

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/generate_casa_dos_pisos_example.py'
HOUSE = (ROOT / 'frontend/public/examples/casa-dos-pisos/casa-dos-pisos.ifc').read_bytes()
AUTO = validate_options({})


def variant(change):
    model = ifcopenshell.file.from_string(HOUSE.decode())
    change(model)
    return model.to_string().encode()


def rotated(model):
    angle = math.radians(27)
    axes = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((100., 50., 0.)), model.createIfcDirection((0., 0., 1.)),
                                           model.createIfcDirection((math.cos(angle), math.sin(angle), 0.)))
    tops = [p for p in model.by_type('IfcLocalPlacement') if p.PlacementRelTo is None]
    root = model.createIfcLocalPlacement(None, axes)
    for placement in tops:
        placement.PlacementRelTo = root
    for context in model.by_type('IfcGeometricRepresentationContext', include_subtypes=False):
        context.TrueNorth = None


def millimetres(model):
    for point in model.by_type('IfcCartesianPoint'):
        point.Coordinates = [c * 1000 for c in point.Coordinates]
    for solid in model.by_type('IfcExtrudedAreaSolid'):
        solid.Depth *= 1000
    for profile in model.by_type('IfcRectangleProfileDef'):
        profile.XDim *= 1000
        profile.YDim *= 1000
    for storey in model.by_type('IfcBuildingStorey'):
        storey.Elevation *= 1000
    for unit in model.by_type('IfcSIUnit'):
        if unit.UnitType == 'LENGTHUNIT':
            unit.Prefix = 'MILLI'


def length(view):
    return sum(math.dist(a, b) for line in view['lines'] + view['edges'] for a, b in zip(line, line[1:]))


def cut_area(view):
    return sum(Polygon(p['rings'][0], p['rings'][1:]).area for p in view['filled'])


@pytest.fixture(scope='module')
def house():
    return extract(HOUSE, AUTO)


@pytest.fixture(scope='module')
def package():
    return zipfile.ZipFile(io.BytesIO(compile_set('casa.ifc', HOUSE, {'office': 'Taller Norte'})))


def test_committed_example_is_what_the_script_writes(monkeypatch):
    monkeypatch.setattr(sys, 'argv', [str(SCRIPT), '--check'])
    runpy.run_path(str(SCRIPT), run_name='__main__')


def test_levels_come_from_the_model_and_every_view_is_drawn(house):
    assert [(l['name'], l['z'], l['cut']) for l in house['levels']] == [('Primer piso', 0, 1.2), ('Segundo piso', 2.7, 3.9)]
    assert house['skipped_levels'][0]['level'] == 'Cubierta'
    assert [v['id'] for v in house['views']] == ['plan-0', 'plan-1', 'roof', 'section-A', 'section-B', *(f'elevation-{i}' for i in range(1, 5))]
    assert all(v['lines'] for v in house['views'])
    assert all(v['filled'] for v in house['views'] if v['kind'] in ('plan', 'section'))
    assert len(house['views'][0]['swings']) == 3


@pytest.mark.parametrize('change', [rotated, millimetres])
def test_rotation_position_and_units_do_not_change_the_drawing(house, change):
    other = extract(variant(change), AUTO)
    assert other['angle_deg'] == pytest.approx(27 if change is rotated else 0)
    for a, b in zip(house['views'], other['views']):
        assert length(b) == pytest.approx(length(a), rel=.02), a['id']
        assert cut_area(b) == pytest.approx(cut_area(a), rel=.001), a['id']
    assert schedule(other) == schedule(house)


def courtyard_house(roofed_patio=False):
    """Two floors of 12 x 10 m round a 3 x 3 m patio, a 2 x 2 m void, a roofed terrace and a pipe."""
    m = runpy.run_path(str(SCRIPT))['Model']()
    ground, upper, roof = m.storey('Piso 1', 0), m.storey('Piso 2', 3), m.storey('Cubierta', 6)
    def slab(z, storey, holes, front=0.):
        item = m.box('IfcSlab', 'Losa', 0, front, 12, 10, z - .2, z, storey)
        for x0, y0, x1, y1 in holes:
            cut = m.box('IfcOpeningElement', 'Vano', x0, y0, x1, y1, z - .3, z + .1, None)
            m.f.createIfcRelVoidsElement(m.guid(), None, None, None, item, cut)
    patio, void = (4, 4, 7, 7), (9, 1, 11, 3)
    slab(0, ground, [patio])
    slab(3, upper, [patio, void], front=-2.)
    slab(6, roof, [] if roofed_patio else [patio])
    for z, storey in ((0, ground), (3, upper)):
        for x0, y0, x1, y1 in ((0, 0, 12, .2), (0, 9.8, 12, 10), (0, .2, .2, 9.8), (11.8, .2, 12, 9.8),
                               (3.8, 3.8, 7.2, 4), (3.8, 7, 7.2, 7.2), (3.8, 4, 4, 7), (7, 4, 7.2, 7)):
            m.wall('Muro', x0, y0, x1, y1, z, z + 2.8, storey)
    m.box('IfcFlowSegment', 'Tubería', 1, 1, 1.1, 9, .5, 2, ground)
    return m.text()


def test_built_area_discounts_patio_and_void_and_reports_the_roofed_terrace():
    model = extract(courtyard_house(), AUTO)
    first, second = schedule(model)['floors']
    assert (first['gross_m2'], first['patios_m2'], first['voids_m2']) == (111, 9, 0)
    assert (second['gross_m2'], second['patios_m2'], second['voids_m2']) == (107, 9, 4)
    assert first['open_covered_m2'] == pytest.approx(24, abs=.05) and second['open_covered_m2'] == 0
    assert schedule(model)['gross_m2'] == 218
    assert [r['m2'] for r in first['rooms']] == [pytest.approx(11.6 * 9.6 - 3.4 * 3.4, abs=.05)]
    assert all(.2 < cut['position'] < 9.8 for cut in model['sections'].values())  # not along the terrace
    assert model['services'] == 1 and not any(e['type'] == 'IfcFlowSegment' for v in model['views'] for e in v.get('cut_elements', []))


def test_roofed_patio_is_a_void_above_and_floor_below():
    first, second = schedule(extract(courtyard_house(roofed_patio=True), AUTO))['floors']
    assert (first['patios_m2'], first['gross_m2']) == (0, 120)
    assert (second['voids_m2'], second['gross_m2']) == (13, 107)


def test_areas_match_the_known_house_and_the_csv(house, package):
    areas = json.loads(package.read('manifest.json'))['areas']
    assert areas == schedule(house)
    assert [f['gross_m2'] for f in areas['floors']] == [74.88, 74.88] and areas['gross_m2'] == 149.76
    assert {r['name']: r['m2'] for r in areas['floors'][0]['rooms']} == {'Estar comedor': 40.8, 'Cocina': 8.12, 'Baño y lavadero': 10.64}
    rows = list(csv.reader(io.StringIO(package.read('superficies.csv').decode('utf-8-sig')), delimiter=';'))
    assert rows[0] == ['Piso', 'Número', 'Recinto', 'Superficie m²'] and rows[-1][-1] == '149,76'
    assert ['Primer piso', '101', 'Estar comedor', '40,80'] in rows


def test_rooms_come_from_the_walls_when_the_model_has_none():
    def strip(model):
        for space in model.by_type('IfcSpace'):
            model.remove(space)
    areas = schedule(extract(variant(strip), AUTO))
    assert areas['gross_m2'] == 149.76 and areas['floors'][0]['rooms_from_walls']


def test_house_load_is_counted_as_one_dwelling_and_reaches_every_file(package):
    load = json.loads(package.read('manifest.json'))['occupancy']
    assert (load['mode'], load['load'], load['persons'], load['pending']) == ('vivienda', 4.99, 5, [])
    assert load['units'] == [{'m2': 149.76, 'destination': 'Vivienda de más de 140 m²', 'm2_per_person': 30, 'load': 4.99}]
    rows = list(csv.reader(io.StringIO(package.read('carga-de-ocupacion.csv').decode('utf-8-sig')), delimiter=';'))
    assert rows[-1] == ['Total', '', 'Carga de ocupación total, en personas', '', '', '', '5']
    with fitz.open(stream=package.read('juego-completo.pdf')) as pdf:
        assert 'Destino según OGUC 4.2.4' in ''.join(page.get_text() for page in pdf)


def measurements(package, name):
    doc = ezdxf.read(io.StringIO(package.read(name).decode()))
    found = {'x': {}, 'y': {}}
    for dim in doc.modelspace().query('DIMENSION'):
        axis = 'x' if dim.dxf.angle % 180 == 0 else 'y'
        base = round(dim.dxf.defpoint[1 if axis == 'x' else 0], 3)
        found[axis].setdefault(base, []).append(round(dim.get_measurement(), 3))
    return found


def test_dimension_chains_add_up_to_the_building(package):
    plan = measurements(package, 'dxf/A-01-planta-primer-piso.dxf')
    for axis, total in (('x', 10.4), ('y', 7.2)):
        full = [v for v in plan[axis].values() if sum(v) == pytest.approx(total, abs=.002)]
        assert [total] in full and any(len(v) > 1 for v in full), axis
    south = min(plan['x'].items(), key=lambda row: (-len(row[1]), row[0]))[1]
    assert south == pytest.approx([1.2, 3, .3, 1.4, .65, .95, .8, 1.4, .7], abs=.002)
    inside = [v for axis in plan.values() for row in axis.values() for v in row]
    for clear in (7.1, 6.8, 2.8, 2.9, 3.8):  # living, kitchen and bathroom between walls
        assert any(v == pytest.approx(clear, abs=.002) for v in inside), clear
    heights = [v for row in measurements(package, 'dxf/A-04-cortes.dxf')['y'].values() for v in row]
    assert any(v == pytest.approx(2.5, abs=.002) for v in heights) and any(v == pytest.approx(2.7, abs=.002) for v in heights)


def test_tight_figures_step_out_and_section_lines_are_avoided():
    width = lambda text, size: 4
    row, hidden = chain('x', [0, .1, 3], 1, {'*': 0}, 1, .05, width)
    assert not hidden and row[0]['text'][1] > 1 and row[1]['text'] is None
    moved = sidestep([{'axis': 'x', 'a': 0, 'b': 4, 'at': 1, 'starts': None, 'text': None}], {'x': 2, 'y': 0}, .05, width)
    assert abs(moved[0]['text'][0] - 2) >= .149


def test_title_block_and_plain_drawings():
    options = {'dimensions': False, 'address': 'Calle Ficticia 100', 'owner': 'Propietaria Ejemplo', 'architect': 'Arquitecta Ejemplo'}
    files = zipfile.ZipFile(io.BytesIO(compile_set('casa.ifc', HOUSE, options)))
    with fitz.open(stream=files.read('juego-completo.pdf')) as pdf:
        assert all(value in page.get_text() for page in pdf for value in list(options.values())[1:])
    doc = ezdxf.read(io.StringIO(files.read('dxf/A-01-planta-primer-piso.dxf').decode()))
    assert not doc.modelspace().query('DIMENSION')


def test_tones_stay_pale_in_the_dxf(package):
    doc = ezdxf.read(io.StringIO(package.read('dxf/A-05-elevaciones.dxf').decode()))
    glass = doc.modelspace().query('HATCH[layer=="A-VIDRIO"]')
    assert glass and all(h.dxf.color == 256 for h in glass) and min(doc.layers.get('A-VIDRIO').rgb) > 200


def test_package_holds_editable_and_printable_sheets(package):
    manifest = json.loads(package.read('manifest.json'))
    assert manifest['scale'] == 50 and manifest['paper'] == 'A2'
    assert [t for s in manifest['sheets'] for t in s['drawings']] == [
        'Planta Primer piso', 'Planta Segundo piso', 'Planta de cubierta', "Corte A-A'", "Corte B-B'",
        'Elevación sur', 'Elevación oriente', 'Elevación norte', 'Elevación poniente',
        'Cuadro de superficies', 'Esquema Primer piso', 'Esquema Segundo piso', 'Carga de ocupación']
    assert set(package.namelist()) == {*manifest['files'], 'manifest.json'}
    with fitz.open(stream=package.read('juego-completo.pdf')) as whole:
        assert len(whole) == len(manifest['sheets'])
        assert [round(v * 25.4 / 72) for v in whole[0].rect[2:]] == [594, 420]
        assert 'Taller Norte' in whole[0].get_text() and 'Estar comedor' in whole[0].get_text()
    for sheet in manifest['sheets']:
        doc = ezdxf.read(io.StringIO(package.read(sheet['dxf']).decode()))
        assert not doc.audit().errors
        assert len(doc.layout('LAMINA').query('VIEWPORT')) >= len(sheet['drawings'])
        assert package.read(sheet['preview']).lstrip().startswith((b'<?xml', b'<svg'))


def test_paper_and_model_space_measure_the_real_house(package):
    """The outer walls measure their metres in the DXF and a fiftieth of them on paper."""
    doc = ezdxf.read(io.StringIO(package.read('dxf/A-01-planta-primer-piso.dxf').decode()))
    points = [p for e in doc.modelspace().query('LWPOLYLINE[layer=="A-MURO-CORTE"]') for p in e.get_points('xy')]
    size = [max(p[i] for p in points) - min(p[i] for p in points) for i in (0, 1)]
    with fitz.open(stream=package.read('pdf/A-01-planta-primer-piso.pdf')) as pdf:
        walls = [d['rect'] for d in pdf[0].get_drawings() if d['type'] == 'fs' and d['rect'].width > 20]
        paper = [max(r[2 + i] for r in walls) - min(r[i] for r in walls) for i in (0, 1)]
    assert size == pytest.approx([10.4, 7.2], abs=.001)
    assert [v * 25.4 / 72 * 50 / 1000 for v in paper] == pytest.approx(size, abs=.02)


def test_section_moves_where_asked_and_automatic_one_crosses_the_stair(house):
    assert house['sections']['B']['automatic'] and any(e['type'].startswith('IfcStair') for v in house['views'] if v['id'] == 'section-B' for e in v['cut_elements'])
    moved = extract(HOUSE, validate_options({'sections': {'B': 2}}))
    assert moved['sections']['B']['offset_m'] == 2 and not moved['sections']['B']['automatic']
    assert moved['sections']['A'] == house['sections']['A']


@pytest.mark.parametrize('blob,options,message', [
    (b'hola', {}, 'IFC STEP'), (b'', {}, 'vacío'), (HOUSE, {'sections': {'A': 500}}, 'El corte A debe quedar'), (HOUSE, {'scale': 20, 'paper': 'A3'}, 'no cabe'),
    (HOUSE, {'scale': 33}, 'Escala'), (HOUSE, {'otro': 1}, 'Opciones'), (HOUSE, {'dimensions': 1}, 'Opciones'), (HOUSE, {'occupancy': {'rooms': {'ajeno': 'oficinas'}}}, 'no está en este modelo'), (HOUSE, {'owner': 'x' * 81}, '80 caracteres'), (HOUSE, {'cut_height_m': True}, 'altura de corte'), (HOUSE, [], 'Opciones')])
def test_problems_are_explained(blob, options, message):
    with pytest.raises(ValueError, match=message):
        compile_set('x.ifc', blob, options)


def test_model_without_storeys_is_explained():
    def strip(model):
        for storey in model.by_type('IfcBuildingStorey'):
            model.remove(storey)
    with pytest.raises(ValueError, match='no declara niveles'):
        compile_set('x.ifc', variant(strip), {})


def test_minimal_ifc2x3_model():
    f = ifcopenshell.file(schema='IFC2X3')
    guid = ifcopenshell.guid.new
    point, direction = f.createIfcCartesianPoint, f.createIfcDirection
    axes = f.createIfcAxis2Placement3D(point((0., 0., 0.)), None, None)
    context = f.createIfcGeometricRepresentationContext(None, 'Model', 3, 1e-5, axes, None)
    person = f.createIfcPersonAndOrganization(f.createIfcPerson(), f.createIfcOrganization(None, 'x'), None)
    owner = f.createIfcOwnerHistory(person, f.createIfcApplication(person.TheOrganization, '1', 'x', 'x'), None, 'ADDED', None, None, None, 0)
    project = f.createIfcProject(guid(), owner, 'Antiguo', None, None, None, None, [context], f.createIfcUnitAssignment([f.createIfcSIUnit(None, 'LENGTHUNIT', None, 'METRE')]))
    storey = f.createIfcBuildingStorey(guid(), owner, 'Piso 1', None, None, f.createIfcLocalPlacement(None, axes), None, None, 'ELEMENT', 0.)
    f.createIfcRelAggregates(guid(), owner, None, None, project, [storey])
    walls = []
    for x, y, w, d in ((0, 0, 6, .2), (0, 3.8, 6, .2), (0, .2, .2, 3.6), (5.8, .2, .2, 3.6)):
        profile = f.createIfcRectangleProfileDef('AREA', None, f.createIfcAxis2Placement2D(point((x + w / 2, y + d / 2)), None), float(w), float(d))
        solid = f.createIfcExtrudedAreaSolid(profile, axes, direction((0., 0., 1.)), 2.6)
        body = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(context, 'Body', 'SweptSolid', [solid])])
        walls.append(f.createIfcWall(guid(), owner, 'Muro', None, None, f.createIfcLocalPlacement(None, axes), body, None))
    f.createIfcRelContainedInSpatialStructure(guid(), owner, None, None, walls, storey)
    result = extract(f.to_string().encode(), AUTO)
    assert result['schema'] == 'IFC2X3' and cut_area(result['views'][0]) == pytest.approx(3.84, abs=.01)


@pytest.mark.asyncio
async def test_endpoint_returns_the_package_and_readable_errors():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://127.0.0.1:8000') as client:
        good = await client.post('/api/v1/drawing-set/generate', files={'file': ('casa.ifc', HOUSE)}, data={'options': '{"scale":100}'})
        assert good.status_code == 200 and good.headers['cache-control'] == 'no-store'
        assert json.loads(zipfile.ZipFile(io.BytesIO(good.content)).read('manifest.json'))['scale'] == 100
        for body, options in ((b'no', '{}'), (HOUSE, '{'), (HOUSE, '[]')):
            bad = await client.post('/api/v1/drawing-set/generate', files={'file': ('casa.ifc', body)}, data={'options': options})
            assert bad.status_code == 422 and isinstance(bad.json()['detail'], str)


def test_admission_is_exclusive_and_bounded():
    from app.core.upload_admission import HEAVY_ROUTES, ROUTE_LIMITS
    assert '/api/v1/drawing-set/generate' in HEAVY_ROUTES
    assert ROUTE_LIMITS['/api/v1/drawing-set'] == 18 * 1024 * 1024


def test_a_far_window_is_not_seen_through_a_door():
    """Found with a real lot: the glass of the street side tinted the door of the other one."""
    import sys

    import numpy as np
    core = str(ROOT / 'backend/app/core')  # the worker runs as a script, next to its modules
    sys.path.append(core)
    try:
        from drawing_set_worker import Surfaces
    finally:
        sys.path.remove(core)

    def panel(kind, x0, x1, depth):
        return {'type': kind, 'v': np.array([(x0, depth, 0.), (x1, depth, 0.), (x1, depth, 2.), (x0, depth, 2.)]), 'f': np.array([(0, 1, 2), (0, 2, 3)])}
    near, far, door = panel('IfcWindow', 0, 2, -1.), panel('IfcWindow', 1.5, 4, -9.), panel('IfcDoor', 2, 4, -1.05)  # set back from the glass beside it
    seen = Surfaces([near, far, door], np.zeros(3), np.array((1., 0, 0)), np.array((0, 0, 1.)), np.array((0, 1., 0))).glass()
    assert sum(p.area for p in seen) == pytest.approx(4, abs=.05)
