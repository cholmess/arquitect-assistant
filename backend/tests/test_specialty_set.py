"""Specialty sheets checked against the known sizes of the example, and against how exporters really write IFC."""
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
from test_drawing_set import HOUSE as ARCHITECTURE, millimetres, rotated

from app.core.drawing_set import validate_options
from app.core.specialty_set import compile_specialties, extract, table
from main import app

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
HOUSE = (ROOT / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc').read_bytes()
AUTO = validate_options({})


def variant(change):
    model = ifcopenshell.file.from_string(HOUSE.decode())
    change(model)
    return extract(model.to_string().encode(), AUTO)


def named(model, name):
    return next(i for i in model['items'] if i['name'] == name)


def metres(model, service):
    return sum(i['axis']['length'] for i in model['items'] if service in i['services'] and i.get('axis'))


@pytest.fixture(scope='module')
def house():
    return extract(HOUSE, AUTO)


@pytest.fixture(scope='module')
def package():
    return zipfile.ZipFile(io.BytesIO(compile_specialties('casa.ifc', HOUSE, {'office': 'Taller Norte'})))


def test_committed_example_is_what_the_script_writes(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    script = SCRIPTS / 'generate_casa_especialidades_example.py'
    monkeypatch.setattr(sys, 'argv', [str(script), '--check'])
    runpy.run_path(str(script), run_name='__main__')


def test_sizes_are_the_ones_that_were_modelled(house):
    beam, duct, drain = named(house, 'Viga estar 2.5'), named(house, 'Ducto extracción'), named(house, 'UD colector 1')
    assert [beam['axis'][k] for k in ('length', 'width', 'height')] == pytest.approx([7.1, .2, .3], abs=1e-3)
    assert beam['volume'] == pytest.approx(7.1 * .2 * .3, abs=1e-4)
    assert [duct['axis'][k] for k in ('length', 'width', 'height')] == pytest.approx([2.3, .2, .1], abs=1e-3)
    a, b = drain['axis']['a'], drain['axis']['b']
    assert drain['axis']['round'] and drain['nominal'] == 110
    assert abs(a[2] - b[2]) / math.dist(a[:2], b[:2]) == pytest.approx(.02, abs=1e-4)
    # Gas pipes carry no nominal size, so the outer diameter is measured.
    assert named(house, 'Gas principal 1')['axis']['width'] == pytest.approx(.0222, abs=1e-4)
    assert named(house, 'Losa segundo piso')['thickness'] == pytest.approx(.2)
    assert [g['tag'] for g in house['grid']] == ['1', '2', '3', '4', 'A', 'B', 'C']


def test_each_element_goes_to_the_plan_where_it_is_read(house):
    assert named(house, 'Viga estar 2.5')['levels'] == [0] and named(house, 'Viga estar 5.2')['levels'] == [1]
    assert named(house, 'Zapata 1')['levels'] == [-1]
    assert named(house, 'Bajada de aguas lluvias 1 1')['levels'] == [0, 1]
    assert named(house, 'AF montante 1')['levels'] == [0, 1]
    assert named(house, 'Calefón')['services'] == ['agua_fria', 'agua_caliente', 'gas']
    outlet = named(house, 'Enchufe 3')  # under a window: held by the wall at its own height
    assert outlet['wall'] == {'at': [2.4, 7.0], 'out': [0, -1]}


@pytest.mark.parametrize('change', [rotated, millimetres])
def test_rotation_position_and_units_do_not_change_what_is_measured(house, change):
    def convert(model):
        change(model)
        if change is millimetres:
            for value in model.by_type('IfcPropertySingleValue'):
                if value.Name == 'NominalDiameter':
                    value.NominalValue = model.createIfcPositiveLengthMeasure(value.NominalValue.wrappedValue * 1000)
    other = variant(convert)
    assert len(other['items']) == len(house['items'])
    for service in ('agua_fria', 'agua_caliente', 'alcantarillado', 'gas', 'electricidad', 'climatizacion', 'ventilacion'):
        assert metres(other, service) == pytest.approx(metres(house, service), abs=.005)
    assert sorted(i['nominal'] for i in other['items'] if i['nominal']) == sorted(i['nominal'] for i in house['items'] if i['nominal'])
    assert sum(i.get('volume') or 0 for i in other['items']) == pytest.approx(sum(i.get('volume') or 0 for i in house['items']), rel=1e-3)


def test_systems_without_a_type_are_read_by_name_and_never_guessed(house):
    names = {'Agua fría': 'Domestic Cold Water 1', 'Agua caliente': 'Agua caliente sanitaria 2', 'Alcantarillado': 'Sanitary 3', 'Aguas lluvias': 'Red pluvial', 'Gas': 'Sistema 7'}

    def change(model):
        for system in model.by_type('IfcDistributionSystem'):
            if system.Name in names:
                system.PredefinedType, system.Name = 'NOTDEFINED', names[system.Name]
    other = variant(change)
    for service in ('agua_fria', 'agua_caliente', 'alcantarillado', 'aguas_lluvias'):
        assert metres(other, service) == pytest.approx(metres(house, service))
    pipe = named(other, 'Gas principal 1')
    assert pipe['services'] == ['sin_clasificar'] and pipe['systems'] == ['Sistema 7']


def test_system_property_replaces_a_missing_system():
    def change(model):
        for rel in model.by_type('IfcRelAssignsToGroup'):
            if rel.RelatingGroup.Name == 'Gas':
                rel.RelatedObjects = [e for e in rel.RelatedObjects if e.Name != 'Gas cocina 1']
        pipe = next(e for e in model.by_type('IfcPipeSegment') if e.Name == 'Gas cocina 1')
        value = model.createIfcPropertySingleValue('Tipo de sistema', None, model.createIfcLabel('Red de gas'))
        model.createIfcRelDefinesByProperties(ifcopenshell.guid.new(), None, None, None, [pipe], model.createIfcPropertySet(ifcopenshell.guid.new(), None, 'Mecánica', None, [value]))
    pipe = named(variant(change), 'Gas cocina 1')
    assert pipe['services'] == ['gas'] and pipe['evidence'] == 'propiedad del elemento'


def test_equipment_on_a_roof_gets_its_own_plan():
    def change(model):
        roof = next(s for s in model.by_type('IfcBuildingStorey') if s.Name == 'Cubierta')
        unit = next(e for e in model.by_type('IfcUnitaryEquipment') if e.Name == 'Condensadora')
        for rel in model.by_type('IfcRelContainedInSpatialStructure'):
            if unit in rel.RelatedElements:
                rel.RelatedElements = [e for e in rel.RelatedElements if e != unit]
        model.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [unit], roof)
        lift = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0., 0., 6.)), None, None)
        unit.ObjectPlacement = model.createIfcLocalPlacement(None, lift)
    other = variant(change)
    assert [l['name'] for l in other['levels']] == ['Primer piso', 'Segundo piso', 'Cubierta']
    assert named(other, 'Condensadora')['levels'] == [2] and other['levels'][2]['contour']


