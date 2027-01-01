"""Occupancy load of a set, following the table of OGUC article 4.2.4.

Dwellings are counted per unit on their useful area. Everything else is counted
per room, on its interior area, without circulation, bathrooms or kitchens
(MINVU circular DDU 137). A use is only proposed from the room's name: the
person can change it, and a room without a use leaves the total open.
"""
import csv
import io
import math
import re
import unicodedata

from app.core.drawing_areas import number

# key: (group, destination as named by the article, m2 per person)
USES = {
    'oficinas': ('Oficinas', 'Oficinas', 10),
    'venta_principal': ('Comercio', 'Salas de venta, niveles -1, 1 y 2', 3),
    'venta_otros': ('Comercio', 'Salas de venta, otros pisos', 5),
    'supermercado': ('Comercio', 'Supermercados, área de público', 3),
    'supermercado_trastienda': ('Comercio', 'Supermercados, trastienda', 15),
    'mercado': ('Comercio', 'Mercados y ferias, área de público', 1),
    'mercado_puestos': ('Comercio', 'Mercados y ferias, puestos de venta', 4),
    'mall_acceso': ('Mall', 'Locales, niveles con acceso exterior', 10),
    'mall_acceso_pasillos': ('Mall', 'Pasillos, niveles con acceso exterior', 5),
    'mall_otros': ('Mall', 'Locales, otros niveles', 14),
    'mall_otros_pasillos': ('Mall', 'Pasillos, otros niveles', 7),
    'mall_comidas': ('Mall', 'Patios de comida y áreas con mesas', 1),
    'educacion_salones': ('Educación', 'Salones, auditorios', .5),
    'educacion_multiple': ('Educación', 'Salas de uso múltiple, casino', 1),
    'educacion_clases': ('Educación', 'Salas de clase', 1.5),
    'educacion_camarines': ('Educación', 'Camarines, gimnasios', 4),
    'educacion_talleres': ('Educación', 'Talleres, laboratorios, bibliotecas', 5),
    'educacion_oficinas': ('Educación', 'Oficinas administrativas', 7),
    'educacion_cocina': ('Educación', 'Cocina', 15),
    'hospital_ambulatorio': ('Hospitales y clínicas', 'Servicios ambulatorios y diagnóstico', 6),
    'hospital_habitaciones': ('Hospitales y clínicas', 'Sector de habitaciones', 8),
    'hospital_oficinas': ('Hospitales y clínicas', 'Oficinas administrativas', 10),
    'hospital_internos': ('Hospitales y clínicas', 'Tratamiento a pacientes internos', 20),
    'consultorio_espera': ('Consultorios', 'Salas de espera', .8),
    'consultorio_consultas': ('Consultorios', 'Consultas', 3),
    'espectadores_pie': ('Otros', 'Espectáculos, espectadores de pie', .25),
    'capilla_discoteca': ('Otros', 'Capillas, discotecas', .5),
    'reuniones': ('Otros', 'Salones de reuniones', .8),
    'bar_cafeteria': ('Otros', 'Público en bares, cafeterías, pubs', 1),
    'restaurante': ('Otros', 'Restaurantes (comedores), salones de juego', 1.5),
    'exposicion': ('Otros', 'Salas de exposición', 3),
    'hogar_ninos': ('Otros', 'Hogares de niños', 3),
    'gimnasio': ('Otros', 'Gimnasios, academias de danza', 4),
    'hogar_ancianos': ('Otros', 'Hogares de ancianos', 6),
    'estacionamiento': ('Otros', 'Estacionamientos de uso común o públicos', 16),
    'hotel': ('Otros', 'Hoteles', 18),
    'bodega': ('Otros', 'Bodegas, archivos', 40),
}
NO_LOAD, DWELLING = 'no_suma', 'vivienda'
SPECIAL = {NO_LOAD: 'Circulación, baño o cocina', DWELLING: 'Parte de una vivienda'}
MODES = ('auto', 'vivienda', 'recintos')
MAX_ROOMS, MAX_UNITS, TABLE_ROWS, ROW, WIDTH = 1500, 300, 30, 5.6, 168

