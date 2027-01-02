"""A typical plan drawn by an office, made to repeat along a building.

It takes one storey as the reader of 2D plans gives it: walls by their centre
lines, openings and room names. It is turned until its facade faces v = 0 and,
in flats, its entrance faces the stair at u = 0. Nothing is completed: when the
plan cannot be repeated, the reason is told.
"""
import json
import math
import re
from functools import lru_cache

from app.core import site_types
from app.core.site_lot import flat

LIMITS = {'walls': 120, 'openings': 80, 'labels': 40}
SIDES = ('front', 'right', 'back', 'left')
NEAR = .08  # of a wall to the side it belongs to
LENGTH, DEPTH = (4., 16.), (4., 12.)
BEDROOM = r'\b(dormitorios?|dorm|suite|habitacion|pieza)\b'


def _number(v, low, high):
    if type(v) not in (int, float) or not low <= v <= high:
        raise ValueError('La planta dibujada tiene una medida fuera de rango.')
    return round(float(v), 4)


def checked(raw):
    """Only numbers and words of a drawing, whoever sends it."""
    if not isinstance(raw, dict) or any(not isinstance(raw.get(k, []), list) or len(raw.get(k, [])) > top or any(not isinstance(x, dict) for x in raw.get(k, [])) for k, top in LIMITS.items()):
        raise ValueError('La planta dibujada no es válida o tiene demasiados elementos.')

    def point(v):
        if not isinstance(v, list) or len(v) != 2:
            raise ValueError('La planta dibujada tiene un punto no válido.')
        return [_number(x, -5000, 5000) for x in v]
    walls = [{'a': point(w.get('a')), 'b': point(w.get('b')), 't': _number(w.get('t'), .03, 1.)} for w in raw.get('walls', [])]
    walls_ok = all(math.dist(w['a'], w['b']) >= .05 for w in walls)
    openings = []
    for o in raw.get('openings', []):
        if o.get('kind') not in ('door', 'window', 'void') or type(o.get('wall')) is not int or not 0 <= o['wall'] < len(walls) or o.get('swing') not in (None, 'single', 'double') or o.get('hinge', 'a') not in ('a', 'b') or o.get('side', 1) not in (1, -1):
            raise ValueError('La planta dibujada tiene un vano no válido.')
        openings.append({'kind': o['kind'], 'p': point(o.get('p')), 'width': _number(o.get('width'), .3, 6), 'wall': o['wall'], 'swing': o.get('swing'), 'hinge': o.get('hinge', 'a'), 'side': o.get('side', 1),
                         **{k: _number(o[k], 0, 3) for k in ('sill', 'head') if o.get(k) is not None}})
    labels = []
    for l in raw.get('labels', []):
        if not isinstance(l.get('name'), str):
            raise ValueError('La planta dibujada tiene un nombre no válido.')
        name = ' '.join(''.join(c for c in l['name'] if c.isprintable()).split())[:60]
        if name:
            labels.append({'name': name, 'at': point(l.get('at'))})
    if len(walls) < 4 or not walls_ok:
        raise ValueError('La planta necesita todos sus muros.')
    return {'walls': walls, 'openings': openings, 'labels': labels}


def moved(d, move):
    """The drawing under a rigid move; mirrored doors keep their hinge and the room they open to."""
    o, x, y = move([0., 0.]), move([1., 0.]), move([0., 1.])
    mirror = (x[0] - o[0]) * (y[1] - o[1]) - (x[1] - o[1]) * (y[0] - o[0]) < 0
    at = lambda p: [round(v, 4) for v in move(p)]
    return {'walls': [{**w, 'a': at(w['a']), 'b': at(w['b'])} for w in d['walls']], 'openings': [{**q, 'p': at(q['p']), 'side': -q['side'] if mirror else q['side']} for q in d['openings']],
            'labels': [{**l, 'at': at(l['at'])} for l in d['labels']]}


def squared(d):
    """The drawing with its sides along the axes and its corner on the origin."""
    longest = max(d['walls'], key=lambda w: math.dist(w['a'], w['b']))
    a = -math.atan2(longest['b'][1] - longest['a'][1], longest['b'][0] - longest['a'][0])
    c, s = math.cos(a), math.sin(a)
    turned = moved(d, lambda p: [p[0] * c - p[1] * s, p[0] * s + p[1] * c])
    ends = [p for w in turned['walls'] for p in (w['a'], w['b'])]
    x, y = min(p[0] for p in ends), min(p[1] for p in ends)
    return moved(turned, lambda p: [p[0] - x, p[1] - y])


def sides(d):
    """Length, depth, and the side each wall belongs to or None."""
    ends = [p for w in d['walls'] for p in (w['a'], w['b'])]
    L, P = max(p[0] for p in ends), max(p[1] for p in ends)
    on = {'front': lambda p: abs(p[1]) <= NEAR, 'right': lambda p: abs(p[0] - L) <= NEAR, 'back': lambda p: abs(p[1] - P) <= NEAR, 'left': lambda p: abs(p[0]) <= NEAR}
    return L, P, [next((k for k in SIDES if on[k](w['a']) and on[k](w['b'])), None) for w in d['walls']]


def closed(d, L, P, at):
    for name, size, axis in (('front', L, 0), ('back', L, 0), ('left', P, 1), ('right', P, 1)):
        spans, reach = sorted(sorted((w['a'][axis], w['b'][axis])) for w, k in zip(d['walls'], at) if k == name), 0.
        for low, high in spans:
            if low - reach > .25:
                break
            reach = max(reach, high)
        if size - reach > .25:
            return False
    return True


