"""Isolated process: one confirmed 2D draft in, one IFC4 architecture model out.

Walls, openings and rooms keep the measures of the plan. Heights, slabs and roof
come from the draft; the property set of the building says which were assumed.
Identical input gives identical bytes.
"""
import json
import math
import re
import sys
import uuid

import numpy as np

PSET = 'Origen_del_plano'


class InputError(ValueError):
    """Message written for the person who confirmed the plan."""


class Model:
    def __init__(self, draft, seed):
        import ifcopenshell
        import ifcopenshell.guid
        self.guids, self.seed, self.count = ifcopenshell.guid, seed, 0
        self.f = f = ifcopenshell.file(schema='IFC4')
        self.axes, self.parent = self.frame((0, 0, 0)), None  # parent: where a building sits on its lot
        north = None if draft['north_deg'] is None else f.createIfcDirection((math.sin(math.radians(draft['north_deg'])), math.cos(math.radians(draft['north_deg']))))
        self.context = f.createIfcGeometricRepresentationContext(None, 'Model', 3, 1e-5, self.axes, north)
        units = f.createIfcUnitAssignment([f.createIfcSIUnit(None, 'LENGTHUNIT', None, 'METRE'), f.createIfcSIUnit(None, 'AREAUNIT', None, 'SQUARE_METRE'), f.createIfcSIUnit(None, 'PLANEANGLEUNIT', None, 'RADIAN')])
        project = f.createIfcProject(self.guid(), None, draft['project'], None, None, None, None, [self.context], units)
        site = f.createIfcSite(self.guid(), None, 'Terreno sin definir')
        self.building = f.createIfcBuilding(self.guid(), None, draft['project'])
        self.aggregate(project, [site])
        self.aggregate(site, [self.building])
        self.storeys = []

    def guid(self):
        self.count += 1
        return self.guids.compress(uuid.uuid5(uuid.NAMESPACE_URL, f'edivetra-plano/{self.seed}/{self.count}').hex)

    def aggregate(self, parent, children):
        self.f.createIfcRelAggregates(self.guid(), None, None, None, parent, children)

    def frame(self, origin, z=(0, 0, 1), x=(1, 0, 0)):
        f, numbers = self.f, lambda v: tuple(round(float(n), 7) for n in v)
        return f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(numbers(origin)), f.createIfcDirection(numbers(z)), f.createIfcDirection(numbers(x)))

    def storey(self, name, elevation):
        item = self.f.createIfcBuildingStorey(self.guid(), None, name, None, None, self.f.createIfcLocalPlacement(self.parent, self.frame((0, 0, elevation))), None, None, 'ELEMENT', round(float(elevation), 6))
        self.storeys.append((item, []))
        return self.storeys[-1]

    def loop(self, ring):
        points = [self.f.createIfcCartesianPoint((round(float(x), 6), round(float(y), 6))) for x, y in ring]
        if points[0].Coordinates == points[-1].Coordinates:
            points.pop()
        return self.f.createIfcPolyline([*points, points[0]])

    def solid(self, kind, name, rings, depth, origin=(0, 0, 0), z=(0, 0, 1), x=(1, 0, 0), storey=None, placement=None, **extra):
        """Extrude outlines (outer, *holes) drawn on the plane (origin, x, z cross x)."""
        f = self.f
        outer, *holes = [self.loop(r) for r in rings]
        profile = f.createIfcArbitraryProfileDefWithVoids('AREA', None, outer, holes) if holes else f.createIfcArbitraryClosedProfileDef('AREA', None, outer)
        body = f.createIfcExtrudedAreaSolid(profile, self.frame(origin, z, x), f.createIfcDirection((0., 0., 1.)), float(depth))
        shape = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(self.context, 'Body', 'SweptSolid', [body])])
        item = f.create_entity(kind, GlobalId=self.guid(), Name=name, ObjectPlacement=f.createIfcLocalPlacement(self.parent, placement or self.axes), Representation=shape, **extra)
        if storey:
            if kind == 'IfcSpace':
                self.aggregate(storey[0], [item])
            else:
                storey[1].append(item)
        return item

    def plate(self, kind, name, shape, low, high, storey, **extra):
        """Every polygon of a flat shape, extruded between two heights."""
        return [(self.solid(kind, name, [r.coords for r in (p.exterior, *p.interiors)], high - low, (0, 0, low), storey=storey, **extra), p)
                for p in polygons(shape, .0005)]

    def properties(self, rows):
        f = self.f
        items = [f.createIfcPropertySingleValue(name, note, f.create_entity('IfcText', value), None) for name, note, value in rows]
        f.createIfcRelDefinesByProperties(self.guid(), None, None, None, [self.building], f.createIfcPropertySet(self.guid(), None, PSET, None, items))

    def text(self):
        self.aggregate(self.building, [s for s, _ in self.storeys])
        for storey, items in self.storeys:
            if items:
                self.f.createIfcRelContainedInSpatialStructure(self.guid(), None, None, None, items, storey)
        self.f.header.file_name.name = 'modelo-desde-plano.ifc'
        self.f.header.file_name.time_stamp = '2000-01-01T00:00:00'
        return self.f.to_string()


