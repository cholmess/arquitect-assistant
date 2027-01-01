"""Review of a permit file the way a municipal reviewer reads it.

Each check says what was measured, against what, and under which article. A
check without differences is only that: it never states that the project
complies. Corrections are proposals; nothing changes until a person approves.
"""
import math
import re

from app.core.drawing_set import compass
from app.core.permit_norms import plain
from app.core.site_sheet import ACCESS, KINDS, comma, off

SCHEMA = 'permit-review/v1'
FIX, MISSING, LOOK, CLEAR = 'corregir', 'falta', 'revisar', 'sin_diferencias'
HABITABLE = re.compile(r'\b(?:dormitorios?|dorm|piezas?|comedor(?:es)?|estar|living|sala de estar|oficinas?|estudio|escritorio|consultas?|consultorios?|salas? de reunion(?:es)?|salas? de ventas?|bedroom|suite)\b')
BEDROOM = re.compile(r'\b(?:dormitorios?|dorm|piezas?|bedroom|suite)\b')
SERVICE = re.compile(r'\b(?:banos?|wc|walk in closet|closet|cocina|lavadero|pasillo|hall|vestibulo|bodega)\b')
MIN_HEIGHT, MIN_OPENING = 2.3, 3.
WORDS = {1: 'un', 2: 'dos', 3: 'tres', 4: 'cuatro', 5: 'cinco'}


def m(value):
    return comma(value) + ' m'


def outward(declared):
    """Unit normals of the lot that point to the building, in the order of its sides."""
    ring = [p[:2] for p in declared['lot']]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
    out = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        size = math.dist(a, b)
        n = (-(b[1] - a[1]) / size, (b[0] - a[0]) / size)
        out.append(n if area > 0 else (-n[0], -n[1]))
    return out


def side_names(site, north):
    """'deslinde norte (lado 3-4)', or only the side when the model has no north."""
    names = []
    for side, n in zip(site['sides'], outward(site['declared'])):
        way = compass((-n[0], -n[1]), north)
        street = side['kind'].startswith('calle')
        names.append(f"{'frente' if street else 'deslinde'} {way + ' ' if way else ''}(lado {side['side']})")
    return names


def slope(declared):
    return math.tan(math.radians(declared['angle_deg'])) if declared.get('angle_deg') else None


def move(site, extra=None):
    """Smallest move (dx, dy) that leaves every side with what it asks; None when it does not fit.

    extra: {side index: distance asked by someone else}. Each side is one linear
    condition on the move, so the smallest one is zero, a projection on one
    condition, or the meeting point of two.
    """
    extra, tan, conditions = extra or {}, slope(site['declared']), []
    for i, (side, n) in enumerate(zip(site['sides'], outward(site['declared']))):
        if side['kind'] == 'adosado':  # it has to keep touching
            conditions += [(n, 0.), ((-n[0], -n[1]), 0.)]
            continue
        slack = [r['difference'] if r['what'] == 'distance' else r['difference'] / tan for r in side['rows'] if r['difference'] is not None and (r['what'] == 'distance' or tan)]
        if side['nearest']:
            slack.append(side['nearest']['distance_m'] - extra.get(i, 0.))
        if slack:
            least = min(slack)
            conditions.append((n, -least if least < -.0049 else -max(least, 0.)))
    fits = lambda v: all(n[0] * v[0] + n[1] * v[1] >= need - .002 for n, need in conditions)
    options = [(0., 0.)] + [(n[0] * need, n[1] * need) for n, need in conditions]
    for i, (p, a) in enumerate(conditions):
        for q, b in conditions[i + 1:]:
            det = p[0] * q[1] - p[1] * q[0]
            if abs(det) > 1e-6:
                options.append(((a * q[1] - b * p[1]) / det, (p[0] * b - q[0] * a) / det))
    found = sorted((v for v in options if fits(v)), key=lambda v: math.hypot(*v))
    if not found:
        return None
    # Whole centimetres, rounded to the side that still fits.
    exact = found[0]
    near = [(round(math.floor(exact[0] * 100) / 100 + i / 100, 2), round(math.floor(exact[1] * 100) / 100 + j / 100, 2)) for i in (0, 1) for j in (0, 1)]
    whole = sorted((v for v in near if fits(v)), key=lambda v: math.hypot(*v))
    best = whole[0] if whole else (round(exact[0], 4), round(exact[1], 4))
    return (best[0] + 0., best[1] + 0.)


def direction(v, north):
    way = compass(v, north)
    return f'hacia el {way}' if way else f'({comma(v[0])} m en X, {comma(v[1])} m en Y)'


