"""Typical plans the design assistant starts from: one dwelling, and the module that repeats it.

Plain geometry in metres with no dependencies, shared by the search (which needs
the size) and by the model writer (which needs walls and openings). Every length
between walls is a centre line. An architect is expected to change these plans.
"""
import math

OUTER, INNER = .15, .1
FLOOR, CLEAR = 2.6, 2.45            # floor to floor, and floor to ceiling
TERRACE = 1.2
CORE, LIFT = 2.75, 1.9              # stair hall, and what a lift adds to it
DEPTH = (6.2, 7.8)
RISER, GOING, LANDING, FLIGHT = .175, .28, 1.2, 1.25
GABLE_SLOPE, EAVE = .35, .3
BEDROOMS = {1: (3.0,), 2: (2.85, 2.75), 3: (2.85, 2.65, 2.65)}
NAMES = {1: 'un dormitorio', 2: 'dos dormitorios', 3: 'tres dormitorios'}
# What an office may set in its own way: label, starting value, least and most, unit.
DETAILS = {
    'clear_m': ('Altura libre, de piso a cielo', CLEAR, 2.3, 3.5, 'm'),
    'slab_m': ('Espesor de losa', round(FLOOR - CLEAR, 3), .12, .3, 'm'),
    'sill_m': ('Antepecho de ventanas', .9, .3, 1.5, 'm'),
    'window_m': ('Ancho de ventana en dormitorios', 1.4, .6, 2.4, 'm'),
    'corridor_m': ('Ancho de pasillo', 1.05, .9, 1.4, 'm'),
    'terrace_m': ('Fondo de terrazas', TERRACE, .8, 2.5, 'm'),
    'eave_m': ('Alero de las casas', EAVE, .1, 1., 'm'),
    'slope_pct': ('Pendiente de techo de las casas', GABLE_SLOPE * 100, 10., 100., '%'),
}
PLAN = {'living_m': ('Estar', 3., 6.5), 'beds_m': ('Dormitorio', 2.4, 4.5), 'depth_m': ('Fondo', DEPTH[0], 8.5)}
MAX_PLANS = 24


def measure(value, label, low, high, unit='m'):
    shown = lambda v: f'{v:g}'.replace('.', ',')
    if type(value) not in (int, float) or not low - 1e-9 <= value <= high + 1e-9:
        raise ValueError(f'{label} debe estar entre {shown(low)} y {shown(high)} {unit}.')
    return round(float(value), 3)


def clean_details(raw):
    if not isinstance(raw, dict) or set(raw) - set(DETAILS):
        raise ValueError('Los detalles no son válidos.')
    return {k: measure(raw[k], label, low, high, unit) for k, (label, _, low, high, unit) in DETAILS.items() if raw.get(k) is not None}


def clean_plan(raw):
    """A typical plan of the office: drawn by it, or its measures over the arrangement of this file."""
    if not isinstance(raw, dict) or raw.get('kind') not in ('departamentos', 'casas') or type(raw.get('bedrooms')) is not int or raw['bedrooms'] not in BEDROOMS:
        raise ValueError('La planta tipo debe ser de departamentos o casas, con uno a tres dormitorios.')
    beds, name = raw.get('beds_m'), raw.get('name', '')
    if not isinstance(name, str) or len(name) > 60:
        raise ValueError('El nombre de la planta admite hasta 60 caracteres.')
    if raw.get('drawing') is not None:
        from app.core import site_plans
        drawing = site_plans.checked(raw['drawing'])
        if site_plans.resolve(drawing, raw['kind'])['bedrooms'] != raw['bedrooms']:
            raise ValueError('La planta dibujada no tiene los dormitorios que dice.')
        return {'name': ' '.join(name.split()), 'kind': raw['kind'], 'bedrooms': raw['bedrooms'], 'drawing': drawing}
    if not isinstance(beds, list) or len(beds) != raw['bedrooms']:
        raise ValueError('Falta el ancho de cada dormitorio.')
    one = lambda key, value, more='': measure(value, PLAN[key][0] + more, *PLAN[key][1:])
    return {'name': ' '.join(name.split()), 'kind': raw['kind'], 'bedrooms': raw['bedrooms'], 'living_m': one('living_m', raw.get('living_m')),
            'beds_m': [one('beds_m', b, f' {n}') for n, b in enumerate(beds, 1)], 'depth_m': one('depth_m', raw.get('depth_m'))}


