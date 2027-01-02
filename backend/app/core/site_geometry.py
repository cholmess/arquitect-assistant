"""Distances and height planes of a building on its lot, measured on the model.

Runs inside the drawing worker. Rules follow article 2.6.3 of the OGUC (text in
force since 02-10-2026). Everything is in the drawing frame of the set. What is
returned is a measurement next to the figure it is compared with, never a verdict.
"""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon

BANDS = ((.3, 3.5), (3.5, 7.), (7., 1e6))  # height over natural ground; below 30 cm is paving
FURNITURE = ('IfcFurni', 'IfcSystemFurniture', 'IfcSanitary', 'IfcFlowTerminal', 'IfcGeographicElement')
# Not counted by the definition of "distanciamiento": roofs that overhang, eaves, beams.
OVERHANG = ('IfcRoof', 'IfcBeam', 'IfcCovering', 'IfcShadingDevice')
GLAZED = ('IfcWindow', 'IfcDoor', 'IfcCurtainWall', 'IfcPlate')
FENCE, FENCE_HEIGHT = .3, 2.5
STEP = .25
MAX_POINTS = 300  # of a survey, that travel with the lot


def thin(points, limit=MAX_POINTS):
    """Few points that keep the shape: one per cell, the nearest to its centre."""
    points = np.asarray(points, float)
    span = np.ptp(points[:, :2], axis=0)
    size = max(.25, math.sqrt(max(span[0] * span[1], 1.) / limit) * .7)
    while True:
        cell = np.floor((points[:, :2] - points[:, :2].min(axis=0)) / size)
        off = np.linalg.norm(points[:, :2] - points[:, :2].min(axis=0) - (cell + .5) * size, axis=1)
        order = np.lexsort((off, cell[:, 1], cell[:, 0]))
        first = np.unique(cell[order], axis=0, return_index=True)[1]
        if len(first) <= limit:
            return points[order[first]]
        size *= 1.15


def merged(shapes):
    """Union of many pieces. Long rows of equal dwellings can defeat the exact method; then a tenth of a millimetre is enough."""
    shapes = np.asarray(shapes)
    try:
        return shapely.union_all(shapes)
    except shapely.errors.GEOSException:
        return shapely.union_all(shapes, grid_size=.0001)


def kind_of(mesh, *names):
    return mesh['type'].startswith(names)


class Ground:
    """Natural ground: one level, levels at the corners of the lot and at points of a survey, or the terrain of the model."""
    def __init__(self, lot, levels=None, terrain=None, relief=None):
        self.level = levels if isinstance(levels, (int, float)) else None
        self.lot, self.levels = np.asarray(lot, float), None if self.level is not None else levels
        self.flat = None
        if self.level is None:
            if terrain is not None:
                self.flat = terrain
            else:
                corner = {tuple(p): z for p, z in zip(self.lot.tolist(), levels)}
                for x, y, z in relief or ():
                    if all(math.dist((x, y), p) > .5 for p in self.lot):
                        corner[(x, y)] = z
                faces = shapely.delaunay_triangles(MultiPoint(list(corner))).geoms
                self.flat = np.array([[(*p, corner[p] if p in corner else corner[min(corner, key=lambda q: math.dist(p, q))]) for p in list(f.exterior.coords)[:3]] for f in faces])
            tri = self.flat[:, :, :2]
            a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
            self.flat = self.flat[np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-9]
            if not len(self.flat):
                raise ValueError('El terreno del modelo no tiene superficie que medir.')
            tri = self.flat[:, :, :2]
            self.tree = shapely.STRtree(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1)))

    def z(self, points):
        points = np.asarray(points, float).reshape(-1, 2)
        if self.level is not None:
            return np.full(len(points), float(self.level))
        out = np.full(len(points), -np.inf)
        where = shapely.points(points)
        pi, ti = self.tree.query(where, predicate='intersects')
        np.maximum.at(out, pi, self.plane(ti, points[pi]))
        far = np.where(~np.isfinite(out))[0]
        if len(far):  # past the modelled ground: the level of its nearest edge
            ti = self.tree.nearest(where[far])
            edge = shapely.get_coordinates(shapely.get_point(shapely.shortest_line(where[far], self.tree.geometries[ti]), -1))
            out[far] = self.plane(ti, edge)
        return out

    def plane(self, ti, points):
        t = self.flat[ti]
        a, b, rel = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], points - t[:, 0, :2]
        area = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        s = (rel[:, 0] * b[:, 1] - rel[:, 1] * b[:, 0]) / area
        r = (a[:, 0] * rel[:, 1] - a[:, 1] * rel[:, 0]) / area
        return t[:, 0, 2] + s * a[:, 2] + r * b[:, 2]


