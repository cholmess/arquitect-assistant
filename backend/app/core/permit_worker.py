"""Isolated process: what a reviewer measures in a model, and the edits a person approved.

Input is one JSON line and the IFC. Without edits it returns the facts of each
room (height, windows) and the elements to specify; with edits it returns the
changed IFC. Every edit is recomputed here from the model: the request only
names the element, never its geometry.
"""
import json
import math
import sys

import numpy as np

from plan_geometry import cut_triangles, room_polygon

MAX_ELEMENTS, MAX_TRIANGLES, MAX_ROOMS, MAX_EDITS = 5000, 500_000, 2000, 60
REACH = .6  # a window belongs to a room no further than this from it
SPECIFIED = ('IfcWall', 'IfcSlab', 'IfcRoof', 'IfcColumn', 'IfcBeam', 'IfcFooting', 'IfcStair', 'IfcRamp', 'IfcRailing', 'IfcDoor', 'IfcWindow', 'IfcCurtainWall', 'IfcCovering',
             'IfcChimney', 'IfcSanitaryTerminal', 'IfcFurnishingElement', 'IfcPlate', 'IfcMember', 'IfcPile')


class InputError(ValueError):
    """Message written for the person who uploaded the model."""


def kind_of(name):
    return next((k for k in SPECIFIED if name.startswith(k)), None)


def section(row, z):
    """Cut lines at a height; ends meet exactly, which closing outlines needs.

    The cut rounds each triangle on its own, so one corner can come back as two
    points 0,01 mm apart. They are joined here.
    """
    lines, _ = cut_triangles(row['v'].tolist(), row['f'].tolist(), z)
    cells = {}

    def same(p):
        i, j = round(p[0] * 1e4), round(p[1] * 1e4)
        for di in (0, -1, 1):
            for dj in (0, -1, 1):
                q = cells.get((i + di, j + dj))
                if q and math.dist(p, q) < 3e-5:
                    return q
        return cells.setdefault((i, j), tuple(p))
    joined = [(same(p), same(q)) for p, q in lines]
    return [line for line in joined if line[0] != line[1]]


def read(model, geom, Polygon):
    settings = geom.settings()
    settings.set('use-world-coords', True)
    wanted = [e for e in [*model.by_type('IfcElement'), *model.by_type('IfcSpace')] if e.Representation and (e.is_a('IfcSpace') or kind_of(e.is_a()))]
    if len(wanted) > MAX_ELEMENTS:
        raise InputError('El modelo tiene demasiados elementos para revisarlo. Exporta sólo arquitectura.')
    rows, total = [], 0
    iterator = geom.iterator(settings, model, 1, include=wanted) if wanted else None
    if iterator and iterator.initialize():
        while True:
            shape = iterator.get()
            entity = model.by_id(shape.id)
            v = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            f = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
            total += len(f)
            if total > MAX_TRIANGLES:
                raise InputError('El modelo supera 500.000 triángulos. Exporta sólo arquitectura, con menos detalle.')
            if len(f) and np.isfinite(v).all() and np.abs(v).max() < 1e7:
                rows.append({'entity': entity, 'type': entity.is_a(), 'v': v, 'f': f, 'low': float(v[:, 2].min()), 'high': float(v[:, 2].max())})
            if not iterator.next():
                break
    rooms = []
    for row in rows:
        if row['type'] == 'IfcSpace' and len(rooms) < MAX_ROOMS:
            ring = room_polygon(section(row, (row['low'] + row['high']) / 2))
            rooms.append({**row, 'shape': Polygon(ring).simplify(.01) if ring else None, 'sloped': sloped(row)})
    return rows, rooms


def sloped(row):
    """Whether the top of a room is anything but one horizontal plane."""
    a, b, c = (row['v'][row['f'][:, i]] for i in range(3))
    n = np.cross(b - a, c - a)
    size = np.linalg.norm(n, axis=1)
    up = np.abs(n[:, 2]) > .05 * np.maximum(size, 1e-12)
    tops = np.stack([a, b, c], axis=1)[up & (size > 1e-6)][:, :, 2]
    upper = tops[tops.mean(axis=1) > (row['low'] + row['high']) / 2]
    return bool(len(upper) and upper.max() - upper.min() > .03)


def near(row, rooms):
    """Rooms at each side of a window or door: one when it looks outside."""
    from shapely.geometry import MultiPoint
    centre = MultiPoint(row['v'][:, :2]).convex_hull.centroid
    middle = (row['low'] + row['high']) / 2
    found = [(room['shape'].distance(centre), n) for n, room in enumerate(rooms) if room['shape'] is not None and room['low'] - .05 <= middle <= room['high'] + .05]
    found = sorted(d for d in found if d[0] <= REACH)
    return [n for d, n in found if d <= found[0][0] + .05]