def clean_style(raw):
    """How an office designs: its typical plans, the preferred one first, and its details."""
    raw = raw or {}
    if not isinstance(raw, dict) or set(raw) - {'plans', 'details'} or not isinstance(raw.get('plans') or [], list) or len(raw.get('plans') or []) > MAX_PLANS:
        raise ValueError('Las plantas tipo no son válidas.')
    return {'plans': [clean_plan(p) for p in raw.get('plans') or []], 'details': clean_details(raw.get('details') or {})}


def catalog():
    """What the page needs to show and edit these measures."""
    plans = [{'name': '', 'kind': kind, 'bedrooms': n, 'living_m': 3.5, 'beds_m': list(beds), 'depth_m': DEPTH[0]} for kind in ('departamentos', 'casas') for n, beds in BEDROOMS.items()]
    return {'details': [{'key': k, 'label': label, 'value': value, 'low': low, 'high': high, 'unit': unit} for k, (label, value, low, high, unit) in DETAILS.items()],
            'limits': {k: {'label': label, 'low': low, 'high': high} for k, (label, low, high) in PLAN.items()}, 'plans': plans}


def drawing(t):
    """Rooms of a dwelling, to draw it small."""
    return {'area_m2': round(area(t), 1), 'length_m': t['length'], 'depth_m': t['depth'],
            'rooms': [{'name': r['name'], 'ring': r['ring']} for r in t['layout']['rooms']] if t['layout'] else [{'name': n, 'ring': [[round(x, 3), round(y, 3)] for x, y in ((a, b), (c, b), (c, d), (a, d))]} for n, a, b, c, d in rooms(t)]}


def rooms(t, accessible=False):
    """(name, u0, v0, u1, v1) inside the walls. The living room is two rectangles."""
    w, p, b, c = t['living'], t['depth'], t['bed_depth'](accessible), t['corridor'](accessible)
    half = INNER / 2
    out = [('Estar, comedor y cocina', OUTER / 2, OUTER / 2, w - half, p - OUTER / 2)]
    u = w
    for n, size in enumerate(t['beds'], 1):
        end = t['length'] - OUTER / 2 if n == len(t['beds']) else u + size - half
        out.append((f'Dormitorio {n}', u + half, OUTER / 2, end, b - half))
        u += size
    out.append(('Pasillo', w - half, b + half, t['length'] - OUTER / 2, b + c - half))
    for name, u0, u1 in t['band'](accessible):
        left = w - half if name == 'Cocina' else u0 + half
        right = t['length'] - OUTER / 2 if abs(u1 - t['length']) < 1e-9 else u1 - half
        out.append((name, left, b + c + half, right, p - OUTER / 2))
    return out


def area(t, accessible=False):
    if t['layout']:
        return t['layout']['area']
    return sum((u1 - u0) * (v1 - v0) for _, u0, v0, u1, v1 in rooms(t, accessible))