def level_lines(ground, shape, low, high):
    """Level lines inside the lot, at a round interval."""
    rise = high - low
    step = next((s for s in (.25, .5, 1., 2., 5., 10.) if rise / s <= 14), 20.)
    out, tri = [], ground.flat
    for n in range(math.ceil(low / step), math.floor(high / step) + 1):
        level, lines = n * step, []
        over = tri[:, :, 2] >= level
        for t, o in zip(tri, over):
            if o.all() or not o.any():
                continue
            ends = []
            for a, b in ((0, 1), (1, 2), (2, 0)):
                if o[a] != o[b]:
                    s = (level - t[a, 2]) / (t[b, 2] - t[a, 2])
                    ends.append(tuple(np.round(t[a, :2] + s * (t[b, :2] - t[a, :2]), 3)))
            if len(ends) == 2 and ends[0] != ends[1]:
                lines.append(LineString(ends))
        if lines:
            joined = shapely.line_merge(shapely.union_all(lines)).intersection(shape)
            for g in getattr(joined, 'geoms', [joined]):
                if g.geom_type == 'LineString' and g.length > 1:
                    out.append({'z': round(level, 2), 'line': [[round(x, 2), round(y, 2)] for x, y in g.coords], 'main': n % 5 == 0})
    return out


class Edge:
    """One side of the lot, or the street axis in front of it, with its ground level."""
    def __init__(self, a, b, inward, levels, lot):
        self.a, self.b, self.n = np.asarray(a, float), np.asarray(b, float), np.asarray(inward, float)
        self.length = float(np.linalg.norm(self.b - self.a))
        self.t = (self.b - self.a) / self.length
        self.stops, self.levels = levels
        self.lot = lot

    def measure(self, points):
        """Signed distance (positive towards the lot), position along the side, ground there."""
        rel = np.asarray(points, float) - self.a
        along, across = rel @ self.t, rel @ self.n
        s = np.clip(along, 0, self.length)
        d = np.hypot(across, along - s)
        # At an inner corner the lot continues behind the line of the side.
        behind = np.where(across < 0)[0]
        past = behind[~shapely.intersects_xy(self.lot, np.asarray(points, float)[behind])]
        d[past] *= -1
        return d, s, np.interp(s, self.stops, self.levels)

    def at(self, s):
        return (self.a + self.t * s).tolist()


def dense(tri, step=STEP):
    """Points spread over triangles, for when the extreme may fall between corners."""
    out, owner = [], []
    size = np.sqrt(((tri - np.roll(tri, 1, axis=1)) ** 2).sum(axis=2)).max(axis=1)
    for n in np.unique(np.clip(np.ceil(size / step), 1, 60).astype(int)):
        rows = np.where(np.clip(np.ceil(size / step), 1, 60).astype(int) == n)[0]
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
        i, j = i[i + j <= n] / n, j[i + j <= n] / n
        weights = np.stack([1 - i - j, i, j], axis=1)
        out.append(np.einsum('wk,tkc->twc', weights, tri[rows]).reshape(-1, 3))
        owner.append(np.repeat(rows, len(weights)))
    return (np.concatenate(out), np.concatenate(owner)) if out else (np.zeros((0, 3)), np.zeros(0, int))


def band_points(tri, height, low, high):
    """Corners of each triangle once cut to a band of height over the ground."""
    points, owner = [], []
    inside = (height >= low - 1e-9) & (height <= high + 1e-9)
    r, c = np.where(inside)
    points.append(tri[r, c])
    owner.append(r)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        for plane in (low, high):
            h0, h1 = height[:, i], height[:, j]
            r = np.where((h0 - plane) * (h1 - plane) < 0)[0]
            f = ((plane - h0[r]) / (h1[r] - h0[r]))[:, None]
            points.append(tri[r, i] + f * (tri[r, j] - tri[r, i]))
            owner.append(r)
    return np.concatenate(points), np.concatenate(owner)