def solid(rows, z):
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    parts = []
    for row in rows:
        if row['type'].startswith(('IfcWall', 'IfcCurtainWall')) and row['low'] < z < row['high']:
            lines = section(row, z)
            if lines:
                parts += polygonize(unary_union([LineString(s) for s in lines]))
    return unary_union(parts) if parts else None


def indoors(room, rows, rooms):
    """Everything enclosed by the outer walls at the height of a room, with its openings closed."""
    from shapely.geometry import MultiPoint, Polygon
    from shapely.ops import unary_union
    z = room['low'] + 2.35 if room['high'] - room['low'] > 2.4 else (room['low'] + room['high']) / 2
    walls = solid(rows, z)
    if walls is None:
        return None
    fills = [MultiPoint(r['v'][:, :2]).convex_hull.buffer(.1, join_style='mitre') for r in rows if r['type'].startswith(('IfcWindow', 'IfcDoor')) and r['low'] < room['high'] and r['high'] > room['low']]
    closed = unary_union([walls, *fills]).buffer(.15, join_style='mitre').buffer(-.15, join_style='mitre')
    return unary_union([Polygon(g.exterior) for g in getattr(closed, 'geoms', [closed]) if g.geom_type == 'Polygon'] + [r['shape'] for r in rooms if r['shape'] is not None and r['low'] < z < r['high']])


def faces_out(row, covered):
    """Whether one side of a window or door is open air."""
    from shapely.geometry import Point
    if covered is None:
        return True
    centre, along = (row['v'][:, :2].min(axis=0) + row['v'][:, :2].max(axis=0)) / 2, main_axis(row)
    return any(not covered.contains(Point(centre + np.array([-along[1], along[0]]) * d)) for d in (.6, -.6))


def places(room, rows, rooms, taken, floors=None):
    """Where a window fits on the outer walls of a room, widest first. floors: what rooms of equal height already found."""
    from shapely.geometry import LineString, MultiPoint, Point
    head = min(2.1, room['high'] - room['low'] - .15)
    sill = .9
    if room['shape'] is None or head - sill < .6:
        return []
    floors, key = {} if floors is None else floors, (room['low'], room['high'])
    if key not in floors:
        floors[key] = indoors(room, rows, rooms)
    covered = floors[key]
    if covered is None:
        return []
    ring = list(room['shape'].exterior.coords)[:-1]
    sign = 1 if room['shape'].exterior.is_ccw else -1
    boxes = [(MultiPoint(r['v'][:, :2]).convex_hull, r) for r in rows if r['type'].startswith('IfcWall') and r['low'] <= room['low'] + sill and r['high'] >= room['low'] + head + .05]
    out = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        length = math.dist(a, b)
        if length < 1.2:
            continue
        t = np.array([(b[0] - a[0]) / length, (b[1] - a[1]) / length])
        n = np.array([t[1], -t[0]]) * sign
        a = np.array(a)
        middle = LineString([a + n * .05, a + t * length + n * .05])
        host = max(((box.intersection(middle).length, k, box, r) for k, (box, r) in enumerate(boxes)), default=None)
        if host is None or host[0] < 1.2:
            continue
        _, _, box, wall = host
        across = (np.array(box.exterior.coords) - a) @ n
        near_face, far_face = float(across.min()), float(across.max())
        if not .04 <= far_face - near_face <= .8:
            continue
        # free stretch: inside the wall, looking outside, away from other openings
        busy = []
        for row in taken:
            flat = row['v'][:, :2] - a
            if row['low'] < room['low'] + head and row['high'] > room['low'] + sill and ((flat @ n) > near_face - .3).any() and ((flat @ n) < far_face + .3).any():
                busy.append((float((flat @ t).min()) - .3, float((flat @ t).max()) + .3))
        steps, run, best = np.arange(.3, length - .3 + 1e-9, .05), None, None
        for s in steps:
            p = a + t * s
            inside = box.distance(Point(p + n * (near_face + far_face) / 2)) < 1e-6
            free = inside and not covered.contains(Point(p + n * (far_face + .25))) and not any(x <= s <= y for x, y in busy)
            if free:
                run = (run[0], s) if run else (s, s)
                if best is None or run[1] - run[0] > best[1] - best[0]:
                    best = run
            else:
                run = None
        if best is None or best[1] - best[0] < .6:
            continue
        width = round(min(1.5, best[1] - best[0]), 2)
        centre = a + t * (best[0] + best[1]) / 2
        out.append({'wall': wall['entity'], 'width': width, 'sill': sill, 'head': round(head, 2), 'centre': centre, 't': t, 'n': n, 'faces': (near_face, far_face), 'z': room['low']})
    return sorted(out, key=lambda p: -p['width'])


