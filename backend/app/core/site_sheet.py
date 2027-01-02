"""Site plan of the set: the building on its lot, distances and height planes.

The lot, the kind of each side, the natural ground and the planning figures are
declared by the architect. The table of article 2.6.3 of the OGUC is applied as
published; what nobody declared is shown as missing, never assumed.
"""
import csv
import io
import math

from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import unary_union

from app.core.drawing_dimensions import upright

SNAPSHOT = '2026-10-02'
SOURCE = 'https://www.bcn.cl/leychile/navegar?idNorma=8201&idVersion=2026-10-02'
KINDS = {'vecino': 'Vecino', 'calle': 'Calle', 'calle_abierta': 'Calle sin línea oficial al frente', 'area_verde': 'Área verde pública', 'adosado': 'Adosado o pareado'}
# OGUC 2.6.3, table of maximum angles by region.
REGIONS = {name: angle for angle, names in ((80, ('Arica y Parinacota', 'Tarapacá', 'Antofagasta', 'Atacama')),
                                            (70, ('Coquimbo', 'Valparaíso', 'Metropolitana', "O'Higgins", 'Maule', 'Ñuble', 'Biobío', 'La Araucanía')),
                                            (60, ('Los Ríos', 'Los Lagos', 'Aysén', 'Magallanes'))) for name in names}
# OGUC 2.6.3, table of distances: up to 3,5 m, up to 7 m, above.
MINIMUM, MINIMUM_OPENINGS = (1.4, 2.5, 4.), 3.
BANDS = ('Hasta 3,5 m de altura', 'Entre 3,5 y 7 m', 'Sobre 7 m')
SCALES = (100, 200, 500, 1000, 2000)
# What else stands on the lot, declared as outlines: it is drawn, not measured against the rules.
AREAS = ('estacionamiento', 'accesible', 'franja', 'calle_interior', 'edificio')
ACCESS = {'peatonal': 'Acceso peatonal', 'vehicular': 'Acceso vehicular'}
INK, GREY, RED = (.09, .1, .11), (.42, .44, .46), (.72, .2, .13)
LAYERS = {
    'A-DESLINDE': (.5, INK, 7, (9, 1.6, 1, 1.6)), 'A-LINEA-OFICIAL': (.35, INK, 7, (7, 1.8)), 'A-EJE-CALLE': (.13, GREY, 8, (9, 1.6, 1, 1.6)),
    'A-ANTEJARDIN': (.18, INK, 7, (2, 1.4)), 'A-SILUETA': (.35, INK, 7, None), 'A-TERRENO': (.4, INK, 7, None), 'A-TERRENO-NATURAL': (.25, INK, 7, (4, 1.6)), 'A-RASANTE': (.3, RED, 1, None),
    'A-CURVA-NIVEL': (.09, GREY, 8, None), 'A-CURVA-MAESTRA': (.18, GREY, 8, None), 'A-ESTACIONAMIENTO': (.18, INK, 7, None), 'A-CALLE-INTERIOR': (.25, GREY, 8, None),
}


