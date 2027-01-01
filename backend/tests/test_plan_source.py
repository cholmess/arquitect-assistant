"""From a 2D drawing with known measures to the model and its sheets."""
import copy
import io
import json
import math
import re
import runpy
import zipfile
from pathlib import Path

import ezdxf
import fitz
import httpx
import ifcopenshell
import pytest
from ezdxf.math import Matrix44

from app.core import plan_source, plan_trace
from app.core.drawing_set import compile_set
from app.core.plan_source import build_model, read_plan, validate_draft
from main import app

ROOT = Path(__file__).resolve().parents[2]
G = runpy.run_path(str(ROOT / 'scripts/generate_casa_dwg_example.py'))
DWG = (ROOT / 'frontend/public/examples/casa-en-dwg/casa-en-dwg.dwg').read_bytes()
HEIGHTS = {'clear': 2.4, 'slab': .15, 'door_head': 2.1, 'sill': .9, 'window_head': 2.1}


def edited(change, **options):
    doc = ezdxf.read(io.StringIO(G['dxf'](**options).decode()))
    change(doc)
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode()


def draft(reading, **changes):
    levels = [{**{k: f[k] for k in ('name', 'walls', 'openings', 'stairs', 'stairs_known', 'labels')}, 'gaps': len(f['gaps'])} for f in reading['floors'] if f['use']]
    return {'schema': 'plan-draft/v1', 'project': 'Casa', 'source': {'kind': reading['kind'], 'file': 'casa.dwg', 'sha256': reading['sha256'], 'unit': reading['unit']},
            'scale_confirmed': True, 'confirmed': [], 'heights': dict(HEIGHTS), 'roof': {'kind': 'flat'}, 'levels': levels, **changes}


def outline(points, t=.2, **more):
    """One level whose walls follow a closed line through their axes."""
    return {'name': 'Piso 1', 'walls': [{'a': list(p), 'b': list(q), 't': t} for p, q in zip(points, [*points[1:], points[0]])], **more}


def traced(*levels, kind='croquis', **changes):
    return {'schema': 'plan-draft/v1', 'source': {'kind': kind}, 'scale_confirmed': True, 'heights': dict(HEIGHTS), 'roof': {'kind': 'flat'}, 'levels': list(levels), **changes}


def sheets(ifc):
    with zipfile.ZipFile(io.BytesIO(compile_set('casa.ifc', ifc, {}))) as z:
        return json.loads(z.read('manifest.json')), {n: z.read(n) for n in z.namelist()}


def assert_house(reading, turned=False):
    first, second = reading['floors']
    assert [first['name'], second['name']] == ['Primer piso', 'Segundo piso']
    if not turned:
        assert first['size_m'] == second['size_m'] == [9.6, 7.2]
    assert (len(first['walls']), len(second['walls'])) == (6, 8)
    assert sorted((o['kind'], round(o['width'], 2)) for o in first['openings']) == [('door', .7), ('door', .8), ('door', .95), ('window', .8), ('window', 1.2), ('window', 1.4), ('window', 1.6), ('window', 1.8), ('window', 2.4)]
    assert all(o['swing'] == 'single' for f in reading['floors'] for o in f['openings'] if o['kind'] == 'door')
    assert {l['name'] for l in first['labels']} == {'ESTAR COMEDOR', 'COCINA', 'BAÑO'} and {l['name'] for l in second['labels']} == {'DORMITORIO 1', 'DORMITORIO 2', 'ESTUDIO', 'BAÑO', 'PASILLO'}
    assert not first['gaps'] and not second['gaps'] and second['fit'] > .99
    stair, = first['stairs']
    assert stair['risers'] == 15 and stair['width'] == 1 and first['stairs_known'] and not second['stairs']


@pytest.fixture(scope='module')
def reading():
    return read_plan(DWG, {})


def test_the_committed_drawing_is_read_with_its_real_measures(reading):
    assert reading['kind'] == 'dwg' and reading['unit'] == 'cm' and reading['unit_evidence']['agrees'] and reading['notes'] == []
    assert reading['unit_evidence']['dimensions'][0] == {'shown': 960.0, 'measures_m': 9.6}
    assert_house(reading)
    # The front door hinges on its left jamb and opens inwards.
    door = next(o for o in reading['floors'][0]['openings'] if o['width'] == .95)
    assert door['p'] == [5.6, .1] and (door['hinge'], door['side']) == ('a', 1)


@pytest.mark.parametrize('blob,unit,agrees', [(lambda: G['dxf'](), 'cm', True), (lambda: G['dxf'](unit=.001, insunits=0), 'mm', True), (lambda: G['dxf'](unit=1., insunits=4), 'm', False)])
def test_the_unit_comes_from_what_is_drawn(blob, unit, agrees):
    r = read_plan(blob(), {})
    assert r['unit'] == unit and r['unit_evidence']['agrees'] is agrees
    assert_house(r)