def label(entity):
    return (getattr(entity, 'LongName', None) or entity.Name or '').strip()[:80]


def facts(model, rows, rooms):
    import ifcopenshell.util.element as element
    views = {n: {'windows': [], 'doors': 0, 'glazed': 0} for n in range(len(rooms))}
    covers = {}

    def outer(row, n):
        key = round(rooms[n]['low'], 2)
        if key not in covers:
            covers[key] = indoors(rooms[n], rows, rooms)
        return faces_out(row, covers[key])
    for row in rows:
        if row['type'].startswith('IfcWindow'):
            sides = near(row, rooms)
            if len(sides) == 1 and outer(row, sides[0]):
                wide = float(np.ptp(row['v'][:, :2] @ main_axis(row)))
                views[sides[0]]['windows'].append({'guid': row['entity'].GlobalId, 'name': label(row['entity']), 'width_m': round(wide, 2), 'height_m': round(row['high'] - row['low'], 2)})
        elif row['type'].startswith('IfcDoor'):
            sides = near(row, rooms)
            if len(sides) == 1 and outer(row, sides[0]):
                views[sides[0]]['doors'] += 1
        elif row['type'].startswith('IfcCurtainWall') or row['type'] == 'IfcPlate':
            for n in near(row, rooms):
                views[n]['glazed'] += 1
    openings = [r for r in rows if r['type'].startswith(('IfcWindow', 'IfcDoor'))]
    out, floors = [], {}
    for n, room in enumerate(rooms):
        parent = element.get_aggregate(room['entity'])
        fits = [] if views[n]['windows'] else places(room, rows, rooms, openings, floors)
        out.append({'guid': room['entity'].GlobalId, 'number': (room['entity'].Name or '')[:40], 'name': (room['entity'].LongName or '').strip()[:80], 'level': label(parent) if parent is not None else '',
                    'height_m': round(room['high'] - room['low'], 3), 'sloped': room['sloped'], **views[n],
                    'places': [{'wall': p['wall'].GlobalId, 'wall_name': label(p['wall']), 'width_m': p['width'], 'height_m': round(p['head'] - p['sill'], 2), 'sill_m': p['sill'],
                                'at': [round(float(v), 3) for v in p['centre'] + p['n'] * p['faces'][1]], 'out': [round(float(v), 4) for v in p['n']]} for p in fits]})
    groups = {}
    for row in rows:
        kind = kind_of(row['type'])
        if not kind or kind in ('IfcPlate', 'IfcMember'):
            continue
        entity = row['entity']
        style = element.get_type(entity)
        material = element.get_material(entity)
        names = []
        if material is not None:
            layers = element.get_materials(entity)
            names = [str(m.Name)[:60] for m in layers if getattr(m, 'Name', None)][:6]
        key = (kind, label(style) if style is not None else '', ', '.join(dict.fromkeys(names)))
        groups[key] = groups.get(key, 0) + 1
    return {'rooms': out, 'parts': [{'type': k, 'name': n, 'materials': m, 'count': c} for (k, n, m), c in sorted(groups.items())][:200]}


def main_axis(row):
    flat = row['v'][:, :2] - row['v'][:, :2].mean(axis=0)
    _, _, axes = np.linalg.svd(flat, full_matrices=False)
    return axes[0]


def box(model, context, kind, name, place, low, high, back, front, scale, history):
    """A plain box along a wall, in its own absolute placement and project units."""
    import ifcopenshell.guid
    n, t = place['n'], place['t']
    size = lambda v: float(round(v / scale, 6))
    corner = place['centre'] - t * place['width'] / 2 + n * back
    f = model
    point = lambda *v: f.createIfcCartesianPoint(tuple(size(c) for c in v))
    axis = f.createIfcAxis2Placement3D(point(float(corner[0]), float(corner[1]), low), f.createIfcDirection((0., 0., 1.)), f.createIfcDirection((float(t[0]), float(t[1]), 0.)))
    side = 1 if t[0] * n[1] - t[1] * n[0] > 0 else -1
    depth = (front - back) * side
    outline = [(0, 0), (place['width'], 0), (place['width'], depth), (0, depth)]
    profile = f.createIfcArbitraryClosedProfileDef('AREA', None, f.createIfcPolyline([point(*p) for p in [*outline, outline[0]]]))
    body = f.createIfcExtrudedAreaSolid(profile, f.createIfcAxis2Placement3D(point(0, 0, 0), None, None), f.createIfcDirection((0., 0., 1.)), size(high - low))
    shape = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(context, 'Body', 'SweptSolid', [body])])
    return f.create_entity(kind, GlobalId=ifcopenshell.guid.new(), OwnerHistory=history, Name=name, ObjectPlacement=f.createIfcLocalPlacement(None, axis), Representation=shape)