def validate(raw):
    """Clean site options; ValueError with a message for the person."""
    if raw is None:
        return None
    keys = {'lot', 'edges', 'ground', 'angle_deg', 'region', 'single_family', 'limits', 'accesses', 'source', 'areas', 'relief'}
    if not isinstance(raw, dict) or set(raw) - keys:
        raise ValueError('Datos del terreno no válidos.')
    number = lambda v, low, high: type(v) in (int, float) and math.isfinite(v) and low <= v <= high
    lot, edges, ground = raw.get('lot'), raw.get('edges'), raw.get('ground')
    if not isinstance(lot, list) or not 3 <= len(lot) <= 40:
        raise ValueError('El terreno necesita entre 3 y 40 vértices.')
    size = 3 if ground == 'vertices' else 2
    if any(not isinstance(p, list) or len(p) not in (2, 3) or len(p) < size or not all(number(v, -1e7, 1e7) for v in p) for p in lot):
        raise ValueError('Cada vértice del terreno necesita sus coordenadas X e Y en metros' + (', y su nivel.' if size == 3 else '.'))
    if any(math.dist(p[:2], q[:2]) < .05 for p, q in zip(lot, lot[1:] + lot[:1])):
        raise ValueError('Dos vértices seguidos del terreno están en el mismo punto.')
    shape = Polygon([p[:2] for p in lot])
    if not shape.is_valid or not 10 <= shape.area <= 1e6:
        raise ValueError('Los vértices no forman un terreno cerrado. Revisa su orden.')
    if ground not in ('model', 'vertices') and not number(ground, -1e4, 1e4):
        raise ValueError('Falta el nivel de suelo natural.')
    if not isinstance(edges, list) or len(edges) != len(lot):
        raise ValueError('Indica con qué limita cada lado del terreno.')
    clean = []
    for i, row in enumerate(edges):
        if not isinstance(row, dict) or set(row) - {'kind', 'width_m', 'setback_m'} or row.get('kind') not in KINDS:
            raise ValueError(f'Indica con qué limita el lado {name(i, len(lot))} del terreno.')
        if row.get('width_m') is not None and (row['kind'] != 'calle' or not number(row['width_m'], .5, 1000)):
            raise ValueError(f'Revisa el ancho entre líneas oficiales del lado {name(i, len(lot))}.')
        if row.get('setback_m') is not None and not number(row['setback_m'], 0, 1000):
            raise ValueError(f'Revisa el retiro declarado del lado {name(i, len(lot))}.')
        clean.append({'kind': row['kind'], 'width_m': row.get('width_m'), 'setback_m': row.get('setback_m')})
    region, angle = raw.get('region') or None, raw.get('angle_deg')
    if region is not None and region not in REGIONS:
        raise ValueError('Región no reconocida.')
    if angle is not None and not number(angle, 1, 89):
        raise ValueError('La rasante debe estar entre 1 y 89 grados.')
    limits = raw.get('limits') or {}
    bounds = {'occupancy_pct': (0, 100), 'far': (0, 1000), 'height_m': (0, 1000)}
    if not isinstance(limits, dict) or set(limits) - set(bounds) or any(v is not None and not number(v, *bounds[k]) for k, v in limits.items()):
        raise ValueError('Revisa los valores declarados del plan regulador.')
    accesses = raw.get('accesses') or []
    if not isinstance(accesses, list) or len(accesses) > 10 or any(not isinstance(a, dict) or set(a) != {'edge', 'at_m', 'kind'} or a['kind'] not in ACCESS or type(a['edge']) is not int
                                                                  or not 0 <= a['edge'] < len(lot) or not number(a['at_m'], 0, 1e4) for a in accesses):
        raise ValueError('Revisa los accesos del terreno.')
    for a in accesses:
        p, q = lot[a['edge']], lot[(a['edge'] + 1) % len(lot)]
        if not clean[a['edge']]['kind'].startswith('calle') or a['at_m'] > math.dist(p[:2], q[:2]):
            raise ValueError(f"El acceso del lado {name(a['edge'], len(lot))} debe quedar sobre un lado que da a la calle, dentro de su largo.")
    if not isinstance(raw.get('single_family', False), bool) or not isinstance(raw.get('source', ''), str) or len(raw.get('source', '')) > 120:
        raise ValueError('Datos del terreno no válidos.')
    areas = raw.get('areas') or []
    ring = lambda v: isinstance(v, list) and 3 <= len(v) <= 400 and all(isinstance(p, list) and len(p) == 2 and all(number(n, -1e7, 1e7) for n in p) for p in v)
    if not isinstance(areas, list) or len(areas) > 3000:
        raise ValueError('Datos del conjunto no válidos.')
    for a in areas:
        built = {'footprint_m2', 'built_m2'}
        if not isinstance(a, dict) or a.get('kind') not in AREAS or set(a) - {'kind', 'ring', 'label', *built} or not ring(a.get('ring')) or not isinstance(a.get('label', ''), str) or len(a.get('label', '')) > 60 or (
                a['kind'] == 'edificio' and not all(number(a.get(k), 0, 1e6) for k in built)):
            raise ValueError('Datos del conjunto no válidos.')
    relief = raw.get('relief') or []
    if relief:
        if ground != 'vertices':
            raise ValueError('El relieve necesita el nivel de cada vértice del terreno.')
        from app.core.site_relief import check
        relief = check(relief)
    return {'lot': [[float(v) for v in p[:size]] for p in lot], 'edges': clean, 'ground': ground, 'region': region, 'declared_angle': angle is not None,
            'angle_deg': angle if angle is not None else REGIONS.get(region), 'single_family': raw.get('single_family', False),
            'limits': {k: v for k, v in limits.items() if v is not None}, 'accesses': accesses, 'source': ' '.join(raw.get('source', '').split()), **({'areas': areas} if areas else {}), **({'relief': relief} if relief else {})}


def name(i, count):
    return f'{i + 1}-{(i + 1) % count + 1}'


def comma(value, digits=2):
    return f'{value:.{digits}f}'.replace('.', ',')


def level(value, digits=2):
    text = comma(abs(value), digits)
    return ('±' if not float(text.replace(',', '.')) else '+' if value > 0 else '-') + text


def degrees(value):
    return comma(value, 0 if value == int(value) else 1) + '°'