def dwelling(bedrooms=2, unit_m2=None, kind='departamentos', style=None):
    """The typical dwelling closest to the asked usable area, never under it when it can be reached.

    A plan of the office keeps its own measures: whether it reaches the area is told, not hidden."""
    style = style or {}
    own = next((p for p in style.get('plans') or [] if p['kind'] == kind and p['bedrooms'] == bedrooms), None)
    mine = own if own and not own.get('drawing') else None
    beds, d = list(mine['beds_m'] if mine else BEDROOMS[bedrooms]), {**{k: v[1] for k, v in DETAILS.items()}, **(style.get('details') or {})}
    t = {'kind': kind, 'bedrooms': bedrooms, 'living': mine['living_m'] if mine else 3.5, 'beds': beds, 'depth': mine['depth_m'] if mine else DEPTH[0], 'own': own, 'd': d}
    t['floor'], t['layout'] = round(d['clear_m'] + d['slab_m'], 3), None
    if own and own.get('drawing'):
        from app.core import site_plans
        t['layout'] = site_plans.resolve(own['drawing'], kind)
        t.update(length=t['layout']['length'], depth=t['layout']['depth'])
        return t
    t['length'] = t['living'] + sum(beds)
    t['corridor'] = lambda accessible: max(1.3, d['corridor_m']) if accessible else d['corridor_m']
    t['bed_depth'] = lambda accessible: round(min(3.5, t['depth'] - t['corridor'](accessible) - (2.3 if accessible else 1.85)), 3)

    def band(accessible):
        u, out = t['living'], []
        bath = 2.35 if accessible else 1.75
        parts = ([('Cocina', 2.2)] if bedrooms > 1 else []) + [('Baño', bath)] + ([('Baño 2', 1.6)] if bedrooms > 2 else [])
        for name, size in parts:
            out.append((name, u, u + size))
            u += size
        if t['length'] - u >= .85:
            out.append(('Lavadero', u, t['length']))
        else:
            out[-1] = (out[-1][0], out[-1][1], t['length'])
        return out
    t['band'] = band
    if unit_m2 and not own:
        while area(t) < unit_m2 - 1e-6 and t['depth'] < DEPTH[1] - 1e-9:
            t['depth'] = round(t['depth'] + .05, 3)
        while area(t) < unit_m2 - 1e-6 and t['living'] < 5.5:
            t['living'] = round(t['living'] + .05, 3)
            t['beds'] = [round(b + .02, 3) for b in t['beds']]
            t['length'] = t['living'] + sum(t['beds'])
    t['length'] = round(t['length'], 3)
    return t


def module(t, lift=False):
    """Width, depth and dwellings per floor of the piece that repeats along a building."""
    if t['kind'] == 'casas':
        return {'width': t['length'], 'depth': t['depth'], 'units': 1, 'core': 0.}
    core = CORE + (LIFT if lift else 0)
    return {'width': round(2 * t['length'] + core, 3), 'depth': round(2 * t['depth'], 3), 'units': 4, 'core': core}


def height(t, floors):
    """Top of the building over its first floor."""
    if t['kind'] == 'casas':
        return t['floor'] + t['d']['slope_pct'] / 100 * t['depth'] / 2 + .13
    return floors * t['floor']


def reach(t, terrace):
    """What stands out of each long side, past the centre line of its wall."""
    if t['kind'] == 'casas':
        return t['d']['eave_m']
    if t['layout']:  # a drawn plan has a terrace where its facade has a door
        terrace = bool(terraces(t['layout']))
    return OUTER / 2 + (t['d']['terrace_m'] + .05 if terrace else 0)


def terraces(layout):
    """Spans of the facade with a terrace in a drawn flat, one or more doors each."""
    out = []
    for o in sorted((o for o in layout['openings'] if o['on'] == 'front' and o['kind'] == 'door'), key=lambda o: o['p'][0]):
        low, high = max(.15, o['p'][0] - o['width'] / 2 - .6), min(layout['length'] - .15, o['p'][0] + o['width'] / 2 + .6)
        if out and low <= out[-1][1] + .1:
            out[-1][1] = high
        else:
            out.append([low, high])
    return out


def size(t, modules, lift, terrace):
    """Overall length and width with walls and terraces, as seen from above."""
    m = module(t, lift)
    return m['width'] * modules + OUTER, m['depth'] + 2 * reach(t, terrace)


def gross(t, modules, floors, lift):
    """Built area per building, to the outer face of its walls; terraces apart."""
    m = module(t, lift)
    return (m['width'] * modules + OUTER) * (m['depth'] + OUTER) * floors