def misfit(d, kind):
    """Why this position of the plan does not work, or ''."""
    L, P, at = sides(d)
    outer = {k: [o for o in d['openings'] if at[o['wall']] == k] for k in SIDES}
    if outer['right'] or kind == 'casas' and outer['left']:
        return 'party'
    if kind == 'casas':
        return '' if any(o['kind'] == 'door' for o in outer['front']) else 'door'
    if outer['back'] or any(o['kind'] == 'window' for o in outer['left']):
        return 'party'
    return '' if outer['front'] and sum(o['kind'] == 'door' for o in outer['left']) == 1 else 'door'


WHY = {('casas', 'party'): 'Las casas van pareadas: la planta necesita dos costados opuestos sin puertas ni ventanas.',
       ('casas', 'door'): 'Falta la puerta de entrada en una de las fachadas.',
       ('departamentos', 'party'): 'En el edificio tipo cada departamento tiene una sola fachada: todas las ventanas van en un lado, y la puerta de entrada en un costado vecino.',
       ('departamentos', 'door'): 'El departamento necesita ventanas en un lado y una sola puerta de entrada en un costado vecino.'}


def oriented(raw, kind):
    """The drawing turned or mirrored so that it can be repeated, or ValueError with the reason."""
    base, reasons = squared(checked(raw)), set()
    L, P, at = sides(base)
    if not closed(base, L, P, at):
        raise ValueError('El contorno de la planta debe ser un rectángulo cerrado. Las plantas con entrantes todavía no se pueden repetir.')
    turns = (lambda p: p, lambda p: [L - p[0], P - p[1]], lambda p: [p[1], L - p[0]], lambda p: [P - p[1], p[0]],
             lambda p: [L - p[0], p[1]], lambda p: [p[0], P - p[1]], lambda p: [p[1], p[0]], lambda p: [P - p[1], L - p[0]])
    for turn in turns:
        found = moved(base, turn)
        wrong = misfit(found, kind)
        if not wrong:
            resolve(found, kind)
            return found
        reasons.add(wrong)
    raise ValueError(WHY[kind, 'door' if 'door' in reasons else 'party'])


def resolve(drawing, kind):
    return _resolve(json.dumps(drawing, sort_keys=True), kind)


@lru_cache(maxsize=256)
def _resolve(text, kind):
    """What the building needs of an oriented drawing: inner walls, its openings by side, rooms and areas."""
    from shapely.geometry import Point
    from app.core import plan_trace
    d = json.loads(text)
    L, P, at = sides(d)
    if not closed(d, L, P, at) or misfit(d, kind):
        raise ValueError('La planta guardada ya no se puede repetir. Vuelve a cargarla.')
    if not LENGTH[0] <= L <= LENGTH[1] or not DEPTH[0] <= P <= DEPTH[1]:
        raise ValueError(f'La planta debe medir entre {LENGTH[0]:g} y {LENGTH[1]:g} m de frente y entre {DEPTH[0]:g} y {DEPTH[1]:g} m de fondo.')
    t, inner, index = site_types.OUTER, [], {}
    for n, (w, side) in enumerate(zip(d['walls'], at)):
        if side is None:
            index[n] = len(inner)
            inner.append(w)
    corners = [[0, 0], [L, 0], [L, P], [0, P]]
    spaces = plan_trace.rooms([*inner, *({'a': corners[i], 'b': corners[(i + 1) % 4], 't': t} for i in range(4))])
    rooms, loose = [], list(d['labels'])
    for s in spaces:
        named = [l for l in loose if s.contains(Point(l['at']))]
        loose = [l for l in loose if l not in named]
        rooms.append({'name': ' / '.join(l['name'] for l in named), 'ring': [[round(x, 3), round(y, 3)] for x, y in s.exterior.coords[:-1]], 'area': s.area})
    if not rooms or loose and len(loose) == len(d['labels']):
        raise ValueError('Los muros de la planta no encierran sus recintos.')
    beds = sum(len(re.findall(BEDROOM, flat(l['name']))) for l in d['labels'])
    if not 1 <= beds <= 3:
        raise ValueError('Escribe el nombre de cada recinto: la planta tipo necesita entre uno y tres dormitorios.')
    openings = []
    for o in d['openings']:
        w = d['walls'][o['wall']]
        size = math.dist(w['a'], w['b'])
        u = [(w['b'][i] - w['a'][i]) / size for i in (0, 1)]
        sign = -1 if o['hinge'] == 'a' else 1
        openings.append({**o, 'on': at[o['wall']] or index[o['wall']], 'hinge_at': [o['p'][i] + sign * u[i] * o['width'] / 2 for i in (0, 1)], 'opens_to': [o['p'][0] - u[1] * o['side'], o['p'][1] + u[0] * o['side']]})
    return {'length': round(L, 3), 'depth': round(P, 3), 'walls': inner, 'openings': openings, 'labels': d['labels'], 'rooms': rooms, 'area': sum(r['area'] for r in rooms), 'bedrooms': beds}


def entrance(layout, lift, risers):
    """The door of a flat must miss the stair, and the lift when there is one."""
    door = next(o for o in layout['openings'] if o['on'] == 'left' and o['kind'] == 'door')
    least = site_types.OUTER / 2 + site_types.LANDING + (max(risers) - 1) * site_types.GOING + .3
    if lift:
        least = max(least, layout['depth'] - 1.5 + site_types.OUTER / 2)
    if door['p'][1] - door['width'] / 2 < least - 1e-6:
        shown = f'{least:.2f}'.replace('.', ',')
        raise ValueError(f"En tu planta tipo, la puerta de entrada topa con la escalera común{' o el ascensor' if lift else ''}: debe partir a {shown} m o más de la fachada.")
