"""A permit file end to end on the fictional house: norms, review, corrections, acta and answer."""
import base64
import io
import json
import runpy
import zipfile
from pathlib import Path

import docx
import pytest
from fastapi.testclient import TestClient

from app.core import permit_acta, permit_norms
from app.core.permit_review import move
from main import app

EXAMPLE = Path(__file__).resolve().parents[2] / 'frontend/public/examples/expediente'
HOUSE = (EXAMPLE / 'casa-con-observaciones.ifc').read_bytes()
SITE = {'lot': [[-2.6, -4.5], [16.4, -4.5], [16.4, 14.5], [-2.6, 14.5]], 'edges': [{'kind': 'calle', 'width_m': 12, 'setback_m': 3}, {'kind': 'vecino'}, {'kind': 'vecino'}, {'kind': 'vecino'}],
        'ground': -.15, 'region': 'Metropolitana', 'single_family': True, 'limits': {'far': .6, 'height_m': 9, 'occupancy_pct': 40}}
client = TestClient(app)


def post(path, **kw):
    answer = client.post('/api/v1/permit-file/' + path, **kw)
    assert answer.status_code == 200, answer.text
    return answer


def build(blob, options):
    z = zipfile.ZipFile(io.BytesIO(post('build', files={'file': ('casa.ifc', blob)}, data={'options': json.dumps(options)}).content))
    return z, json.loads(z.read('manifest.json')), json.loads(z.read('revision.json'))


def status(review):
    return {c['id']: c['status'] for c in review['checks']}


@pytest.fixture(scope='module')
def first():
    return build(HOUSE, {'site': SITE})


@pytest.fixture(scope='module')
def acta():
    return post('acta', files={'file': ('acta.pdf', (EXAMPLE / 'acta-ficticia.pdf').read_bytes())}).json()


@pytest.fixture(scope='module')
def plan(first, acta):
    return post('plan', json={'observations': acta['observations'], 'manifest': first[1], 'review': first[2]}).json()['items']


def test_example_matches_its_generator():
    made = runpy.run_path(str(EXAMPLE.parents[3] / 'scripts/generate_expediente_example.py'))
    assert made['house']() == HOUSE
    acta = (EXAMPLE / 'acta-ficticia.pdf').read_bytes()
    assert made['words'](acta) == made['words'](made['page'](made['ACTA'])) and 'FICTICIO' in made['words'](acta)[0]


def test_communes_cover_every_region():
    assert len(permit_norms.PLACES) == 346 and set(permit_norms.COMUNAS) == set(permit_norms.REGIONS)
    assert permit_norms.place(address='Los Alerces 123, Puerto Montt') == ('Puerto Montt', 'Los Lagos')
    assert permit_norms.place(address='Santiago 123') == (None, None)  # a street is not a commune
    assert permit_norms.place('nuñoa') == permit_norms.place('Nunoa') == ('Ñuñoa', 'Metropolitana')


def test_certificate_gives_figures_with_their_line():
    out = post('norms', files={'file': ('cip.pdf', (EXAMPLE / 'certificado-ficticio.pdf').read_bytes())}).json()
    rows = {r['key']: r for r in out['certificate']['rows']}
    assert {k: r['value'] for k, r in rows.items()} == {'area_m2': 361, 'height_m': 9, 'far': .6, 'occupancy_pct': 40, 'front': 3, 'angle': 70, 'street': 12}
    assert all(r['literal'] for r in rows.values()) and out['comuna'] is None


def test_review_finds_the_faults_of_the_house(first):
    package, manifest, review = first
    found = status(review)
    room = next(i for i in found if i.endswith(':name'))
    assert [c['title'] for c in review['checks'] if c['status'] == 'corregir'] == ['Distanciamiento en el deslinde poniente (lado 4-1)', 'Rasante en el deslinde poniente (lado 4-1)', 'Ventana de Dormitorio 2']
    assert found[room] == 'falta' and found['data:owner'] == 'falta' and found['whole:far'] == 'sin_diferencias'
    assert all(c['article'] and c['detail'] for c in review['checks'])
    assert not review['professional_approval']
    names = package.namelist()
    assert len([n for n in names if n.startswith('documentos/')]) == 4 and 'juego-completo.pdf' in names
    listing = docx.Document(io.BytesIO(package.read('documentos/listado-de-documentos-y-planos.docx')))
    assert [c.text for c in listing.tables[1].columns[0].cells][1:] == [s['code'] for s in manifest['sheets']]