def figures(site, options, areas):
    """Every comparison of the sheet: what is asked, what was measured, and the difference."""
    count, sides = len(site['lot']), []
    for edge, row in zip(site['edges'], options['edges']):
        rows, notes = [], []
        street = row['kind'].startswith('calle')
        found = [b for b in edge['bands'] if b]
        nearest = min(found, key=lambda b: b['distance_m'], default=None)
        ask = lambda label, need, got, origin: rows.append({'label': label, 'required': need, 'measured': got['distance_m'], 'difference': round(got['distance_m'] - need, 4) if need is not None else None, 'origin': origin, 'element': got['element'], 'what': 'distance'})
        if row['kind'] in ('vecino', 'area_verde'):
            local = row['setback_m'] or 0
            if edge['openings']:
                need = max(MINIMUM_OPENINGS, local)
                ask('Fachada con vano', need, edge['openings'], 'OGUC 2.6.3' if need == MINIMUM_OPENINGS else 'Declarado')
            for label, minimum, band in zip(BANDS, MINIMUM, edge['bands']):
                if band:
                    need = max(minimum, local)
                    ask(label, need, band, 'OGUC 2.6.3' if need == minimum else 'Declarado')
        elif nearest:
            ask('Antejardín' if street and row['setback_m'] is not None else 'Distancia a la línea oficial' if street else 'Distancia medida', row['setback_m'], nearest, 'Declarado' if row['setback_m'] is not None else '')
        plane = edge['plane']
        if plane:
            rows.append({'label': f"Rasante {degrees(plane['angle_deg'])}, cota en el punto crítico", 'required': plane['allowed_z'], 'measured': plane['at'][2], 'difference': plane['margin_m'],
                         'origin': 'Declarado' if options['declared_angle'] else 'OGUC 2.6.3', 'element': plane['element'], 'what': 'plane'})
        elif row['kind'] == 'adosado':
            notes.append('Adosamiento o pareo: no se evalúa (OGUC 2.6.1 y 2.6.2)')
        elif row['kind'] == 'calle_abierta' or (row['width_m'] or 0) > 100:
            notes.append('Sin rasante en este frente (OGUC 2.6.3)')
        elif options['angle_deg'] is None:
            notes.append('Rasante sin evaluar: falta el ángulo')
        elif row['kind'] == 'calle':
            notes.append('Rasante sin evaluar: falta el ancho entre líneas oficiales')
        if nearest and nearest['distance_m'] < -.005:
            notes.append(f"El edificio sobrepasa este lado en {comma(-nearest['distance_m'])} m")
        sides.append({'side': name(edge['index'], count), 'kind': row['kind'], 'length_m': round(edge['length_m'], 2), 'rows': rows, 'notes': notes, 'nearest': nearest})
    limits = options['limits']
    first = next((f['gross_m2'] for f in areas['floors']), None)
    ratio = lambda v: None if v is None else round(v / site['area_m2'], 4)
    others = [a for a in options.get('areas', ()) if a['kind'] == 'edificio']  # the rest of the group counts on the same lot
    first = first if first is None else first + sum(a['footprint_m2'] for a in others)
    built = areas['gross_m2'] if areas['gross_m2'] is None else areas['gross_m2'] + sum(a['built_m2'] for a in others)
    whole = [('Superficie del predio, m²', None, site['area_m2']),
             ('Ocupación de suelo, %', limits.get('occupancy_pct'), None if first is None else ratio(first * 100)),
             ('Constructibilidad', limits.get('far'), ratio(built)),
             ('Altura máxima, m', limits.get('height_m'), site['height_without_chimneys']['over_ground_m'])]
    return {'sides': sides, 'whole': [{'label': a, 'required': b, 'measured': c, 'difference': None if b is None or c is None else round(b - c, 4)} for a, b, c in whole]}


def off(row):
    return row['difference'] is not None and row['difference'] < -.0049


def bends(site, options):
    """Runs of sides that follow one curved street: same declared figures and less than 35 degrees between them."""
    ring, rows, count = site['lot'], options['edges'], len(site['lot'])
    way = [math.atan2(ring[(i + 1) % count][1] - ring[i][1], ring[(i + 1) % count][0] - ring[i][0]) for i in range(count)]
    follows = lambda i, j: rows[i]['kind'].startswith('calle') and rows[i] == rows[j] and abs(math.remainder(way[j] - way[i], math.tau)) < math.radians(35)
    start = next((i for i in range(count) if not follows(i - 1, i)), 0)
    runs = []
    for i in ((start + n) % count for n in range(count)):
        if runs and follows(runs[-1][-1], i):
            runs[-1].append(i)
        else:
            runs.append([i])
    return runs


