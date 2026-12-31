"""From a 2D plan or a traced sketch to a building model, with its assumptions.

A plan does not say how high anything is. Whatever the file does not contain is
taken from the draft and written on the sheets: as given by the architect when
they confirmed it, as an assumption when they did not. The server decides which
is which from the draft itself, so that no client can drop the warning.
"""
import json
import math

from app.core.cad_revision import sha
from app.core.ifc_runtime import IFCWorkerError, run_json_worker

SCHEMA = 'plan-draft/v1'
MAX_FILE = 16 * 1024 * 1024
MAX_DRAFT = 2 * 1024 * 1024
UNITS = ('mm', 'cm', 'm', 'in', 'ft')
ROLES = ('muros', 'puertas', 'ventanas', 'escaleras', 'textos', 'fondo', 'ignorar')
SOURCES = {'dwg': 'plano DWG', 'dxf': 'plano DXF', 'croquis': 'croquis calcado'}
TOPICS = ('heights', 'openings', 'roof', 'stairs', 'alignment', 'thickness')
HEIGHTS = {'clear': (2.0, 8), 'slab': (.05, 1.5), 'door_head': (1.8, 6), 'sill': (0, 3), 'window_head': (.4, 7)}
MAX_LEVELS, MAX_WALLS, MAX_OPENINGS = 8, 600, 600


def read_plan(blob, raw_options):
    """Proposed floors of a DWG or DXF; nothing is decided here."""
    if not isinstance(raw_options, dict) or set(raw_options) - {'unit', 'layers'}:
        raise ValueError('Opciones de lectura no válidas.')
    unit, layers = raw_options.get('unit'), raw_options.get('layers', {})
    if unit is not None and unit not in UNITS:
        raise ValueError('Unidad no disponible.')
    if not isinstance(layers, dict) or len(layers) > 500 or not all(isinstance(k, str) and len(k) <= 255 and v in ROLES for k, v in layers.items()):
        raise ValueError('Asignación de capas no válida.')
    if not blob or len(blob) > MAX_FILE:
        raise ValueError('El plano está vacío o supera 16 MB.')
    header = json.dumps({'unit': unit, 'layers': layers}).encode() + b'\n'
    if len(header) > 65536:
        raise ValueError('Asignación de capas no válida.')
    try:
        result = run_json_worker('plan_source', header + blob)
    except IFCWorkerError as exc:
        raise ValueError('El plano tarda demasiado o supera la memoria disponible. Deja sólo las plantas de arquitectura.') from exc
    if 'error' in result:
        raise ValueError(result['error'])
    return {'schema': 'plan-reading/v1', 'kind': 'dwg' if blob[:2] == b'AC' else 'dxf', 'sha256': sha(blob), **result}


def _number(value, low, high, message):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(message)
    return float(value)


def _point(value):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError('El borrador tiene un punto no válido.')
    return [_number(v, -2000, 2000, 'El borrador tiene un punto fuera de rango.') for v in value]


def _text(value, limit):
    if value is None:
        return ''
    if not isinstance(value, str) or len(value) > limit * 4:
        raise ValueError('El borrador tiene un texto no válido.')
    return ' '.join(''.join(c for c in value if c.isprintable()).split())[:limit]


def _keys(value, allowed, required=()):
    if not isinstance(value, dict) or set(value) - set(allowed) or set(required) - set(value):
        raise ValueError('El borrador del plano no tiene el formato esperado.')
    return value