def test_layers_without_names_exploded_blocks_and_a_turned_plan():
    def rename(doc):
        for i, name in enumerate(G['LAYERS']):
            doc.layers.get(name).rename(f'Capa{i}')

    def explode(doc):
        for item in list(doc.modelspace().query('INSERT')):
            item.explode()

    def turn(doc):
        for item in list(doc.modelspace()):
            if item.dxftype() == 'DIMENSION':
                doc.modelspace().delete_entity(item)
            else:
                item.transform(Matrix44.z_rotate(math.radians(27)))
    r = read_plan(edited(rename), {})
    assert next(l for l in r['layers'] if l['name'] == 'Capa0')['by'] == 'geometría'
    assert_house(r)
    assert_house(read_plan(edited(explode), {}))
    assert_house(read_plan(edited(turn), {}), turned=True)


def test_a_plan_kept_as_one_block_reads_the_same():
    def wrap(doc):
        block = doc.blocks.new('PLANTAS')
        for item in list(doc.modelspace()):
            if item.dxftype() == 'DIMENSION':
                doc.modelspace().delete_entity(item)
            else:
                doc.modelspace().move_to_layout(item, block)
        doc.modelspace().add_blockref('PLANTAS', (500, -300))
    assert_house(read_plan(edited(wrap), {}))


def test_doors_drawn_against_the_face_and_two_doors_in_one_gap():
    # Two parallel faces with one 1.80 m gap; both leaves start on the upper face, .02 m away.
    faces = [r for a, b in ((0, 2), (3.8, 6)) for r in ([a, 0, b, 0], [a, .1, b, .1])] + [[a, 3, b, 3.] for a, b in ((0, 6),)] + [[0, 3.1, 6, 3.1]]

    def door(hinge, way):
        arc = {'c': [hinge, .12], 'r': .8, 'sweep': 90., 'mid': [hinge + way * .566, .686]}
        return {'kind': 'door', 'arcs': [arc], 'shape': plan_trace.LineString([(hinge, .12), (hinge, .92), (hinge + way * .8, .12)])}
    walls, openings, gaps = plan_trace.trace(faces, [door(2.8, -1), door(3., 1)])
    assert gaps == [] and [(round(o['p'][0], 3), o['width'], o['swing']) for o in openings] == [(2.4, .8, 'single'), (3.4, .8, 'single')]
    assert [o['hinge'] for o in openings] == ['b', 'a']
    # Here the second jamb is only a stub of the cross wall: the wall goes on to it.
    faces = [[0, 0, 2, 0], [0, .1, 2, .1], [2.8, -2, 2.8, 2], [2.9, -2, 2.9, 2]]
    walls, openings, _ = plan_trace.trace(faces, [door(2., 1)])
    assert [(round(o['p'][0], 3), o['width'], o['hinge']) for o in openings] == [(2.4, .8, 'a')]


def test_what_is_not_recognised_is_asked_and_sections_are_left_out():
    def change(doc):
        door = next(e for e in doc.modelspace().query('INSERT[name=="PUERTA"]') if abs(e.dxf.xscale - .95) < 1e-6)
        doc.modelspace().delete_entity(door)
        next(e for e in doc.modelspace().query('TEXT') if e.dxf.text == 'PLANTA SEGUNDO PISO').dxf.text = 'CORTE A-A'
    r = read_plan(edited(change), {})
    gap, = r['floors'][0]['gaps']
    assert math.dist(gap['a'], gap['b']) == pytest.approx(.95) and [f['use'] for f in r['floors']] == [True, False]


def test_layers_and_unit_can_be_corrected():
    r = read_plan(G['dxf'](), {'layers': {'A-VENTANAS': 'ignorar'}, 'unit': 'cm'})
    assert not any(o['kind'] == 'window' for f in r['floors'] for o in f['openings']) and len(r['floors'][0]['gaps']) == 6
    assert read_plan(G['dxf'](), {'layers': {'A-MUROS': 'ignorar'}})['notes'][-1]['code'] == 'sin_muros'
    with pytest.raises(ValueError, match='capas'):
        read_plan(DWG, {'layers': {'A-MUROS': 'x'}})
    for blob in (b'nada', b'AC1032' + b'\0' * 400):
        with pytest.raises(ValueError, match='DWG'):
            read_plan(blob, {})