def plan(site, options, view, roof, model, scale, new, width):
    """The lot from above, squared to the building like every plan of the set."""
    k, count = scale / 1000, len(site['lot'])
    d = new('Emplazamiento', 'site', scale)
    lot, ring = Polygon(site['lot']), site['lot']
    for outline in roof['outline']:
        d.fill('A-SUPERFICIE', [outline])
        d.path('A-SILUETA', outline[:-1], True)
    for rings in view['floor']['contour']:
        d.path('A-PROYECCION', rings[0][:-1], True)

    def turned(value, at, size, angle, layer='A-TEXTO'):
        d.turned.append((layer, value, tuple(at), size, angle))
    gap = lambda i: min((b['distance_m'] for b in site['edges'][i]['bands'] if b), default=math.inf)
    bent, lead, closest = set(), set(), set()  # a curved street is labelled once and dimensioned where the building is nearest
    for run in bends(site, options):
        lead.add(max(run, key=lambda i: site['edges'][i]['length_m']))
        closest.add(min(run, key=gap))
        if len(run) > 1:
            bent.update(run)
            setback = options['edges'][run[0]]['setback_m']
            if setback:
                street = LineString([ring[run[0]], *(ring[(i + 1) % count] for i in run)])
                line = street.buffer(setback, cap_style='flat', join_style='mitre').boundary.intersection(lot.buffer(-.01)).difference(street.buffer(setback - .01))
                for g in getattr(line, 'geoms', [line]):
                    if g.geom_type == 'LineString' and g.length > .1:
                        d.path('A-ANTEJARDIN', list(g.coords))
    relief(d, site.get('contours') or (), [Polygon(o) for o in roof['outline']] + others(options.get('areas', ()), model['angle_deg']), k)
    group(d, options.get('areas', ()), model['angle_deg'], k)
    for i, (edge, row, inward) in enumerate(zip(site['edges'], options['edges'], site['inward'])):
        a, b = ring[i], ring[(i + 1) % count]
        street = row['kind'].startswith('calle')
        d.path('A-LINEA-OFICIAL' if street else 'A-DESLINDE', [a, b])
        t = ((b[0] - a[0]) / edge['length_m'], (b[1] - a[1]) / edge['length_m'])
        at = lambda s, out: (a[0] + t[0] * s - inward[0] * out, a[1] + t[1] * s - inward[1] * out)
        angle = math.degrees(math.atan2(t[1], t[0]))
        angle = upright(angle)
        d.aligned.append((a, b, tuple(-v for v in inward), 9))
        label = f"{name(i, count)}  {KINDS[row['kind']]}"
        middle = edge['length_m'] / 2
        turned(label, at(middle, 16 * k), 2.5, angle)
        on_axis = bool(edge['axis']) and row['width_m'] / 2 > 24 * k
        if edge['plane'] and not on_axis and i in lead:
            turned(f"Punto de aplicación de rasante {degrees(edge['plane']['angle_deg'])}, N.S.N. {level(edge['plane']['foot_z'])}", at(middle, 20.5 * k), 1.8, angle, 'A-NIVEL')
        if row['setback_m'] and street and i not in bent:
            line = LineString([at(-200, -row['setback_m']), at(edge['length_m'] + 200, -row['setback_m'])]).intersection(lot)
            for g in getattr(line, 'geoms', [line]):
                if g.geom_type == 'LineString' and g.length > .1:
                    d.path('A-ANTEJARDIN', list(g.coords))
                    p = g.interpolate(min(g.length / 2, 14 * k)) if g.project(Point(at(0, -row['setback_m']))) < g.length / 2 else g.interpolate(max(g.length / 2, g.length - 14 * k))
                    turned('Línea de edificación', (p.x + inward[0] * 1.9 * k, p.y + inward[1] * 1.9 * k), 1.8, angle, 'A-NIVEL')
        mark = lambda p: d.fill('A-RASANTE', [[(p[0] - t[0] * 1.3 * k, p[1] - t[1] * 1.3 * k), (p[0] + t[0] * 1.3 * k, p[1] + t[1] * 1.3 * k), (p[0] + inward[0] * 2.2 * k, p[1] + inward[1] * 2.2 * k)]])
        if edge['axis']:
            p, q = edge['axis']
            d.path('A-EJE-CALLE', [p, q])
            reach = row['width_m']
            if on_axis and i in lead:
                words = f"plicación de rasante {degrees(edge['plane']['angle_deg'])}, N.S.N. {level(edge['plane']['foot_z'])}"
                turned('Punto medio entre líneas oficiales, a' + words if edge['length_m'] > 120 * k else 'A' + words, ((p[0] + q[0]) / 2 - inward[0] * 2.4 * k, (p[1] + q[1]) / 2 - inward[1] * 2.4 * k), 1.8, angle, 'A-NIVEL')
            d.path('A-LINEA-OFICIAL', [at(0, reach), at(edge['length_m'], reach)])
            if i in lead:
                turned('Línea oficial al frente', at(middle, reach + 2.6 * k), 1.8, angle, 'A-NIVEL')
                end = edge['length_m'] - 5 * k
                d.aligned.append((at(end, 0), at(end, reach), t, 0))
            mark(at(middle, reach / 2))
        elif edge['plane']:
            mark(at(middle, 0))
        near = min((b for b in edge['bands'] if b), key=lambda b: b['distance_m'], default=None)
        if near and near['distance_m'] > .05 and i in closest:
            foot, point = edge['drawn']['foot'], edge['drawn']['at']
            d.aligned.append((tuple(foot), tuple(point), t, 0))
        x, y = a
        d.text(str(i + 1), (x + (inward[0] + site['inward'][i - 1][0]) * 2.4 * k, y + (inward[1] + site['inward'][i - 1][1]) * 2.4 * k - 1.1 * k), 2.2)
        d.path('A-TEXTO', [(x + .8 * k * math.cos(n * math.pi / 6), y + .8 * k * math.sin(n * math.pi / 6)) for n in range(12)], True)
    for access in options['accesses']:
        i = access['edge']
        a, b, inward = ring[i], ring[(i + 1) % count], site['inward'][i]
        size = site['edges'][i]['length_m']
        t = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        p = (a[0] + t[0] * access['at_m'], a[1] + t[1] * access['at_m'])
        half = 2.2 if access['kind'] == 'vehicular' else 1.5
        d.path('A-TEXTO', [(p[0] - inward[0] * 6 * k, p[1] - inward[1] * 6 * k), (p[0] + inward[0] * 1 * k, p[1] + inward[1] * 1 * k)])
        d.fill('A-TEXTO', [[(p[0] + inward[0] * 4 * k, p[1] + inward[1] * 4 * k), (p[0] + t[0] * half * k, p[1] + t[1] * half * k), (p[0] - t[0] * half * k, p[1] - t[1] * half * k)]])
        angle = math.degrees(math.atan2(t[1], t[0]))
        turned(ACCESS[access['kind']], (p[0] + inward[0] * 6.4 * k, p[1] + inward[1] * 6.4 * k), 1.8, upright(angle))
    x0, y0, x1, y1 = Polygon(max(roof['outline'], key=lambda o: Polygon(o).area)).bounds if roof['outline'] else lot.bounds
    every = MultiPoint([p for o in roof['outline'] for p in o])
    if not every.is_empty:  # the whole silhouette, dimensioned inside itself
        a0, b0, a1, b1 = every.bounds
        d.aligned += [((a0, b1), (a1, b1), (0, -1), 12), ((a1, b0), (a1, b1), (-1, 0), 12)]
    d.text(f"N.P.T. {level(view['level']['z'])}", ((x0 + x1) / 2, (y0 + y1) / 2), 2.5)
    d.text(f"Altura {comma(site['height_without_chimneys']['over_ground_m'])} m", ((x0 + x1) / 2, (y0 + y1) / 2 - 4.5 * k), 2.2, layer='A-NIVEL')
    if model['true_north']:
        turn = math.radians(model['angle_deg'])
        nx, ny = model['true_north']
        size = math.hypot(nx, ny)
        nx, ny = (nx * math.cos(turn) + ny * math.sin(turn)) / size, (-nx * math.sin(turn) + ny * math.cos(turn)) / size
        bounds = d.bounds(scale)
        c = (bounds[2] + 12 * k, bounds[3] - 12 * k)
        tip, tail = (c[0] + nx * 8 * k, c[1] + ny * 8 * k), (c[0] - nx * 8 * k, c[1] - ny * 8 * k)
        d.path('A-TEXTO', [tail, tip])
        d.fill('A-TEXTO', [[tip, (c[0] + ny * 2.6 * k, c[1] - nx * 2.6 * k), c]])
        d.text('N', (tip[0] + nx * 3.5 * k, tip[1] + ny * 3.5 * k - 1.25 * k), 3)
    return d


