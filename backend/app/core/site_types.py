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
RISERS, GOING, LANDING, FLIGHT = (8, 7), .28, 1.2, 1.25
GABLE_SLOPE, EAVE = .35, .3
BEDROOMS = {1: (3.0,), 2: (2.85, 2.75), 3: (2.85, 2.65, 2.65)}
NAMES = {1: 'un dormitorio', 2: 'dos dormitorios', 3: 'tres dormitorios'}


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
    return sum((u1 - u0) * (v1 - v0) for _, u0, v0, u1, v1 in rooms(t, accessible))


def dwelling(bedrooms=2, unit_m2=None, kind='departamentos'):
    """The typical dwelling closest to the asked usable area, never under it when it can be reached."""
    beds = list(BEDROOMS[bedrooms])
    t = {'kind': kind, 'bedrooms': bedrooms, 'living': 3.5, 'beds': beds, 'depth': DEPTH[0]}
    t['length'] = t['living'] + sum(beds)
    t['corridor'] = lambda accessible: 1.3 if accessible else 1.05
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
    if unit_m2:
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
        return FLOOR + GABLE_SLOPE * t['depth'] / 2 + .13
    return floors * FLOOR


def reach(t, terrace):
    """What stands out of each long side, past the centre line of its wall."""
    if t['kind'] == 'casas':
        return EAVE
    return OUTER / 2 + (TERRACE + .05 if terrace else 0)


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
    m, L, P, w = module(t, lift), t['length'], t['depth'], t['living']
    house, W, D = t['kind'] == 'casas', m['width'] * modules, m['depth']
    walls, openings, labels, stairs, balconies, fixtures = [], [], [], [], [], []

    def wall(a, b, thickness=INNER):
        walls.append({'a': [round(a[0], 4), round(a[1], 4)], 'b': [round(b[0], 4), round(b[1], 4)], 't': thickness})
        return len(walls) - 1

    def opening(index, at, kind, width, sill=0., head=2.1, hinge='a', side=1):
        o = walls[index]
        openings.append({'wall': index, 'at': round(math.dist(o['a'], at), 4), 'kind': kind, 'width': width, 'sill': sill, 'head': head, 'swing': 'single' if kind == 'door' else None, 'hinge': hinge, 'side': side})

    front, back = wall((0, 0), (W, 0), OUTER), wall((0, D), (W, D), OUTER)
    wall((0, 0), (0, D), OUTER)
    wall((W, 0), (W, D), OUTER)
    spare = accessible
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
                opening(facade, at(u + wide / 2, 0), 'window', 1.4, .9)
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
                opening(front, at((1.3 + w) / 2, 0), 'window', round(min(1.8, w - 1.7), 2), .9)
            else:
                opening(entry, at(0, P - .7), 'door', .9, side=(1 if k in (0, 2) else -1))
                open_air = terrace and level > 0
                opening(facade, at(w / 2, 0), 'window', 1.8, 0. if open_air else .9)
                if open_air:
                    p, q = at(.15, -OUTER / 2), at(w - .1, -OUTER / 2 - TERRACE)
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
            stairs.append([{'a': [lane[1], high - (RISERS[0] - 1) * GOING], 'b': [lane[1], high], 'width': FLIGHT, 'risers': RISERS[0]},
                           {'a': [lane[0], high], 'b': [lane[0], high - (RISERS[1] - 1) * GOING], 'width': FLIGHT, 'risers': RISERS[1]}])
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