def test_model_and_sheets_keep_the_plan_and_print_every_assumption(reading):
    ifc, report = build_model(draft(reading, confirmed=['heights'], north_deg=90))
    assert build_model(draft(reading, confirmed=['heights'], north_deg=90))[0] == ifc
    model = ifcopenshell.file.from_string(ifc.decode())
    assert (len(model.by_type('IfcDoor')), len(model.by_type('IfcWindow')), len(model.by_type('IfcSpace'))) == (7, 11, 8)
    assert [s.Elevation for s in model.by_type('IfcBuildingStorey')] == [0, 2.55, 5.1] and report['warnings'] == []
    manifest, files = sheets(ifc)
    assert manifest['areas']['gross_m2'] == 138.24 and not manifest['omitted_elements']
    assert {r['name']: r['m2'] for r in manifest['areas']['floors'][0]['rooms']} == {'ESTAR COMEDOR': 44.54, 'COCINA': 8.54, 'BAÑO': 8.54}
    assert not any(f['voids_m2'] for f in manifest['areas']['floors'])  # the stair well counts as floor
    statements = manifest['origin']['statements']
    assert manifest['origin']['source'] == 'dwg' and [s['confirmed'] for s in statements] == [True, False, False, False, False]
    with fitz.open(stream=files['juego-completo.pdf'], filetype='pdf') as pdf:
        text = [' '.join(p.get_text().split()) for p in pdf]
    titles = [s['title'] for s in manifest['sheets']]
    section, table = text[titles.index('Cortes')], text[titles.index('Superficies y carga de ocupación')]
    for s in statements:
        assert s['text'] in section
    assert 'SUPUESTO, SIN CONFIRMAR: Antepecho' in section and 'no figura en el plano de origen: Altura' in section and 'SUPUESTO' not in table
    dxf = ezdxf.read(io.StringIO(files[manifest['sheets'][titles.index('Cortes')]['dxf']].decode()))
    assert any(t.dxf.text.startswith('SUPUESTO') for t in dxf.layout('LAMINA').query('TEXT[layer=="A-SUPUESTO"]'))
    assert 'Elevación oriente' in ' '.join(text) and '2,40' in section


def test_distances_to_the_lot_say_which_heights_nobody_confirmed(reading):
    site = {'lot': [[-60, -60], [60, -60], [60, 60], [-60, 60]], 'edges': [{'kind': 'calle', 'width_m': 12}] + [{'kind': 'vecino'}] * 3, 'ground': 0, 'region': 'Metropolitana', 'single_family': True}
    with zipfile.ZipFile(io.BytesIO(compile_set('casa.ifc', build_model(draft(reading))[0], {'site': site}))) as z:
        manifest = json.loads(z.read('manifest.json'))
        kinds = [s['kind'] for s in manifest['sheets']]
        with fitz.open(stream=z.read('juego-completo.pdf'), filetype='pdf') as pdf:
            text = [' '.join(p.get_text().split()) for p in pdf]
    lot = [t for t, kind in zip(text, kinds) if kind in ('site', 'rasantes')]
    assert {'site', 'rasantes'} <= set(kinds) and all('SUPUESTO, SIN CONFIRMAR' in t and 'Cubierta plana' in t for t in lot)


def test_the_scale_must_be_confirmed_and_the_server_lists_the_assumptions(reading):
    with pytest.raises(ValueError, match='Confirma la escala'):
        build_model(draft(reading, scale_confirmed=False))
    rows = plan_source.basis(validate_draft(draft(reading)))
    assert [r['topic'] for r in rows] == ['heights', 'openings', 'roof', 'stairs', 'alignment'] and not any(r['confirmed'] for r in rows)
    with pytest.raises(ValueError, match='formato'):
        validate_draft(draft(reading, basis=[]))
    low = draft(reading)
    low['heights']['clear'] = 3.6
    assert '25,0 cm' in build_model(low)[1]['warnings'][0]


@pytest.mark.parametrize('change,message', [
    (lambda d: d['levels'][0]['openings'][0].update(width=11.), 'se sale de su muro'),
    (lambda d: d['levels'][0]['openings'].append(dict(d['levels'][0]['openings'][0])), 'superpuestos'),
    (lambda d: d['levels'][0]['openings'][0].update(head=2.6), 'dintel'),
    (lambda d: d['levels'][0]['walls'][0].update(t=3), 'espesor'),
    (lambda d: d['levels'][0]['walls'][0].update(a=[float('nan'), 0]), 'fuera de rango'),
    (lambda d: d['levels'][1].update(name='primer PISO'), 'nombre distinto'),
    (lambda d: d['heights'].update(clear='2'), 'altura libre'),
    (lambda d: d['levels'][0].update(walls=[]), 'tres muros')])
def test_drafts_that_cannot_be_built_say_why(reading, change, message):
    d = copy.deepcopy(draft(reading))
    change(d)
    with pytest.raises(ValueError, match=message):
        validate_draft(d)