def streets_joined(rows, inward, points):
    """Street axes in front of the lot; two that meet are carried to their crossing."""
    n, axes = len(rows), {}
    for i, row in enumerate(rows):
        if row['axis']:
            axes[i] = [points[i] - inward[i] * row['axis'], points[(i + 1) % n] - inward[i] * row['axis']]
    for i in list(axes):
        j = (i + 1) % n
        if j not in axes or j == i:
            continue
        p, q = axes[i][0], axes[j][1]
        u, v = axes[i][1] - axes[i][0], axes[j][1] - axes[j][0]
        cross = u[0] * v[1] - u[1] * v[0]
        if abs(cross) < 1e-6 * np.linalg.norm(u) * np.linalg.norm(v):
            continue
        s = ((axes[j][0] - p)[0] * v[1] - (axes[j][0] - p)[1] * v[0]) / cross
        meet = p + u * s
        if s > 0 and (q - meet) @ v > 0 and np.linalg.norm(meet - points[j]) < 200:
            axes[i][1] = axes[j][0] = meet
    return axes


def spot(point, mesh=None, **more):
    row = {'at': [round(float(v), 4) for v in point], **more}
    if mesh is not None:
        row['element'] = {'type': mesh['type'], 'name': (mesh.get('name') or '')[:80], 'guid': mesh['guid']}
    return row


def openings(meshes, hosts, contours, storeys):
    """Windows, doors, glazing and balconies with the side they look to.

    A sill more than 1,80 m over its floor does not count (OGUC 1.1.2).
    """
    every = shapely.union_all([c for _, c in contours]) if contours else Polygon()
    found = []
    for mesh in meshes:
        if not kind_of(mesh, *GLAZED):
            continue
        flat = mesh['p'][:, :2]
        floor = max((z for z in storeys if z <= mesh['low'] + .1), default=min(storeys, default=mesh['low']))
        if mesh['low'] - floor > 1.8:
            continue
        host = hosts.get(mesh['step'])
        if host is not None and kind_of(host, 'IfcRoof', 'IfcSlab'):
            found.append((mesh, host, None))  # a roof light looks everywhere
            continue
        middle = flat.mean(axis=0)
        frame = MultiPoint(flat).minimum_rotated_rectangle
        if frame.geom_type == 'Polygon':
            c = np.array(frame.exterior.coords)
            long = max((c[1] - c[0], c[2] - c[1]), key=np.linalg.norm)
        elif frame.geom_type == 'LineString':
            long = np.subtract(frame.coords[-1], frame.coords[0])
        else:
            continue
        long = long / np.linalg.norm(long)
        normal = np.array([-long[1], long[0]])
        solid = next((c for level, c in contours if mesh['low'] < level < mesh['high']), every)
        for way in (normal, -normal):
            if not any(solid.contains(Point(middle + way * reach)) for reach in (.35, .6)):
                found.append((mesh, host, way))
    return found


def fences(meshes, edges, ground):
    """Low walls that follow a side of the lot: its enclosure, not the building."""
    out = []
    for i, mesh in enumerate(meshes):
        if not kind_of(mesh, 'IfcWall', 'IfcRailing', 'IfcMember', 'IfcBuildingElementProxy', 'IfcPlate'):
            continue
        p = mesh['p']
        if (p[:, 2] - ground.z(p[:, :2])).max() <= FENCE_HEIGHT and any(np.abs(e.measure(p[:, :2])[0]).max() <= FENCE for e in edges):
            out.append(i)
    return set(out)