def polygons(shape, minimum=0.):
    return [g for g in getattr(shape, 'geoms', [shape]) if g.geom_type == 'Polygon' and g.area > minimum]


def wall_shapes(walls):
    """One outline per wall that share their edges instead of overlapping."""
    import plan_trace as trace
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    whole = trace.wall_union(walls)
    bodies = [LineString([w['a'], w['b']]).buffer(w['t'] / 2, cap_style='flat') for w in walls]
    order = sorted(range(len(walls)), key=lambda i: (-walls[i]['t'], -math.dist(walls[i]['a'], walls[i]['b']), i))
    taken, out = Polygon(), [None] * len(walls)
    # Corners outside both rectangles go to the first wall that touches them.
    corners = polygons(whole.difference(unary_union(bodies)), 1e-6)
    for i in order:
        mine = [c for c in corners if c.buffer(.002).intersection(bodies[i]).area > 1e-6]
        corners = [c for c in corners if c not in mine]
        shape = unary_union([bodies[i], *[c.buffer(.0005, join_style='mitre') for c in mine]])
        out[i] = shape.difference(taken).buffer(-.0004, join_style='mitre').buffer(.0004, join_style='mitre')
        taken = unary_union([taken, shape])
    return whole, out


def footprint(whole):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    return unary_union([Polygon(p.exterior) for p in polygons(whole.buffer(.01, join_style='mitre').buffer(-.01, join_style='mitre'))])


def flight_box(s, extra=0.):
    from shapely.geometry import LineString
    a, b = np.array(s['a']), np.array(s['b'])
    u = (b - a) / math.dist(a, b)
    return LineString([a - u * extra, b + u * extra]).buffer(s['width'] / 2, cap_style='flat')


def landings(stairs):
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    out = []
    for f, g in zip(stairs, stairs[1:]):
        parts = []
        for s, end, way in ((f, 'b', 1), (g, 'a', -1)):
            a, b = np.array(s['a']), np.array(s['b'])
            u = (b - a) / math.dist(a, b) * way
            p = np.array(s[end])
            parts.append(LineString([p, p + u * min(f['width'], g['width'])]).buffer(s['width'] / 2, cap_style='flat'))
        out.append(unary_union(parts).convex_hull.difference(unary_union([flight_box(f), flight_box(g)])))
    return out


def draw_stairs(m, stairs, z, height, storey):
    """Flights and landings that share the height between the drawn risers."""
    rise, base = height / sum(s['risers'] for s in stairs), z
    for n, s in enumerate(stairs):
        a, b = np.array(s['a']), np.array(s['b'])
        size, count = math.dist(a, b), s['risers'] - 1
        u, going = (b - a) / size, size / count
        steps = [(0, 0)]
        for i in range(count):
            steps += [(i * going, (i + 1) * rise), ((i + 1) * going, (i + 1) * rise)]
        under = count * rise - .2
        if n == 0 and under > 0:
            steps += [(size, under), (max(.02, size - under * going / rise), 0)] if size - under * going / rise < size - .05 else []
        else:
            steps += [(size, under), (0, -.2)]
        side = np.array([u[1], -u[0]])  # z cross x of the sketch plane is up
        start = a - side * s['width'] / 2
        m.solid('IfcStair', f'Escalera tramo {n + 1}', [steps], s['width'], (*start, base), z=(*side, 0), x=(*u, 0), storey=storey)
        base += s['risers'] * rise
        if n < len(stairs) - 1:
            m.plate('IfcStair', 'Descanso', landings(stairs)[n], base - .15, base, storey)


def flights(level):
    """One staircase of a traced plan, or the several of a building with more than one core."""
    return level.get('staircases') or ([level['stairs']] if level['stairs'] else [])


