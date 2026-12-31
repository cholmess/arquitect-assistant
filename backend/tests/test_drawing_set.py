"""The whole architecture set, from one IFC, checked against known dimensions."""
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
    return sum(math.dist(a, b) for a, b in view['lines'])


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


def test_package_holds_editable_and_printable_sheets(package):
    manifest = json.loads(package.read('manifest.json'))
    assert manifest['scale'] == 50 and manifest['paper'] == 'A2'
    assert [t for s in manifest['sheets'] for t in s['drawings']] == [
        'Planta Primer piso', 'Planta Segundo piso', 'Planta de cubierta', "Corte A-A'", "Corte B-B'",
        'Elevación sur', 'Elevación oriente', 'Elevación norte', 'Elevación poniente']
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
    (HOUSE, {'scale': 33}, 'Escala'), (HOUSE, {'otro': 1}, 'Opciones'), (HOUSE, {'cut_height_m': True}, 'altura de corte'), (HOUSE, [], 'Opciones')])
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
