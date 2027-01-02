"""Reads what the architect writes: programme, planning figures, place. Every datum keeps its words.

Rules only, no model: it works without a key and always the same way. What it does
not understand stays out and is asked.
"""
import io
import re

from app.core import permit_norms, site_lot, site_relief, site_types
from app.core.site_lot import NUMBER, flat, number
from app.core.site_sheet import REGIONS, comma

WORDS = {'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8, 'nueve': 9, 'diez': 10, 'doce': 12}
COUNT = r'(\d{1,3}(?:\.\d{3})+|\d+|' + '|'.join(WORDS) + r')'
MAX_TEXT = 400_000


def whole(text):
    return WORDS.get(text) or int(text.replace('.', ''))


# (key, pattern, value from the match). First match wins, so the specific ones go first.
RULES = [
    ('accessible_units', rf'{COUNT}\s+(?:viviendas|departamentos|deptos|casas|unidades)?\s*(?:son |seran |para |destinad[oa]s? a )*(?:personas (?:con|en) (?:situacion de )?discapacidad|personas con movilidad reducida|movilidad reducida|accesibles?|discapacidad)', lambda m: whole(m[1])),
    ('accessible_units', rf'(?:movilidad reducida|accesibles?|discapacidad)\s*[:=]\s*{COUNT}', lambda m: whole(m[1])),
    ('units', rf'\b{COUNT}\s+(?:viviendas|departamentos|deptos\.?|dptos\.?|casas|unidades)\b(?!\s+(?:por|accesible|para (?:movilidad|personas)|en movilidad))', lambda m: whole(m[1])),
    ('floors', rf'(?:de|entre)\s+{COUNT}\s+(?:a|y|hasta)\s+{COUNT}\s+pisos', lambda m: (whole(m[1]), whole(m[2]))),
    ('floors', rf'\b{COUNT}\s*(?:a|-)\s*{COUNT}\s+pisos', lambda m: (whole(m[1]), whole(m[2]))),
    ('floors', rf'(?:hasta|maximo(?: de)?|tope(?: de)?|no mas de)\s+{COUNT}\s+pisos', lambda m: (1, whole(m[1]))),
    ('floors', rf'(?:minimo(?: de)?|al menos|desde)\s+{COUNT}\s+pisos', lambda m: (whole(m[1]), None)),
    ('floors', rf'\b{COUNT}\s+pisos', lambda m: (whole(m[1]), whole(m[1]))),
    ('bedrooms', rf'\b{COUNT}\s*(?:dormitorios?|habitaciones|dorm\b|[dD]\b)', lambda m: whole(m[1])),
    ('parking_per_unit', rf'({NUMBER}|un|uno|dos)\s+(?:estacionamientos?|autos?)\s+(?:por|para|x|cada)\s*(?:cada\s+)?(?:una? )?(?:vivienda|departamento|depto|casa|unidad)', lambda m: float(WORDS[m[1]]) if m[1] in WORDS else number(m[1])),
    ('parking_per_unit', rf'(?:un|1) estacionamiento cada {COUNT} (?:viviendas|departamentos)', lambda m: round(1 / whole(m[1]), 4)),
    ('parking_total', rf'\b{COUNT}\s+estacionamientos\b', lambda m: whole(m[1])),
    ('unit_m2', rf'(?:viviendas|departamentos|deptos|casas|unidades|superficie (?:util|interior|minima)[^.;\n]{{0,40}}?)[^.;\n]{{0,30}}?({NUMBER})\s*(?:m2|m²|metros cuadrados)', lambda m: number(m[1])),
    ('unit_m2', rf'({NUMBER})\s*(?:m2|m²|metros cuadrados)\s*(?:utiles|interiores|cada un[oa]|por (?:vivienda|departamento|casa))', lambda m: number(m[1])),
    ('lift', r'\b(sin|con|incluy\w*|requier\w*)\s+(?:de\s+)?(?:un\s+)?ascensor', lambda m: m[1] != 'sin'),
    ('terrace', r'\b(sin|con)\s+(?:terrazas?|balcon(?:es)?)', lambda m: m[1] != 'sin'),
    ('far', rf'(?:constructibilidad|coeficiente de construct\w*)[^\d\n]{{0,40}}?({NUMBER})(?!\s*(?:m|%))', lambda m: number(m[1])),
    ('occupancy_pct', rf'ocupacion (?:de suelo|del? (?:terreno|predio)|maxima)?[^\d\n]{{0,40}}?({NUMBER})\s*(%)?', lambda m: number(m[1]) if m[2] or number(m[1]) > 1 else round(number(m[1]) * 100, 2)),
    ('height_m', rf'altura (?:maxima|maxima de edificacion|de edificacion|tope)[^\d\n]{{0,30}}?({NUMBER})\s*(?:m\b|mts|metros)', lambda m: number(m[1])),
    ('density_viv_ha', rf'(?:densidad)?[^\d\n]{{0,40}}?({NUMBER})\s*(?:viv\w*)\s*(?:/|por)\s*(?:ha|hectarea)', lambda m: number(m[1])),
    ('front_m', rf'antejardin(?:es)?[^\d\n]{{0,30}}?({NUMBER})\s*(?:m\b|mts|metros)', lambda m: number(m[1])),
    ('street_m', rf'(?:calle|pasaje|avenida|ancho entre lineas oficiales)[^.;\n\d]{{0,40}}(?:de )({NUMBER})\s*(?:m|metros|mts)\s+(?:de ancho|entre lineas)', lambda m: number(m[1])),
    ('street_m', rf'(?:entre lineas oficiales|ancho de (?:la )?(?:calle|via))[^\d\n]{{0,20}}?({NUMBER})\s*(?:m\b|mts|metros)', lambda m: number(m[1])),
    ('clear_m', rf'altura (?:libre|interior|de piso a cielo)[^\d\n.;]{{0,30}}?({NUMBER})\s*(?:m\b|mts|metros)', lambda m: number(m[1])),
    ('sill_m', rf'antepechos?[^\d\n.;]{{0,30}}?({NUMBER})\s*(?:m\b|mts|metros)', lambda m: number(m[1])),
    ('corridor_m', rf'pasillos?\b[^\d\n.;]{{0,20}}?({NUMBER})\s*(?:m\b|mts|metros)', lambda m: number(m[1])),
    ('terrace_m', rf'terrazas? (?:de|con) ({NUMBER})\s*(?:m\b|mts|metros) de (?:fondo|profundidad|ancho)', lambda m: number(m[1])),
    ('angle_deg', rf'rasantes?[^\d\n]{{0,20}}?({NUMBER})\s*(?:°|º|grados)', lambda m: number(m[1])),
]
LABELS = {'units': 'Viviendas', 'unit_m2': 'Superficie por vivienda', 'bedrooms': 'Dormitorios', 'floors': 'Pisos', 'parking_per_unit': 'Estacionamientos por vivienda', 'accessible_units': 'Viviendas accesibles', 'lift': 'Ascensor', 'terrace': 'Terrazas',
          'far': 'Constructibilidad', 'occupancy_pct': 'Ocupación de suelo', 'height_m': 'Altura máxima', 'density_viv_ha': 'Densidad', 'front_m': 'Antejardín', 'street_m': 'Ancho entre líneas oficiales', 'angle_deg': 'Rasante', 'region': 'Región', 'kind': 'Programa', 'lot': 'Terreno', **{k: v[0] for k, v in site_types.DETAILS.items()}}
BOUNDS = {'units': (1, 2000), 'unit_m2': (25, 200), 'bedrooms': (1, 3), 'parking_per_unit': (0, 5), 'accessible_units': (0, 500), 'far': (.05, 20), 'occupancy_pct': (1, 100), 'height_m': (2, 300), 'density_viv_ha': (1, 5000), 'front_m': (0, 50), 'street_m': (2, 200), 'angle_deg': (1, 89), **{k: v[2:4] for k, v in site_types.DETAILS.items()}}


def shown(key, value):
    if key == 'floors':
        a, b = value
        return f'desde {a}' if b is None else str(a) if a == b else f'hasta {b}' if a == 1 else f'{a} a {b}'
    if isinstance(value, bool):
        return 'Sí' if value else 'No'
    if isinstance(value, str):
        return value
    unit = {'unit_m2': ' m²', 'occupancy_pct': ' %', 'height_m': ' m', 'density_viv_ha': ' viv/ha', 'front_m': ' m', 'street_m': ' m', 'angle_deg': '°', **{k: f' {v[4]}' for k, v in site_types.DETAILS.items()}}.get(key, '')
    return (f'{value:g}'.replace('.', ',')) + unit


def quote(text, m, spread=45):
    a, b = max(0, m.start() - spread), min(len(text), m.end() + spread)
    a = a if a == 0 else text.find(' ', a, m.start()) + 1 or m.start()
    b = b if b == len(text) else (text.rfind(' ', m.end(), b) if text.rfind(' ', m.end(), b) > 0 else m.end())
    return ' '.join(text[a:b].split())[:200]


def place(low):
    """Region named in the text, or the one of the commune named."""
    for name in REGIONS:
        if re.search(r'\bregion (?:de |del |metropolitana)?.{0,12}?' + re.escape(flat(name)) + r'\b', low):
            return name, re.search(re.escape(flat(name)), low)
    best = None
    for key, (name, region) in permit_norms.PLACES.items():
        m = re.search(r'\b(?:en|comuna(?: de)?|municipalidad de|de|ciudad de)\s+' + re.escape(flat(name)) + r'\b', low)
        if m and (best is None or len(name) > len(best[2])):
            best = (region, m, name)
    return best[:2] if best else (None, None)


def facts(text):
    """[{key, label, value, shown, quote}] found in a text."""
    low, out, used = flat(text), [], set()
    for key, pattern, value in RULES:
        if key in used:
            continue
        for m in re.finditer(pattern, low):
            try:
                v = value(m)
            except (KeyError, ValueError):
                continue
            span = BOUNDS.get(key)
            if span and not span[0] <= v <= span[1] or key == 'floors' and (not 1 <= v[0] <= 8 or v[1] and not v[0] <= v[1] <= 8):
                continue
            used.add(key)
            out.append({'key': key, 'label': LABELS.get(key, key), 'value': v, 'quote': quote(text, m), 'shown': shown(key, v)})
            break
    flats, houses = re.search(r'\b(departamentos?|deptos?|edificios?|block|en altura)\b', low), re.search(r'\bcasas?\b', low)
    if flats or houses:
        m = flats or houses
        kind = 'departamentos' if flats else 'casas'
        out.insert(0, {'key': 'kind', 'label': LABELS['kind'], 'value': kind, 'quote': quote(text, m), 'shown': 'Departamentos' if flats else 'Casas'})
    region, m = place(low)
    if region:
        out.append({'key': 'region', 'label': LABELS['region'], 'value': region, 'quote': quote(text, m), 'shown': region})
    return out


def merge(brief, found):
    """Brief with the new data on top; what was there and nobody contradicts stays."""
    brief = {**brief, 'programme': dict(brief.get('programme') or {}), 'limits': dict(brief.get('limits') or {}), 'edges': [dict(e) for e in brief.get('edges') or []]}
    data = {f['key']: f['value'] for f in found}
    p = brief['programme']
    if data.get('parking_total') and 'parking_per_unit' not in data and (data.get('units') or p.get('units')):
        p['parking_per_unit'] = round(min(5, data['parking_total'] / (data.get('units') or p['units'])), 4)
    for key, value in data.items():
        if key == 'floors':
            p['floors_min'] = value[0]
            if value[1]:
                p['floors_max'] = value[1]
            elif (p.get('floors_max') or 8) < value[0]:
                p['floors_max'] = None
        elif key in ('kind', 'units', 'unit_m2', 'bedrooms', 'parking_per_unit', 'accessible_units', 'lift', 'terrace'):
            p[key] = value
        elif key in ('far', 'occupancy_pct', 'height_m'):
            brief['limits'][key] = value
        elif key in ('region', 'density_viv_ha', 'angle_deg'):
            brief[key] = value
        elif key in site_types.DETAILS:
            style = brief.get('style') or {}
            brief['style'] = {**style, 'details': {**(style.get('details') or {}), key: value}}
        elif key in ('front_m', 'street_m'):
            for e in brief['edges']:
                if e['kind'] == 'calle':
                    e['setback_m' if key == 'front_m' else 'width_m'] = value
            brief[key] = value
    return brief


def with_lot(brief, lot, pick=0):
    """Put a lot in the brief, its streets with the figures already given."""
    points = lot['shapes'][pick]
    rows = [dict(e) for e in lot.get('edges') or [{'kind': 'vecino', 'width_m': None, 'setback_m': None}] * len(points)]
    for e in rows:
        if e['kind'] == 'calle':
            e.update(width_m=e.get('width_m') or brief.get('street_m'), setback_m=e.get('setback_m') if e.get('setback_m') is not None else brief.get('front_m'))
    brief = {k: v for k, v in brief.items() if k not in ('relief', 'relief_kind')}  # another lot, another ground
    return {**brief, 'lot': points, 'edges': rows, 'ground': 'vertices' if all(len(p) > 2 for p in points) else 0, 'area_m2': lot.get('area_m2')}


SLOPE = re.compile(r'\b(?:pendiente|terreno|suelo|sitio|lote)\b[^.;\n]{0,40}?(\d{1,2}(?:[.,]\d+)?) ?(?:%|por ciento)[^.;\n\d]{0,25}?\b(baja|cae|desciende|bajando|descendiendo|hacia abajo|sube|subiendo|asciende)\b[^.;\n\d]{0,14}?\b(?:al?|hacia(?: el)?) (?:el )?(norte|sur|oriente|este|poniente|oeste|nororiente|noreste|suroriente|sureste|surponiente|suroeste|norponiente|noroeste)\b')
SAME = {'este': 'oriente', 'oeste': 'poniente', 'noreste': 'nororiente', 'sureste': 'suroriente', 'suroeste': 'surponiente', 'noroeste': 'norponiente'}


def slope(text):
    """An even slope told in words, always as where it goes down. Without a direction it says nothing about the ground."""
    m = SLOPE.search(flat(text))
    if not m:
        return []
    toward = SAME.get(m[3], m[3])
    if m[2].startswith(('sub', 'asc')):
        names = list(site_relief.TOWARD)
        toward = names[(names.index(toward) + 4) % 8]
    pct = float(m[1].replace(',', '.'))
    return [{'key': 'slope', 'label': 'Pendiente', 'value': [pct, toward], 'quote': quote(text, m), 'shown': f'{comma(pct, 1)} %, baja hacia el {toward}'}]


def sloped(brief, pct, toward):
    """The lot of a brief on an even slope, in place of the ground it had."""
    brief = {k: v for k, v in brief.items() if k not in ('relief', 'relief_kind', 'slope')}
    return {**brief, 'lot': site_relief.plane(brief['lot'], pct, toward, brief.get('north_deg')), 'ground': 'vertices', 'relief_kind': 'declarado'}


def missing(brief):
    """What is still needed, as questions in the order they are asked."""
    p, out = brief.get('programme') or {}, []
    if not brief.get('lot'):
        out.append({'key': 'lot', 'ask': '¿Cómo es el terreno? Pega los deslindes de la escritura o los vértices, o carga el plano en DWG o DXF.'})
    elif not any(e['kind'].startswith('calle') for e in brief.get('edges') or []):
        out.append({'key': 'street', 'ask': '¿Qué lado da a la calle? Tócalo en el dibujo.'})
    if not p.get('kind'):
        out.append({'key': 'kind', 'ask': '¿Qué quieres proyectar: departamentos o casas? ¿Cuántas viviendas?'})
    if not brief.get('region') and not brief.get('angle_deg'):
        out.append({'key': 'region', 'ask': '¿En qué comuna está? De ahí sale la rasante.'})
    return out


def clean(brief):
    """Only the keys the calculation takes."""
    keys = ('lot', 'edges', 'ground', 'region', 'angle_deg', 'limits', 'programme', 'north_deg', 'source', 'density_viv_ha', 'area_m2', 'relief', 'relief_kind', 'style')
    return {k: brief[k] for k in keys if brief.get(k) is not None}


def read(text, brief=None):
    """Everything a text adds to the brief."""
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError('El texto es demasiado largo. Pega sólo los deslindes, el programa y las normas.')
    brief, found, warning, lot = dict(brief or {}), facts(text) + slope(text), '', None
    try:
        lot = site_lot.read(text)
    except ValueError as exc:
        warning = str(exc)
    if lot:
        # A table of corners is not prose: its numbers say nothing about the programme.
        found = [f for f in found if not (f['key'] == 'unit_m2' and lot['area_m2'] == f['value'])]
        area = lot['area_m2'] or _area(lot['shapes'][0])
        found.append({'key': 'lot', 'label': LABELS['lot'], 'value': None, 'quote': lot['quote'], 'shown': f"{comma(area)} m², {len(lot['shapes'][0])} vértices"})
    brief = merge(brief, found)
    if lot:
        brief = with_lot(brief, lot)
    told = next((f['value'] for f in found if f['key'] == 'slope'), brief.get('slope'))
    if told:  # it waits for the lot when it comes first
        if lot:
            lot['shapes'] = [site_relief.plane(s, *told, brief.get('north_deg')) for s in lot['shapes']]
        brief = sloped(brief, *told) if brief.get('lot') else {**brief, 'slope': told}
    return {'brief': brief, 'found': [f for f in found if f['key'] != 'parking_total'], 'shapes': lot['shapes'] if lot and len(lot['shapes']) > 1 else None, 'notes': lot['notes'] if lot else [], 'warning': warning, 'missing': missing(brief)}


def _area(points):
    from shapely.geometry import Polygon
    return Polygon([p[:2] for p in points]).area


def document(blob, name):
    """Text of a PDF or plain file, every page."""
    if blob[:5] != b'%PDF-':
        try:
            return blob.decode('utf-8-sig')
        except UnicodeDecodeError:
            return blob.decode('cp1252', errors='replace')
    import fitz
    try:
        with fitz.open(stream=io.BytesIO(blob), filetype='pdf') as doc:
            text = '\n'.join(page.get_text() for page in doc)
    except Exception as exc:
        raise ValueError('No se pudo abrir este PDF.') from exc
    if len(text.strip()) < 40:
        raise ValueError('Este PDF es una imagen escaneada y no trae texto. Copia en la conversación los deslindes, el programa y las normas.')
    if len(text) > MAX_TEXT:
        raise ValueError('El documento es demasiado largo para leerlo completo. Carga sólo las páginas del terreno, el programa y las normas.')
    return text