def move_proposal(site, north, extra=None, sides=()):
    """One move for all the sides: several corrections never add up two moves."""
    v = move(site, extra)
    ops = list(sides)
    if v is None:
        return None
    if math.hypot(*v) < .005:
        return {'id': 'retiros', 'label': 'Declarar el retiro exigido', 'detail': 'El edificio ya cumple esa distancia en su posición actual.', 'ops': ops, 'kind': 'auto'} if ops else None
    return {'id': 'mover', 'kind': 'auto', 'label': f'Desplazar la casa {m(math.hypot(*v))} {direction(v, north)}' if site['declared'].get('single_family') else f'Desplazar el edificio {m(math.hypot(*v))} {direction(v, north)}',
            'detail': 'Es el desplazamiento más corto que deja todos los lados con la distancia y la rasante exigidas. Después se vuelve a medir todo.', 'ops': [*ops, {'op': 'shift', 'dx': v[0], 'dy': v[1]}]}


def manual(label, detail):
    return {'id': 'manual', 'kind': 'manual', 'label': label, 'detail': detail, 'ops': []}


def form(label, target, detail=''):
    return {'id': 'form-' + target, 'kind': 'form', 'label': label, 'detail': detail, 'ops': [], 'target': target}


def ask(key, label):
    return {'id': 'dato-' + key, 'kind': 'input', 'label': label, 'detail': '', 'ops': [{'op': 'detail', 'key': key}]}


def sheet_codes(manifest, *kinds, level=None):
    return [s['code'] for s in manifest['sheets'] if s['kind'] in kinds and (level is None or any(level in d for d in s['drawings']))]


def window_places(room, site):
    """Free walls where a new window keeps its distance to every neighbour."""
    if not site:
        return room['places']
    ring, normals, good = [p[:2] for p in site['declared']['lot']], outward(site['declared']), []
    for place in room['places']:
        gaps = []
        for side, edge, a, n in zip(site['sides'], site['declared']['edges'], ring, normals):
            facing = -(n[0] * place['out'][0] + n[1] * place['out'][1])
            if facing > .1 and side['kind'] in ('vecino', 'area_verde'):
                gaps.append((place['at'][0] - a[0]) * n[0] + (place['at'][1] - a[1]) * n[1] - max(MIN_OPENING, edge.get('setback_m') or 0))
            elif facing > .1 and side['kind'] == 'adosado':
                gaps.append(-1.)
        if min(gaps, default=0.) > -.005:
            good.append(place)
    return good


def room_title(room):
    return room['name'] or (f"Recinto {room['number']}" if room['number'] else 'Recinto sin nombre')


def window_proposals(room, site):
    return [{'id': f"ventana-{room['guid']}-{p['wall']}", 'kind': 'auto', 'label': f"Abrir una ventana de {comma(p['width_m'])} × {m(p['height_m'])} en {room_title(room)}" + (f", {p['wall_name'].lower()}" if p['wall_name'] else ''),
             'detail': f"Con antepecho de {m(p['sill_m'])}. Confirma su dintel con el calculista.", 'ops': [{'op': 'add_window', 'room': room['guid'], 'wall': p['wall']}]} for p in window_places(room, site)[:3]]