def draw_opening(m, wall, o, pieces, z, storey, name):
    import shapely
    from shapely.geometry import LineString
    a, b = np.array(wall['a']), np.array(wall['b'])
    u = (b - a) / math.dist(a, b)
    n = np.array([-u[1], u[0]])
    start, end = a + u * (o['at'] - o['width'] / 2), a + u * (o['at'] + o['width'] / 2)
    hole = LineString([start, end]).buffer(wall['t'] / 2 + .05, cap_style='flat')
    low, high = o['sill'], o['head']
    void = None
    for piece, shape in pieces:
        if shape.intersection(hole).area < 1e-4:
            continue
        below = .02 if low < .001 else 0
        void = m.solid('IfcOpeningElement', name, [hole.exterior.coords], high - low + below, (0, 0, z + low - below))
        m.f.createIfcRelVoidsElement(m.guid(), None, None, None, piece, void)
    if void is None or o['kind'] == 'void':
        return
    size = {'OverallHeight': round(high - low, 6), 'OverallWidth': round(o['width'], 6)}
    if o['kind'] == 'window':
        glass = LineString([start, end]).buffer(.03, cap_style='flat')
        part = m.solid('IfcWindow', name, [shapely.get_coordinates(glass)], high - low, (0, 0, z + low), storey=storey, **size)
    else:
        # Leaf in its own frame: x along the door, y towards the side it opens to.
        flip = o['side'] < 0
        origin, x_axis = (end, -u) if flip else (start, u)
        operation = {'double': 'DOUBLE_DOOR_SINGLE_SWING', 'single': 'SINGLE_SWING_LEFT' if (o['hinge'] == 'a') != flip else 'SINGLE_SWING_RIGHT'}.get(o['swing'], 'NOTDEFINED')
        w = o['width']
        part = m.solid('IfcDoor', name, [[(0, -.02), (w, -.02), (w, .02), (0, .02)]], high - low, storey=storey, placement=m.frame((*origin, z + low), x=(*x_axis, 0)), OperationType=operation, **size)
    m.f.createIfcRelFillsElement(m.guid(), None, None, None, void, part)


def gable(m, area, z, roof, storey, warnings):
    """Two slopes over a rectangular floor; None when the floor is not one."""
    frame = area.minimum_rotated_rectangle
    if frame.geom_type != 'Polygon' or area.area < .97 * frame.area:
        warnings.append('La planta superior no es un rectángulo: la cubierta a dos aguas se reemplazó por una plana.')
        return False
    p = np.array(frame.exterior.coords)
    sides = [math.dist(p[0], p[1]), math.dist(p[1], p[2])]
    along = int(np.argmax(sides)) if roof['axis'] == 'long' else int(np.argmin(sides))
    u = (p[along + 1] - p[along]) / sides[along]
    span, length = sides[1 - along], sides[along]
    v = np.array([-u[1], u[0]])  # shapely may return either orientation
    corner = min(p[:4], key=lambda q: (round(float(q @ u), 6), round(float(q @ v), 6)))
    slope, eave = roof['slope'] / 100, roof['eave']
    ridge, t = slope * span / 2, .12 * math.hypot(1, slope)
    for name, at in (('Faldón 1', lambda y: y), ('Faldón 2', lambda y: span - y)):
        section = [(at(-eave), -slope * eave), (at(span / 2), ridge), (at(span / 2), ridge + t), (at(-eave), -slope * eave + t)]
        m.solid('IfcRoof', name, [section], length + 2 * eave, (*(corner - u * eave), z), z=(*u, 0), x=(*v, 0), storey=storey)
    for n, along in enumerate((0, length - .15), 1):
        m.solid('IfcWall', f'Tímpano {n}', [[(0, 0), (span, 0), (span / 2, ridge)]], .15, (*(corner + u * along), z), z=(*u, 0), x=(*v, 0), storey=storey)
    return True


