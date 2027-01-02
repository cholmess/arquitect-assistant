"""First proposal of the installations of a dwelling, from its architecture alone.

Rooms are read by name, fixtures are taken from the model or placed where they
fit, and each network is laid out with the minimums that Chilean rules state in
numbers. What those rules leave to a calculation is never filled in: it is listed
as pending for the specialist who corrects, calculates and signs the design.
"""
import math
import re
import uuid

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from app.core.drawing_occupancy import PUBLIC, guess, plain
from app.core.installation_circuits import board
from app.core.installation_routes import OFF, Grid, eased, network

KINDS = {'dormitorio': 'Dormitorio', 'estar': 'Estar o comedor', 'estudio': 'Estudio', 'cocina': 'Cocina', 'bano': 'Baño', 'medio_bano': 'Baño de visitas', 'lavadero': 'Lavadero o logia',
         'circulacion': 'Circulación', 'guardado': 'Clóset o bodega', 'garage': 'Estacionamiento', 'exterior': 'Exterior'}
ENERGY = ('gas', 'electric')
WORDS = [(re.compile(r'\b(?:' + words + r')\b'), kind) for words, kind in (
    (r'terrazas?|balcon(?:es)?|patios?|quinchos?|jardin|antejardin|porche|corredor exterior', 'exterior'),
    (r'estacionamientos?|garage|garaje|cocheras?', 'garage'),
    (r'(?:bano|aseo) (?:de )?visitas?|medio bano|toilettes?|wc', 'medio_bano'),
    (r'banos?|ss ?hh|servicios? higienicos?|bathroom', 'bano'),
    (r'lavaderos?|logias?|lavanderia|laundry', 'lavadero'),
    (r'cocinas?|kitchen|kitchenette', 'cocina'),
    (r'pasillos?|hall|accesos?|circulacion(?:es)?|vestibulo|distribuidor|corridor|escaleras?|caja escala', 'circulacion'),
    (r'closets?|walk in|walking|vestidor|bodegas?|despensa|storage', 'guardado'),
    (r'dormitorios?|dorm|suite|piezas?|habitacion(?:es)?|bedroom', 'dormitorio'),
    (r'estar|living|comedor|dining|sala|family', 'estar'),
    (r'escritorios?|estudio|oficina|office', 'estudio'))]
# These say what the room is, whatever it belongs to: "baño suite", "hall dormitorios".
OWN = ('exterior', 'garage', 'medio_bano', 'bano', 'circulacion', 'guardado')
HABITABLE = ('dormitorio', 'estar', 'estudio')
# code: (name, cold and hot flow in L/min, discharge units, drain mm, width, depth, inlet height). RIDAA, annexes 3 and 5, class 1.
FIXTURES = {
    'WC': ('Inodoro', 10, 0, 3, 110, .4, .65, .2), 'LM': ('Lavamanos', 8, 8, 1, 40, .5, .45, .55), 'DU': ('Ducha', 10, 10, 2, 50, .8, .8, 1.1), 'TI': ('Tina', 15, 15, 3, 50, 1.5, .7, .7),
    'LP': ('Lavaplatos', 12, 12, 3, 50, .8, .5, .55), 'LV': ('Lavadora', 15, 15, 3, 50, .6, .6, .9)}
NAMES = [(re.compile(words), code) for words, code in (
    (r'lavaplatos|kitchen sink|fregadero', 'LP'), (r'lavadora|washing machine|lavarropa', 'LV'), (r'lavamanos|lavatorio|vanitorio|washbasin|wash basin|lavabo|vanity', 'LM'),
    (r'\bwc\b|inodoro|toilet|excusado|water closet', 'WC'), (r'ducha|shower', 'DU'), (r'\btina\b|bath ?tub|banera', 'TI'), (r'encimera|anafe|cooktop|stove|cocina a gas|cocina \d', 'CO'))]
PREDEFINED = {'TOILETPAN': 'WC', 'WCSEAT': 'WC', 'WASHHANDBASIN': 'LM', 'SHOWER': 'DU', 'BATH': 'TI'}
COPPER = ((13, .01384), (19, .01994), (25, .02604), (32, .03213), (38, .03823))  # nominal mm, inner diameter of type L
SEWER, FALL = .25, .03  # first depth under the ground floor, slope
FAMILY = {'agua_potable': ('agua', 'agua_fria', 'agua_caliente'), 'alcantarillado': ('alcantarillado', 'ventilacion_sanitaria'), 'gas': ('gas',), 'electricidad': ('electricidad',), 'climatizacion': ('climatizacion', 'ventilacion', 'calefaccion')}


class NotProposed(ValueError):
    """Why this building gets no proposal, for the person who asked."""


def validate(raw):
    """False, True or {'energy', 'rooms': {guid: kind}}."""
    if raw is False:
        return None
    raw = {} if raw is True else raw
    if not isinstance(raw, dict) or set(raw) - {'energy', 'rooms'} or raw.get('energy', 'gas') not in ENERGY:
        raise ValueError('Opciones de la propuesta de instalaciones no válidas.')
    rooms = raw.get('rooms', {})
    if not isinstance(rooms, dict) or len(rooms) > 1500 or not all(len(k) <= 64 and isinstance(v, str) and v in KINDS for k, v in rooms.items()):
        raise ValueError('Opciones de la propuesta de instalaciones no válidas.')
    return {'energy': raw.get('energy', 'gas'), 'rooms': rooms}


def kinds_of(name):
    found = [kind for words, kind in WORDS if words.search(plain(name))]
    own = next((k for k in found if k in OWN), None)
    if own in ('bano', 'medio_bano'):
        return {own, *({'lavadero'} & set(found))}
    return {own} if own else set(found)


def shape_of(rows):
    return unary_union([Polygon(r[0], r[1:]).buffer(0) for r in rows]) if rows else Polygon()


def biggest(shape):
    parts = [g for g in getattr(shape, 'geoms', [shape]) if g.geom_type == 'Polygon']
    return max(parts, key=lambda p: p.area) if parts else Polygon()


def add(p, v, size=1.):
    return p[0] + v[0] * size, p[1] + v[1] * size


class Strip:
    """Stretch of wall seen from a room; n points into the room."""
    def __init__(self, a, b, n):
        self.a, self.b, self.n, self.size = a, b, n, math.dist(a, b)
        self.u = ((b[0] - a[0]) / self.size, (b[1] - a[1]) / self.size)

    def at(self, s):
        return add(self.a, self.u, s)

    def part(self, test, step=.05):
        """Pieces of the strip whose points pass the test."""
        count = max(1, round(self.size / step))
        marks = [test(self.at((i + .5) * self.size / count)) for i in range(count)]
        out, start = [], None
        for i, ok in enumerate([*marks, False]):
            if ok and start is None:
                start = i
            elif not ok and start is not None:
                if (i - start) * self.size / count >= .1:
                    out.append(Strip(self.at(start * self.size / count), self.at(i * self.size / count), self.n))
                start = None
        return out


class Room:
    def __init__(self, row, index, floor, chosen):
        self.guid, self.level, self.floor = row['guid'], index, floor
        self.name = ' '.join(str(row.get('label') or row.get('name') or '').split())[:40] or 'Recinto sin nombre'
        raw = Polygon(row['polygon']).buffer(0)
        self.shape = orient(biggest(raw.difference(floor.walls.buffer(.001))).simplify(.002))
        self.kinds = {chosen} if chosen else kinds_of(f"{row.get('label') or ''} {row.get('name') or ''}")
        self.height = floor.row['heights'].get(self.guid, 2.4)
        self.low = self.strips(floor.low)
        self.high = self.strips(floor.high)

    def strips(self, walls):
        ring, near, out = list(self.shape.exterior.coords), walls.buffer(.03), []
        shapely.prepare(near)
        for a, b in zip(ring, ring[1:]):
            if math.dist(a, b) > .1:
                edge = Strip(a, b, (-(b[1] - a[1]) / math.dist(a, b), (b[0] - a[0]) / math.dist(a, b)))
                out += edge.part(lambda p: near.contains(Point(add(p, edge.n, -.05))))
        return out

    def outer(self, strips):
        """The part of these strips that is a façade."""
        return [s for strip in strips for s in strip.part(lambda p: self.floor.outside(p, strip.n) is not None, .1)]