def site_checks(manifest, facts):
    site, north = manifest['site'], manifest['true_north']
    plans, planes = sheet_codes(manifest, 'site'), sheet_codes(manifest, 'rasantes')
    if not site:
        return [{'id': 'sheet:site', 'group': 'terreno', 'title': 'Plano de emplazamiento', 'status': MISSING, 'article': 'OGUC 5.1.6 N° 7', 'detail': 'El expediente no tiene terreno: faltan deslindes, distancias, rasantes y accesos.', 'sheets': [],
                 'proposals': [form('Indicar el terreno', 'site')]}]
    out, names, fix = [], side_names(site, north), move_proposal(site, north)
    windows = {w['guid']: (w, r) for r in facts['rooms'] for w in r['windows']}
    for i, (side, name) in enumerate(zip(site['sides'], names)):
        street = side['kind'].startswith('calle')
        rows = [r for r in side['rows'] if r['what'] == 'distance']
        asked = [r for r in rows if r['required'] is not None]
        if side['kind'] == 'adosado':
            out.append({'id': f'site:{i}:distance', 'group': 'terreno', 'title': f'Adosamiento en el {name}', 'status': LOOK, 'article': 'OGUC 2.6.2', 'detail': 'El adosamiento o pareo no se evalúa: revisa su largo, su altura y el muro de adosamiento.', 'sheets': plans, 'proposals': []})
        elif rows:
            worst = min(asked, key=lambda r: r['difference'], default=None)
            bad = [r for r in asked if off(r)]
            proposals = []
            if bad:
                proposals += [fix] if fix else []
                blind = {r['element']['guid'] for r in bad}
                if len(bad) == 1 and bad[0]['label'] == 'Fachada con vano' and blind <= set(windows):
                    window, room = windows[bad[0]['element']['guid']]
                    alone = len(room['windows']) == 1 and HABITABLE.search(plain(room['name']))
                    if not alone:
                        proposals.append({'id': 'cerrar-' + window['guid'], 'kind': 'auto', 'label': f"Cerrar la ventana de {room_title(room)} hacia ese lado", 'detail': 'Se elimina la ventana más cercana al deslinde y se cierra su vano. Después se vuelve a medir.', 'ops': [{'op': 'remove_window', 'window': window['guid']}]})
                if not fix:
                    proposals.append(manual('Reducir el edificio en el modelo', 'No cabe en el terreno con todas las distancias exigidas: moverlo no basta. Modifica el modelo y súbelo de nuevo.'))
            if worst is None:
                status, detail = MISSING, f"Distancia medida: {m(rows[0]['measured'])}. Falta el {'antejardín' if street else 'retiro'} que exige el plan regulador."
                proposals = [form('Indicar el antejardín exigido', 'site')]
            else:
                status = FIX if bad else CLEAR
                window = next((r for r in asked if r['label'] == 'Fachada con vano' and r is not worst), None)
                detail = ' '.join((f"{r['label']}: mide" if not street else 'Mide') + f" {m(r['measured'])} y se exigen {m(r['required'])}" + (' (declarado)' if r['origin'] == 'Declarado' else '') + '.' for r in (worst, window) if r)
            out.append({'id': f'site:{i}:distance', 'group': 'terreno', 'title': f"{'Antejardín' if street else 'Distanciamiento'} en el {name}", 'status': status, 'article': 'Plan regulador comunal' if street or worst and worst['origin'] == 'Declarado' else 'OGUC 2.6.3', 'detail': detail,
                        'required': worst and worst['required'], 'measured': (worst or rows[0])['measured'], 'nearest': side['nearest'] and side['nearest']['distance_m'], 'sheets': plans, 'proposals': proposals})
        plane = next((r for r in side['rows'] if r['what'] == 'plane'), None)
        if plane:
            bad = off(plane)
            out.append({'id': f'site:{i}:plane', 'group': 'terreno', 'title': f'Rasante en el {name}', 'status': FIX if bad else CLEAR, 'article': 'OGUC 2.6.3',
                        'detail': f"El punto crítico {'sobrepasa' if bad else 'queda bajo'} la rasante de {comma(site['declared']['angle_deg'], 0)}° en {m(abs(plane['difference']))}.", 'required': plane['required'], 'measured': plane['measured'], 'sheets': planes or plans,
                        'proposals': ([fix] if fix else []) + ([] if fix else [manual('Bajar o retirar el volumen en el modelo', f"Mover el edificio no basta. Falta bajar {m(-plane['difference'])} en «{plane['element']['name'] or 'el punto crítico'}».")]) if bad else []})
        elif any('sin evaluar' in n for n in side['notes']):
            out.append({'id': f'site:{i}:plane', 'group': 'terreno', 'title': f'Rasante en el {name}', 'status': MISSING, 'article': 'OGUC 2.6.3', 'detail': next(n for n in side['notes'] if 'sin evaluar' in n) + '.', 'sheets': planes or plans, 'proposals': [form('Completar el terreno', 'site')]})
    keys = (('occupancy', 'occupancy_pct', 'Ocupación de suelo', ' %'), ('far', 'far', 'Coeficiente de constructibilidad', ''), ('height', 'height_m', 'Altura máxima', ' m'))
    for (key, limit, title, unit), row in zip(keys, site['whole'][1:]):
        need, got = row['required'], row['measured']
        show = lambda v: comma(v, 1 if key == 'occupancy' else 2) + unit
        if got is None:
            continue
        bad = off(row)
        excess = site['whole'][0]['measured'] * (got - need) / (100 if key == 'occupancy' else 1) if bad else 0
        out.append({'id': f'whole:{key}', 'group': 'terreno', 'title': title, 'status': MISSING if need is None else FIX if bad else CLEAR, 'article': 'Plan regulador comunal',
                    'detail': f'El proyecto tiene {show(got)}. ' + ('Falta el máximo del certificado de informaciones previas.' if need is None else f'El máximo declarado es {show(need)}.'), 'required': need, 'measured': got,
                    'sheets': sheet_codes(manifest, 'areas') if key != 'height' else sheet_codes(manifest, 'elevation', 'rasantes'),
                    'proposals': [form(f'Indicar {title.lower()}', 'site')] if need is None else [manual('Reducir la superficie en el modelo' if key != 'height' else 'Bajar la altura en el modelo', f"Sobran {comma(excess) + ' m²' if key != 'height' else m(got - need)}. Modifica el modelo y súbelo de nuevo.")] if bad else []})
    have = {a['kind'] for a in site['declared']['accesses']}
    lack = [ACCESS[k].lower() for k in ACCESS if k not in have]
    out.append({'id': 'sheet:access', 'group': 'terreno', 'title': 'Accesos desde la calle', 'status': MISSING if 'peatonal' not in have else LOOK if lack else CLEAR, 'article': 'OGUC 5.1.6 N° 7', 'detail': f"Falta indicar: {' y '.join(lack)}." if lack else 'El emplazamiento muestra el acceso peatonal y el vehicular.',
                'sheets': plans, 'proposals': [form('Indicar los accesos', 'site')] if lack else []})
    return out