def run(draft, seed):
    import plan_trace as trace
    from shapely.geometry import Point, Polygon, box
    from shapely.ops import unary_union
    m, h, warnings, report = Model(draft, seed), draft['heights'], [], []
    levels, high, base = draft['levels'], h['clear'] + h['slab'], draft.get('base_z', 0)
    if draft.get('placed'):
        x, y, angle = draft['placed']
        angle = math.radians(angle)
        m.parent = m.f.createIfcLocalPlacement(None, m.frame((x, y, 0), x=(math.cos(angle), math.sin(angle), 0)))
    plans, same = [], {}
    for level in levels:
        key = json.dumps(level['walls'])
        if key not in same:  # storeys repeated one over the other share their walls
            outline = wall_shapes(level['walls'])
            same[key] = (*outline, trace.rooms(level['walls']), footprint(outline[0]))
        whole, shapes, rooms, area = same[key]
        named, patios, longs = [], [], {}
        for room in rooms:
            inside = [l for l in level['labels'] if room.contains(Point(l['at']))]
            name = ' / '.join(dict.fromkeys(l['name'] for l in inside))[:60]
            longs[name, round(room.centroid.x, 3), round(room.centroid.y, 3)] = ' / '.join(dict.fromkeys(l.get('room', l['name']) for l in inside))[:60]
            (patios if re.search(r'\bpatio\b', trace.plain(name)) else named).append((room, name))
        if not rooms:
            warnings.append(f"{level['name']}: los muros no encierran ningún recinto. Revisa si falta un muro o un vano.")
        nameless = sum(not name for _, name in named)
        if nameless:
            warnings.append(f"{level['name']}: {nameless} {'recintos' if nameless > 1 else 'recinto'} sin nombre.")
        plans.append({'whole': whole, 'shapes': shapes, 'rooms': named, 'patios': unary_union([p for p, _ in patios]) if patios else Polygon(), 'area': area, 'longs': longs})
    for i, (level, plan) in enumerate(zip(levels, plans)):
        z = base + i * high
        storey = m.storey(level['name'], z)
        floor = plan['area'] if i == 0 else unary_union([plan['area'], plans[i - 1]['area'].difference(plans[i - 1]['patios'])])
        if i:
            floor = floor.difference(plan['patios'])
            for stairs in flights(levels[i - 1]):
                shaft = unary_union([*[flight_box(s) for s in stairs], *[p.buffer(.001, join_style='mitre') for p in landings(stairs)]])
                floor = floor.difference(shaft.difference(unary_union([plan['whole'], plans[i - 1]['whole']]).buffer(.001)))
        m.plate('IfcSlab', 'Radier' if i == 0 else f"Losa {level['name']}", floor, z - h['slab'], z, storey)
        pieces = []
        for n, shape in enumerate(plan['shapes'], 1):
            pieces.append(m.plate('IfcWall', f'Muro {i + 1}.{n}', shape, z, z + h['clear'], storey))
        solids = [p for group in pieces for p in group]
        for n, o in enumerate(level['openings'], 1):
            word = {'door': 'Puerta', 'window': 'Ventana', 'void': 'Paso'}[o['kind']]
            draw_opening(m, level['walls'][o['wall']], o, solids, z, storey, f'{word} {i + 1}.{n}')
        for stairs in flights(level):
            draw_stairs(m, stairs, z, high, storey)
        for room, name in plan['rooms']:
            m.plate('IfcSpace', name or None, room, z, z + h['clear'], storey, LongName=plan['longs'][name, round(room.centroid.x, 3), round(room.centroid.y, 3)] or None)
        for x0, y0, x1, y1 in level.get('balconies', ()):
            slab = box(x0, y0, x1, y1)
            m.plate('IfcSlab', 'Terraza', slab, z - h['slab'], z, storey)
            edge = slab.difference(slab.buffer(-.05, join_style='mitre')).difference(plan['area'].buffer(.06, join_style='mitre'))
            m.plate('IfcRailing', 'Baranda de terraza', edge, z, z + 1., storey)
        for name, rect, tall in level.get('fixtures', ()):
            m.plate('IfcFurniture' if name in ('Cama', 'Mueble de cocina') else 'IfcSanitaryTerminal', name, box(*rect), z, z + tall, storey)
        report.append({'name': level['name'], 'z_m': round(z, 4), 'walls': len(level['walls']), 'openings': len(level['openings']), 'rooms': len(plan['rooms'])})
    top, z = plans[-1], base + len(levels) * high - h['slab']
    storey = m.storey('Cubierta', z + h['slab'])
    cover = top['area'].difference(top['patios'])
    m.plate('IfcSlab', 'Losa de cubierta' if draft['roof']['kind'] == 'flat' else 'Losa de cielo', cover, z, z + h['slab'], storey)
    if draft['roof']['kind'] == 'gable':
        gable(m, cover, z + h['slab'], draft['roof'], storey, warnings)
    source = draft['source']
    rows = [('Fuente', None, source['kind']), ('Archivo', None, source['file']), ('SHA256', None, source['sha256'])]
    rows += [(f"{'Indicado' if b['confirmed'] else 'Supuesto'} {n:02}", ','.join(b['views']), b['text']) for n, b in enumerate(draft['basis'], 1)]
    m.properties([r for r in rows if r[2]])
    return {'ifc': m.text(), 'levels': report, 'warnings': warnings}


if __name__ == '__main__':
    import hashlib
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (50, 50))
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024 ** 3, 3 * 1024 ** 3))
    try:
        raw = sys.stdin.buffer.read()
        result = run(json.loads(raw), hashlib.sha256(raw).hexdigest())
    except InputError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': 'No se pudo construir el modelo de este plano. Revisa los muros y vuelve a intentar.'}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