class Floor:
    def __init__(self, row, index, chosen):
        self.row, self.index, self.z, self.name = row, index, row['z'], row['name']
        self.walls, self.low, self.high = (shape_of(row[k]) for k in ('walls', 'walls_low', 'walls_high'))
        openings = [Polygon(r).buffer(.02) for o in row['openings'] for r in o['shape'] if len(r) > 3]
        polygons = [Polygon(r['polygon']).buffer(0) for r in row['rooms'] if r.get('polygon')]
        shell = unary_union([self.walls, *openings, *polygons]).buffer(.35, join_style='mitre').buffer(-.35, join_style='mitre')
        self.inside = unary_union([Polygon(g.exterior) for g in getattr(shell, 'geoms', [shell]) if g.geom_type == 'Polygon' and g.area > 1])
        self.rooms = [room for r in row['rooms'] if r.get('polygon') and not (room := Room(r, index, self, chosen.get(r['guid']))).shape.is_empty and room.shape.area > .3]
        self.doors = [d for o in row['openings'] if o['door'] and (d := self.door(o))]
        self.windows = unary_union([p for o, r in ((o, r) for o in row['openings'] if not o['door'] for r in o['shape']) if (p := Polygon(r).buffer(.05))])
        self.leaves = [LineString(s[:2]).buffer(.12) for s in row['swings']]
        self.sweeps = [Polygon(s).buffer(.03) for s in row['swings'] if len(s) > 3]
        self.ways = unary_union([LineString([add(d['at'], d['n'], -.7), add(d['at'], d['n'], .7)]).buffer(d['width'] / 2, cap_style='flat') for d in self.doors])
        self.taken = []  # footprints of what was placed or already stood on this floor

    def door(self, row):
        frame = unary_union([Polygon(r).buffer(0) for r in row['shape']]).minimum_rotated_rectangle
        if frame.geom_type != 'Polygon':
            return None
        p = list(frame.exterior.coords)
        i = 0 if math.dist(p[0], p[1]) >= math.dist(p[1], p[2]) else 1
        width, c = math.dist(p[i], p[i + 1]), (frame.centroid.x, frame.centroid.y)
        u = ((p[i + 1][0] - p[i][0]) / width, (p[i + 1][1] - p[i][1]) / width)
        n = (-u[1], u[0])
        sides = [next((r for r in self.rooms if r.shape.buffer(.01).contains(Point(add(c, n, .45 * way)))), None) for way in (1, -1)]
        hinges = [s[0] for s in self.row['swings'] if math.dist(((s[0][0] + s[-1][0]) / 2, (s[0][1] + s[-1][1]) / 2), c) < width / 2]
        outer = next((way for way in (1, -1) if not self.inside.contains(Point(add(c, n, .45 * way)))), 0)
        return {'at': c, 'u': u, 'n': n, 'width': width, 'sides': sides, 'hinges': hinges, 'outer': outer}

    def outside(self, p, n):
        """Point on the outer face behind a wall point; None when another room or the house is there."""
        for i in range(2, 13):
            q = add(p, n, -.05 * i)
            if not self.walls.buffer(.01).contains(Point(q)):
                return add(q, n, .05) if not self.inside.contains(Point(add(q, n, -.1))) else None
        return None

    def guides(self):
        """Coordinates of runs beside each wall face: across x and across y."""
        out = ([], [])
        for shape in (self.walls, self.inside):
            for g in getattr(shape, 'geoms', [shape]):
                for ring in (g.exterior, *g.interiors) if g.geom_type == 'Polygon' else ():
                    for a, b in zip(ring.coords, ring.coords[1:]):
                        if math.dist(a, b) > .3:
                            for axis in (0, 1):
                                if abs(a[axis] - b[axis]) < .01:
                                    out[axis].extend((a[axis] - OFF, a[axis] + OFF))
        return out