# First match wins. Words are compared without accents, in Spanish and English.
NAMES = [(re.compile(r'\b(?:' + words + r')\b'), use) for words, use in (
    (r'dormitorios?|dorm|living|sala de estar|estar|suite|bedroom|walk in closet|closet|escritorio|pieza', DWELLING),
    (r'banos?|wc|toilettes?|ss ?hh|servicios? higienicos?|aseo|lavadero|logia|pasillos?|circulacion(?:es)?|hall|vestibulo|acceso|escaleras?|ascensor(?:es)?|shaft|ductos?|corridor|stairs?|bathroom|restroom|toilet|lobby|cocinas?|kitchenette|kitchen', NO_LOAD),
    (r'salas? de espera|espera', 'consultorio_espera'),
    (r'salas? de clases?|aulas?|classroom', 'educacion_clases'),
    (r'reunion(?:es)?|directorio|meeting(?: room)?', 'reuniones'),
    (r'consultas?|box(?: medico)?', 'consultorio_consultas'),
    (r'laboratorios?|bibliotecas?', 'educacion_talleres'),
    (r'auditorio|aula magna', 'educacion_salones'),
    (r'restaurante?|salon comedor', 'restaurante'),
    (r'cafeteria|bar|pub', 'bar_cafeteria'),
    (r'gimnasio|gym', 'gimnasio'),
    (r'showroom|exposicion(?:es)?', 'exposicion'),
    (r'bodegas?|archivos?|storage', 'bodega'),
    (r'estacionamientos?|parking', 'estacionamiento'),
    (r'salas? de ventas?|tienda|local comercial|locales comerciales', 'venta'),
    (r'oficinas?|gerencia|office|open ?plan|planta libre', 'oficinas'),
)]
HOME = re.compile(r'\b(?:dormitorios?|dorm|bedroom)\b')
KITCHEN = re.compile(r'^(?:cocina|kitchen|kitchenette)\b')
# What an office, shop, school or clinic has and a house does not.
PUBLIC = {'consultorio_espera', 'educacion_clases', 'reuniones', 'consultorio_consultas', 'educacion_salones', 'restaurante', 'bar_cafeteria', 'exposicion', 'venta'}


def plain(value):
    value = unicodedata.normalize('NFD', str(value or '').lower())
    return ' '.join(re.sub(r'[^a-z0-9ñ]+', ' ', ''.join(c for c in value if not unicodedata.combining(c))).split())


def guess(name):
    return next((use for words, use in NAMES if words.search(plain(name))), None)


def validate(raw):
    """Choices of the person: {mode, rooms: {id: use | {seats}}, units: [m2]}."""
    bad = ValueError('Los datos de la carga de ocupación no son válidos.')
    if not isinstance(raw, dict) or set(raw) - {'mode', 'rooms', 'units'}:
        raise bad
    mode, rooms, units = raw.get('mode', 'auto'), raw.get('rooms', {}), raw.get('units', [])
    if not isinstance(mode, str) or mode not in MODES or not isinstance(rooms, dict) or len(rooms) > MAX_ROOMS or not isinstance(units, list) or len(units) > MAX_UNITS:
        raise bad
    for key, use in rooms.items():
        seats = isinstance(use, dict) and set(use) == {'seats'} and type(use['seats']) is int and 0 < use['seats'] <= 100000
        if len(key) > 64 or not seats and not (isinstance(use, str) and (use in USES or use in SPECIAL)):
            raise bad
    if not all(type(v) in (int, float) and math.isfinite(v) and 5 <= v <= 10000 for v in units):
        raise ValueError('La superficie útil de cada vivienda debe estar entre 5 y 10.000 m².')
    return {'mode': mode, 'rooms': rooms, 'units': units}


def dwelling_factor(area):
    return 15 if area <= 60 else 20 if area <= 140 else 30


def dwelling_name(area):
    return 'Vivienda de hasta 60 m²' if area <= 60 else 'Vivienda de más de 60 y hasta 140 m²' if area <= 140 else 'Vivienda de más de 140 m²'


