"""Floor contours, areas, stair paths and roof slopes read from model geometry.

Everything is in the drawing frame of the set (metres, squared to the building).
How a floor is measured follows MINVU circulars DDU 110 and DDU 361: to the outer
face of the perimeter walls, without voids or vertical ducts, stairs included.
What the model cannot settle is returned as undecided, never guessed.
"""
import math

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

COVERS = ('IfcSlab', 'IfcRoof', 'IfcCovering', 'IfcPlate')
FURNITURE = ('IfcFurni', 'IfcSystemFurniture', 'IfcSanitary', 'IfcFlowTerminal')


def polygons(shape, minimum=0.):
    return [g for g in getattr(shape, 'geoms', [shape]) if g.geom_type == 'Polygon' and g.area > minimum]


def sound(polygon, minimum=1e-5):
    """Rings that later unions accept: a rotated block can leave a hair-thin crossing in a cut outline."""
    return [polygon] if polygon.is_valid else polygons(polygon.buffer(0), minimum)


def opened(shape, size):
    """Remove what is thinner than twice the size; keep square corners."""
    return shape.buffer(-size, join_style='mitre').buffer(size, join_style='mitre')


def footprint(mesh, turn):
    """Projection of one element on the ground, in the drawing frame."""
    flat = (mesh['v'] @ turn)[mesh['f']]
    a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
    keep = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-6
    if not keep.any():
        return Polygon()
    closed = np.concatenate([flat[keep], flat[keep][:, :1]], axis=1)
    return shapely.union_all(shapely.polygons(closed)).buffer(.001, join_style='mitre').buffer(-.001, join_style='mitre')


def opening_fill(shape, walls):
    """The piece of wall an opening interrupts, as thick as the wall at its jambs."""
    frame = shape.minimum_rotated_rectangle
    if frame.geom_type != 'Polygon':
        return None
    p = list(frame.exterior.coords)
    sides = sorted(((math.dist(p[i], p[i + 1]), i) for i in (0, 1)), reverse=True)
    length, i = sides[0]
    angle = math.degrees(math.atan2(p[i + 1][1] - p[i][1], p[i + 1][0] - p[i][0]))
    center = frame.centroid
    level = lambda g, sign: affinity.rotate(g, sign * angle, origin=center)
    x0, y0, x1, y1 = level(frame, -1).bounds
    if sides[1][0] > .7:
        return None  # modelled open, or not a flat opening
    local = level(walls.intersection(frame.buffer(1)), -1)
    ends = []
    for a, b in ((x0 - .08, x0 - .01), (x1 + .01, x1 + .08)):
        jamb = [g for g in polygons(local.intersection(box(a, y0 - .6, b, y1 + .6)), 1e-5) if g.bounds[1] < y1 and g.bounds[3] > y0]
        if jamb:
            low, high = min(g.bounds[1] for g in jamb), max(g.bounds[3] for g in jamb)
            ends.append((high - low, low, high))
    if not ends:
        return None
    _, low, high = min(ends)
    return level(box(x0 - .02, low, x1 + .02, high), 1)