def old_schema():
    """IFC2X3 writes generic occurrences; only their types say what they are."""
    f = ifcopenshell.file(schema='IFC2X3')
    guid, point, direction = ifcopenshell.guid.new, f.createIfcCartesianPoint, f.createIfcDirection
    axes = f.createIfcAxis2Placement3D(point((0., 0., 0.)), None, None)
    context = f.createIfcGeometricRepresentationContext(None, 'Model', 3, 1e-5, axes, None)
    person = f.createIfcPersonAndOrganization(f.createIfcPerson(), f.createIfcOrganization(None, 'x'), None)
    owner = f.createIfcOwnerHistory(person, f.createIfcApplication(person.TheOrganization, '1', 'x', 'x'), None, 'ADDED', None, None, None, 0)
    project = f.createIfcProject(guid(), owner, 'Antiguo', None, None, None, None, [context], f.createIfcUnitAssignment([f.createIfcSIUnit(None, 'LENGTHUNIT', None, 'METRE')]))
    storey = f.createIfcBuildingStorey(guid(), owner, 'Piso 1', None, None, f.createIfcLocalPlacement(None, axes), None, None, 'ELEMENT', 0.)
    f.createIfcRelAggregates(guid(), owner, None, None, project, [storey])

    def solid(kind, name, profile, origin, z, depth):
        frame = f.createIfcAxis2Placement3D(point(origin), direction(z), direction((0., 1., 0.)))
        body = f.createIfcExtrudedAreaSolid(profile, frame, direction((0., 0., 1.)), depth)
        shape = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(context, 'Body', 'SweptSolid', [body])])
        return f.create_entity(kind, GlobalId=guid(), OwnerHistory=owner, Name=name, ObjectPlacement=f.createIfcLocalPlacement(None, axes), Representation=shape)
    flat = f.createIfcAxis2Placement2D(point((0., 0.)), None)
    walls = [solid('IfcWall', 'Muro', f.createIfcRectangleProfileDef('AREA', None, flat, float(d), float(w)), (x, y, 0.), (0., 0., 1.), 2.6)
             for x, y, w, d in ((3., .1, 6., .2), (3., 3.9, 6., .2), (.1, 2., .2, 3.6), (5.9, 2., .2, 3.6))]
    pipe = solid('IfcFlowSegment', 'Tubo', f.createIfcCircleHollowProfileDef('AREA', None, flat, .055, .003), (1., 1., .3), (1., 0., 0.), 3.)
    lamp = solid('IfcFlowTerminal', 'Foco', f.createIfcRectangleProfileDef('AREA', None, flat, .2, .2), (3., 2., 2.4), (0., 0., 1.), .1)
    loose = solid('IfcFlowSegment', 'Tubo suelto', f.createIfcCircleProfileDef('AREA', None, flat, .01), (1., 3., .3), (1., 0., 0.), 2.)
    for item, kind, predefined in ((pipe, 'IfcPipeSegmentType', 'RIGIDSEGMENT'), (lamp, 'IfcLightFixtureType', 'POINTSOURCE'), (loose, 'IfcPipeSegmentType', 'RIGIDSEGMENT')):
        f.createIfcRelDefinesByType(guid(), owner, None, None, [item], f.create_entity(kind, GlobalId=guid(), OwnerHistory=owner, Name='Tipo', PredefinedType=predefined))
    f.createIfcRelAssignsToGroup(guid(), owner, None, None, [pipe], None, f.createIfcSystem(guid(), owner, 'Sanitario 1', None, None))
    f.createIfcRelContainedInSpatialStructure(guid(), owner, None, None, [*walls, pipe, lamp, loose], storey)
    return f.to_string().encode()