def floor_numbers(floors):
    """1 for the first floor at or above the ground, -1 for the first below it."""
    ground = [n for n, f in enumerate(floors) if f['z'] >= -.5]
    first = ground[0] if ground else len(floors)
    return [n - first + 1 if n >= first else n - first for n in range(len(floors))]


def schedule(areas, choices):
    floors, chosen = areas['floors'], choices['rooms']
    known = {r['id'] for f in floors for r in f['rooms']}
    if set(chosen) - known:
        raise ValueError('Un uso elegido corresponde a un recinto que no está en este modelo. Vuelve a dibujar el juego.')
    guesses = [guess(r['name']) for f in floors for r in f['rooms']]
    storeys = [s for f, s in zip(floors, floor_numbers(floors)) for _ in f['rooms']]
    public = PUBLIC & set(guesses)
    guesses = [('venta_principal' if s in (-1, 1, 2) else 'venta_otros') if g == 'venta' else g for g, s in zip(guesses, storeys)]
    proposed = {r['id']: g for r, g in zip((r for f in floors for r in f['rooms']), guesses)}
    names = [plain(r['name']) for f in floors for r in f['rooms']]
    kitchens = sum(bool(KITCHEN.search(n)) for n in names)
    home = any(HOME.search(n) for n in names) and not public
    mode = choices['mode']
    if mode == 'auto':
        mode = 'vivienda' if home and kitchens <= 1 and not choices['units'] and not chosen else 'recintos'
    out = {'article': 'OGUC 4.2.4', 'mode': mode, 'automatic': choices['mode'] == 'auto', 'floors': [], 'units': [], 'pending': [], 'load': None, 'persons': None,
           'proposed': proposed,
           'uses': [{'key': k, 'group': g, 'name': n, 'm2_per_person': v} for k, (g, n, v) in USES.items()]}
    if mode == 'vivienda':
        areas_m2 = choices['units'] or ([areas['gross_m2']] if areas['gross_m2'] else [])
        if not areas_m2:
            out['pending'].append('falta la superficie útil de la vivienda')
    else:
        areas_m2 = choices['units']
        dwelling = 0
        for level in floors:
            rows = []
            for room in level['rooms']:
                own = chosen.get(room['id'])
                use = own or proposed[room['id']]
                row = {'id': room['id'], 'number': room['number'], 'name': room['name'], 'm2': room['m2'], 'use': use, 'chosen': own is not None, 'destination': None, 'm2_per_person': None, 'load': None}
                if isinstance(use, dict):
                    row.update(use='asientos', destination='Asientos fijos', load=float(use['seats']))
                elif use in USES:
                    row.update(destination=USES[use][1], m2_per_person=USES[use][2], load=round(room['m2'] / USES[use][2], 2))
                elif use in SPECIAL:
                    row.update(destination=SPECIAL[use], load=0.)
                    dwelling += use == DWELLING
                rows.append(row)
            missing = sum(r['load'] is None for r in rows)
            if missing:
                out['pending'].append(f"falta el uso de {missing} {'recinto' if missing == 1 else 'recintos'} en {level['level']}")
            out['floors'].append({'level': level['level'], 'rooms': rows, 'load': None if missing else round(sum(r['load'] for r in rows), 2)})
        if dwelling and not areas_m2:
            out['pending'].append('falta la superficie útil de cada vivienda')
        if not any(f['rooms'] for f in out['floors']) and not areas_m2:
            out['pending'].append('no hay recintos reconocibles')
    out['units'] = [{'m2': round(v, 2), 'destination': dwelling_name(v), 'm2_per_person': dwelling_factor(v), 'load': round(v / dwelling_factor(v), 2)} for v in areas_m2]
    if not out['pending']:
        out['load'] = round(sum(f['load'] for f in out['floors']) + sum(u['load'] for u in out['units']), 2)
        out['persons'] = math.ceil(out['load'] - 1e-9)  # part of a person takes a whole place
    return out


def factor(value):
    return '' if value is None else f'{value:g}'.replace('.', ',')