def floor_plan(level, walls, meshes, rooms, turn, following, lowest):
    """Contour, built area, voids and rooms of one level."""
    z, cut = level['z'], level['cut']
    result = {'contour': [], 'gross_m2': None, 'voids': [], 'patios': [], 'open_covered': [], 'notes': [], 'rooms_from_walls': False}
    fills = []
    for mesh in meshes:
        if mesh['type'].startswith(('IfcDoor', 'IfcWindow', 'IfcCurtainWall', 'IfcPlate', 'IfcMember')) and mesh['low'] < cut < mesh['high']:
            piece = footprint(mesh, turn)
            fill = opening_fill(piece, walls) if not piece.is_empty else None
            fills.append(fill if fill is not None else piece if mesh['type'].startswith(('IfcCurtainWall', 'IfcPlate', 'IfcMember')) else Polygon())
    built_up = unary_union([walls, *fills]).buffer(.03, join_style='mitre').buffer(-.03, join_style='mitre')
    # Rooms the model declares close what walls alone leave open, unless they are outside.
    named = [r['shape'] for r in rooms if r.get('shape') is not None]
    declared = []
    for n, shape in enumerate(named):
        around = unary_union([built_up, *named[:n], *named[n + 1:]]).buffer(.3)
        if shape.exterior.difference(around).length <= .25 * shape.exterior.length:
            declared.append(shape)
    closed = unary_union([built_up, *declared]).buffer(.03, join_style='mitre').buffer(-.03, join_style='mitre')
    # Walls standing free inside a hole (round a patio, a core) are not part of it.
    masses = [Polygon(p.exterior) for p in polygons(closed)]
    holes = [g for p in polygons(closed) for ring in p.interiors
             for g in polygons(Polygon(ring).difference(unary_union([m for m in masses if Polygon(ring).contains(m)])))]
    holes = [h for h in holes if h.area > .5 and not h.buffer(-.25).is_empty]
    if not holes and not declared:
        result['notes'].append('el contorno de muros no cierra')
        return result, rooms
    above = [m for m in meshes if m['type'].startswith(COVERS) and m['low'] > cut]
    # A shaft or a double height is indoors: what matters is any roof over it.
    cover = unary_union([footprint(m, turn) for m in above]) if above else None
    if cover is None:
        result['notes'].append('sin techo en el modelo; se considera cubierto')
    inside, patios = list(declared), []
    for hole in holes:
        (inside if cover is None or hole.intersection(cover).area > .5 * hole.area else patios).append(hole)
    if not inside:
        result['notes'].append('sin recintos cubiertos')
        return result, rooms
    solid = unary_union([Polygon(p.exterior) for p in polygons(closed) if any(p.intersects(h) for h in inside)])
    solid = unary_union([p for p in polygons(opened(solid, .35)) if any(p.intersects(h) for h in inside)])
    doors = unary_union([footprint(m, turn) for m in meshes if m['type'].startswith('IfcDoor') and m['low'] < cut < m['high']])
    recesses = solid.buffer(1.3, join_style='mitre').buffer(-1.3, join_style='mitre').difference(solid)
    solid = unary_union([solid, *[p for p in polygons(recesses, .01) if p.intersects(doors) and opened(p, .35).is_empty]])
    built = solid.difference(unary_union(patios)) if patios else solid
    # A floor slab with a hole: stairs count as floor, any other void does not.
    if not lowest:
        slabs = [footprint(m, turn) for m in meshes if m['type'].startswith('IfcSlab') and z - .3 <= m['high'] <= z + .15]
        floor = unary_union(slabs) if slabs else Polygon()
        if floor.intersection(built).area < .5 * built.area:
            result['notes'].append('sin losa de piso reconocible; no se buscaron vacíos')
        else:
            stairs = unary_union([footprint(m, turn) for m in meshes if m['type'].startswith(('IfcStair', 'IfcRamp')) and m['low'] < z - .3 < m['high'] + .5])
            for hole in polygons(opened(unary_union(inside).difference(floor), .1), .3):
                if hole.intersection(stairs).area < .2 * hole.area:
                    result['voids'].append(hole)
    if result['voids']:
        built = built.difference(unary_union(result['voids']))
    result['gross_m2'] = built.area
    result['contour'] = [p.simplify(.005) for p in polygons(solid)]
    result['patios'] = patios
    near = [footprint(m, turn) for m in above if following is None or m['low'] < following + .6]
    if near:
        result['open_covered'] = polygons(opened(unary_union(near).difference(solid), .75), 1.)
    if len(declared) < len(named):
        result['notes'].append(f'{len(named) - len(declared)} recintos abiertos no se sumaron')
    if not rooms:
        result['rooms_from_walls'] = True
        rooms = [{'guid': '', 'name': '', 'label': '', 'polygon': list(h.exterior.coords), 'area_m2': h.area} for h in sorted(inside, key=lambda h: (-round(h.centroid.y, 1), h.centroid.x))]
    return result, rooms


def stair_paths(level, meshes, turn):
    """Walking line through the treads: up to the cut, or down from this level."""
    out = []
    for mesh in meshes:
        if not mesh['type'].startswith('IfcStair'):
            continue
        a, b, c = (mesh['v'][mesh['f'][:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        size = np.linalg.norm(n, axis=1)
        flat = (size > 1e-6) & (n[:, 2] > .99 * np.maximum(size, 1e-12))
        treads = {}
        for middle, weight in zip(((a + b + c) / 3)[flat], size[flat]):
            treads.setdefault(round(middle[2] / .02), []).append((middle, weight))
        steps = [np.average([m for m, _ in rows], axis=0, weights=[w for _, w in rows]) for _, rows in sorted(treads.items())]
        if len(steps) < 3:
            continue
        if abs(mesh['low'] - level['z']) < .4:
            steps, word = [s for s in steps if s[2] <= level['cut'] + .05], 'sube'
        elif abs(mesh['high'] - level['z']) < .4:
            steps, word = steps[::-1], 'baja'
        else:
            continue
        if len(steps) < 3:
            continue
        line = LineString([tuple(s @ turn) for s in steps]).simplify(.12)
        if line.length > .6:
            out.append({'word': word, 'path': [tuple(p) for p in line.coords]})
    return out


def roof_slopes(meshes, turn):
    """One downhill arrow per inclined roof plane, with its slope in percent."""
    planes = {}
    for mesh in meshes:
        if not mesh['type'].startswith(('IfcRoof', 'IfcSlab', 'IfcPlate', 'IfcCovering')):
            continue
        a, b, c = (mesh['v'][mesh['f'][:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        size = np.linalg.norm(n, axis=1)
        ok = size > 1e-6
        for p, q, r, normal in zip(a[ok], b[ok], c[ok], n[ok] / size[ok][:, None]):
            if not .2 < normal[2] < .9999:
                continue
            key = (*np.round(normal, 2), round(float(p @ normal) / .05))
            planes.setdefault(key, []).append((normal, Polygon([tuple(x @ turn) for x in (p, q, r)])))
    out = []
    for _, rows in sorted(planes.items()):
        shape = unary_union([p for _, p in rows])
        if shape.area < 1.5:
            continue
        normal = rows[0][0]
        down = normal @ turn
        steep = math.hypot(*down)
        largest = max(polygons(shape), key=lambda g: g.area)
        at = largest.centroid if largest.contains(largest.centroid) else largest.representative_point()
        percent = 100 * steep / normal[2]
        if percent >= .5:
            out.append({'at': (at.x, at.y), 'direction': (float(down[0] / steep), float(down[1] / steep)), 'percent': round(percent, 1), 'area': shape.area})
    return out