def test_proposed_corrections_pass_the_next_review(first):
    checks = {c['title']: c for c in first[2]['checks']}
    shift = checks['Distanciamiento en el deslinde poniente (lado 4-1)']['proposals'][0]['ops'][-1]
    assert shift == {'op': 'shift', 'dx': 1.4, 'dy': 0}  # 4 m above 7 m of height governs, not the 3 m of the window
    window = checks['Ventana de Dormitorio 2']['proposals'][0]['ops'][0]
    name = next(c for c in first[2]['checks'] if c['id'].endswith(':name'))['proposals'][0]['ops'][0]
    fixed = post('correct', files={'file': ('casa.ifc', HOUSE)}, data={'edits': json.dumps([window, {**name, 'name': 'Pasillo'}])}).json()
    assert len(fixed['applied']) == 2
    moved = {**SITE, 'lot': [[x - shift['dx'], y] for x, y in SITE['lot']]}
    _, _, review = build(fixed['ifc'].encode(), {'site': moved, 'owner': 'Persona Ficticia'})
    assert not [c['title'] for c in review['checks'] if c['status'] == 'corregir']


def test_acta_is_read_whole(acta):
    assert (acta['number'], acta['record'], acta['date']) == ('45/2026', '312/2026', '2026-12-15')
    assert [o['number'] for o in acta['observations']] == [str(n) for n in range(1, 11)]
    assert acta['observations'][5]['text'].endswith('4.1.1.') and acta['observations'][-1]['text'].endswith('predio.')


def test_each_observation_gets_its_answer(plan):
    assert [(i['topic'], i['state']) for i in plan] == [
        ('antejardin', 'corregible'), ('ventana', 'corregible'), ('distancia', 'corregible'), ('accesos', 'corregible'), ('destino', 'corregible'), ('altura_recinto', 'aclarar'),
        ('propietario', 'corregible'), ('patente', 'antecedente'), ('agua', 'antecedente'), (None, 'sin_entender')]
    front, west = plan[0]['proposals'][0], plan[2]['proposals'][0]
    assert front == west and front['ops'] == [{'op': 'side', 'index': 0, 'setback_m': 5}, {'op': 'shift', 'dx': 1.4, 'dy': .5}]  # one move answers both
    assert '2,50 m' in plan[5]['draft']


def test_only_a_passed_check_says_corrected(first, acta, plan):
    _, manifest, review = first
    before = {'review': review, 'sheets': review['sheets']}
    item = lambda i, action, **kw: {**{k: plan[i].get(k) for k in ('id', 'number', 'text', 'checks', 'needed')}, 'action': action, **kw}
    items = [item(0, 'corregir'), item(2, 'corregir'), item(5, 'aclarar', reply=plan[5]['draft']), item(7, 'adjuntar', reply='Se adjunta la patente.'), item(9, 'pendiente')]
    send = lambda after: post('response', json={'acta': acta, 'items': items, 'before': before, 'after': after, 'details': {'project': 'Casa'}}).json()
    assert [r['state'] for r in send(before)['rows']] == ['pendiente', 'pendiente', 'aclarada', 'antecedente', 'pendiente']
    lot = [[x - 1.4, y - .5] for x, y in SITE['lot']]
    edges = [{**SITE['edges'][0], 'setback_m': 5}, *SITE['edges'][1:]]
    later = build(HOUSE, {'site': {**SITE, 'lot': lot, 'edges': edges}})[2]
    out = send({'review': later, 'sheets': later['sheets']})
    assert [r['state'] for r in out['rows']] == ['corregida', 'corregida', 'aclarada', 'antecedente', 'pendiente']
    assert {'A-01', 'A-02'} <= {s['code'] for s in out['changed']} and 'A-07' not in {s['code'] for s in out['changed']}
    # Moving by the sides alone is not enough: the municipality asked for 5 m.
    short = build(HOUSE, {'site': {**SITE, 'lot': [[x - 1.4, y] for x, y in SITE['lot']]}})[2]
    assert [r['state'] for r in send({'review': short, 'sheets': short['sheets']})['rows']][:2] == ['pendiente', 'corregida']
    letter = '\n'.join(p.text for p in docx.Document(io.BytesIO(base64.b64decode(out['docx']))).paragraphs)
    assert 'queda 1 observación sin responder' in letter and out['deadline'] == '2027-02-13' and '13 de febrero de 2027' in letter