def others(areas, angle):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [Polygon([(x * c + y * s, -x * s + y * c) for x, y in a['ring']]) for a in areas if a['kind'] == 'edificio']


def relief(d, lines, bodies, k):
    """Contour lines of the natural ground, hidden under the buildings; the main ones carry their level."""
    solid = unary_union([b.buffer(0) for b in bodies]) if bodies else Polygon()
    only = not any(r['main'] for r in lines)
    for row in lines:
        main = row['main'] or only
        seen = LineString(row['line']).difference(solid)
        parts = [g for g in getattr(seen, 'geoms', [seen]) if g.geom_type == 'LineString' and g.length > 2 * k]
        for g in parts:
            d.path('A-CURVA-MAESTRA' if row['main'] else 'A-CURVA-NIVEL', list(g.coords))
        longest = max(parts, key=lambda g: g.length, default=None)
        if main and longest is not None and longest.length > 14 * k:
            at = longest.length * .12
            p, a, b = longest.interpolate(at), longest.interpolate(at - k), longest.interpolate(at + k)
            angle = upright(math.degrees(math.atan2(b.y - a.y, b.x - a.x)))
            d.turned.append(('A-NIVEL', comma(row['z']), (p.x - math.sin(math.radians(angle)) * 1.4 * k, p.y + math.cos(math.radians(angle)) * 1.4 * k), 1.6, angle))