def add_window(model, geom, Polygon, scale, edit):
    import ifcopenshell.guid
    import ifcopenshell.util.element as element
    rows, rooms = read(model, geom, Polygon)
    room = next((r for r in rooms if r['entity'].GlobalId == edit['room']), None)
    if room is None:
        raise InputError('El recinto de una corrección ya no está en el modelo.')
    openings = [r for r in rows if r['type'].startswith(('IfcWindow', 'IfcDoor'))]
    place = next((p for p in places(room, rows, rooms, openings) if p['wall'].GlobalId == edit['wall']), None)
    if place is None:
        raise InputError(f"Ya no hay espacio para la ventana propuesta en {label(room['entity']) or 'el recinto'}.")
    wall = place['wall']
    history = getattr(wall, 'OwnerHistory', None)
    context = next((r.ContextOfItems for r in wall.Representation.Representations if r.RepresentationIdentifier == 'Body'), wall.Representation.Representations[0].ContextOfItems)
    near_face, far_face = place['faces']
    low, high = place['z'] + place['sill'], place['z'] + place['head']
    name = f"Ventana nueva {label(room['entity'])}".strip()
    hole = box(model, context, 'IfcOpeningElement', name + ' vano', place, low, high, near_face - .05, far_face + .05, scale, history)
    middle = (near_face + far_face) / 2
    half = min(.03, (far_face - near_face) / 4)
    window = box(model, context, 'IfcWindow', name, place, low, high, middle - half, middle + half, scale, history)
    window.OverallHeight, window.OverallWidth = float(round((high - low) / scale, 6)), float(round(place['width'] / scale, 6))
    model.createIfcRelVoidsElement(ifcopenshell.guid.new(), history, None, None, wall, hole)
    model.createIfcRelFillsElement(ifcopenshell.guid.new(), history, None, None, hole, window)
    storey = element.get_container(wall)
    if storey is not None:
        model.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), history, None, None, [window], storey)
    return f"Se agregó una ventana de {place['width']:.2f} × {high - low:.2f} m en {label(room['entity']) or 'el recinto'}, a {place['sill']:.2f} m del piso".replace('.', ',')


def remove_window(model, edit):
    import ifcopenshell.api.root
    try:
        window = model.by_guid(edit['window'])
    except RuntimeError:
        window = None
    if window is None or not window.is_a('IfcWindow'):
        raise InputError('La ventana de una corrección ya no está en el modelo.')
    name = label(window) or 'sin nombre'
    for fill in list(getattr(window, 'FillsVoids', ()) or ()):
        ifcopenshell.api.root.remove_product(model, product=fill.RelatingOpeningElement)
    ifcopenshell.api.root.remove_product(model, product=window)
    return f'Se eliminó la ventana «{name}» y se cerró su vano'


def rename_room(model, edit):
    try:
        room = model.by_guid(edit['room'])
    except RuntimeError:
        room = None
    if room is None or not room.is_a('IfcSpace'):
        raise InputError('El recinto de una corrección ya no está en el modelo.')
    room.LongName = edit['name']
    return f"El recinto {room.Name or 'sin número'} ahora se llama «{edit['name']}»"


def run():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (110, 110))
    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024 ** 3, 4 * 1024 ** 3))
    import ifcopenshell
    import ifcopenshell.geom as geom
    import ifcopenshell.util.unit as unit
    from shapely.geometry import Polygon
    config = json.loads(sys.stdin.buffer.readline(65536))
    raw = sys.stdin.buffer.read(16 * 1024 * 1024 + 1)
    text = raw.decode('utf-8-sig')
    if len(raw) > 16 * 1024 * 1024 or not text.lstrip().startswith('ISO-10303-21;') or not text.rstrip().endswith('END-ISO-10303-21;'):
        raise InputError('El archivo no es un IFC STEP completo.')
    model = ifcopenshell.file.from_string(text)
    edits = config.get('edits')
    if not edits:
        return facts(model, *read(model, geom, Polygon))
    scale, done = unit.calculate_unit_scale(model), []
    for edit in edits[:MAX_EDITS]:
        if edit['op'] == 'add_window':
            done.append(add_window(model, geom, Polygon, scale, edit))
        elif edit['op'] == 'remove_window':
            done.append(remove_window(model, edit))
        else:
            done.append(rename_room(model, edit))
    return {'ifc': model.to_string(), 'applied': done}


if __name__ == '__main__':
    try:
        result = run()
    except InputError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': 'El motor no pudo revisar este modelo. Revisa que el IFC abra en tu programa y vuelve a exportarlo.'}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