@pytest.mark.parametrize('text, expected', [
    ('1.- Falta cota\nen planta.\n2.- Falta corte según art.\n2.6.3. de la OGUC.\n3.- Otra observación más.', 3),
    ('Observación N° 1: Acotar la planta.\nObservación N° 2: Corregir la rasante.', 2),
    ('1\nAcotar la planta del primer piso.\n2\nCorregir la rasante norte.', 2),
    ('I. PLANOS\n1) Acotar la planta del primer piso.\n2) Corregir la rasante norte.\nII. ANTECEDENTES\n1) Adjuntar la patente.', 3),
    ('- Acotar la planta del primer piso.\n- Corregir la rasante norte.', 2),
    ('1. Medida de\n3.50 m en el acceso.\n2. Corregir la rasante norte.', 2)])
def test_numbering_styles(text, expected):
    assert len(permit_acta.read_acta(text=text)['observations']) == expected


@pytest.mark.parametrize('text, unit, value', [
    ('El proyecto tiene 3,00 m y se exigen 5,00 m', None, 5), ('distancia de 2 m, inferior a 3 metros', None, 3), ('mide 2,5 m', None, None),
    ('según art. 2.6.3 debe corregirse', None, None), ('constructibilidad máxima de 0,6', ('', ), .6), ('la rasante debe ser de 60°', ('°',), 60)])
def test_the_figure_asked_is_not_the_one_measured(text, unit, value):
    assert permit_acta.measure(text, unit) == value


def test_a_building_too_wide_has_no_move():
    side = lambda slack: {'kind': 'vecino', 'rows': [{'what': 'distance', 'difference': slack}], 'nearest': None}
    site = {'declared': {'lot': [[0, 0], [9, 0], [9, 9], [0, 9]], 'angle_deg': 70}, 'sides': [side(2), side(-1), side(2), side(.5)]}
    assert move(site) is None
    site['sides'][3] = side(1.5)
    assert move(site) == (-1, 0)


@pytest.mark.parametrize('edits', [[], [{'op': 'delete_all'}], [{'op': 'remove_window', 'window': 'x'}], [{'op': 'rename_room', 'room': 'a' * 22, 'name': '\n'}], ['x']])
def test_bad_edits_are_refused(edits):
    answer = client.post('/api/v1/permit-file/correct', files={'file': ('a.ifc', HOUSE)}, data={'edits': json.dumps(edits)})
    assert answer.status_code == 422 and len(answer.json()['detail']) < 120


def test_broken_requests_stay_readable():
    for path, kw in (('plan', {'json': {'observations': [{}]}}), ('response', {'json': {}}), ('acta', {'data': {'text': 'hola'}}), ('acta', {'files': {'file': ('a.pdf', b'x')}}), ('build', {'files': {'file': ('a.ifc', b'x')}, 'data': {'options': '{'}})):
        answer = client.post('/api/v1/permit-file/' + path, **kw)
        assert answer.status_code == 422 and isinstance(answer.json()['detail'], str), (path, answer.text)


@pytest.mark.parametrize('text', ['Baños sin ventilación.', 'El muro de adosamiento debe cumplir F-60 conforme art. 2.6.2.', "Corte A-A' no indica nivel de terreno natural.",
                                  'Cuadro de superficies no coincide con planta de segundo piso.', 'Falta plano de cubiertas indicando pendientes.', 'Elevación norte no muestra la materialidad.'])
def test_what_the_review_does_not_measure_is_never_answered_by_it(first, text):
    _, manifest, review = first
    row = permit_acta.plan([{'id': 'o1', 'number': '1', 'text': text}], manifest, review)[0]
    assert (row['state'], row['checks'], row['draft']) == ('sin_medir', [], '')


def test_listing_names_the_sheets_of_every_set():
    sheet = {'code': 'EL-01', 'title': 'Electricidad, Primer piso, propuesta', 'drawings': ['Electricidad, Primer piso, propuesta']}
    send = lambda others: client.post('/api/v1/permit-file/build', files={'file': ('casa.ifc', HOUSE)}, data={'others': json.dumps(others)})
    package = zipfile.ZipFile(io.BytesIO(send([sheet]).content))
    table = docx.Document(io.BytesIO(package.read('documentos/listado-de-documentos-y-planos.docx'))).tables[1]
    codes = [s['code'] for s in json.loads(package.read('manifest.json'))['sheets']]
    assert [c.text for c in table.columns[0].cells][1:] == [*codes, 'EL-01'] and table.rows[-1].cells[1].text == sheet['title']
    for bad in ({}, [1], [{**sheet, 'code': 'x' * 21}], [{**sheet, 'drawings': [None]}], [sheet] * 201):
        assert send(bad).status_code == 422