def test_ifc2x3_model():
    blob = old_schema()
    model = extract(blob, AUTO)
    pipe = named(model, 'Tubo')
    assert pipe['class'] == 'IfcPipeSegment' and pipe['services'] == ['alcantarillado'] and pipe['evidence'] == 'nombre del sistema'
    assert pipe['axis']['length'] == pytest.approx(3) and pipe['axis']['width'] == pytest.approx(.11, abs=.001)
    assert named(model, 'Foco')['services'] == ['electricidad'] and named(model, 'Tubo suelto')['services'] == ['sin_clasificar']
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(compile_specialties('x.ifc', blob, {}))).read('manifest.json'))
    assert [s['code'] for s in manifest['sheets']] == ['AL-01', 'EL-01', 'OT-01'] and manifest['unclassified_elements'] == 1
    assert manifest['absent_specialties'] == ['Estructura', 'Agua potable', 'Gas', 'Climatización']


def test_package_holds_one_family_of_sheets_per_specialty(package):
    manifest = json.loads(package.read('manifest.json'))
    assert manifest['scale'] == 50 and manifest['paper'] == 'A2'
    codes = [s['code'] for s in manifest['sheets']]
    assert codes == ['E-01', 'E-02', 'E-03', 'AP-01', 'AP-02', 'AP-03', 'AL-01', 'AL-02', 'G-01', 'EL-01', 'EL-02', 'CL-01', 'CL-02', 'OT-01']
    # Cold and hot water share a sheet at most, never one plan.
    assert next(s for s in manifest['sheets'] if s['code'] == 'AP-03')['drawings'] == ['Agua fría, Segundo piso', 'Agua caliente, Segundo piso']
    assert set(package.namelist()) == {*manifest['files'], 'manifest.json'}
    with fitz.open(stream=package.read('especialidades.pdf')) as whole:
        assert len(whole) == len(codes)
        text = [' '.join(p.get_text().split()) for p in whole]
    assert all('Taller Norte' in t and 'firma' in t for t in text)
    assert 'V 20/30' in text[1] and 'Cimiento corrido 40/60' in text[0] and 'Ø110 i=2,0 %' in text[6] and 'C1' in text[9]
    for sheet in manifest['sheets']:
        doc = ezdxf.read(io.StringIO(package.read(sheet['dxf']).decode()))
        assert not doc.audit().errors
        assert not {e.dxf.layer for e in doc.modelspace()} - {l.dxf.name for l in doc.layers}