class Proposal:
    def __init__(self, model, choices, seed, wanted):
        self.model, self.choices, self.seed, self.wanted = model, choices, seed, wanted
        self.items, self.pending, self.criteria, self.count = [], {k: [] for k in FAMILY}, {}, 0
        self.floors = [Floor(row, n, choices['rooms']) for n, row in enumerate(model['levels']) if row['rooms']]
        self.rooms = [r for f in self.floors for r in f.rooms]
        self.check()
        self.entrance = self.find_entrance()

    def check(self):
        if not self.rooms:
            raise NotProposed('El modelo no trae recintos (IfcSpace) con contorno cerrado. Agrégalos con su nombre y vuelve a exportar.')
        kitchens = [r for r in self.rooms if 'cocina' in r.kinds]
        # The architect's own choice of use weighs more than what the name suggests.
        public = {guess(r.name) for r in self.rooms if r.guid not in self.choices['rooms']} & PUBLIC
        if public or not any(r.kinds & {'dormitorio', 'cocina', 'bano'} for r in self.rooms):
            raise NotProposed('La propuesta automática sirve para viviendas, y los nombres de los recintos no corresponden a una.')
        if len(kitchens) > 1:
            raise NotProposed(f'El modelo tiene {len(kitchens)} cocinas. La propuesta automática sirve para una vivienda por modelo.')

    # --- writing ---------------------------------------------------------
    def guid(self):
        self.count += 1
        number, chars = uuid.uuid5(uuid.NAMESPACE_URL, f'edivetra-propuesta/{self.seed}/{self.count}').int, '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$'
        return ''.join(chars[number >> 6 * i & 63] for i in range(21, -1, -1))

    def put(self, kind, text, services, at, low, size, level, out=None, **extra):
        """A device: size is along the wall, away from it, and high."""
        w, d, h = size
        n = out or (0, 1)
        u = (-n[1], n[0])
        back = at if out else add(at, n, -d / 2)
        ring = [add(add(back, u, a * w / 2), n, b * d) for a, b in ((-1, 0), (1, 0), (1, 1), (-1, 1), (-1, 0))]
        c = add(back, n, d / 2)
        item = {'guid': self.guid(), 'class': kind, 'predefined': None, 'name': text, 'text': text, 'tag': '', 'role': None, 'services': list(services), 'evidence': 'propuesta automática', 'systems': [], 'circuit': '', 'material': '',
                'nominal': None, 'low': round(low, 4), 'high': round(low + h, 4), 'at': [round(v, 4) for v in c], 'level': level, 'levels': [level], 'wall': {'at': [round(v, 4) for v in at], 'out': [round(v, 4) for v in out]} if out else None,
                'shape': [[[[round(v, 4) for v in p] for p in (ring if area(ring) > 0 else ring[::-1])]]], 'proposed': True, **extra}
        self.items.append(item)
        return item

    def run(self, service, a, b, nominal, material, level, kind='IfcPipeSegment', **extra):
        """A straight run between two points in space."""
        size = math.dist(a, b)
        if size < .02:
            return None
        vertical = abs(b[2] - a[2]) > .8 * size
        item = {'guid': self.guid(), 'class': kind, 'predefined': None, 'name': extra.get('family') or service.replace('_', ' ').capitalize(), 'tag': '', 'role': None, 'services': [service], 'evidence': 'propuesta automática', 'systems': [], 'circuit': '',
                'material': material, 'nominal': nominal, 'low': round(min(a[2], b[2]), 4), 'high': round(max(a[2], b[2]), 4), 'at': [round((a[i] + b[i]) / 2, 4) for i in (0, 1)], 'level': level, 'levels': [level], 'shape': [], 'proposed': True,
                'axis': {'a': [round(v, 4) for v in a], 'b': [round(v, 4) for v in b], 'length': round(size, 4), 'round': True, 'width': (nominal or 20) / 1000, 'height': (nominal or 20) / 1000, 'vertical': vertical}, **extra}
        self.items.append(item)
        return item

    def ask(self, family, text):
        if text not in self.pending[family]:
            self.pending[family].append(text)

    # --- reading ---------------------------------------------------------
    def find_entrance(self):
        rank = lambda d: (not any(s and s.kinds & {'circulacion', 'estar'} for s in d['sides']), abs(d['width'] - 1))
        doors = [(f.index, *rank(d), n, f, d) for f in self.floors for n, d in enumerate(f.doors) if d['outer']]
        return min(doors, key=lambda r: r[:4])[4:] if doors else None

    def free(self, strips, zones):
        zone = unary_union(zones) if zones else Polygon()
        return [p for s in strips for p in s.part(lambda q: not zone.contains(Point(add(q, s.n, .06))))]

    def nearest(self, strips, p, margin=.1):
        """Closest usable point of some strips to another point: (point, normal)."""
        best = None
        for s in strips:
            m = min(margin, s.size / 2)
            t = min(s.size - m, max(m, (p[0] - s.a[0]) * s.u[0] + (p[1] - s.a[1]) * s.u[1]))
            q = s.at(t)
            if best is None or math.dist(q, p) < best[0] - 1e-9:
                best = (math.dist(q, p), q, s.n)
        return best and best[1:]

    # --- fixtures --------------------------------------------------------
    def read_fixtures(self):
        """What the architect already placed, by class or by name."""
        found = []
        for floor in self.floors:
            for row in floor.row['fixtures']:
                shape = unary_union([Polygon(r).buffer(0) for r in row['shape'] if len(r) > 3])
                code = PREDEFINED.get(row['predefined']) or next((c for words, c in NAMES if words.search(plain(row['name']))), None)
                room = next((r for r in floor.rooms if r.shape.buffer(.05).contains(shape.centroid)), None)
                if row['height'] > .2 or code:
                    floor.taken.append((shape, code, row['height']))
                if room is None or code is None and row['class'] != 'IfcSanitaryTerminal':
                    continue
                code = code or ('LP' if row['predefined'] == 'SINK' and 'cocina' in room.kinds else None)
                if code is None:
                    self.ask('agua_potable', f"En {room.name} hay un artefacto que no se reconoció ({row['name'] or 'sin nombre'}): quedó sin conectar.")
                    continue
                c = (shape.centroid.x, shape.centroid.y)
                held = self.nearest(room.strips(floor.walls), c) or (c, (0, 1))
                found.append({'code': code, 'room': room, 'at': held[0], 'n': held[1], 'shape': shape, 'given': row['guid']})
        return found

    def fit(self, room, size, score, counter=False):
        """Best free rectangle against a wall, or on a kitchen counter: (point on the wall, normal, footprint)."""
        w, d = size
        busy = unary_union([s for s, c, h in room.floor.taken if not (counter and c is None and .6 <= h <= 1.1)] + [*room.floor.sweeps, room.floor.ways.intersection(room.shape)]).buffer(.03)
        inner, best = room.shape.buffer(.01), None
        for s in room.strips(room.floor.walls):
            for t in np.arange(w / 2, s.size - w / 2 + .001, .1) if s.size >= w else ():
                p = s.at(float(t))
                box = Polygon([add(add(p, s.u, a * w / 2), s.n, b * d) for a, b in ((-1, .001), (1, .001), (1, 1), (-1, 1))])
                if inner.contains(box) and not busy.intersects(box):
                    value = score(p, s, float(t), box)
                    if best is None or value < best[0] - 1e-9:
                        best = (value, p, s.n, box)
        return best and best[1:]

    def place(self, code, room, score, counter=False):
        name, *_, w, d, _ = FIXTURES[code]
        for size in ((w, d), (w * .85, d * .9)):
            spot = self.fit(room, size, score, counter)
            if spot:
                p, n, box = spot
                room.floor.taken.append((box, code, 3))
                self.fixtures.append({'code': code, 'room': room, 'at': p, 'n': n, 'shape': box, 'given': None, 'size': size})
                return p
        self.ask('agua_potable', f'En {room.name} no cabe {name.lower()} sin topar la puerta u otro artefacto: ubicarlo a mano.')
        return None

    def furnish(self):
        """Fixtures of every wet room; only what the model does not already bring."""
        self.fixtures = self.read_fixtures()
        have = lambda room: {f['code'] for f in self.fixtures if f['room'] is room}
        for room in self.rooms:
            door = next(((d['at']) for d in room.floor.doors if room in d['sides']), (room.shape.centroid.x, room.shape.centroid.y))
            if room.kinds & {'bano', 'medio_bano'} and not have(room) & {'WC', 'LM', 'DU', 'TI'}:
                corner = lambda p, s, t, box: min(t, s.size - t) * 2 - math.dist(p, door)
                shower = self.place('DU', room, corner) if 'bano' in room.kinds and room.shape.area >= 2.2 else None
                self.place('WC', room, lambda p, s, t, box: math.dist(p, shower) if shower else -math.dist(p, door))
                wc = self.fixtures[-1]['at'] if self.fixtures and self.fixtures[-1]['code'] == 'WC' else door
                self.place('LM', room, lambda p, s, t, box: math.dist(p, wc) + .3 * math.dist(p, door))
            if 'cocina' in room.kinds and 'LP' not in have(room):
                windows = room.floor.windows
                counters = unary_union([s for s, _, h in room.floor.taken if .6 <= h <= 1.1])
                self.place('LP', room, lambda p, s, t, box: min(3, windows.distance(box) if not windows.is_empty else 0) + (0 if box.intersects(counters) else 2), True)
            if 'lavadero' in room.kinds and 'LV' not in have(room):
                self.place('LV', room, lambda p, s, t, box: -math.dist(p, door))
        if not any(f['code'] == 'WC' for f in self.fixtures):
            self.ask('alcantarillado', 'No se reconoció ningún baño: indica cuál es en el uso de los recintos.')
        self.cooker = self.place_cooker()
        self.heater = self.place_heater()

    def place_cooker(self):
        room = next((r for r in self.rooms if 'cocina' in r.kinds), None)
        if room is None:
            self.ask('gas', 'No se reconoció la cocina: indica cuál es en el uso de los recintos.')
            return None
        given = next((f for f in self.fixtures if f['code'] == 'CO'), None)
        if given:
            self.fixtures.remove(given)
            return given
        sink = next((f for f in self.fixtures if f['code'] == 'LP' and f['room'] is room), None)
        counters = unary_union([s for s, _, h in room.floor.taken if .6 <= h <= 1.1])
        # Beside the sink with a worktop between, off the window, on the counter.
        score = lambda p, s, t, box: (abs(math.dist(p, sink['at']) - 1.4) if sink else 0) + (0 if room.floor.windows.distance(box) > .2 else 1.5) + (0 if box.intersects(counters) else 2)
        spot = self.fit(room, (.6, .55), score, True)
        if spot is None:
            self.ask('gas', f'En {room.name} no quedó lugar para la cocina: ubicarla a mano.')
            return None
        room.floor.taken.append((spot[2], 'CO', 3))
        return {'code': 'CO', 'room': room, 'at': spot[0], 'n': spot[1], 'shape': spot[2], 'given': None}

    def place_heater(self):
        """Gas: on the outer face of the kitchen or laundry wall. Electric: inside one of them."""
        rooms = sorted((r for r in self.rooms if r.kinds & {'cocina', 'lavadero'}), key=lambda r: (r.level, 'lavadero' not in r.kinds or bool(r.kinds & {'bano', 'medio_bano'})))
        if self.choices['energy'] == 'electric':
            for room in rooms:
                spot = self.fit(room, (.5, .5), lambda p, s, t, box: min(t, s.size - t))
                if spot:
                    return {'room': room, 'at': spot[0], 'n': spot[1], 'inside': True}
            self.ask('agua_potable', 'No quedó lugar para el termo eléctrico: ubicarlo a mano.')
            return None
        best = None
        for room in rooms:
            floor = room.floor
            holes = unary_union([floor.windows, *[Point(d['at']).buffer(d['width'] / 2) for d in floor.doors]])
            for s in room.outer(room.strips(floor.high)):
                for t in np.arange(.25, s.size - .2, .1):
                    p = s.at(float(t))
                    q = floor.outside(p, s.n)
                    if q:
                        gap = holes.distance(Point(q)) if not holes.is_empty else 2
                        wet = min((math.dist(f['at'], q) for f in self.fixtures), default=0)
                        value = (room.level, gap < .6, .15 * wet - min(gap, 1.5))
                        if best is None or value < best[0]:
                            best = (value, {'room': room, 'at': q, 'n': (-s.n[0], -s.n[1]), 'inside': False})
        if best is None:
            self.ask('gas', 'Ni la cocina ni el lavadero tienen un muro exterior para el calefón: ubicarlo a mano.')
            return None
        return best[1]

    # --- networks --------------------------------------------------------
    def grid(self, floor, points, prices, guides=True):
        """prices: near a wall, inside a room, outside, in a void; then (shape, price) that win over them."""
        near, room, out, void, *special = prices
        walls = floor.walls.buffer(.12)
        rooms = unary_union([r.shape for r in floor.rooms])
        for shape in (walls, floor.inside, rooms, *[s for s, _ in special]):
            shapely.prepare(shape)

        def cost(x, y):
            value = np.where(shapely.contains_xy(rooms, x, y), room, void)
            value = np.where(shapely.contains_xy(walls, x, y), near, value)
            value = np.where(shapely.contains_xy(floor.inside, x, y), value, out)
            for shape, price in special:
                value = np.where(shapely.contains_xy(shape, x, y), price, value)
            return value
        x, y = floor.guides() if guides else ([], [])
        x0, y0, x1, y1 = floor.inside.bounds
        return Grid(points, (x + [x0 - .6, x1 + .6], y + [y0 - .6, y1 + .6]), cost)

    def tap(self, f):
        return add(f['at'], f['n'], OFF)

    def shafts(self):
        """Where waste and supply change floor: one per group of wet rooms, in a wall that continues below."""
        out = []
        for floor in reversed(self.floors[1:]):
            under = self.floors[self.floors.index(floor) - 1]
            for room in floor.rooms:
                mine = [f for f in self.fixtures if f['room'] is room]
                if not mine:
                    continue
                main = next((f for f in mine if f['code'] == 'WC'), mine[0])
                if any(math.dist(s['at'], main['at']) < 2 for s in out):
                    continue
                best = None
                for strip in room.strips(floor.walls):
                    for t in np.arange(min(.1, strip.size / 2), strip.size, .1):
                        p = add(strip.at(float(t)), strip.n, OFF)
                        below = next((r for r in under.rooms if r.shape.contains(Point(p))), None)
                        lost = not under.walls.buffer(.15).contains(Point(p))
                        value = math.dist(p, main['at']) + 1.5 * lost + (0 if below is None or below.kinds & {'bano', 'medio_bano', 'lavadero', 'cocina', 'guardado'} else 1) + 2 * under.ways.contains(Point(p)) + .6 * any(c != 'TDA' and q.contains(Point(p)) for q, c, _ in under.taken)
                        if best is None or value < best[0]:
                            best = (value, p, lost)
                if best:
                    out.append({'at': best[1], 'top': floor.index, 'room': room})
                    if best[2]:
                        self.ask('alcantarillado', f'La bajada de {room.name} cae separada de los muros del piso de abajo: necesita un shaft.')
        return out

    def storey_of(self, index):
        return next(f for f in self.floors if f.index == index)

    def spans(self, low, high):
        return [f.index for f in self.floors if low <= f.index <= high]

    def source(self):
        """Point outside, beside the main door: where the supply is assumed to arrive."""
        ground = self.floors[0]
        if self.entrance and self.entrance[0] is ground:
            d = self.entrance[1]
            for way in (1, -1):
                p = add(add(d['at'], d['u'], way * (d['width'] / 2 + .5)), d['n'], .5 * d['outer'])
                if not ground.inside.contains(Point(p)):
                    return p
        x0, y0, x1, _ = ground.inside.bounds
        return (x0 + x1) / 2, y0 - .5

    def water(self):
        fixtures, ground = self.fixtures, self.floors[0]
        if not fixtures:
            self.ask('agua_potable', 'No hay artefactos que abastecer.')
            return
        start, heater = self.source(), self.heater
        for n, f in enumerate(fixtures):
            f['id'] = n
        copper = 'Cobre tipo L'
        rising = self.risers
        for service, side in (('agua_fria', 0), ('agua_caliente', 1)):
            takers = [f for f in fixtures if FIXTURES[f['code']][1 + side]]
            if service == 'agua_caliente' and heater is None:
                self.ask('agua_potable', 'Sin ubicación para el calentador no se trazó el agua caliente.')
                break
            depth = -.06 - .06 * side
            home = heater['room'].floor if side else ground
            origin = add(heater['at'], heater['n'], OFF) if side else start
            tops = {f['room'].level for f in takers if f['room'].floor is not home}
            # One riser serves every other floor, next to the first waste shaft.
            riser = add(rising[0]['at'], (.07 * (1 + side), 0)) if tops and rising else None
            below = {}
            for floor in reversed(self.floors):
                mine = [f for f in takers if f['room'].floor is floor]
                ends = {('f', f['id']): self.tap(f) for f in mine}
                if not side and heater and heater['room'].floor is floor:
                    ends['heater'] = add(heater['at'], heater['n'], OFF)
                if floor is home:
                    if riser:
                        ends['riser'] = riser
                    roots = [origin]
                elif riser and ends:
                    roots = [riser]
                else:
                    continue
                if not ends:
                    continue
                grid = self.grid(floor, [*roots, *ends.values()], (1, 2.4, 1.6, 9))
                runs, missing = network(grid, roots, ends)
                if missing:
                    self.ask('agua_potable', f'En {floor.name} quedaron artefactos sin conectar.')
                z = floor.z + depth
                flows = {}
                for r in runs:
                    served = self.served(r['ids'], below)
                    flows[id(r)] = served
                    nominal = self.bore(served, side)
                    self.run(service, (*r['a'], z), (*r['b'], z), nominal, copper, floor.index)
                if floor is not home:
                    below[floor.index] = frozenset().union(*flows.values()) if flows else frozenset()
                for key, p in ends.items():
                    if key == 'riser':
                        continue
                    height = 1.3 if key == 'heater' else FIXTURES[fixtures[key[1]]['code']][7] + .05 * side
                    served = self.served([key], below)
                    self.run(service, (*p, z), (*p, floor.z + height), self.bore(served, side), copper, floor.index, quiet=True)
                self.stops(service, floor, runs, z)
            if riser:
                last = max(tops, default=home.index)
                if last > home.index:
                    served = frozenset().union(*below.values())
                    self.run(service, (*riser, home.z + depth), (*riser, self.storey_of(last).z + depth), self.bore(served, side), copper, home.index, levels=self.spans(home.index, last))
            if side:
                self.run(service, (*origin, home.z + depth), (*origin, home.z + 1.3), self.bore(frozenset(f['id'] for f in takers), 1), copper, home.index, quiet=True)
        self.put('IfcValve', 'Llave de paso general', ['agua_fria'], start, ground.z + .1, (.1, .1, .1), ground.index, predefined='STOPCOCK')
        for f in fixtures:
            name = FIXTURES[f['code']][0]
            hot = ['agua_caliente'] if FIXTURES[f['code']][2] and heater else []
            self.fixture(f, name, ['agua_fria', *hot, 'alcantarillado'])
        if heater:
            gas = self.choices['energy'] == 'gas'
            self.put('IfcBoiler', 'Calefón' if gas else 'Termo eléctrico', ['agua_fria', 'agua_caliente', 'gas' if gas else 'electricidad'], heater['at'], heater['room'].floor.z + 1.3, (.35, .25, .65) if gas else (.5, .5, .9),
                     heater['room'].level, heater['n'], predefined='WATER')
        self.criteria['agua_potable'] = ['Gastos por artefacto del Anexo 3 del RIDAA; diámetros para el gasto máximo probable a no más de 2 m/s (art. 52). Llaves de paso fría y caliente por recinto.', 'Trazado por el piso, desde un punto supuesto junto al acceso.']
        for text in ('Ubicación del medidor y del arranque.', 'Presión disponible y pérdidas de carga hasta el artefacto más desfavorable.', 'Aislación del agua caliente y material definitivo.'):
            self.ask('agua_potable', text)
        if any(f['given'] is None for f in fixtures):
            self.ask('agua_potable', 'Los artefactos que el modelo no traía se ubicaron solos: revisar su posición con arquitectura.')

    def fixture(self, f, name, services):
        """The fixture itself, drawn and named on each sheet that serves it."""
        x0, y0, x1, y1 = f['shape'].bounds
        item = self.put('IfcSanitaryTerminal', name, [s for s in services if s in self.services], f['at'], f['room'].floor.z, (x1 - x0, y1 - y0, .5), f['room'].level, f['n'], given=f['given'])
        item['shape'] = [[[[round(v, 4) for v in p] for p in orient(g).exterior.coords]] for g in getattr(f['shape'], 'geoms', [f['shape']])]
        item['at'] = [round(f['shape'].centroid.x, 4), round(f['shape'].centroid.y, 4)]
        item['label'] = f['code']
        if f['given']:
            item['guid'] = f['given']
        if not item['services']:
            self.items.remove(item)

    def served(self, ids, below):
        """Fixtures whose water goes through: once each, also when it reaches them through the heater."""
        out = set()
        for key in ids:
            if key == 'riser':
                out |= frozenset().union(*below.values())
            elif key == 'heater':
                out |= {('hot', f['id']) for f in self.fixtures if FIXTURES[f['code']][2]}
            else:
                out.add(key[1])
        return frozenset(out)

    def bore(self, served, side):
        """Smallest copper tube that carries the probable flow at 2 m/s or less."""
        flow = {}
        for key in served:
            n, hot = (key[1], True) if isinstance(key, tuple) else (key, side)
            row = FIXTURES[self.fixtures[n]['code']]
            flow[n] = max(flow.get(n, 0), row[2] if hot else row[1])
        total = sum(flow.values())
        probable = min(total, 1.7391 * total ** .6891) / 60000
        return next((nominal for nominal, inner in COPPER if probable / (math.pi * inner ** 2 / 4) <= 2), COPPER[-1][0])

    def stops(self, service, floor, runs, z):
        """A stop valve where each wet room takes its water."""
        for room in floor.rooms:
            mine = {('f', f['id']): f for f in self.fixtures if f['room'] is room and FIXTURES[f['code']][2 if service == 'agua_caliente' else 1]}
            own = [r for r in runs if r['ids'] and r['ids'] <= set(mine)]
            first = [r for r in own if not any(o is not r and r['ids'] <= o['ids'] and o['near'] < r['near'] for o in own)]
            for r in first:
                size = math.dist(r['a'], r['b'])
                t = min(.3, size / 2) / size
                along = ((r['a'][0] - r['b'][0]) / size, (r['a'][1] - r['b'][1]) / size)
                self.valve(service, add(r['b'], along, t * size), floor, z, along)
            # A fixture fed straight from the trunk is closed at its own drop.
            for key in sorted(set(mine) - {k for r in first for k in r['ids']}):
                f = mine[key]
                self.valve(service, self.tap(f), floor, floor.z + .4, (-f['n'][1], f['n'][0]))

    def valve(self, service, at, floor, z, along):
        self.put('IfcValve', 'Llave de paso', [service], at, z, (.08, .08, .08), floor.index, predefined='ISOLATING', turn=[-along[1], along[0]])

    def sewage(self):
        ground, fixtures, shafts = self.floors[0], self.fixtures, self.risers
        if not any(f['code'] == 'WC' for f in fixtures):
            self.ask('alcantarillado', 'Sin baños reconocidos no se trazó la red.')
            return
        pvc = 'PVC sanitario'
        codes = {n: f['code'] for n, f in enumerate(fixtures)}

        def size(ids):
            """The widest outlet upstream; one size more where several small ones meet."""
            widest = max((FIXTURES[codes[i[1]]][4] if i[0] == 'f' else 110 for i in ids), default=110)
            units = sum(FIXTURES[codes[i[1]]][3] for i in ids if i[0] == 'f')
            return 50 if widest == 40 and units > 1 else 75 if widest == 50 and units > 6 else widest
        drain = lambda f: add(f['at'], f['n'], .3 if f['code'] == 'WC' else OFF) if f['code'] not in ('DU', 'TI') else (f['shape'].centroid.x, f['shape'].centroid.y)
        for floor in reversed(self.floors[1:]):
            ends = {('f', n): drain(f) for n, f in enumerate(fixtures) if f['room'].floor is floor}
            roots = [s['at'] for s in shafts if s['top'] >= floor.index]
            if not ends or not roots:
                continue
            runs, missing = network(self.grid(floor, [*roots, *ends.values()], (1, 1.6, 20, 9)), roots, ends)
            if missing:
                self.ask('alcantarillado', f'En {floor.name} quedaron artefactos sin desagüe.')
            self.drains(runs, floor, size, floor.z - .3, pvc)
        ends = {('f', n): drain(f) for n, f in enumerate(fixtures) if f['room'].floor is ground}
        ends.update({('s', n): s['at'] for n, s in enumerate(shafts)})
        heavy = [p for k, p in ends.items() for _ in range(3 if size([k]) == 110 else 1)]
        fronts = unary_union([Point(d['at']).buffer(1.3) for d in ground.doors if d['outer']])
        ring = ground.inside.buffer(1., join_style='mitre')
        ring = biggest(ring).exterior
        spots = [ring.interpolate(i * .25) for i in range(int(ring.length / .25))]
        chamber = min(((p.x, p.y) for p in spots), key=lambda p: (round(sum(math.dist(p, q) for q in heavy) + 4 * fronts.contains(Point(p)), 3), p))
        runs, missing = network(self.grid(ground, [chamber, *ends.values()], (1.2, 1.5, 1.3, 2.5)), [chamber], ends)
        if missing:
            self.ask('alcantarillado', f'En {ground.name} quedaron artefactos sin desagüe.')
        longest = max((r['far'] for r in runs), default=0)
        bottom = ground.z - SEWER - FALL * longest
        self.drains(runs, ground, size, bottom, pvc)
        away = {k: r['far'] for r in runs for k in r['ids'] if math.dist(r['a'], ends[k]) < .01}
        top = self.model['top'] + .6
        for n, s in enumerate(shafts):
            z = bottom + FALL * away.get(('s', n), 0)
            self.run('alcantarillado', (*s['at'], self.storey_of(s['top']).z - .3), (*s['at'], z), 110, pvc, ground.index, levels=self.spans(ground.index, s['top']), family='Bajada de alcantarillado')
            self.run('ventilacion_sanitaria', (*s['at'], self.storey_of(s['top']).z - .3), (*s['at'], top), 110, pvc, s['top'], family='Ventilación')
        # A ground-floor toilet far from the chamber needs its own vent; a house without shafts needs at least one.
        closets = sorted(((away.get(('f', n), 0), n) for n, f in enumerate(fixtures) if f['code'] == 'WC' and f['room'].floor is ground), reverse=True)
        for far, n in closets:
            if far > 3 and not any(('f', n) in r['ids'] and any(k[0] == 's' for k in r['ids']) and r['far'] - r['near'] > 0 and far - r['far'] < 3 for r in runs) or not shafts and n == closets[0][1]:
                p = self.tap(fixtures[n])
                self.run('ventilacion_sanitaria', (*p, bottom + FALL * far), (*p, top), 75, pvc, ground.index, levels=[f.index for f in self.floors], family='Ventilación')
        self.put('IfcDistributionChamberElement', 'Cámara de inspección', ['alcantarillado'], chamber, bottom - .1, (.6, .6, round(ground.z - bottom + .1, 3)), ground.index, predefined='INSPECTIONCHAMBER', label='CI 1')
        units = sum(FIXTURES[c][3] for c in codes.values())
        if units > 230:
            self.ask('alcantarillado', f'La descarga suma {units} UEH: recalcular los diámetros.')
        self.criteria['alcantarillado'] = [f'Descargas del Anexo 5 del RIDAA, {units} UEH en total. Pendiente de 3 % (art. 88) y giros a 45°.', 'Ventilación sobre la cubierta (art. 97). Radier atravesado según el trazado.']
        for text in ('Unión domiciliaria: trazado de la cámara al colector y cota de la calle.', 'Cámaras adicionales en cambios de dirección, y accesibilidad de los registros.', 'Paso de las tuberías del piso superior bajo la losa: requiere cielo falso o coordinarlo con estructura.' if shafts else 'Profundidad de las fundaciones en los cruces.'):
            self.ask('alcantarillado', text)

    def drains(self, runs, floor, size, bottom, material):
        for r in eased(runs):
            self.run('alcantarillado', (*r['a'], bottom + FALL * r['far']), (*r['b'], bottom + FALL * r['near']), size(r['ids']), material, floor.index, **({'mute': True} if r.get('elbow') else {}))

    def gas(self):
        if self.choices['energy'] == 'electric':
            return
        users = [('Cocina', self.cooker), ('Calefón', self.heater)]
        floors = {u['room'].floor for _, u in users if u}
        if not floors:
            self.ask('gas', 'Sin cocina ni calefón ubicados no se trazó la red.')
            return
        floor = min(floors, key=lambda f: f.index)
        ends = {}
        for name, u in users:
            if u and u['room'].floor is floor:
                ends[name] = add(u['at'], u['n'], OFF)
            elif u:
                self.ask('gas', f'{name} queda en otro piso: trazar su alimentación.')
        anchor = self.heater if self.heater and self.heater['room'].floor is floor else self.cooker
        doors = unary_union([Point(d['at']).buffer(d['width'] / 2 + .6) for d in floor.doors] + [floor.windows.buffer(.3)])
        best = None
        for ring in [g.exterior for g in getattr(floor.inside, 'geoms', [floor.inside])]:
            for a, b in zip(ring.coords, ring.coords[1:]):
                if math.dist(a, b) < .8:
                    continue
                wall = Strip(a, b, (0, 0))
                n = (wall.u[1], -wall.u[0]) if area(list(ring.coords)) > 0 else (-wall.u[1], wall.u[0])
                for t in np.arange(.4, wall.size - .3, .1):
                    p = wall.at(float(t))
                    far = math.dist(p, anchor['at'])
                    value = (doors.contains(Point(p)), far < 1, far)
                    if best is None or value < best[0]:
                        best = (value, p, n)
        _, meter, n = best
        start = add(meter, n, OFF)
        closed = unary_union([r.shape for r in floor.rooms if r.kinds & {'dormitorio', 'bano', 'medio_bano'}])
        skin = floor.inside.buffer(.14, join_style='mitre').difference(floor.inside)
        ways = unary_union([Point(d['at']).buffer(d['width'] / 2 + .1) for d in floor.doors])
        runs, missing = network(self.grid(floor, [start, *ends.values()], (1.6, 6, 2.5, 30, (skin, 1), (ways, 30), (closed, 40))), [start], ends)
        if missing:
            self.ask('gas', 'Quedó un artefacto sin conectar.')
        self.gas_zones = {floor.index: []}
        z = floor.z + .3
        for r in runs:
            self.run('gas', (*r['a'], z), (*r['b'], z), None, 'Cobre tipo L', floor.index, mute=True)
            self.gas_zones[floor.index].append(LineString([r['a'], r['b']]).intersection(unary_union([r.shape for r in floor.rooms])).buffer(.5))
        for name, p in ends.items():
            u = dict(users)[name]
            self.run('gas', (*p, z), (*p, floor.z + (.5 if name == 'Cocina' else 1.3)), None, 'Cobre tipo L', floor.index, quiet=True)
            side = (-u['n'][1], u['n'][0])
            self.put('IfcValve', 'Llave de paso de gas', ['gas'], add(p, side, .25), floor.z + .5, (.08, .08, .08), floor.index, predefined='GASTAP')
            if u['room'].shape.contains(Point(add(p, u['n'], .05))):
                self.gas_zones[floor.index].append(Point(p).buffer(.75))
        self.put('IfcFlowMeter', 'Medidor de gas', ['gas'], meter, floor.z + .4, (.3, .25, .4), floor.index, n, predefined='GASMETER')
        if self.cooker:
            c = self.cooker
            self.cooker_item(c, 'Cocina a gas', ['gas'])
            solid = [c['shape'].buffer(.25), floor.windows, floor.ways]
            outer = self.free(c['room'].outer(c['room'].high), solid) or self.free(c['room'].outer(c['room'].low), solid[:1])
            low = self.nearest([s for s in outer if s.size > .4], c['at'], .3)
            if low:
                for text, height in (('Celosía inferior', .15), ('Celosía superior', max(1.9, c['room'].height - .35))):
                    self.put('IfcAirTerminal', text, ['gas'], low[0] if height < 1 else add(low[0], (-low[1][1], low[1][0]), .22), floor.z + height, (.2, .05, .15), floor.index, low[1], predefined='GRILLE', mute=True)
            else:
                self.ask('gas', 'La cocina no tiene muro exterior libre: resolver la ventilación del recinto.')
        self.criteria['gas'] = ['Calefón por fuera, nunca en dormitorios ni baños, y una llave de paso a la vista por artefacto (D.S. 66, art. 70 y 75).', 'Tuberías a 50 cm de enchufes, interruptores y tablero (art. 46).']
        for text in ('Diámetros, según la potencia de los artefactos, el tipo de gas y el largo.', 'Superficie libre de las celosías y volumen mínimo de la cocina (D.S. 66, capítulo IX).', 'Distancia del calefón y su conducto a ventanas y vecinos.', 'Ubicación del medidor o de los cilindros, y su distancia al medidor eléctrico.'):
            self.ask('gas', text)

    def cooker_item(self, c, text, services):
        x0, y0, x1, y1 = c['shape'].bounds
        item = self.put('IfcElectricAppliance' if 'electricidad' in services else 'IfcBurner', text, services, c['at'], c['room'].floor.z, (.6, .55, .9), c['room'].level, c['n'], given=c['given'], label='CO')
        item['shape'] = [[[[round(v, 4) for v in p] for p in orient(g).exterior.coords]] for g in getattr(c['shape'], 'geoms', [c['shape']])]
        if c['given']:
            item['guid'] = c['given']

    def climate(self):
        for room in self.rooms:
            floor, top = room.floor, room.floor.z + room.height
            outer = room.outer(room.high)
            if room.kinds & {'dormitorio', 'estar'}:
                wide = [s for s in self.free(outer, floor.leaves) if s.size >= .9]
                if not wide:
                    self.ask('climatizacion', f'{room.name} no tiene muro exterior libre para un equipo: resolver su ubicación.')
                    continue
                s = max(wide, key=lambda s: round(s.size, 2))
                p = s.at(s.size / 2)
                q = floor.outside(p, s.n) or add(p, s.n, -.2)
                back, z = (-s.n[0], -s.n[1]), min(floor.z + 2.05, top - .35)
                self.run('climatizacion', (*add(p, s.n, .1), z + .05), (*add(q, back, .12), z + .05), None, 'Cobre aislado', room.level, mute=True, family='Línea frigorífica')
                self.put('IfcUnitaryEquipment', 'Unidad interior', ['climatizacion'], p, z, (.8, .22, .3), room.level, s.n, predefined='SPLITSYSTEM', label='UI')
                self.put('IfcUnitaryEquipment', 'Unidad exterior', ['climatizacion'], add(q, back, .1), floor.z + .1, (.8, .3, .6), room.level, back, predefined='AIRCONDITIONINGUNIT', label='UE')
                self.splits.append({'room': room, 'at': p, 'n': s.n})
            if room.kinds & {'bano', 'medio_bano', 'cocina'}:
                hood = 'cocina' in room.kinds
                start = (self.cooker['at'], self.cooker['n']) if hood and self.cooker and self.cooker['room'] is room else None
                if hood and start is None:
                    continue
                c = add(start[0], start[1], .28) if hood else (room.shape.centroid.x, room.shape.centroid.y)
                exit_ = self.nearest([s for s in outer if s.size > .3], c, .15)
                z = top - .12
                if exit_:
                    p, n = exit_
                    fan = c if hood else add(p, n, min(.6, max(.3, math.dist(p, c))))
                    q = floor.outside(p, n) or p
                    bend = add(fan, n, (p[0] - fan[0]) * n[0] + (p[1] - fan[1]) * n[1])
                    if math.dist(bend, p) < .05:
                        self.run('ventilacion', (*fan, z), (*q, z), 100, 'Acero galvanizado', room.level, 'IfcDuctSegment')
                    else:
                        turn = add(p, n, .15)
                        mid = add(fan, n, (turn[0] - fan[0]) * n[0] + (turn[1] - fan[1]) * n[1])
                        for a, b in ((fan, mid), (mid, turn), (turn, q)):
                            self.run('ventilacion', (*a, z), (*b, z), 100, 'Acero galvanizado', room.level, 'IfcDuctSegment')
                    self.put('IfcAirTerminal', 'Descarga al exterior', ['ventilacion'], add(q, n, -.1), z - .08, (.16, .1, .16), room.level, predefined='LOUVRE')
                else:
                    fan = c
                    above = [f for f in self.floors if f.index > floor.index]
                    self.run('ventilacion', (*fan, z), (*fan, self.model['top'] + .6), 100, 'Acero galvanizado', room.level, 'IfcDuctSegment', levels=[room.level, *(f.index for f in above)])
                    self.ask('climatizacion', f"{room.name} no da al exterior: el ducto sube{' por el piso de arriba' if above else ' a la cubierta'} y necesita su paso (OGUC 4.1.3).")
                self.put('IfcFan', 'Campana' if hood else 'Extractor', ['ventilacion'], fan, z - (.6 if hood else .05), (.25, .25, .12), room.level)
        self.criteria['climatizacion'] = ['Un equipo por dormitorio y estar, con su unidad exterior al otro lado del muro. Extracción en baños y cocina, sin compartir ducto (OGUC 4.1.3).']
        for text in ('Cálculo de cargas térmicas y capacidad de cada equipo.', 'Desagüe de condensado y ruido de las unidades exteriores.', 'Caudales de extracción y sección de los ductos.'):
            self.ask('climatizacion', text)

    # --- electricity -----------------------------------------------------
    def centres(self, room):
        """One lighting centre, or two over 10 m2, each in the middle of its share of the room."""
        shape = room.shape
        if shape.area <= 10:
            parts = [shape]
        else:
            p = list(shape.minimum_rotated_rectangle.exterior.coords)
            i = 0 if math.dist(p[0], p[1]) >= math.dist(p[1], p[2]) else 1
            size = math.dist(p[i], p[i + 1])
            u = ((p[i + 1][0] - p[i][0]) / size, (p[i + 1][1] - p[i][1]) / size)
            half = lambda t: shape.intersection(LineString([add(p[i], u, -1), add(p[i], u, t)]).buffer(1000, cap_style='flat'))
            low, high = 0., size
            for _ in range(30):
                middle = (low + high) / 2
                low, high = (middle, high) if half(middle).area < shape.area / 2 else (low, middle)
            parts = [biggest(half(low)), biggest(shape.difference(half(low)))]
        points = [g.centroid if g.contains(g.centroid) else g.representative_point() for g in parts]
        return [(round(q.x, 2), round(q.y, 2)) for q in points]

    def switch_spots(self, room, count):
        doors = [d for d in room.floor.doors if room in d['sides']]
        strips = self.free(room.high, [*room.floor.leaves, *self.electric_zones(room)]) or room.high
        if not strips:
            return []
        if doors:
            def rank(d):
                other = next((s for s in d['sides'] if s is not room), None)
                return (3 if other and other.kinds & {'bano', 'medio_bano', 'guardado'} else 2 if other and not other.kinds & {'circulacion', 'estar'} else 1 if d['outer'] and 'exterior' not in room.kinds else 0, -d['width'])
            d = min(doors, key=rank)
            jambs = [add(d['at'], d['u'], way * (d['width'] / 2 + .15)) for way in (1, -1)]
            if len(d['hinges']) == 1:  # by the side that opens
                jambs.sort(key=lambda p: -math.dist(p, d['hinges'][0]))
            spots = [self.nearest(strips, p, .08) for p in jambs]
            first = spots[0] if math.dist(spots[0][0], jambs[0]) < .6 or math.dist(spots[0][0], jambs[0]) <= math.dist(spots[1][0], jambs[1]) else spots[1]
        else:  # open to the next space: where the opening ends
            gap = room.shape.exterior.difference(unary_union([LineString([s.a, s.b]).buffer(.05) for s in room.strips(room.floor.walls)]) if room.high else Polygon())
            goal = (gap.centroid.x, gap.centroid.y) if not gap.is_empty else (room.shape.centroid.x, room.shape.centroid.y)
            first = self.nearest(strips, goal, .15)
        out = [first]
        if count > 1:
            p, n = first
            u = (-n[1], n[0])
            tries = [add(p, u, way * .16) for way in (1, -1)]
            out.append((min(tries, key=lambda q: math.dist(self.nearest(strips, q, 0)[0], q)), n))
        return out

    def electric_zones(self, room):
        """Where no outlet or switch goes: by gas, in the shower volumes, and under what was placed."""
        zones = list(self.gas_zones.get(room.level, []))
        for f in self.fixtures:
            if f['room'] is room:
                zones.append(f['shape'].buffer(.62) if f['code'] in ('DU', 'TI') else f['shape'].buffer(.02) if f['code'] in ('WC', 'LV') else f['shape'].buffer(-.1))
        return zones

    def spread(self, strips, count):
        """Even places along the free wall: [(point, normal)]."""
        parts = [(s, min(.2, s.size / 2)) for s in strips if s.size >= .3] or [(s, s.size / 2) for s in strips]
        total = sum(max(s.size - 2 * m, 1e-6) for s, m in parts)
        out = []
        for i in range(count):
            t = (i + .5) * total / count
            for s, m in parts:
                usable = max(s.size - 2 * m, 1e-6)
                if t <= usable + 1e-9:
                    out.append((s.at(m + t), s.n))
                    break
                t -= usable
        return out

    def beside(self, strips, shape, count, apart=.5):
        """The free places closest to a footprint, kept apart: [(point, normal)]."""
        tries = [(s.at(float(t)), s.n) for s in strips if s.size >= .2 for t in np.arange(.1, s.size - .1 + .001, .05)]
        out = []
        for p, n in sorted(tries, key=lambda r: round(shape.distance(Point(r[0])), 3)):
            if len(out) < count and all(math.dist(p, q) >= apart for q, _ in out):
                out.append((p, n))
        return out

    def panel_spot(self):
        """Main board: near the entrance, never in bedrooms, bathrooms, laundries or closets (RIC 10, 5.1.3.2)."""
        order = {'circulacion': 0, 'estar': 0, 'estudio': 1, 'cocina': 2, 'garage': 2}
        goal = self.entrance[1]['at'] if self.entrance else self.source()
        best = None
        for room in self.floors[0].rooms:
            if not room.kinds or room.kinds - set(order):
                continue
            strips = [s for s in self.free(room.high, [*self.floors[0].sweeps, self.floors[0].ways, *self.electric_zones(room)]) if s.size >= .6]
            spot = self.nearest(strips, goal, .3)
            if spot:
                value = (max(order[k] for k in room.kinds), math.dist(spot[0], goal))
                if best is None or value < best[0]:
                    best = (value, spot, room)
        return best and best[1:]

    def electricity(self):
        found = self.panel_spot()
        if found is None:
            self.ask('electricidad', 'No hay un recinto permitido con muro libre para el tablero: ubicarlo a mano.')
            panel, home = (self.source(), (0, 1)), self.floors[0].rooms[0]
        else:
            panel, home = found
            home.floor.taken.append((Point(panel[0]).buffer(.35), 'TDA', 3))
        points = []  # {'use', 'room', 'at', 'n', 'z', 'text'}
        for room in self.rooms:
            k, base, name = room.kinds, room.floor.z, room.name
            if 'exterior' in k:
                continue
            if not k:
                self.ask('electricidad', f'{name}: no se reconoció su uso, así que sólo lleva luz. Indícalo para proponer enchufes.')
            lamps = self.centres(room)
            switches = self.switch_spots(room, len(lamps))
            for n, p in enumerate(lamps):
                lamp = {'use': 'luz', 'room': room, 'at': p, 'n': None, 'z': base + room.height - .1}
                points.append(lamp)
                if n < len(switches):
                    points.append({'use': 'interruptor', 'room': room, 'at': switches[n][0], 'n': switches[n][1], 'z': base + 1.1, 'lamp': lamp})
                else:
                    self.ask('electricidad', f'{name}: sin muro libre para el interruptor.')
            zones = [*self.electric_zones(room), *[Point(s[0]).buffer(.25) for s in switches], *[s for s, c, _ in room.floor.taken if c == 'TDA'], *room.floor.leaves]
            perimeter = room.shape.exterior.length
            wanted = []
            if k & set(HABITABLE):
                wanted.append(('enchufe', math.ceil(perimeter / 8 - 1e-6), room.low, .3, None))
            if 'cocina' in k:
                tops = [s for s, c, h in room.floor.taken if .6 <= h <= 1.1 or c == 'LP']
                # A sofa or a table of an open room is no counter: only what stands with the sink or the cooker.
                wet = unary_union([s for s, c, _ in room.floor.taken if c in ('LP', 'CO') and s.intersects(room.shape)]).buffer(.15)
                counters = unary_union([s for s in tops if s.intersects(wet)] or tops)
                near = counters.buffer(.12)
                over = [p for s in room.high for p in s.part(lambda q: near.contains(Point(add(q, s.n, .06))))]
                roomy = sum(s.size for s in self.free(over, zones)) >= 1.2
                # With a window over the counter: the free wall closest to it, not anywhere in the room.
                wanted.append(('cocina', 3, over if roomy else room.high, 1.1, None if roomy or counters.is_empty else counters))
            if 'lavadero' in k:
                wanted.append(('cocina', 1, room.high, 1.1, next((f['at'] for f in self.fixtures if f['room'] is room and f['code'] == 'LV'), None)))
            if k & {'bano', 'medio_bano'}:
                wanted.append(('enchufe', 1, room.high, 1.1, next((f['at'] for f in self.fixtures if f['room'] is room and f['code'] == 'LM'), None)))
            for use, count, strips, height, goal in wanted:
                strips = self.free(strips, zones)
                spots = self.beside(strips, goal, count) if hasattr(goal, 'geom_type') else [s for s in [self.nearest(strips, goal, .1)] if s] if goal else self.spread(strips, count)
                if len(spots) < count:
                    self.ask('electricidad', f"{name}: {'faltan' if count > 1 else 'falta'} {count - len(spots)} de {count} enchufes por falta de muro libre." if count > 1 else f'{name}: sin muro libre para el enchufe a la distancia exigida.')
                points += [{'use': use, 'room': room, 'at': p, 'n': n, 'z': base + height} for p, n in spots]
                zones += [Point(p).buffer(.3) for p, _ in spots]
        electric = self.choices['energy'] == 'electric'
        if electric and self.cooker:
            points.append({'use': 'horno', 'room': self.cooker['room'], 'at': self.cooker['at'], 'n': self.cooker['n'], 'z': self.cooker['room'].floor.z + .5})
        if electric and self.heater:
            points.append({'use': 'termo', 'room': self.heater['room'], 'at': add(self.heater['at'], (-self.heater['n'][1], self.heater['n'][0]), .35), 'n': self.heater['n'], 'z': self.heater['room'].floor.z + 1.2})
        points += [{'use': 'clima', 'room': s['room'], 'at': add(s['at'], (-s['n'][1], s['n'][0]), .55), 'n': s['n'], 'z': s['room'].floor.z + min(2.1, s['room'].height - .3)} for s in self.splits]
        self.board = board(points)
        self.wire(points, panel, home, found is not None)
        area_ = sum(r.shape.area for r in self.rooms)
        self.criteria['electricidad'] = ['RIC N° 10: un centro de luz por recinto y dos sobre 10 m², cada uno con su interruptor; un enchufe doble cada 8 m de perímetro; tres en cocina y uno en lavadero.',
                                         f"{len(self.board['circuits'])} circuitos (mínimo {3 if area_ >= 30 else 2}), con diferencial de 30 mA para tres circuitos como máximo. Enchufes a más de 60 cm de ducha o tina (RIC N° 11)."]
        for text in ('Demanda, protección general y alimentador: no menos de 25 A y 4 mm² (RIC N° 10, 5.2.1).', 'Caída de tensión, ocupación de ductos y selectividad de protecciones.', 'Puesta a tierra y ubicación del empalme.', 'Consumo de extractores y campana.', 'Corrientes débiles: citofonía, datos y alarma no se proponen.'):
            self.ask('electricidad', text)
        if self.splits or electric:
            self.ask('electricidad', 'Potencia de los equipos de clima, horno o termo, para confirmar sus circuitos.')

    def wire(self, points, panel, home, real):
        spec = {'luz': ('IfcLightFixture', 'Centro de luz', (.2, .2, .08), 'POINTSOURCE'), 'interruptor': ('IfcSwitchingDevice', 'Interruptor', (.08, .04, .12), 'TOGGLESWITCH'), 'enchufe': ('IfcOutlet', 'Enchufe doble', (.12, .04, .08), 'POWEROUTLET'),
                'cocina': ('IfcOutlet', 'Enchufe doble 10/16 A', (.12, .04, .08), 'POWEROUTLET'), 'horno': ('IfcOutlet', 'Punto de cocina eléctrica', (.12, .04, .08), 'POWEROUTLET'),
                'termo': ('IfcOutlet', 'Punto de termo', (.12, .04, .08), 'POWEROUTLET'), 'clima': ('IfcOutlet', 'Punto de clima', (.12, .04, .08), 'POWEROUTLET')}
        if real:
            self.put('IfcElectricDistributionBoard', 'Tablero de distribución', ['electricidad'], panel[0], home.floor.z + 1.3, (.4, .1, .5), home.level, panel[1], predefined='DISTRIBUTIONBOARD', label='TDA')
        for p in points:
            kind, text, size, enum = spec[p['use']]
            p['item'] = self.put(kind, text, ['electricidad'], p['at'], p['z'] - size[2] / 2, size, p['room'].level, p['n'], predefined=enum, circuit=p['mark'].split(' ')[0], mark=p['mark'].split(' ')[1] if p['use'] == 'interruptor' else p['mark'])
        climb = {}
        for circuit in self.board['circuits']:
            lighting = circuit['use'] == 'luz'
            family, layer = ('Canalización de alumbrado', None) if lighting else ('Canalización de enchufes', 'EL-ENCHUFES')
            link = lambda a, b, level, **more: self.run('electricidad', a, b, 20, 'PVC', level, 'IfcCableCarrierSegment', family=family, mute=True, **({'layer': layer} if layer else {}), **({'circuit': circuit['code']}), **more)
            for floor in self.floors:
                mine = [p for p in circuit['points'] if p['room'].floor is floor]
                if not mine:
                    continue
                roof = lambda p: floor.z + p['room'].height - .05
                z = max(roof(p) for p in mine)
                climb[floor.index] = z
                start = add(panel[0], panel[1], .05)
                mine += [p for p in points if p.get('lamp') in mine]
                ends = {n: p['at'] if p['n'] is None else add(p['at'], p['n'], .05) for n, p in enumerate(mine)}
                # Lighting crosses the ceiling; outlets are fed along the walls.
                runs, _ = network(self.grid(floor, [start, *ends.values()], (1.1, 1, 20, 1.5) if lighting else (1, 1.8, 20, 2.5)), [start], ends)
                for r in runs:
                    link((*r['a'], z), (*r['b'], z), floor.index)
                for n, p in enumerate(mine):
                    link((*ends[n], z), (*ends[n], p['z']), floor.index, quiet=True)
                low = home.floor.z + 1.8
                crossed = self.spans(home.level, floor.index)
                link((*start, low), (*start, z), home.level, quiet=floor is home.floor, levels=crossed)

    def build(self):
        self.services = {s for f in self.wanted for s in FAMILY[f]}
        self.splits, self.gas_zones, self.board = [], {}, None
        self.furnish()
        self.risers = self.shafts()
        # Networks depend on each other, so all are laid out and only the missing ones are kept.
        self.water()
        self.sewage()
        self.gas()
        self.climate()
        self.electricity()
        if self.choices['energy'] == 'electric' and self.cooker:
            self.cooker_item(self.cooker, 'Cocina eléctrica', ['electricidad'])
        items = []
        for item in self.items:
            item['services'] = [s for s in item['services'] if s in self.services]
            if item['services']:
                items.append(item)
        kept = [f for f in self.wanted if any(set(i['services']) & set(FAMILY[f]) for i in items)]
        used = {kind for r in self.rooms for kind in r.kinds}
        return items, {
            'families': kept, 'energy': self.choices['energy'], 'board': self.summary() if 'electricidad' in kept else None,
            'criteria': {f: self.criteria.get(f, []) for f in kept}, 'pending': {f: self.pending[f] for f in self.wanted if self.pending[f]},
            'rooms': [{'id': r.guid, 'level': r.floor.name, 'name': r.name, 'm2': round(r.shape.area, 2), 'kinds': sorted(r.kinds), 'chosen': r.guid in self.choices['rooms']} for r in self.rooms],
            'kinds': [{'key': k, 'name': v} for k, v in KINDS.items()], 'placed_fixtures': sum(f['given'] is None for f in self.fixtures), 'recognised': len(used) > 0}

    def summary(self):
        return {**self.board, 'circuits': [{k: v for k, v in c.items() if k != 'points'} for c in self.board['circuits']]}


def area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) / 2


def propose(model, choices, seed, wanted):
    """(items to draw, report) for the families of installations that the model does not bring."""
    return Proposal(model, choices, seed, wanted).build()