def analyse(site, meshes, terrain, turn, contours, storeys, hosts):
    """site: validated lot in project coordinates. Returns figures and points to draw."""
    points = np.asarray([p[:2] for p in site['lot']], float) @ turn[:2]
    lot = Polygon(points)
    count, way = len(points), 1 if lot.exterior.is_ccw else -1
    if site['ground'] == 'model':
        if terrain is None:
            raise ValueError('El modelo no trae un terreno que se pueda leer. Escribe el nivel de suelo natural.')
        ground = Ground(points, terrain=np.concatenate([terrain[:, :, :2] @ turn[:2], terrain[:, :, 2:]], axis=2))
    elif site['ground'] == 'vertices':
        relief = site.get('relief')
        ground = Ground(points, [p[2] for p in site['lot']], relief=relief and [(*(np.array(p[:2]) @ turn[:2]).tolist(), p[2]) for p in relief])
    else:
        ground = Ground(points, float(site['ground']))

    bare = site['ground'] != 'model' and not site.get('relief')  # the ground runs straight between corners
    inward, sides, reentrant = [], [], []
    for i in range(count):
        a, b = points[i], points[(i + 1) % count]
        t = (b - a) / np.linalg.norm(b - a)
        inward.append(np.array([-t[1], t[0]]) * way)
        size = float(np.linalg.norm(b - a))
        stops = np.linspace(0, size, 2 if bare else max(2, min(200, int(size / .5) + 1)))
        if site['ground'] == 'vertices' and bare:
            levels = np.array([site['lot'][i][2], site['lot'][(i + 1) % count][2]], float)
        else:
            levels = ground.z(a + stops[:, None] * t)
        sides.append(Edge(a, b, inward[i], (stops, levels), lot))
        before, after = a - points[i - 1], b - a
        reentrant.append((before[0] * after[1] - before[1] * after[0]) * way < -1e-9)
    rows = [{'axis': row.get('width_m', 0) / 2 if row['kind'] == 'calle' and row.get('width_m') and row['width_m'] <= 100 else 0} for row in site['edges']]
    axes = streets_joined(rows, inward, points)

    meshes = [{**m, 'p': np.column_stack([m['v'] @ turn, m['v'][:, 2]])} for m in meshes if not kind_of(m, *FURNITURE)]
    skipped = fences(meshes, sides, ground)
    enclosure = [meshes[i] for i in sorted(skipped)]
    meshes = [m for i, m in enumerate(meshes) if i not in skipped]
    if not meshes:
        raise ValueError('No quedan elementos del edificio que medir en este terreno.')
    projected = {m['step']: m for m in meshes}
    hosts = {step: projected[host['step']] for step, host in hosts.items() if host['step'] in projected}
    everything = np.concatenate([m['p'] for m in meshes])
    if lot.disjoint(MultiPoint(everything[:, :2]).convex_hull):
        raise ValueError('El edificio queda fuera del terreno. Revisa que los vértices usen las coordenadas del modelo.')
    owner = np.concatenate([np.full(len(m['p']), i) for i, m in enumerate(meshes)])
    height = everything[:, 2] - ground.z(everything[:, :2])
    top = int(height.argmax())
    plain = np.array([not kind_of(m, 'IfcChimney') for m in meshes])[owner]
    top_plain = int(np.where(plain, height, -np.inf).argmax())

    # What counts for distances: overhanging roofs do not, balconies count as openings.
    solid = shapely.union_all([c for _, c in contours]) if contours else Polygon()
    near, core = solid.buffer(.02), solid.buffer(-.05)
    walkable = [z for z, _ in contours]
    parts, roof, balconies = [], [], []
    for i, m in enumerate(meshes):
        tri = m['p'][m['f']]
        flat_roof = m.get('predefined') == 'ROOF'
        if kind_of(m, *OVERHANG) or flat_roof:
            if kind_of(m, 'IfcRoof') or flat_roof:
                roof.append((i, tri))
            continue
        if kind_of(m, 'IfcSlab') and not any(abs(m['high'] - (z - site['cut'])) < .4 for z in walkable):
            roof.append((i, tri))
            continue
        lifted = m['high'] - float(ground.z(m['p'][:, :2]).max()) > 1.
        if lifted and kind_of(m, 'IfcRailing', 'IfcSlab', 'IfcStair', 'IfcRamp'):
            out = ~shapely.contains_xy(near, m['p'][:, :2])
            if out.any():
                balconies.append((i, m['p'][out]))
        parts.append((i, tri))
    owners = np.concatenate([np.full(len(t), i) for i, t in parts]) if parts else np.zeros(0, int)
    tri = np.concatenate([t for _, t in parts]) if parts else np.zeros((0, 3, 3))
    over = tri[:, :, 2] - ground.z(tri[:, :, :2].reshape(-1, 2)).reshape(-1, 3)
    bands = []
    for low, high in BANDS:
        p, o = band_points(tri, over, low, high)
        bands.append((p, owners[o]))
    if roof and not site['single_family']:  # over the walls the roof is part of the building
        for i, t in roof:
            p, _ = dense(t)
            p = p[shapely.contains_xy(near, p[:, :2])]
            h = p[:, 2] - ground.z(p[:, :2])
            for n, (low, high) in enumerate(BANDS):
                keep = (h >= low) & (h <= high)
                if keep.any():
                    bands[n] = (np.concatenate([bands[n][0], p[keep]]), np.concatenate([bands[n][1], np.full(keep.sum(), i)]))
    spread = None
    if any(reentrant):  # next to an inner corner the extreme can fall between corners
        p, o = dense(tri)
        h = p[:, 2] - ground.z(p[:, :2])
        spread = [(np.concatenate([b[0], p[(h >= low) & (h <= high)]]), np.concatenate([b[1], owners[o][(h >= low) & (h <= high)]])) for b, (low, high) in zip(bands, BANDS)]
        whole, o = dense(np.concatenate([m['p'][m['f']] for m in meshes]))
        whole_owner = np.concatenate([np.full(len(m['f']), i) for i, m in enumerate(meshes)])[o]
    seen = openings(meshes, hosts, contours, storeys)

    out = []
    for i, (row, side) in enumerate(zip(site['edges'], sides)):
        inner = reentrant[i] or reentrant[(i + 1) % count]
        result = {'index': i, 'length_m': round(side.length, 4), 'levels': [round(float(v), 4) for v in (side.levels[0], side.levels[-1])], 'bands': [], 'openings': None, 'plane': None, 'axis': None}
        for p, o in (spread if inner and spread else bands):
            if not len(p):
                result['bands'].append(None)
                continue
            d, s, _ = side.measure(p[:, :2])
            k = int(d.argmin())
            result['bands'].append(spot(p[k], meshes[o[k]], distance_m=round(float(d[k]), 4), foot=side.at(s[k])))
        # Where to draw the distance: half way along the face that sets it.
        nearest = min((b for b in result['bands'] if b), key=lambda b: b['distance_m'], default=None)
        if nearest:
            d, s, _ = (v.reshape(-1, 3) for v in side.measure(tri[:, :, :2].reshape(-1, 2)))
            close = (np.abs(d - nearest['distance_m']) < .005) & (over >= BANDS[0][0] - .01)
            runs = [(np.where(close[:, m] & close[:, n], np.abs(s[:, m] - s[:, n]), 0), m, n) for m, n in ((0, 1), (1, 2), (2, 0))]
            run, m, n = max(runs, key=lambda v: v[0].max(initial=0))
            result['drawn'] = {'at': nearest['at'][:2], 'foot': nearest['foot']}
            if run.max(initial=0) > .5:
                t = int(run.argmax())
                middle = (tri[t, m, :2] + tri[t, n, :2]) / 2
                result['drawn'] = {'at': middle.tolist(), 'foot': side.at(float(s[t, m] + s[t, n]) / 2)}
        best = None
        for mesh, host, look in seen:
            d, s, _ = side.measure(mesh['p'][:, :2])
            k = int(d.argmin())
            if look is not None:
                away = np.subtract(side.at(s[k]), mesh['p'][k, :2])
                if look @ away <= .17 * np.linalg.norm(away):
                    continue
            point, value = mesh['p'][k], float(d[k])
            if host is not None and look is not None:  # the wall face next to the opening
                hd, hs, _ = side.measure(host['p'][:, :2])
                beside = (hs >= s.min() - .03) & (hs <= s.max() + .03) & (host['p'][:, 2] >= mesh['low'] - .03) & (host['p'][:, 2] <= mesh['high'] + .03)
                if beside.any() and hd[beside].min() < value:
                    k = int(np.where(beside, hd, np.inf).argmin())
                    point, value, s = host['p'][k], float(hd[k]), hs
            if best is None or value < best['distance_m']:
                best = spot(point, mesh, distance_m=round(value, 4), foot=side.at(s[k]))
        for m, p in balconies:
            d, s, _ = side.measure(p[:, :2])
            feet = side.a + s[:, None] * side.t  # what the building itself hides does not look to this side
            d = np.where(shapely.intersects(shapely.linestrings(np.stack([p[:, :2], feet], axis=1)), core), np.inf, d)
            if not np.isfinite(d).any():
                continue
            k = int(d.argmin())
            if best is None or d[k] < best['distance_m']:
                best = spot(p[k], meshes[m], distance_m=round(float(d[k]), 4), foot=side.at(s[k]))
        result['openings'] = best
        if row['kind'] in ('vecino', 'area_verde', 'calle') and site['angle_deg'] and (row['kind'] != 'calle' or i in axes):
            source = side
            if i in axes:
                a, b = axes[i]
                shift = float((a - side.a) @ side.t)
                source = Edge(a, b, inward[i], (side.stops - shift, side.levels), lot)
                result['axis'] = [a.tolist(), b.tolist()]
            slope = math.tan(math.radians(site['angle_deg']))
            p, o = (whole, whole_owner) if inner and spread else (everything, owner)
            d, s, z = source.measure(p[:, :2])
            allowed = z + slope * d
            k = int((allowed - p[:, 2]).argmin())
            result['plane'] = spot(p[k], meshes[o[k]], margin_m=round(float(allowed[k] - p[k, 2]), 4), allowed_z=round(float(allowed[k]), 4), distance_m=round(float(d[k]), 4),
                                   foot=source.at(s[k]), foot_z=round(float(z[k]), 4), angle_deg=site['angle_deg'])
        out.append(result)

    # A view along each side keeps every distance to it, so the plane is one straight line.
    profiles, taken = [], set()
    faces = np.concatenate([m['p'][m['f']] for m in meshes])
    for i, side in enumerate(sides):
        if i in taken or not out[i]['plane']:
            continue
        other = next((j for j in range(count) if j not in taken and j != i and out[j]['plane'] and inward[i] @ inward[j] < -.99999), None)
        taken |= {i} | ({other} if other is not None else set())
        flat = np.stack([(faces[:, :, :2] - side.a) @ side.n, faces[:, :, 2]], axis=2)
        e1, e2 = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
        flat = flat[np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) > 1e-6]
        shape = merged(shapely.polygons(np.concatenate([flat, flat[:, :1]], axis=1))).buffer(.002, join_style='mitre').buffer(-.002, join_style='mitre').simplify(.002)
        middle = np.asarray(out[i]['plane']['at'][:2])
        cross = shapely.intersection(lot, LineString([middle - side.n * 2000, middle + side.n * 2000]))
        reach = [(np.asarray(c)[:2] - side.a) @ side.n for g in getattr(cross, 'geoms', [cross]) for c in g.coords] or [0., 10.]
        far = float((points[other] - side.a) @ side.n) if other is not None else float(max(reach))
        line = np.linspace(max(0., min(reach)), min(far, max(reach)), 2 if ground.level is not None else 60)
        profiles.append({'edge': i, 'opposite': other, 'width_m': round(far, 4),
                         'outline': [[[round(float(x), 4), round(float(y), 4)] for x, y in g.exterior.coords] for g in getattr(shape, 'geoms', [shape]) if g.geom_type == 'Polygon' and g.area > .01],
                         'ground': [[round(float(x), 4), round(float(z), 4)] for x, z in zip(line, ground.z(middle + (line - (middle - side.a) @ side.n)[:, None] * side.n))]})
    return {'lot': [[round(float(v), 4) for v in p] for p in points], 'area_m2': round(lot.area, 2), 'inward': [n.tolist() for n in inward], 'edges': out, 'profiles': profiles,
            'height': spot(everything[top], meshes[owner[top]], over_ground_m=round(float(height[top]), 4)),
            'height_without_chimneys': spot(everything[top_plain], meshes[owner[top_plain]], over_ground_m=round(float(height[top_plain]), 4)),
            'fences': [{'name': (m.get('name') or '')[:80], 'type': m['type'], 'guid': m['guid']} for m in enclosure],
            'contours': level_lines(ground, lot, float(ground.flat[:, :, 2].min()), float(ground.flat[:, :, 2].max())) if site['ground'] == 'vertices' else [],
            'ground': ground}


def lot_candidate(terrain):
    """Outline of the modelled ground, offered as a starting point for the lot."""
    if terrain is None:
        return None
    flat = terrain[:, :, :2]
    a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
    flat = flat[np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-6]
    if not len(flat):
        return None
    shape = merged(shapely.polygons(np.concatenate([flat, flat[:, :1]], axis=1))).buffer(.01, join_style='mitre').buffer(-.01, join_style='mitre')
    shape = max(getattr(shape, 'geoms', [shape]), key=lambda g: g.area)
    ring = list(shape.simplify(.03).exterior.coords)[:-1] if shape.geom_type == 'Polygon' else []
    return [[round(x, 3), round(y, 3)] for x, y in ring] if 3 <= len(ring) <= 40 else None