def test_traced_shapes_with_slanted_walls_patio_and_gable():
    slanted = [(0, 0), (8, 0), (8, 4), (4, 7), (0, 7)]
    ifc, _ = build_model(traced(outline(slanted, labels=[{'name': 'Taller', 'at': [3, 3]}])))
    manifest, _ = sheets(ifc)
    expected = plan_trace.Polygon(slanted).buffer(.1, join_style='mitre').area
    assert manifest['areas']['gross_m2'] == pytest.approx(expected, abs=.02)
    assert any('croquis' in s['text'] and not s['confirmed'] for s in manifest['origin']['statements'])

    inner = outline([(3, 3), (6, 3), (6, 6), (3, 6)])['walls']
    level = outline([(0, 0), (9, 0), (9, 9), (0, 9)], labels=[{'name': 'Patio', 'at': [4.5, 4.5]}, {'name': 'Sala', 'at': [1, 1]}])
    level['walls'] += inner
    manifest, _ = sheets(build_model(traced(level))[0])
    assert manifest['areas']['gross_m2'] == pytest.approx(9.2 ** 2 - 2.8 ** 2, abs=.02)

    ifc, report = build_model(traced(outline([(0, 0), (9, 0), (9, 6), (0, 6)]), roof={'kind': 'gable', 'slope': 50, 'eave': .5}))
    manifest, files = sheets(ifc)
    with fitz.open(stream=files['juego-completo.pdf'], filetype='pdf') as pdf:
        assert '50 %' in pdf[1].get_text() and '10,20' in pdf[1].get_text()
        # Slab .15 + storey 2.55 + ridge: the same total in the section along it and across it.
        tall = [t for t in re.findall(r'\d,\d\d', pdf[2].get_text()) if float(t.replace(',', '.')) > 3]
        assert len(tall) == 2 and len(set(tall)) == 1
    ell = outline([(0, 0), (9, 0), (9, 4), (5, 4), (5, 8), (0, 8)])
    assert any('se reemplazó por una plana' in w for w in build_model(traced(ell, roof={'kind': 'gable'}))[1]['warnings'])


def test_a_stair_with_two_flights_reaches_the_next_floor():
    stairs = [{'a': [1, 1], 'b': [1, 3.16], 'width': 1, 'risers': 9}, {'a': [2.1, 3.16], 'b': [2.1, 1.0], 'width': 1, 'risers': 9}]
    square = [(0, 0), (6, 0), (6, 6), (0, 6)]
    ifc, _ = build_model(traced(outline(square, stairs=stairs), {**outline(square), 'name': 'Piso 2'}))
    import ifcopenshell.geom as geom
    model, settings, tops = ifcopenshell.file.from_string(ifc.decode()), geom.settings(), {}
    settings.set('use-world-coords', True)
    for s in model.by_type('IfcStair'):
        shape = geom.create_shape(settings, s)  # must outlive its geometry
        z = shape.geometry.verts[2::3]
        tops[s.Name] = (min(z), max(z))
    rise = 2.55 / 18
    assert tops['Escalera tramo 1'] == pytest.approx((0, 8 * rise)) and tops['Descanso'][1] == pytest.approx(9 * rise) and tops['Escalera tramo 2'][1] == pytest.approx(17 * rise)
    assert sheets(ifc)[0]['areas']['gross_m2'] == pytest.approx(2 * 6.2 ** 2, abs=.02)


def test_an_ordinary_ifc_has_no_plan_statements():
    house = (ROOT / 'frontend/public/examples/casa-dos-pisos/casa-dos-pisos.ifc').read_bytes()
    manifest, files = sheets(house)
    assert manifest['origin'] is None
    with fitz.open(stream=files['juego-completo.pdf'], filetype='pdf') as pdf:
        assert not any('SUPUESTO' in p.get_text() for p in pdf)


@pytest.mark.asyncio
async def test_api_reads_builds_and_explains(reading):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        r = await client.post('/api/v1/plan-source/read', files={'file': ('C:/x/casa.dwg', DWG)}, data={'options': '{"unit":"cm"}'})
        assert r.status_code == 200 and r.json()['floors'] == reading['floors'] and r.headers['cache-control'] == 'no-store'
        r = await client.post('/api/v1/plan-source/model', files={'draft': ('plano.json', json.dumps(draft(reading)))})
        assert r.status_code == 200 and r.json()['ifc'].startswith('ISO-10303-21;') and len(r.json()['basis']) == 5
        for path, files, data in (('read', {'file': ('a.dwg', b'x')}, {}), ('read', {'file': ('a.dwg', DWG)}, {'options': '['}), ('model', {'draft': ('p.json', b'{')}, {}), ('model', {'draft': ('p.json', b'[' * 90000)}, {})):
            r = await client.post('/api/v1/plan-source/' + path, files=files, data=data)
            assert r.status_code == 422 and isinstance(r.json()['detail'], str)


def test_example_matches_its_generator():
    assert G['dwg']() == DWG