def validate_draft(raw):
    d = _keys(raw, ('schema', 'project', 'source', 'scale_confirmed', 'confirmed', 'heights', 'roof', 'north_deg', 'levels'), ('schema', 'source', 'heights', 'roof', 'levels'))
    if d['schema'] != SCHEMA:
        raise ValueError('Versión de borrador no compatible.')
    if d.get('scale_confirmed') is not True:
        raise ValueError('Confirma la escala antes de generar: compara una medida del plano con la que conoces.')
    source = _keys(d['source'], ('kind', 'file', 'sha256', 'unit'), ('kind',))
    if source['kind'] not in SOURCES or source.get('unit') not in (None, *UNITS):
        raise ValueError('El borrador del plano no tiene el formato esperado.')
    confirmed = d.get('confirmed', [])
    if not isinstance(confirmed, list) or any(c not in TOPICS for c in confirmed):
        raise ValueError('El borrador del plano no tiene el formato esperado.')
    heights = _keys(d['heights'], HEIGHTS, HEIGHTS)
    names = {'clear': 'La altura libre', 'slab': 'El espesor de losa', 'door_head': 'El dintel de puertas', 'sill': 'El antepecho', 'window_head': 'El dintel de ventanas'}
    heights = {k: _number(heights[k], *limits, f'{names[k]} debe estar entre {metres(limits[0])} y {metres(limits[1])} m.') for k, limits in HEIGHTS.items()}
    if heights['window_head'] - heights['sill'] < .2:
        raise ValueError('El dintel de las ventanas debe quedar sobre el antepecho.')
    if max(heights['window_head'], heights['door_head']) > heights['clear']:
        raise ValueError('Los dinteles no pueden superar la altura libre del piso.')
    roof = _keys(d['roof'], ('kind', 'slope', 'eave', 'axis'), ('kind',))
    if roof['kind'] not in ('flat', 'gable') or roof.get('axis', 'long') not in ('long', 'short'):
        raise ValueError('Tipo de cubierta no disponible.')
    roof = {'kind': roof['kind'], 'axis': roof.get('axis', 'long'), 'slope': _number(roof.get('slope', 40), 3, 200, 'La pendiente de la cubierta debe estar entre 3 y 200 %.'),
            'eave': _number(roof.get('eave', .4), 0, 2, 'El alero debe medir entre 0 y 2 m.')}
    north = d.get('north_deg')
    north = None if north is None else _number(north, -360, 360, 'El norte debe ser un ángulo en grados.')
    if not isinstance(d['levels'], list) or not 1 <= len(d['levels']) <= MAX_LEVELS:
        raise ValueError(f'El plano debe tener entre 1 y {MAX_LEVELS} pisos.')
    levels = []
    for n, level in enumerate(d['levels']):
        _keys(level, ('name', 'walls', 'openings', 'stairs', 'stairs_known', 'labels', 'gaps'), ('walls',))
        name = _text(level.get('name'), 40) or f'Piso {n + 1}'
        for key, limit in (('walls', MAX_WALLS), ('openings', MAX_OPENINGS), ('stairs', 12), ('labels', 400)):
            if not isinstance(level.get(key, []), list) or len(level.get(key, [])) > limit:
                raise ValueError(f'{name} tiene demasiados elementos.')
        walls = []
        for w in level['walls']:
            _keys(w, ('a', 'b', 't'), ('a', 'b', 't'))
            row = {'a': _point(w['a']), 'b': _point(w['b']), 't': _number(w['t'], .03, 1.5, f'En {name} hay un muro con espesor fuera de rango (3 cm a 1,5 m).')}
            if math.dist(row['a'], row['b']) < .05:
                raise ValueError(f'En {name} hay un muro de menos de 5 cm de largo.')
            walls.append(row)
        if len(walls) < 3:
            raise ValueError(f'{name} necesita al menos tres muros.')
        openings = []
        for o in level.get('openings', []):
            _keys(o, ('kind', 'p', 'width', 'wall', 'swing', 'hinge', 'side', 'sill', 'head'), ('kind', 'p', 'width', 'wall'))
            if o['kind'] not in ('door', 'window', 'void') or type(o['wall']) is not int or not 0 <= o['wall'] < len(walls) or o.get('swing') not in (None, 'single', 'double') or \
                    o.get('hinge', 'a') not in ('a', 'b') or o.get('side', 1) not in (1, -1):
                raise ValueError(f'En {name} hay un vano no válido.')
            wall = walls[o['wall']]
            row = {'kind': o['kind'], 'wall': o['wall'], 'width': _number(o['width'], .2, 12, f'En {name} hay un vano con ancho fuera de rango.'), 'swing': o.get('swing'), 'hinge': o.get('hinge', 'a'), 'side': o.get('side', 1)}
            size = math.dist(wall['a'], wall['b'])
            p, u = _point(o['p']), [(wall['b'][i] - wall['a'][i]) / size for i in (0, 1)]
            row['at'] = sum((p[i] - wall['a'][i]) * u[i] for i in (0, 1))
            if row['at'] - row['width'] / 2 < -.06 or row['at'] + row['width'] / 2 > size + .06 or abs((p[0] - wall['a'][0]) * u[1] - (p[1] - wall['a'][1]) * u[0]) > wall['t'] / 2 + .1:
                raise ValueError(f'En {name} hay un vano que se sale de su muro.')
            low, high = (heights['sill'], heights['window_head']) if row['kind'] == 'window' else (0., heights['door_head'])
            row['sill'] = low if o.get('sill') is None else _number(o['sill'], 0, 6, f'En {name} hay un antepecho fuera de rango.')
            row['head'] = high if o.get('head') is None else _number(o['head'], .3, 8, f'En {name} hay un dintel fuera de rango.')
            row['own_height'] = o.get('sill') is not None or o.get('head') is not None
            if row['head'] - row['sill'] < .2 or row['head'] > heights['clear'] + 1e-6:
                raise ValueError(f'En {name} hay un vano cuyo dintel queda bajo el antepecho o sobre el cielo.')
            openings.append(row)
        for i, a in enumerate(openings):
            if any(a['wall'] == b['wall'] and abs(a['at'] - b['at']) < (a['width'] + b['width']) / 2 - .02 for b in openings[i + 1:]):
                raise ValueError(f'En {name} hay dos vanos superpuestos en el mismo muro.')
        stairs = []
        for s in level.get('stairs', []):
            _keys(s, ('a', 'b', 'width', 'risers'), ('a', 'b', 'width', 'risers'))
            if type(s['risers']) is not int or not 2 <= s['risers'] <= 40:
                raise ValueError(f'En {name} hay una escalera con una cantidad de peldaños no válida.')
            row = {'a': _point(s['a']), 'b': _point(s['b']), 'width': _number(s['width'], .4, 6, f'En {name} hay una escalera con ancho fuera de rango.'), 'risers': s['risers']}
            if math.dist(row['a'], row['b']) < .2:
                raise ValueError(f'En {name} hay un tramo de escalera demasiado corto.')
            stairs.append(row)
        labels = [{'name': _text(_keys(l, ('name', 'at'), ('name', 'at'))['name'], 60), 'at': _point(l['at'])} for l in level.get('labels', [])]
        gaps = level.get('gaps', 0)
        if type(gaps) is not int or not 0 <= gaps <= 1000:
            raise ValueError('El borrador del plano no tiene el formato esperado.')
        levels.append({'name': name, 'walls': walls, 'openings': openings, 'stairs': stairs if n < len(d['levels']) - 1 else [], 'stairs_known': level.get('stairs_known') is True, 'labels': [l for l in labels if l['name']], 'gaps': gaps})
    if len({l['name'].casefold() for l in levels}) < len(levels):
        raise ValueError('Cada piso necesita un nombre distinto.')
    return {'project': _text(d.get('project'), 80) or 'Proyecto', 'source': {'kind': source['kind'], 'file': _text(source.get('file'), 120), 'sha256': _text(source.get('sha256'), 64), 'unit': source.get('unit')},
            'confirmed': sorted(set(confirmed)), 'heights': heights, 'roof': roof, 'north_deg': north, 'levels': levels}