def group(d, areas, angle, k):
    """Parking, inner streets and the other buildings, turned like the rest of the sheet."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    flat = lambda ring: [(x * c + y * s, -x * s + y * c) for x, y in ring]
    rings = [(a, flat(a['ring'])) for a in areas]
    lanes = [Polygon(r).buffer(.02, join_style='mitre') for a, r in rings if a['kind'] == 'calle_interior']
    if lanes:
        road = unary_union(lanes).buffer(-.02, join_style='mitre')
        for g in getattr(road, 'geoms', [road]):
            for line in (g.exterior, *g.interiors):
                d.path('A-CALLE-INTERIOR', list(line.coords)[:-1], True)
    count = 0
    for a, r in rings:
        if a['kind'] == 'edificio':
            d.fill('A-SUPERFICIE', [r])
            d.path('A-SILUETA', r, True)
            middle = Polygon(r).centroid
            sides = [(math.dist(p, q), p, q) for p, q in zip(r, r[1:] + r[:1])]
            _, p, q = max(sides)
            if a.get('label'):
                d.turned.append(('A-TEXTO', a['label'], (middle.x, middle.y), 2.5, upright(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])))))
        elif a['kind'] == 'franja':
            d.path('A-ESTACIONAMIENTO', r, True)
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = r[:4] if len(r) >= 4 else [*r, r[0]]
            d.path('A-ESTACIONAMIENTO', [(x0, y0), (x2, y2)])
            d.path('A-ESTACIONAMIENTO', [(x1, y1), (x3, y3)])
        elif a['kind'] != 'calle_interior':
            count += 1
            d.path('A-ESTACIONAMIENTO', r, True)
            middle, size = Polygon(r).centroid, min(1.8, 1.1 / k)
            d.text(f"{'A' if a['kind'] == 'accesible' else ''}{count}", (middle.x, middle.y - size * k / 2), size, layer='A-NIVEL')


def table(site, options, sums, scale, new, width):
    """What is asked against what was measured, side by side, in paper millimetres."""
    k = scale / 1000
    lines = [('head', 'Terreno', '', '', '', False)]
    for row in sums['whole']:
        digits = 1 if '%' in row['label'] else 2
        lines.append(('row', row['label'], '-' if row['required'] is None else comma(row['required'], digits), '-' if row['measured'] is None else comma(row['measured'], digits),
                      '' if row['difference'] is None else level(row['difference'], digits), off(row)))
    if not options['limits']:
        lines.append(('note', 'Sin valores del plan regulador declarados', '', '', '', False))
    areas = options.get('areas', ())
    others, cars = [a for a in areas if a['kind'] == 'edificio'], [a for a in areas if a['kind'] in ('estacionamiento', 'accesible')]
    if others:
        lines.append(('note', f"Ocupación y constructibilidad suman {'los otros ' + str(len(others)) + ' edificios' if len(others) > 1 else 'el otro edificio'} de la propuesta", '', '', '', False))
    if cars:
        lines.append(('row', 'Estacionamientos en superficie', '-', str(len(cars)), '', False))
        lines.append(('row', 'De ellos, accesibles (A en el plano)', '-', str(sum(a['kind'] == 'accesible' for a in cars)), '', False))
    for side in sums['sides']:
        lines.append(('head', f"Lado {side['side']}, {KINDS[side['kind']].lower()}, {comma(side['length_m'])} m", '', '', '', False))
        for row in side['rows']:
            show = level if row['what'] == 'plane' else comma
            lines.append(('row', row['label'], '-' if row['required'] is None else show(row['required']), show(row['measured']), '' if row['difference'] is None else level(row['difference']), off(row)))
        lines += [('note', note, '', '', '', 'sobrepasa' in note) for note in side['notes']]
    chunks, chunk = [], []
    for n, line in enumerate(lines):
        block = next((m for m in range(n + 1, len(lines)) if lines[m][0] == 'head'), len(lines)) - n if line[0] == 'head' else 0
        if chunk and line[0] == 'head' and len(chunk) + block > 42:
            chunks.append(chunk)
            chunk = []
        chunk.append(line)
    chunks.append(chunk)
    out, wide = [], 150
    for n, chunk in enumerate(chunks):
        d = new('Distanciamientos y rasantes' + (f' ({n + 1} de {len(chunks)})' if len(chunks) > 1 else ''), 'site', None, 'sin escala')
        columns, y = (102, 126, wide), 0.
        for label, x in zip(('Exigido o declarado', 'Proyecto', 'Diferencia'), columns):
            d.text(label, (x * k, 0), 1.8, 'right', 'A-NIVEL')
        for kind, label, need, got, gap, wrong in chunk:
            y -= 5.2 * (1.6 if kind == 'head' else 1)
            size, layer = (2.8, 'A-TEXTO') if kind == 'head' else (2.3, 'A-NIVEL' if kind == 'note' and not wrong else 'A-RASANTE' if wrong else 'A-TEXTO')
            d.text(label, ((0 if kind == 'head' else 5) * k, y * k), size, 'left', layer)
            for value, x in zip((need, got, gap), columns):
                if value:
                    d.text(value, (x * k, y * k), 2.3, 'right', layer)
            d.path('A-TEXTO' if kind == 'head' else 'A-NIVEL', [(0, (y - 1.6) * k), (wide * k, (y - 1.6) * k)])
        if n == len(chunks) - 1:
            angle = '' if options['angle_deg'] is None else f"Rasante de {degrees(options['angle_deg'])} " + ('declarada por el arquitecto.' if options['declared_angle'] else f"según la tabla regional ({options['region']}).")
            notes = ['Distancias mínimas de la tabla del artículo 2.6.3 de la OGUC, versión 02-10-2026.', angle,
                     'El plan regulador puede exigir más. Los valores declarados no se han verificado.' + (f" Fuente: {options['source']}." if options['source'] else ''),
                     'Medidas del modelo, sin contar aleros ni techumbres en volado en los distanciamientos.', 'No acredita cumplimiento normativo.']
            y -= 4
            for note in notes:
                for part in wrapped(note, 1.8, wide, width):
                    y -= 3.6
                    d.text(part, (0, y * k), 1.8, 'left', 'A-NIVEL')
        out.append(d)
    return out


def wrapped(text, size, wide, width):
    out, line = [], ''
    for word in text.split():
        if line and (width(line + ' ' + word, size) > wide):
            out.append(line)
            line = word
        else:
            line = (line + ' ' + word).strip()
    return out + ([line] if line else [])


def profile(site, options, row, scale, new, width):
    """Section of the lot seen along one side: silhouette, ground and height planes."""
    k, count = scale / 1000, len(site['lot'])
    sides = [(row['edge'], 0., 1)] + ([(row['opposite'], row['width_m'], -1)] if row['opposite'] is not None else [])
    title = 'Rasantes ' + ' y '.join(name(i, count) for i, _, _ in sides)
    d = new(title, 'rasantes', scale)
    for outline in row['outline']:
        d.fill('A-SUPERFICIE', [outline])
        d.path('A-SILUETA', outline[:-1], True)
    top = max(y for o in row['outline'] for _, y in o)
    ground = row['ground']
    for i, x, way in sides:
        edge, given = site['edges'][i], options['edges'][i]
        plane = edge['plane']
        street = edge['axis'] is not None
        zero = given['width_m'] / 2 if street else 0.
        foot = plane['foot_z']
        slope = math.tan(math.radians(plane['angle_deg']))
        start = (x - way * zero, foot)
        height = max(top + 1.5 - foot, 4.)
        end = (start[0] + way * height / slope, foot + height)
        d.path('A-RASANTE', [start, end])
        d.fill('A-RASANTE', [[(start[0] - 1.1 * k, start[1] - 1.9 * k), (start[0] + 1.1 * k, start[1] - 1.9 * k), start]])
        d.text(f"{degrees(plane['angle_deg'])}", (start[0] + way * 8 * k, start[1] + 1.4 * k), 2.2, 'left' if way > 0 else 'right', 'A-RASANTE')
        d.path('A-LINEA-OFICIAL' if street else 'A-DESLINDE', [(x, foot - 6 * k), (x, top + 1.)])
        if street:
            far = x - way * given['width_m']
            d.path('A-EJE-CALLE', [(start[0], foot - 6 * k), (start[0], foot + 12 * k)])
            d.path('A-LINEA-OFICIAL', [(far, foot - 6 * k), (far, foot + 3.)])
            d.path('A-TERRENO', [(far - way * 1.5, foot), (x, foot)])
            d.text('Línea oficial', (x + way * 1.5 * k, top + 1. - 2 * k), 1.8, 'left' if way > 0 else 'right', 'A-NIVEL')
        spot = plane['at']
        px = x + way * (plane['distance_m'] - zero)
        d.path('A-RASANTE', [(px + 1. * k * math.cos(n * math.pi / 6), spot[2] + 1. * k * math.sin(n * math.pi / 6)) for n in range(12)], True)
        side, out = ('right', 1) if way > 0 else ('left', -1)
        for n, text in enumerate((f'Lado {name(i, count)}', f"Rasante sobre el punto crítico {level(plane['allowed_z'])}", f"Punto crítico {level(spot[2])}", f"Diferencia {level(plane['margin_m'])}")):
            d.text(text, (end[0] + out * 2 * k, end[1] + (13.5 - 3.6 * n) * k), 1.8 if n else 2.2, side, 'A-RASANTE' if n == 3 and plane['margin_m'] < 0 else 'A-TEXTO' if n in (0, 3) else 'A-NIVEL')
        near = min((b for b in edge['bands'] if b), key=lambda b: b['distance_m'], default=None)
        low = min(z for _, z in ground) - 8 * k
        if near and near['distance_m'] > .05:
            points = sorted([(x, low), (x + way * near['distance_m'], low)])
            d.aligned.append((points[0], points[1], (0, -1), 0))
        if street:
            points = sorted([(x, low), (start[0], low)])
            d.aligned.append((points[0], points[1], (0, -1), 0))
        d.text(f'N.S.N. {level(foot)}', (start[0] - way * 1.5 * k, foot + 1.2 * k), 1.8, 'right' if way > 0 else 'left', 'A-NIVEL')
    neighbour = [i for i, x, way in sides]
    first = [(-1.5, ground[0][1])] if site['edges'][neighbour[0]]['axis'] is None else []
    last = [(row['width_m'] + 1.5, ground[-1][1])] if len(sides) < 2 or site['edges'][neighbour[1]]['axis'] is None else []
    d.path('A-TERRENO', [*first, *map(tuple, ground), *last])
    return d


def drawings(model, options, scale, own, new, width):
    """All the site drawings at one scale of their own."""
    site = model['site']
    views = {v['kind']: v for v in reversed(model['views'])}
    sums = figures(site, options, model['areas'])
    return [plan(site, options, views['plan'], views['roof'], model, own, new, width), *table(site, options, sums, scale, new, width),
            *(profile(site, options, row, min(own, 200) if row['width_m'] < 60 else own, new, width) for row in site['profiles'])]


def as_csv(sums):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';', lineterminator='\r\n')
    writer.writerow(['Lado', 'Límite', 'Exigencia', 'Exigido o declarado', 'Origen', 'Proyecto', 'Diferencia', 'Elemento'])
    show = lambda v: '' if v is None else comma(v, 2)
    safe = lambda v: "'" + v if v[:1] in ('=', '+', '-', '@', '\t') else v
    for row in sums['whole']:
        writer.writerow(['Predio', '', row['label'], show(row['required']), 'Declarado' if row['required'] is not None else '', show(row['measured']), show(row['difference']), ''])
    for side in sums['sides']:
        for row in side['rows']:
            writer.writerow([f"{side['side'].replace('-', ' a ')}", KINDS[side['kind']], row['label'], show(row['required']), row['origin'], show(row['measured']), show(row['difference']), safe(row['element']['name'] or row['element']['type'])])
        for note in side['notes']:
            writer.writerow([f"{side['side'].replace('-', ' a ')}", KINDS[side['kind']], note, '', '', '', '', ''])
    return out.getvalue().encode('utf-8-sig')


def context(model):
    """What the form needs to place a lot: the building seen from above, in model coordinates."""
    turn = math.radians(model['angle_deg'])
    back = lambda p: [round(p[0] * math.cos(turn) - p[1] * math.sin(turn), 3), round(p[0] * math.sin(turn) + p[1] * math.cos(turn), 3)]
    roof = next(v for v in model['views'] if v['kind'] == 'roof')
    first = next(v for v in model['views'] if v['kind'] == 'plan')
    floor = MultiPoint([p for rings in first['floor']['contour'] for p in rings[0]])
    terrain = model['terrain']
    return {'angle_deg': model['angle_deg'], 'building': [[back(p) for p in o[:-1]] for o in roof['outline'][:20] if len(o) <= 400], 'ground_level': model['levels'][0]['z'],
            'walls_box': None if floor.is_empty else [round(v, 3) for v in floor.bounds],
            'terrain': None if terrain is None else {'low': round(terrain['low'], 2), 'high': round(terrain['high'], 2), 'outline': terrain['outline']}}


LIMITS = [
    'Los deslindes, el suelo natural, el ancho de las calles, la rasante y los valores del plan regulador son los declarados; no se verifican con el certificado de informaciones previas ni con un levantamiento.',
    'Se aplica la tabla de distanciamientos del artículo 2.6.3 de la OGUC (versión 02-10-2026) a edificación aislada. El plan regulador puede exigir más. No se evalúan adosamientos, pareos, edificación continua, conjunto armónico, sombras, ochavos ni subterráneos.',
    'Los distanciamientos no cuentan techumbres en volado, vigas ni partes a menos de 30 cm sobre el suelo natural. Los balcones y terrazas se reconocen por sus barandas o losas en volado.',
    'La rasante se mide sobre todos los elementos del modelo, con el suelo natural de su punto de aplicación. En una calle se usa el nivel del deslinde, no el del eje.',
    'Los muros de hasta 2,50 m que siguen un deslinde se consideran cierro y no se miden.']