def building(t, modules, lift, terrace, level, accessible=0):
    """Walls, openings, rooms and stairs of one storey in local coordinates.

    The origin is the corner of the centre lines; x runs along the facade.
    accessible: how many dwellings of this storey use the accessible variant.
    """
    d = t['d']
    m, L, P, w = module(t, lift), t['length'], t['depth'], t['living']
    house, W, D = t['kind'] == 'casas', m['width'] * modules, m['depth']
    walls, openings, labels, stairs, balconies, fixtures = [], [], [], [], [], []

    def wall(a, b, thickness=INNER):
        walls.append({'a': [round(a[0], 4), round(a[1], 4)], 'b': [round(b[0], 4), round(b[1], 4)], 't': thickness})
        return len(walls) - 1

    def opening(index, at, kind, width, sill=0., head=2.1, hinge='a', side=1, swing='single'):
        o = walls[index]
        openings.append({'wall': index, 'at': round(math.dist(o['a'], at), 4), 'kind': kind, 'width': width, 'sill': sill, 'head': head, 'swing': swing if kind == 'door' else None, 'hinge': hinge, 'side': side})

    front, back = wall((0, 0), (W, 0), OUTER), wall((0, D), (W, D), OUTER)
    wall((0, 0), (0, D), OUTER)
    wall((W, 0), (W, D), OUTER)
    spare, sill = accessible, d['sill_m']
    steps = math.ceil(t['floor'] / RISER - 1e-9)
    risers = (steps - steps // 2, steps // 2)
    if t['layout'] and not house:
        from app.core import site_plans
        site_plans.entrance(t['layout'], lift, risers)
    for n in range(modules):
        x = n * m['width']
        if n:
            wall((x, 0), (x, D), OUTER)
        if house:
            places = [(lambda u, v, x=x: (x + u, v), front, None, 1)]
        else:
            c = m['core']
            left, right = wall((x + L, 0), (x + L, D), OUTER), wall((x + L + c, 0), (x + L + c, D), OUTER)
            wall((x, P), (x + L, P), OUTER)
            wall((x + L + c, P), (x + m['width'], P), OUTER)
            places = [(lambda u, v, x=x: (x + L - u, v), front, left, -1), (lambda u, v, x=x: (x + L + c + u, v), front, right, 1),
                      (lambda u, v, x=x: (x + L - u, D - v), back, left, 1), (lambda u, v, x=x: (x + L + c + u, D - v), back, right, -1)]
        for k, (at, facade, entry, turn) in enumerate(places):
            if t['layout']:
                unit = f"{level + 1}{n * m['units'] + k + 1:02}"
                inner = [wall(at(*o['a']), at(*o['b']), o['t']) for o in t['layout']['walls']]
                for o in t['layout']['openings']:
                    on = {'front': facade, 'back': back, 'left': entry}[o['on']] if isinstance(o['on'], str) else inner[o['on']]
                    a, b = walls[on]['a'], walls[on]['b']
                    p, h, q = at(*o['p']), at(*o['hinge_at']), at(*o['opens_to'])
                    low = o.get('sill', sill if o['kind'] == 'window' else 0.)
                    high = min(max(o.get('head', 2.1), low + .4), d['clear_m'] - .05)
                    opening(on, p, o['kind'], o['width'], min(low, high - .4), high, 'a' if math.dist(a, h) < math.dist(a, p) else 'b', 1 if (b[0] - a[0]) * (q[1] - p[1]) - (b[1] - a[1]) * (q[0] - p[0]) > 0 else -1, o['swing'])
                if not house and level > 0:
                    for low, high in terraces(t['layout']):
                        p, q = at(low, -OUTER / 2), at(high, -OUTER / 2 - d['terrace_m'])
                        balconies.append([min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])])
                labels += [{'name': unit, 'room': l['name'], 'at': [round(v, 4) for v in at(*l['at'])]} for l in t['layout']['labels']]
                continue
            special, spare = spare > 0, spare - 1
            b, cor = t['bed_depth'](special), t['corridor'](special)
            v1 = b + cor
            unit = f"{level + 1}{n * m['units'] + k + 1:02}"
            wall(at(w, 0), at(w, b))
            u = w
            long_wall = wall(at(w, b), at(L, b))
            for i, wide in enumerate(t['beds']):
                if i:
                    wall(at(u, 0), at(u, b))
                opening(long_wall, at(u + .62, b), 'door', .9 if special else .75, side=-turn)
                opening(facade, at(u + wide / 2, 0), 'window', round(min(t['d']['window_m'], wide - .3), 3), sill)
                u += wide
            strip = t['band'](special)
            inner = wall(at(w, v1), at(L, v1))
            for name, u0, u1 in strip:
                if name != 'Cocina':
                    wall(at(u0, v1), at(u0, P))
                    opening(inner, at((u0 + u1) / 2, v1), 'door', .9 if special and name == 'Baño' else .7, side=turn)
                if house and name.startswith(('Baño', 'Cocina')):
                    opening(back, at((u0 + u1) / 2, P), 'window', .6, 1.5)
            if house:
                opening(front, at(.72, 0), 'door', .9)
                opening(front, at((1.3 + w) / 2, 0), 'window', round(min(1.8, w - 1.7), 2), sill)
            else:
                opening(entry, at(0, P - .7), 'door', .9, side=(1 if k in (0, 2) else -1))
                open_air = terrace and level > 0
                opening(facade, at(w / 2, 0), 'window', 1.8, 0. if open_air else sill)
                if open_air:
                    p, q = at(.15, -OUTER / 2), at(w - .1, -OUTER / 2 - t['d']['terrace_m'])
                    balconies.append([min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])])
            boxes = rooms(t, special)
            for name, u0, v0, u_end, v_end in boxes:
                if name in ('Pasillo', 'Cocina'):
                    continue
                label = name + (' accesible' if special and name == 'Baño' else '')
                spot = at((u0 + u_end) / 2, (v0 + v_end) / 2)
                labels.append({'name': f'{unit}', 'room': label, 'at': [round(s, 4) for s in spot]})
            for kind, u0, v0, u_end, v_end in furniture(t, special):
                p, q = at(u0, v0), at(u_end, v_end)
                fixtures.append((kind, [min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])]))
        if not house:
            cx0, cx1 = x + L + OUTER / 2, x + L + CORE - OUTER / 2
            middle = (cx0 + cx1) / 2
            opening(front, (middle, 0), 'door' if level == 0 else 'window', 1.2, 0. if level == 0 else .9)
            opening(back, (middle, D), 'window', 1.2, 1.65, 2.35)
            high = D - OUTER / 2 - LANDING
            lane = (cx0 + FLIGHT / 2, cx1 - FLIGHT / 2)
            stairs.append([{'a': [lane[1], high - (risers[0] - 1) * GOING], 'b': [lane[1], high], 'width': FLIGHT, 'risers': risers[0]},
                           {'a': [lane[0], high], 'b': [lane[0], high - (risers[1] - 1) * GOING], 'width': FLIGHT, 'risers': risers[1]}])
            if lift:
                s0, s1, top = x + L + CORE, x + L + m['core'], P - 1.5
                door = wall((s0, top - 2.1), (s0, top), OUTER)
                wall((s0, top - 2.1), (s1, top - 2.1), OUTER)
                wall((s0, top), (s1, top), OUTER)
                opening(door, (s0, top - 1.05), 'void', .9)
                labels.append({'name': f'{level + 1}.{n + 1}', 'room': 'Ascensor', 'at': [(s0 + s1) / 2, top - 1.05]})
            labels.append({'name': f'{level + 1}.{n + 1}', 'room': 'Hall y escalera', 'at': [middle, P]})
    return {'walls': walls, 'openings': openings, 'labels': labels, 'stairs': stairs, 'balconies': balconies, 'fixtures': fixtures}


def furniture(t, accessible=False):
    """Enough to read the plan: kitchen, bathroom, beds. (kind, u0, v0, u1, v1)"""
    out, p = [], t['depth'] - OUTER / 2
    for name, u0, u1 in t['band'](accessible):
        a, b = u0 + INNER / 2, (t['length'] - OUTER / 2 if abs(u1 - t['length']) < 1e-9 else u1 - INNER / 2)
        if name == 'Cocina':
            out.append(('Mueble de cocina', a, p - .6, b, p))
        elif name.startswith('Baño'):
            out += [('Ducha' if accessible else 'Tina', a, p - .7, min(b, a + 1.2 if accessible else a + 1.5), p), ('Inodoro', b - .4, p - 1.4, b, p - .75) if b - a < 1.55 or not accessible else ('Inodoro', b - .7, p - .45, b, p)]
    if t['bedrooms'] == 1:
        out.append(('Mueble de cocina', 1.3, p - .6, t['living'] - .1, p))
    u = t['living']
    for n, wide in enumerate(t['beds']):
        bed = 1.5 if n == 0 else 1.
        middle = u + wide / 2 + (.15 if n else 0)
        out.append(('Cama', middle - bed / 2, .35, middle + bed / 2, 2.25))
        u += wide
    return out