def table_rows(load):
    """(kind, number, name, destination, m2, factor, persons) in reading order."""
    rows = []
    if load['units']:
        rows.append(('floor', '', 'Viviendas, superficie útil' if len(load['units']) > 1 else 'Vivienda, superficie útil', '', '', '', ''))
        rows += [('room', '', f'Vivienda {n}' if len(load['units']) > 1 else 'Vivienda', u['destination'], number(u['m2']), factor(u['m2_per_person']), number(u['load'])) for n, u in enumerate(load['units'], 1)]
    for floor in load['floors']:
        if not floor['rooms']:
            continue
        rows.append(('floor', '', floor['level'], '', '', '', ''))
        for r in floor['rooms']:
            quiet = r['use'] in SPECIAL
            rows.append(('note' if quiet else 'room', r['number'] if r['number'] != r['name'] else '', r['name'], r['destination'] or 'Uso por definir', number(r['m2']), factor(r['m2_per_person']), '-' if r['load'] is None or quiet else number(r['load'])))
        rows.append(('sum', '', 'Carga del piso', '', '', '', '-' if floor['load'] is None else number(floor['load'])))
    rows.append(('total', '', 'Carga de ocupación total, en personas', '', '', '', 'por definir' if load['persons'] is None else str(load['persons'])))
    return rows


def tables(load, scale, new):
    """The table as drawings on paper, split when it is long. new(title) makes one."""
    chunks, chunk, header = [], [], None
    for row in table_rows(load):
        if row[0] == 'floor':
            header = row
        if len(chunk) >= TABLE_ROWS and row[0] not in ('sum', 'total'):
            chunks.append(chunk)
            chunk = [] if row[0] == 'floor' or header is None else [('floor', '', header[2] + ' (continúa)', '', '', '', '')]
        chunk.append(row)
    chunks.append(chunk)
    out, k = [], scale / 1000
    for n, chunk in enumerate(chunks, 1):
        d = new('Carga de ocupación' + (f' ({n} de {len(chunks)})' if len(chunks) > 1 else ''))
        y = 0.
        for value, x, align in (('N°', 0, 'left'), ('Recinto', 16, 'left'), ('Destino según OGUC 4.2.4', 62, 'left'), ('m²', 132, 'right'), ('m²/persona', 150, 'right'), ('Personas', WIDTH, 'right')):
            d.text(value, (x * k, 0), 1.8, align, 'A-NIVEL')
        for kind, code, name, use, area, each, persons in chunk:
            strong, title = kind in ('floor', 'sum', 'total'), kind in ('floor', 'total')
            y -= ROW * (1.5 if title else 1)
            layer, size = 'A-NIVEL' if kind == 'note' else 'A-TEXTO', 3 if title else 2.3
            d.text(code[:10], (0, y * k), 2.3, 'left', 'A-NIVEL')
            d.text(name[:60 if strong else 27], ((0 if title else 16) * k, y * k), size, 'left', layer)
            d.text(use[:44], (62 * k, y * k), 2.3, 'left', layer)
            d.text(area, (132 * k, y * k), 2.3, 'right', layer)
            d.text(each, (150 * k, y * k), 2.3, 'right', layer)
            d.text(persons, (WIDTH * k, y * k), size, 'right', layer)
            d.path('A-TEXTO' if strong else 'A-NIVEL', [(0, (y - 1.7) * k), (WIDTH * k, (y - 1.7) * k)])
        out.append(d)
    return out


def as_csv(load):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';', lineterminator='\r\n')
    safe = lambda v: "'" + v if v[:1] in ('=', '+', '@', '\t') or v[:1] == '-' and len(v) > 1 else v
    writer.writerow(['Piso', 'Número', 'Recinto', 'Destino OGUC 4.2.4', 'Superficie m²', 'm² por persona', 'Personas'])
    floor = ''
    for kind, code, name, use, area, each, persons in table_rows(load):
        if kind == 'floor':
            floor = name
            continue
        writer.writerow(['Total' if kind == 'total' else safe(floor), safe(code), safe(name), use, area, each, persons])
    return out.getvalue().encode('utf-8-sig')