def room_checks(manifest, facts):
    site, out = manifest['site'], []
    if not facts['rooms']:
        return [{'id': 'rooms', 'group': 'recintos', 'title': 'Recintos del modelo', 'status': LOOK, 'article': 'OGUC 5.1.6 N° 7', 'detail': 'El modelo no trae recintos: no se pueden revisar sus nombres, alturas ni ventanas.', 'sheets': sheet_codes(manifest, 'plan'), 'proposals': [manual('Exportar el modelo con recintos', 'Incluye los recintos (IfcSpace) al exportar y súbelo de nuevo.')]}]
    for room in facts['rooms']:
        sheets, name, key = sheet_codes(manifest, 'plan', level=room['level'] or None), plain(room['name']), room['guid']
        habitable, title = bool(HABITABLE.search(name)) and not (SERVICE.match(name) and not HABITABLE.match(name)), room_title(room)
        if not name or name.replace(' ', '').isdigit() or name in ('recinto', 'room', 'space'):
            out.append({'id': f'room:{key}:name', 'group': 'recintos', 'title': f'Destino de {title}', 'status': MISSING, 'article': 'OGUC 5.1.6 N° 7', 'detail': f"El recinto {room['number'] or 'sin número'} de {room['level'] or 'el modelo'} no dice para qué se usa.", 'room': title, 'level': room['level'], 'sheets': sheets,
                        'proposals': [{'id': f'nombre-{key}', 'kind': 'input', 'label': 'Nombrar el recinto', 'detail': '', 'ops': [{'op': 'rename_room', 'room': key}]}]})
            continue
        if not habitable:
            continue
        height = room['height_m']
        low = height < MIN_HEIGHT - .0049
        out.append({'id': f'room:{key}:height', 'group': 'recintos', 'title': f'Altura de {title}', 'status': LOOK if room['sloped'] else FIX if low else CLEAR, 'article': 'OGUC 4.1.1', 'room': title, 'level': room['level'], 'required': MIN_HEIGHT, 'measured': height,
                    'detail': f"Mide {m(height)} de piso a cielo{' en su punto más alto' if room['sloped'] else ''}. La altura mínima es {m(MIN_HEIGHT)}" + ('; con cielo inclinado hay excepciones que debes revisar.' if room['sloped'] else '.'), 'sheets': sheet_codes(manifest, 'section') or sheets,
                    'proposals': [manual('Subir el cielo en el modelo', f'Faltan {m(MIN_HEIGHT - height)}. Cambia la altura en tu modelo y súbelo de nuevo.')] if low and not room['sloped'] else []})
        count, other = len(room['windows']), room['glazed'] or room['doors']
        status = CLEAR if count else LOOK if other else FIX
        detail = f"Tiene {'una ventana' if count == 1 else f'{WORDS.get(count, count)} ventanas'} al exterior." if count else 'No tiene ventana. Su puerta o fachada vidriada puede servir si da luz y aire desde el exterior.' if other else 'No tiene ninguna ventana que dé luz y aire desde el exterior.'
        proposals = [] if count else window_proposals(room, site)
        if not count and not proposals and not other:
            proposals = [manual('Abrir una ventana en el modelo', 'No se encontró un muro exterior libre que mantenga 3,00 m al deslinde.' if site else 'No se encontró un muro exterior libre.')]
        out.append({'id': f'room:{key}:window', 'group': 'recintos', 'title': f'Ventana de {title}', 'status': status, 'article': 'OGUC 4.1.2', 'room': title, 'level': room['level'], 'detail': detail, 'sheets': sheets, 'proposals': proposals})
    return out