def test_pipe_measures_the_same_in_the_dxf(package):
    name = next(n for n in package.namelist() if n.startswith('dxf/AL-01'))
    doc = ezdxf.read(io.StringIO(package.read(name).decode()))
    lines = [e for e in doc.modelspace().query('LINE[layer=="AL-RED"]')]
    assert max(math.dist(e.dxf.start.vec2, e.dxf.end.vec2) for e in lines) == pytest.approx(7.5, abs=.001)


def test_quantities_count_each_element_once(house, package):
    rows = list(csv.DictReader(io.StringIO(package.read('cubicacion.csv').decode('utf-8-sig')), delimiter=';'))
    number = lambda v: float(v.replace(',', '.') or 0)
    assert sum(number(r['Largo (m)']) for r in rows if r['Especialidad'] == 'Agua potable') == pytest.approx(metres(house, 'agua_fria') + metres(house, 'agua_caliente'), abs=.005)
    assert sum(int(r['Unidades']) for r in rows if r['Elemento'] == 'Calentador de agua') == 1
    fittings = sum(i['class'].endswith('Fitting') for i in house['items'])
    assert sum(int(r['Unidades']) for r in rows) == len(house['items']) - fittings
    assert len(list(csv.reader(io.StringIO(package.read('elementos.csv').decode('utf-8-sig')), delimiter=';'))) == len(house['items']) + 1
    assert b"'=1+1" in table([['=1+1']])


@pytest.mark.parametrize('blob,options,message', [
    (ARCHITECTURE, {}, 'sólo trae arquitectura'), (b'hola', {}, 'IFC STEP'), (b'', {}, 'vacío'), (HOUSE, {'scale': 20, 'paper': 'A3'}, 'no cabe'), (HOUSE, {'sections': {'A': 2}}, 'Opciones')])
def test_problems_are_explained(blob, options, message):
    with pytest.raises(ValueError, match=message):
        compile_specialties('x.ifc', blob, options)


@pytest.mark.asyncio
async def test_endpoint_returns_the_package_and_readable_errors():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://127.0.0.1:8000') as client:
        good = await client.post('/api/v1/specialty-set/generate', files={'file': ('casa.ifc', HOUSE)}, data={'options': '{"scale":100}'})
        assert good.status_code == 200 and json.loads(zipfile.ZipFile(io.BytesIO(good.content)).read('manifest.json'))['scale'] == 100
        for body, options in ((b'no', '{}'), (HOUSE, '{')):
            bad = await client.post('/api/v1/specialty-set/generate', files={'file': ('casa.ifc', body)}, data={'options': options})
            assert bad.status_code == 422 and isinstance(bad.json()['detail'], str)


def test_admission_is_exclusive_and_bounded():
    from app.core.upload_admission import HEAVY_ROUTES, ROUTE_LIMITS
    assert '/api/v1/specialty-set/generate' in HEAVY_ROUTES and ROUTE_LIMITS['/api/v1/specialty-set'] == 18 * 1024 * 1024