def metres(value):
    return f'{value:.2f}'.replace('.', ',')


def basis(draft):
    """What the plan did not say, in words, and where it shows."""
    h, roof, levels = draft['heights'], draft['roof'], draft['levels']
    kinds = {o['kind'] for l in levels for o in l['openings']}
    out = []

    def add(topic, text, views):
        out.append({'topic': topic, 'text': text, 'views': views, 'confirmed': topic in draft['confirmed']})
    add('heights', f"Altura de piso a cielo {metres(h['clear'])} m; losas y radier de {metres(h['slab'])} m.", ['plan', 'section', 'elevation'] if len(levels) > 1 else ['section', 'elevation'])
    if kinds:
        parts = ([f"antepecho de ventanas a {metres(h['sill'])} m y dintel a {metres(h['window_head'])} m"] if 'window' in kinds else []) + ([f"dintel de puertas y pasos a {metres(h['door_head'])} m"] if kinds & {'door', 'void'} else [])
        own = sum(o['own_height'] for l in levels for o in l['openings'])
        text = '; '.join(parts) + (f'; {own} con altura propia' if own else '') + '.'
        add('openings', text[0].upper() + text[1:], ['section', 'elevation'])
    add('roof', 'Cubierta plana.' if roof['kind'] == 'flat' else f"Cubierta a dos aguas, pendiente {roof['slope']:g} %, alero de {metres(roof['eave'])} m.", ['roof', 'section', 'elevation'])
    risers = [(l['name'], (h['clear'] + h['slab']) / sum(s['risers'] for s in l['stairs'])) for l in levels if l['stairs']]
    if risers:
        sure = all(l['stairs_known'] for l in levels if l['stairs'])
        add('stairs', 'Escalera: ' + ('' if sure else 'sentido de subida y ') + 'contrahuella de ' + ', '.join(f'{r * 100:.1f} cm'.replace('.', ',') for _, r in risers) + ', repartiendo la altura entre los peldaños dibujados.', ['plan', 'section'])
    if len(levels) > 1:
        add('alignment', 'Posición de un piso sobre otro, por coincidencia de sus muros.', ['section', 'elevation', 'roof'])
    if draft['source']['kind'] == 'croquis':
        add('thickness', 'Espesor de los muros.', ['plan', 'section', 'areas'])
        out.append({'topic': 'source', 'text': 'Planta calcada sobre un croquis: sus medidas dependen de la referencia de escala usada.', 'views': ['plan', 'roof', 'section', 'elevation', 'areas'], 'confirmed': False})
    gaps = sum(l['gaps'] for l in levels)
    if gaps:
        out.append({'topic': 'gaps', 'text': f"{gaps} {'interrupciones de muro sin vano reconocido, dibujadas abiertas' if gaps > 1 else 'interrupción de muro sin vano reconocido, dibujada abierta'} de piso a cielo.", 'views': ['plan', 'section', 'elevation', 'areas'], 'confirmed': False})
    return out


def warnings(draft):
    """Checks worth a look before drawing; they do not block."""
    out, h = [], draft['heights']
    for level in draft['levels']:
        if level['stairs']:
            riser = (h['clear'] + h['slab']) / sum(s['risers'] for s in level['stairs'])
            if not .13 <= riser <= .2:
                steps = sum(s['risers'] for s in level['stairs'])
                out.append(f"En {level['name']}, la escalera dibujada tiene {steps} peldaños: con esas alturas cada uno sube {riser * 100:.1f}".replace('.', ',') + ' cm. Revisa la altura de piso o los peldaños.')
    return out


def build_model(raw):
    """(IFC bytes, report) for a confirmed draft."""
    draft = validate_draft(raw)
    draft['basis'] = basis(draft)
    try:
        result = run_json_worker('plan_source_ifc', json.dumps(draft).encode())
    except IFCWorkerError as exc:
        raise ValueError('No se pudo construir el modelo de este plano. Revisa los muros y vuelve a intentar.') from exc
    if 'error' in result:
        raise ValueError(result['error'])
    return result['ifc'].encode(), {'schema': 'plan-model/v1', 'basis': draft['basis'], 'warnings': warnings(draft) + result['warnings'], 'levels': result['levels']}