def sheet_checks(manifest, options):
    out, kinds = [], {s['kind'] for s in manifest['sheets']}
    for kind, title in (('plan', 'Plantas de todos los pisos'), ('roof', 'Planta de cubiertas'), ('section', 'Cortes'), ('elevation', 'Elevaciones')):
        skipped = [s['level'] for s in manifest['skipped_levels'] if not re.search(r'\b(?:cubierta|techumbre|techo|roof)\b', plain(s['level']))] if kind == 'plan' else []
        out.append({'id': f'sheet:{kind}', 'group': 'laminas', 'title': title, 'status': MISSING if kind not in kinds else LOOK if skipped else CLEAR, 'article': 'OGUC 5.1.6 N° 7', 'detail': ('Sin planta: ' + ', '.join(skipped[:4]) + '. Confirma que no corresponde dibujarlos.') if skipped and kind in kinds else 'Incluidas en el juego.' if kind != 'roof' else 'Incluida en el juego.',
                    'sheets': sheet_codes(manifest, kind), 'proposals': []})
    out.append({'id': 'sheet:dims', 'group': 'laminas', 'title': 'Cotas en las plantas', 'status': CLEAR if manifest['dimensions'] else FIX, 'article': 'OGUC 5.1.6 N° 7', 'detail': 'Las plantas salen acotadas.' if manifest['dimensions'] else 'Las plantas salen sin cotas.', 'sheets': sheet_codes(manifest, 'plan'),
                'proposals': [] if manifest['dimensions'] else [{'id': 'cotas', 'kind': 'auto', 'label': 'Acotar las plantas', 'detail': '', 'ops': [{'op': 'dimensions'}]}]})
    gross = manifest['areas']['gross_m2']
    out.append({'id': 'sheet:areas', 'group': 'laminas', 'title': 'Cuadro de superficies', 'status': LOOK if gross is None else CLEAR, 'article': 'OGUC 5.1.6 N° 8', 'detail': 'Una planta no tiene un contorno cerrado que medir.' if gross is None else f'Suma {comma(gross)} m² edificados.', 'sheets': sheet_codes(manifest, 'areas'), 'proposals': []})
    load = manifest['occupancy']
    out.append({'id': 'load', 'group': 'laminas', 'title': 'Carga de ocupación', 'status': MISSING if load['pending'] else CLEAR, 'article': 'OGUC 4.2.4', 'detail': (load['pending'][0].capitalize() + '.') if load['pending'] else f"{load['persons']} personas.", 'sheets': sheet_codes(manifest, 'areas'),
                'proposals': [form('Elegir el uso de cada recinto', 'occupancy')] if load['pending'] else []})
    for key, title, label in (('address', 'Dirección de la obra', 'Escribir la dirección'), ('owner', 'Nombre del propietario', 'Escribir el propietario'), ('architect', 'Nombre del arquitecto', 'Escribir el arquitecto')):
        value = options.get(key, '')
        out.append({'id': f'data:{key}', 'group': 'antecedentes', 'title': title, 'status': CLEAR if value else MISSING, 'article': 'OGUC 1.2.2' if key != 'address' else 'OGUC 5.1.6 N° 1', 'detail': f'Figura como {value}.' if value else 'Falta en la viñeta y en los documentos.', 'sheets': [s['code'] for s in manifest['sheets']] if not value else [], 'proposals': [] if value else [ask(key, label)]})
    return out


NOT_REVIEWED = ['Normas del plan regulador que no estén en el certificado que subiste.', 'Estructura, resistencia al fuego, aislación térmica y accesibilidad universal.', 'Escaleras, barandas y vías de evacuación.', 'Adosamientos, pareos, sombras, ochavos y subterráneos.', 'Las firmas y la vigencia de los documentos.']


def review(manifest, facts, options):
    checks = [*site_checks(manifest, facts), *room_checks(manifest, facts), *sheet_checks(manifest, options)]
    count = {key: sum(c['status'] == key for c in checks) for key in (FIX, MISSING, LOOK, CLEAR)}
    return {'schema': SCHEMA, 'checks': checks, 'count': count, 'not_reviewed': NOT_REVIEWED, 'professional_approval': False, 'zoning_compliance_verified': False}
