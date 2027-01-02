"""What fits on a lot: places buildings and parking, and measures each proposal.

The lot, the rules and the programme are declared by the architect. Distances and
height planes use the same article and table as the site plan (OGUC 2.6.3), which
measures them again on the finished model. Nothing here is a verdict: each row is
what was asked, what was reached and the difference. Same input, same output.
"""
import heapq
import math

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.core import site_relief, site_sheet, site_types
from app.core.site_sheet import comma

KINDS = ('departamentos', 'casas')
STALL, LENGTH, AISLE, STRIP = 2.5, 5., 6., 1.1     # OGUC 2.4.1 and 2.4.2; the aisle is a design criterion
DRIVE = 5.5
GABLE_END = 2.5  # the gable of the typical house rises over 3.5 m, where a blind wall keeps this distance
GAPS = {'departamentos': (2., 5.), 'casas': (1.5, 3.)}  # kept around each building: blind end, facade
MAX_BUILDINGS, MAX_MODULES = 40, 4
# Design criteria on a slope, not rules: ground under one building, and natural slope where cars stand or drive.
DROP, CARS, LANES = site_types.FLOOR, .15, .2
RAMP, FLAT = .08, .02  # OGUC 4.1.7, a ramp up to 9 m long; OGUC 2.4.2, accessible parking
PROGRAMME = {'kind': 'departamentos', 'units': None, 'unit_m2': None, 'bedrooms': 2, 'floors_min': 1, 'floors_max': None, 'parking_per_unit': None, 'accessible_units': 0, 'lift': False, 'terrace': True}


def validate(raw):
    """Clean brief, or ValueError with a message for the person."""
    if not isinstance(raw, dict) or set(raw) - {'lot', 'edges', 'ground', 'region', 'angle_deg', 'limits', 'programme', 'north_deg', 'source', 'density_viv_ha', 'area_m2', 'relief', 'relief_kind', 'style'}:
        raise ValueError('Los datos del encargo no son válidos.')
    programme = raw.get('programme') or {}
    if not isinstance(programme, dict) or set(programme) - set(PROGRAMME):
        raise ValueError('El programa no es válido.')
    limits = {k: v for k, v in (raw.get('limits') or {}).items() if v is not None} if isinstance(raw.get('limits') or {}, dict) else None
    lot = raw.get('lot')
    if not lot:
        raise ValueError('Falta el terreno.')
    edges = raw.get('edges')
    if not isinstance(edges, list):
        raise ValueError('Indica con qué limita cada lado del terreno.')
    site = site_sheet.validate({'lot': lot, 'edges': edges, 'ground': raw.get('ground', 0), 'region': raw.get('region'), 'angle_deg': raw.get('angle_deg'), 'limits': limits,
                                'single_family': programme.get('kind') == 'casas', 'source': raw.get('source') or '', **({'relief': raw['relief']} if raw.get('relief') else {})})
    if raw.get('relief_kind') not in (None, 'topografia', *site_relief.TOLD):
        raise ValueError('Los datos del relieve no son válidos.')
    number = lambda v, low, high: type(v) in (int, float) and math.isfinite(v) and low <= v <= high
    p = {**PROGRAMME, **{k: v for k, v in programme.items() if v is not None}}
    if p['kind'] not in KINDS:
        raise ValueError('El programa puede ser de departamentos o de casas.')
    whole = lambda v, low, high: type(v) is int and low <= v <= high
    checks = ((p['units'] is None or whole(p['units'], 1, 2000), 'El número de viviendas debe estar entre 1 y 2.000.'),
              (p['unit_m2'] is None or number(p['unit_m2'], 25, 200), 'La superficie de cada vivienda debe estar entre 25 y 200 m².'),
              (whole(p['bedrooms'], 1, 3), 'La planta tipo admite entre uno y tres dormitorios.'),
              (p['floors_max'] is None or whole(p['floors_max'], 1, 8), 'Los pisos deben estar entre 1 y 8.'),
              (whole(p['floors_min'], 1, 8), 'Los pisos deben estar entre 1 y 8.'),
              (p['parking_per_unit'] is None or number(p['parking_per_unit'], 0, 5), 'Los estacionamientos por vivienda deben estar entre 0 y 5.'),
              (whole(p['accessible_units'], 0, 500), 'Revisa el número de viviendas accesibles.'),
              (type(p['lift']) is bool and type(p['terrace']) is bool, 'El programa no es válido.'),
              (raw.get('density_viv_ha') is None or number(raw['density_viv_ha'], 1, 5000), 'Revisa la densidad.'),
              (raw.get('area_m2') is None or number(raw['area_m2'], 10, 1e6), 'Revisa la superficie del terreno.'),
              (raw.get('north_deg') is None or number(raw['north_deg'], -360, 360), 'Revisa el norte.'))
    for good, message in checks:
        if not good:
            raise ValueError(message)
    said = None if programme.get('floors_min') is None and p['floors_max'] is None else (p['floors_min'], p['floors_max'] or 8)  # what was asked, before the type's own limit
    if p['kind'] == 'casas':
        p.update(floors_min=1, floors_max=1, lift=False, terrace=False)
    elif p['floors_max'] is None:
        p['floors_max'] = 5 if p['lift'] else 4
    if p['floors_min'] > p['floors_max']:
        raise ValueError('El mínimo de pisos supera el máximo.')
    p['said'] = said
    return {'style': site_types.clean_style(raw.get('style')), 'site': site, 'programme': p, 'relief_kind': raw.get('relief_kind'), 'density_viv_ha': raw.get('density_viv_ha'), 'north_deg': raw.get('north_deg'), 'area_m2': raw.get('area_m2')}


class Lot:
    def __init__(self, brief):
        self.brief, self.site, self.p = brief, brief['site'], brief['programme']
        self.points = np.array([q[:2] for q in self.site['lot']], float)
        self.shape = Polygon(self.points)
        self.area = brief['area_m2'] or self.shape.area
        self.flat = self.site['ground'] != 'vertices'
        levels = [q[2] for q in self.site['lot']] if not self.flat else [float(self.site['ground'])] * len(self.points)
        self.levels = levels
        self.edges = [LineString([self.points[i], self.points[(i + 1) % len(self.points)]]) for i in range(len(self.points))]
        self.low = [min(levels[i], levels[(i + 1) % len(levels)]) for i in range(len(levels))]
        if not self.flat:
            # Same surface as the site plan: triangles between the corners of the lot and the points of the survey.
            from app.core.site_geometry import Ground
            self.ground = Ground(self.points.tolist(), levels, relief=self.site.get('relief'))
            if self.site.get('relief'):
                self.low = [float(self.ground.z(shapely.get_coordinates(e.segmentize(1.))).min()) for e in self.edges]
        self.t = site_types.dwelling(self.p['bedrooms'], self.p['unit_m2'], self.p['kind'], brief['style'])
        self.slope = math.tan(math.radians(self.site['angle_deg'])) if self.site['angle_deg'] else None
        self.masks, self.rings, self.drop = {}, {}, DROP
        self.no_cars, self.no_lanes = (Polygon(), Polygon()) if self.flat else self.steep()

    def z(self, points):
        return np.full(len(points), float(self.site['ground'])) if self.flat else self.ground.z(points)

    def steep(self, step=2.):
        """Ground too steep to park on, and to drive on."""
        at = site_relief.grid(self.points, step)
        if not len(at):
            return Polygon(), Polygon()
        slope = site_relief.steepness(self.ground, at)
        return tuple(unary_union([box(x - step / 2, y - step / 2, x + step / 2, y + step / 2) for x, y in at[slope > limit]]) for limit in (CARS, LANES))

    def under(self, rings):
        """Ground over a grid of each building: an array of buildings by points."""
        a, b, d = rings[:, 0], rings[:, 1], rings[:, 3]
        s, t = np.meshgrid(np.linspace(0, 1, 7), np.linspace(0, 1, 4))
        at = a[:, None] + s.ravel()[None, :, None] * (b - a)[:, None] + t.ravel()[None, :, None] * (d - a)[:, None]
        return self.z(at.reshape(-1, 2)).reshape(len(rings), -1)

    def need(self, i, top, base):
        """Distance a building keeps to side i. top: height over its first floor; base: its level (arrays)."""
        row = self.site['edges'][i]
        over = base + top - self.low[i]
        out = np.full(np.shape(over), float(row['setback_m'] or 0))
        if row['kind'] in ('vecino', 'area_verde'):
            # Terraces and windows look out of both long sides; the blind ends use the same figure.
            least = np.where(over > 7, 4., 1.4 if self.p['kind'] == 'casas' else 3.)
            out = np.maximum(out, least)
        if self.slope and (row['kind'] in ('vecino', 'area_verde') or row['kind'] == 'calle' and row['width_m'] and row['width_m'] <= 100):
            out = np.maximum(out, over / self.slope - (row['width_m'] / 2 if row['kind'] == 'calle' else 0) + .02)
        return out

    def outline(self, b, margin=(0., 0.)):
        w, d = site_types.size(self.t, b['modules'], self.p['lift'], self.p['terrace'] and b['floors'] > 1)
        return affinity.translate(affinity.rotate(box(-w / 2 - margin[0], -d / 2 - margin[1], w / 2 + margin[0], d / 2 + margin[1]), b['angle_deg'], origin=(0, 0)), b['x'], b['y'])

    def corners(self, modules, floors, angle, margin=(0., 0.)):
        """Corners of a building centred on the origin."""
        key = (modules, floors > 1, angle, margin)
        if key not in self.rings:
            self.rings[key] = np.array(self.outline({'modules': modules, 'floors': floors, 'angle_deg': angle, 'x': 0., 'y': 0.}, margin).exterior.coords[:4])
        return self.rings[key]

    def spots(self, modules, floors, angle):
        """Every position on a grid where one building respects the lot."""
        key = (modules, floors, angle)
        if key in self.masks:
            return self.masks[key]
        corners = self.corners(modules, floors, angle)
        a = math.radians(angle)
        turn = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        flat = self.points @ turn.T
        low, high = flat.min(axis=0), flat.max(axis=0)
        step = max(.75, math.sqrt(np.prod(high - low) / 5000))
        xs, ys = np.meshgrid(np.arange(low[0], high[0], step), np.arange(low[1], high[1], step))
        at = np.column_stack([xs.ravel(), ys.ravel()]) @ turn
        at = at[shapely.contains_xy(self.shape, at)]
        if len(at):
            rings = at[:, None, :] + corners[None]
            bodies = shapely.polygons(rings)
            keep = shapely.contains(self.shape, bodies)
            at, rings, bodies = at[keep], rings[keep], bodies[keep]
        if len(at):
            below = self.under(rings) if not self.flat else self.z(rings[:, :1].reshape(-1, 2))[:, None]
            base = below.mean(axis=1)
            if not self.flat:
                fits = np.ptp(below, axis=1) <= self.drop
                at, rings, bodies, base = at[fits], rings[fits], bodies[fits], base[fits]
        if len(at):
            keep, top = np.ones(len(at), bool), site_types.height(self.t, floors)
            facade = bodies
            if self.p['kind'] == 'casas':  # windows look out of the long sides only
                wide = self.corners(modules, floors, angle, (0., 1.6 - self.t['d']['eave_m']))
                facade = shapely.polygons(at[:, None, :] + wide[None])
            for i, edge in enumerate(self.edges):
                near = facade if self.site['edges'][i]['kind'] in ('vecino', 'area_verde') else bodies
                keep &= shapely.distance(near, edge) >= self.need(i, top, base) - 1e-6
                if near is not bodies:
                    keep &= shapely.distance(bodies, edge) >= GABLE_END
            at = at[keep]
        self.masks[key] = at
        return at


def bars(modules, kind):
    """Ways of splitting the modules in buildings: long ones first."""
    out, limit = [], 6 if kind == 'casas' else MAX_MODULES
    for longest in range(min(limit, modules), 0, -1):
        rest, parts = modules, []
        while rest:
            size = min(longest, rest)
            parts.append(size)
            rest -= size
        if len(parts) <= MAX_BUILDINGS and parts not in out:
            out.append(parts)
        if len(parts) > 1 and parts[-1] < longest - 1:  # 3+1 reads better as 2+2
            even = [modules // len(parts) + (1 if i < modules % len(parts) else 0) for i in range(len(parts))]
            if even not in out:
                out.append(even)
    return out


def heights(parts, floors, lowest, wanted):
    """Floors of each building so that the total is exact when it can be."""
    out, extra = [floors] * len(parts), sum(parts) * floors - wanted
    for i in sorted(range(len(parts)), key=lambda i: parts[i]):
        while extra >= parts[i] and out[i] > max(lowest, floors - 2):
            out[i] -= 1
            extra -= parts[i]
    return out


def directions(lot):
    """Orientations worth trying: the long sides of the lot and their perpendiculars, and the contour lines on a slope."""
    out, lines = [], sorted(lot.edges, key=lambda e: -e.length)
    if not lot.flat:  # along the contour lines first: less cut and fill
        at = site_relief.grid(lot.points, 4.)
        if len(at):
            fall = np.linalg.lstsq(np.column_stack([at, np.ones(len(at))]), lot.z(at), rcond=None)[0][:2]
            if np.hypot(*fall) > .03:
                lines.insert(0, LineString([(0., 0.), (float(-fall[1]), float(fall[0]))]))
    for edge in lines:
        (x0, y0), (x1, y1) = edge.coords
        for more in (0, 90):
            angle = round((math.degrees(math.atan2(y1 - y0, x1 - x0)) + more) % 180, 2)
            if all(min(abs(angle - o), 180 - abs(angle - o)) > 9 for o in out):
                out.append(angle)
    return out[:8]


def pack(lot, parts, floors, angles, way, gaps):
    """One building after another, each as far as it goes towards one side of the lot."""
    placed, kept = [], []
    for modules, high in zip(parts, floors):
        best = None
        taken = unary_union(kept) if kept else None
        if kept:
            shapely.prepare(taken)
        for angle in angles:
            at = lot.spots(modules, high, angle)
            if not len(at):
                continue
            if kept:
                ring = lot.corners(modules, high, angle, gaps)
                clear = ~shapely.intersects(taken, shapely.polygons(at[:, None, :] + ring[None]))
                at = at[clear]
                if not len(at):
                    continue
            score = at @ way
            k = int(score.argmin())
            # The far edge of the building decides, not its centre.
            far = float(score[k]) + float((lot.corners(modules, high, angle) @ way).max())
            if best is None or far < best[0] - 1e-9:
                best = (far, angle, at[k])
        if best is None:
            return None
        b = {'x': round(float(best[2][0]), 2), 'y': round(float(best[2][1]), 2), 'angle_deg': best[1], 'modules': modules, 'floors': high}
        placed.append(b)
        kept.append(lot.outline(b, gaps))
    return placed


# --- parking -----------------------------------------------------------------

def runs(strip, free, minimum):
    """Lengths of a horizontal strip whose whole width is free."""
    x0, y0, x1, y1 = strip
    taken = box(*strip).difference(free)
    busy = sorted((g.bounds[0], g.bounds[2]) for g in getattr(taken, 'geoms', [taken]) if g.area > 1e-4)
    out, at = [], x0
    for a, b in busy:
        if a - at >= minimum:
            out.append((at, a))
        at = max(at, b)
    if x1 - at >= minimum:
        out.append((at, x1))
    return out


def rows(free, angle, shift):
    """Aisles with a row of cars on each side, in the frame of the angle."""
    x0, y0, x1, y1 = free.bounds
    out, pitch = [], 2 * LENGTH + AISLE
    y = y0 - pitch + shift
    while y < y1:
        for a, b in runs((x0, y + LENGTH, x1, y + LENGTH + AISLE), free, 2 * STALL):
            cars = []
            for low in (y, y + LENGTH + AISLE):
                for c, d in runs((a, low, b, low + LENGTH), free, STALL):
                    cars.append((low, c, int((d - c + 1e-6) // STALL)))
            if sum(n for *_, n in cars) >= 3:
                out.append({'aisle': (a, y + LENGTH, b, y + LENGTH + AISLE), 'cars': cars})
        y += pitch
    return out


def count(free, angle, step=.5):
    """How many cars each position of the rows would hold, on a raster: quick, and close to rows()."""
    turned = affinity.rotate(free, -angle, origin=(0, 0))
    x0, y0, x1, y1 = turned.bounds
    xs, ys = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 - 16 + step / 2, y1 + 16, step))
    shapely.prepare(turned)
    busy = np.cumsum(np.vstack([np.zeros(xs.shape[1], int), ~shapely.contains_xy(turned, xs, ys)]), axis=0)
    per, car, lane, out = int(16 / step), int(LENGTH / step), int(AISLE / step), []
    whole = int(STALL / step)

    def length(row):
        edges = np.flatnonzero(np.diff(np.concatenate([[0], row.view(np.int8), [0]])))
        return sum((b - a) // whole for a, b in zip(edges[::2], edges[1::2]))
    for shift in range(0, per, int(1 / step)):
        total = 0
        for y in range(shift, len(busy) - 1 - per, per):
            at = [y, y + car, y + car + lane, y + per]
            clear = [busy[b] == busy[a] for a, b in zip(at, at[1:])]
            total += length(clear[0] & clear[1]) + length(clear[2] & clear[1])
        out.append((total, angle, shift * step))
    return out


def route(cells, blocked, sources, goal):
    """Cheapest path on the grid; crossing a parked car is possible but dear."""
    seen, heap, back = {}, [(0., s, None) for s in sources], {}
    heapq.heapify(heap)
    while heap:
        cost, cell, before = heapq.heappop(heap)
        if cell in seen:
            continue
        seen[cell], back[cell] = cost, before
        if cell in goal:
            path = [cell]
            while back[path[-1]] is not None:
                path.append(back[path[-1]])
            return path
        for dx, dy, size in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.42), (1, -1, 1.42), (-1, 1, 1.42), (-1, -1, 1.42)):
            other = (cell[0] + dx, cell[1] + dy)
            if other in cells and other not in seen:
                heapq.heappush(heap, (cost + size * (5 if other in blocked else 1), other, cell))
    return None


def parking(lot, buildings, wanted=None, fast=False):
    """Cars on the surface, with aisles joined to a street. Empty when no car can enter."""
    empty = {'stalls': [], 'aisles': [], 'drive': []}
    streets = [e for e, row in zip(lot.edges, lot.site['edges']) if row['kind'].startswith('calle')]
    bodies = [lot.outline(b) for b in buildings]
    solid = unary_union(bodies) if bodies else Polygon()
    free = lot.shape.buffer(-.3).difference(solid.buffer(1.5, join_style='mitre'))
    for edge, row in zip(lot.edges, lot.site['edges']):
        if row['kind'].startswith('calle') and row['setback_m']:
            free = free.difference(edge.buffer(row['setback_m']))
    around = lot.shape.difference(solid.buffer(.6, join_style='mitre'))
    if not lot.flat:
        free, around = free.difference(lot.no_cars), around.difference(lot.no_lanes)
    # Only ground a car can reach from a street, and the row of cars beside it.
    wide, gate = around.buffer(-DRIVE / 2 + .05), unary_union(streets).buffer(DRIVE / 2 + 1.2)
    wide = unary_union([g for g in getattr(wide, 'geoms', [wide]) if g.intersects(gate)])
    free = free.intersection(wide.buffer(DRIVE / 2 + LENGTH + .3))
    if not streets or free.is_empty:
        return 0 if fast else empty
    angles = []
    for a in [*(b['angle_deg'] for b in buildings), *directions(lot)]:
        for more in (0, 90):
            a = (a + more) % 180
            if all(min(abs(a - o), 180 - abs(a - o)) > 4 for o in angles):
                angles.append(a)
    tries = []
    for a in angles[:3 if fast else 10]:
        tries += count(free, a)
    tries.sort(key=lambda r: (-r[0], r[1], r[2]))
    if fast:
        return tries[0][0] if tries else 0

    room = around.buffer(-DRIVE / 2 + .05)
    x0, y0, x1, y1 = lot.shape.bounds
    xs, ys = np.meshgrid(np.arange(x0, x1, 1.), np.arange(y0, y1, 1.))
    inside = shapely.contains_xy(room, xs, ys)
    cells = {(i, j) for j, i in zip(*np.where(inside))}
    door = unary_union(streets).buffer(DRIVE / 2 + 1.2)
    # A car enters straight: the ends of a street side are left alone.
    doors = {(i, j) for j, i in zip(*np.where(inside & shapely.contains_xy(door, xs, ys)))}
    if not doors:
        return empty
    best, need = empty, reserved(lot.p, wanted)
    limit = math.ceil(1.1 * wanted) + math.ceil(need / 2) if wanted else None  # some room for visitors; the rest of the ground stays free
    worth = lambda park: (min(len(park['stalls']), limit or math.inf), -sum(g.area for g in (*park['aisles'], *park['drive'])) if limit else 0)
    for total, a, shift in tries[:4]:
        found = rows(affinity.rotate(free, -a, origin=(0, 0)), a, shift - 16 + 2 * LENGTH + AISLE)
        if sum(n for r in found for *_, n in r['cars']) < len(best['stalls']):
            continue
        got = lay(lot, found, a, cells, doors, (x0, y0), streets, limit)
        if worth(got) > worth(best):
            best = got
    return accessible(best, need, solid) if need else best


def lay(lot, found, angle, cells, doors, origin, streets, limit=None):
    back = lambda shape: affinity.rotate(shape, angle, origin=(0, 0))
    lanes, cars = [], []
    for r in found:
        lanes.append(back(box(*r['aisle'])))
        for n, (low, start, count) in enumerate(r['cars']):
            cars += [{'shape': back(box(start + i * STALL, low, start + (i + 1) * STALL, low + LENGTH)), 'lane': len(lanes) - 1, 'run': (len(lanes) - 1, n), 'i': i} for i in range(count)]
    if not cars:
        return {'stalls': [], 'aisles': [], 'drive': []}
    names = list(cells)
    at = np.array(names, float) + np.array(origin)
    tree = shapely.STRtree([c['shape'] for c in cars])
    blocked = {names[k] for k in tree.query(shapely.points(at), predicate='intersects')[0]}
    spines = []
    for lane in lanes:
        hit = shapely.contains_xy(lane.buffer(-AISLE / 2 + .9), at[:, 0], at[:, 1])
        spines.append({names[k] for k in np.where(hit)[0]})
    weight = [sum(c['lane'] == i for c in cars) for i in range(len(lanes))]
    joined, paths, reached, entries = None, [], set(), 0
    order = (lambda i: (-min(weight[i], limit), round(min(lanes[i].distance(s) for s in streets)), i)) if limit else (lambda i: (-weight[i], i))
    roads = lambda: unary_union([line.buffer(DRIVE / 2, join_style='mitre') for line, _ in paths]) if paths else Polygon()
    for i in sorted(range(len(lanes)), key=order):
        if limit and sum(weight[n] for n in reached) >= limit:
            over = roads()
            if sum(c['lane'] in reached and c['shape'].intersection(over).area <= .3 for c in cars) >= limit:
                break
        if not spines[i]:
            continue
        path = route(cells, blocked, sorted(spines[i]), doors if joined is None else joined | doors if entries < 3 and weight[i] >= 6 else joined)
        if path is None:
            continue
        enters = joined is None or path[0] not in joined
        drive = LineString([np.array(c) + origin for c in path]) if len(path) > 1 else None
        cost = 0
        if drive is not None:
            drive = drive.simplify(.8)
            wide = drive.buffer(DRIVE / 2, join_style='mitre')
            cost = sum(1 for k in tree.query(wide, predicate='intersects') if cars[k]['shape'].intersection(wide).area > .3)
        if joined is not None and cost >= weight[i]:
            continue
        reached.add(i)
        joined = (joined or set()) | spines[i] | set(path)
        if drive is not None:
            paths.append((drive, enters))
        entries += enters
    if not reached:
        return {'stalls': [], 'aisles': [], 'drive': []}
    wide = []
    for line, enters in paths:
        if enters:  # carry the entrance to the street line
            end = Point(line.coords[0])
            edge = min(streets, key=lambda e: e.distance(end))
            line = LineString([edge.interpolate(edge.project(end)).coords[0], *line.coords])
        wide.append(line.buffer(DRIVE / 2, join_style='mitre', cap_style='flat'))
    drive = unary_union(wide).intersection(lot.shape) if wide else Polygon()
    kept = [c for c in cars if c['lane'] in reached and c['shape'].intersection(drive).area <= .3]
    if limit and len(kept) > limit:
        # The cars farthest from the way in go first, and their aisle ends with the last one that stays.
        start = {i: drive.intersection(lanes[i]) for i in reached}
        far = lambda c: c['shape'].distance(start[c['lane']]) if not start[c['lane']].is_empty else c['shape'].distance(unary_union(streets))
        kept = sorted(sorted(kept, key=lambda c: (round(far(c), 1), c['run'], c['i']))[:limit], key=lambda c: (c['run'], c['i']))
        flat = lambda shape: affinity.rotate(shape, -angle, origin=(0, 0)).bounds
        for i in sorted(reached):
            uses = [flat(s) for s in (*(c['shape'] for c in kept if c['lane'] == i), *([start[i]] if not start[i].is_empty else []))]
            x0, y0, x1, y1 = flat(lanes[i])
            lanes[i] = back(box(max(x0, min(u[0] for u in uses) - 1), y0, min(x1, max(u[2] for u in uses) + 1), y1)) if uses else Polygon()
    lanes = [lanes[i] for i in sorted(reached) if not lanes[i].is_empty]
    road = drive.difference(unary_union(lanes))
    parts = [g for g in getattr(road, 'geoms', [road]) if g.geom_type == 'Polygon' and g.area > .5]
    return {'stalls': [{'ring': c['shape'], 'run': c['run'], 'i': c['i'], 'accessible': False} for c in kept], 'aisles': lanes, 'drive': parts}


def reserved(p, total):
    """Stalls for people with disability: the table of OGUC 2.4.2, or one per accessible dwelling."""
    if p['kind'] == 'casas' and not p['accessible_units']:
        return 0
    table = 0 if not total else next((n for top, n in ((20, 1), (50, 2), (200, 3), (400, 4), (500, 5)) if total <= top), math.ceil(total / 100))
    return max(table, p['accessible_units'])


def accessible(park, need, solid):
    """Three stalls in a row become two accessible ones with their shared strip."""
    stalls, by = park['stalls'], {(s['run'], s['i']): s for s in park['stalls']}
    groups = [[by.get((s['run'], s['i'] + n)) for n in range(3)] for s in stalls]
    groups = sorted((g for g in groups if all(g)), key=lambda g: (round(g[1]['ring'].distance(solid), 1), g[0]['run'], g[0]['i']))
    gone, new = set(), []
    for g in groups:
        if need <= 0:
            break
        if any(id(s) in gone for s in g):
            continue
        gone.update(id(s) for s in g)
        a, b = np.array(g[0]['ring'].exterior.coords[:4]), np.array(g[2]['ring'].exterior.coords[:4])
        both = g[0]['ring'].union(g[1]['ring']).union(g[2]['ring']).minimum_rotated_rectangle
        way = (b.mean(axis=0) - a.mean(axis=0))
        way = way / np.linalg.norm(way)
        for shape, move in ((g[0]['ring'], 0.), (g[0]['ring'], STALL + STRIP)):
            new.append({'ring': affinity.translate(shape, *(way * move)), 'accessible': True})
        side = affinity.translate(affinity.scale(g[0]['ring'], 1, 1), *(way * STALL))
        new[-1]['strip'] = side.intersection(both).difference(unary_union([new[-1]['ring'], new[-2]['ring']]))
        need -= 2
    return {**park, 'stalls': [s for s in stalls if id(s) not in gone] + new}


# --- measuring ---------------------------------------------------------------

def compass(angle, north):
    """Where the two long sides look."""
    names = ('norte', 'nororiente', 'oriente', 'suroriente', 'sur', 'surponiente', 'poniente', 'norponiente')
    look = [names[round(((90 - (angle + side)) - (north or 0)) % 360 / 45) % 8] for side in (-90, 90)]
    return ' y '.join(sorted(look))


def ring(shape):
    return [[round(x, 3), round(y, 3)] for x, y in list(shape.exterior.coords)[:-1]]


def clean(raw, lot):
    """Buildings sent back by the browser."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_BUILDINGS:
        raise ValueError(f'Una propuesta tiene entre 1 y {MAX_BUILDINGS} edificios.')
    out = []
    for b in raw:
        good = isinstance(b, dict) and all(type(b.get(k)) in (int, float) and math.isfinite(b[k]) and abs(b[k]) <= 1e7 for k in ('x', 'y', 'angle_deg'))
        if not good or type(b.get('modules')) is not int or not 1 <= b['modules'] <= 6 or type(b.get('floors')) is not int or not 1 <= b['floors'] <= 8:
            raise ValueError('Los edificios de la propuesta no son válidos.')
        out.append({'x': round(float(b['x']), 3), 'y': round(float(b['y']), 3), 'angle_deg': round(float(b['angle_deg']) % 180, 2), 'modules': b['modules'], 'floors': 1 if lot.p['kind'] == 'casas' else b['floors']})
        if b.get('own_level_m') is not None:
            if type(b['own_level_m']) not in (int, float) or not abs(b['own_level_m'] - float(lot.z(np.array([[b['x'], b['y']]]))[0])) <= 15:
                raise ValueError('El nivel del primer piso queda a más de 15 m del suelo. Revísalo.')
            out[-1]['own_level_m'] = round(float(b['own_level_m']), 2)
    return out


def measure(lot, buildings):
    """Everything the architect compares, for buildings placed by the search or by hand."""
    p, t, site = lot.p, lot.t, lot.site
    per = site_types.module(t, p['lift'])['units']
    units = sum(b['modules'] * b['floors'] * per for b in buildings)
    asked = None if p['parking_per_unit'] is None else math.ceil((p['units'] or units) * p['parking_per_unit'] - 1e-9)
    park = parking(lot, buildings, asked)
    cars = park['stalls']
    shapes, out, problems = [lot.outline(b) for b in buildings], [], []
    worst, cut, fill, deep, high_fill = None, 0., 0., 0., 0.
    for n, (b, shape) in enumerate(zip(buildings, shapes)):
        letter = chr(65 + n) if n < 26 else f'A{chr(65 + n - 26)}'
        below = lot.under(np.array([shape.exterior.coords[:4]]))[0]
        natural = float(below.mean())
        level, top, issues = b.get('own_level_m', round(natural, 2)), site_types.height(t, b['floors']), []
        over = below - level
        cut, fill = cut + float(np.maximum(over, 0).mean()) * shape.area, fill + float(np.maximum(-over, 0).mean()) * shape.area
        deep, high_fill = max(deep, float(over.max())), max(high_fill, float(-over.min()))
        if not lot.shape.buffer(.01).contains(shape):
            issues.append('sale del terreno')
        for i, edge in enumerate(lot.edges):
            row = site['edges'][i]
            body = lot.outline(b, (0., 1.6 - t['d']['eave_m'])) if p['kind'] == 'casas' and row['kind'] in ('vecino', 'area_verde') else shape
            need, got = float(lot.need(i, top, np.array(level))), float(body.distance(edge))
            if body is not shape and shape.distance(edge) - GABLE_END < got - need:
                need, got = GABLE_END, float(shape.distance(edge))
            if worst is None or got - need < worst:
                worst = got - need
            if got < need - .005:
                issues.append(f"queda a {comma(got)} m del lado {site_sheet.name(i, len(lot.edges))} y necesita {comma(need)} m")
        for m, other in enumerate(shapes):
            if m != n and shape.intersects(other):
                issues.append(f'se cruza con el edificio {chr(65 + m) if m < 26 else "A" + chr(65 + m - 26)}')
        out.append({**b, 'name': letter, 'ring': ring(shape), 'units': b['modules'] * b['floors'] * per, 'level_m': round(level, 2), 'natural_m': round(natural, 2), 'drop_m': round(float(np.ptp(below)), 2), 'ground_low_m': float(below.min()),
                    'height_m': round(top, 2), 'faces': compass(b['angle_deg'], lot.brief['north_deg']), 'issues': issues})
        if issues:
            more = len(issues) - 1
            problems.append(f"El edificio {letter} {issues[0]}{'' if not more else ', y otro problema más' if more == 1 else f', y {more} problemas más'}.")
    m = site_types.module(t, p['lift'])
    foot = sum(site_types.gross(t, b['modules'], 1, p['lift']) for b in buildings)
    built = sum(site_types.gross(t, b['modules'], b['floors'], p['lift']) for b in buildings)
    limits, rows_ = site['limits'], []

    def row(key, label, asked, got, good, note=''):
        rows_.append({'key': key, 'label': label, 'asked': asked, 'got': got, 'ok': good, 'note': note})
    count = lambda n: f'{n:,}'.replace(',', '.')
    row('units', 'Viviendas', count(p['units']) if p['units'] else None, count(units), units >= p['units'] if p['units'] else None,
        f'{units - p["units"]} sobre lo pedido' if p['units'] and units > p['units'] else '')
    useful = site_types.area(t)
    row('unit_m2', 'Superficie interior por vivienda', f"{comma(p['unit_m2'], 1)} m²" if p['unit_m2'] else None, f'{comma(useful, 1)} m²', useful >= p['unit_m2'] - .05 if p['unit_m2'] else None,
        f"{typical(t)}, suma de sus recintos")
    floors = sorted({b['floors'] for b in buildings})
    low, high = p['said'] or (1, 8)
    row('floors', 'Pisos', None if not p['said'] else str(low) if low == high else f'{low} a {high}' if low > 1 else f'hasta {high}', ' y '.join(map(str, floors)) if len(floors) < 3 else f'{floors[0]} a {floors[-1]}',
        low <= floors[0] and floors[-1] <= high if p['said'] else None,
        'La casa tipo tiene un piso' if p['kind'] == 'casas' else 'Sin ascensor' if not p['lift'] and floors[-1] > 1 else '')
    if asked is not None or cars:
        row('parking', 'Estacionamientos', count(asked) if asked is not None else None, count(len(cars)), len(cars) >= asked if asked is not None else None, f'En superficie, {len(cars) - asked} sobre lo pedido' if asked is not None and len(cars) > asked else 'En superficie')
    special = sum(s['accessible'] for s in cars)
    need = reserved(p, asked)
    if need:
        row('parking_accessible', 'Estacionamientos accesibles', count(need), count(special), special >= need, 'OGUC 2.4.2, o uno por vivienda accesible')
    if p['accessible_units']:
        ground = sum(b['modules'] * m['units'] for b in buildings)
        row('accessible', 'Viviendas accesibles', count(p['accessible_units']), count(min(ground, p['accessible_units'])), False if ground < p['accessible_units'] else None if t['layout'] else True, 'En primer piso. Tu planta no trae una variante accesible: revisa sus medidas' if t['layout'] else 'En primer piso')
    row('occupancy', 'Ocupación de suelo', f"{comma(limits['occupancy_pct'], 1)} %" if 'occupancy_pct' in limits else None, f'{comma(100 * foot / lot.area, 1)} %', 100 * foot / lot.area <= limits['occupancy_pct'] + 1e-6 if 'occupancy_pct' in limits else None)
    row('far', 'Constructibilidad', comma(limits['far']) if 'far' in limits else None, comma(built / lot.area), built / lot.area <= limits['far'] + 1e-6 if 'far' in limits else None, 'Con toda la superficie común, sin descuentos')
    density = units / lot.area * 1e4
    ask = lot.brief['density_viv_ha']
    row('density', 'Densidad', f'{comma(ask, 0)} viv/ha' if ask else None, f'{comma(density, 0)} viv/ha', density <= ask + .5 if ask else None)
    tall = max(b['height_m'] + b['level_m'] - b.pop('ground_low_m') for b in out)
    row('height', 'Altura', f"{comma(limits['height_m'], 1)} m" if 'height_m' in limits else None, f'{comma(tall, 1)} m', tall <= limits['height_m'] + 1e-6 if 'height_m' in limits else None)
    row('distance', 'Distancias y rasantes', 'OGUC 2.6.3' if site['angle_deg'] else 'Falta la región o la rasante', 'Dentro' if worst is not None and worst >= -.005 else f'Faltan {comma(-worst)} m', worst >= -.005 if site['angle_deg'] else None,
        f'El punto más justo tiene {comma(worst)} m de holgura' if worst >= 0 else '')
    if not lot.flat:
        drop = max(b['drop_m'] for b in out)
        row('slope', 'Desnivel bajo un edificio', None, f'{comma(drop, 1)} m', None, f'Corte de hasta {comma(max(deep, 0), 1)} m y relleno de hasta {comma(max(high_fill, 0), 1)} m')
        row('earth', 'Corte y relleno bajo edificios', None, f'{count(round(cut))} y {count(round(fill))} m³', None, 'Sin contar esponjamiento, fundaciones ni calles')
        if cars:
            natural = site_relief.steepness(lot.ground, np.array([s['ring'].centroid.coords[0] for s in cars]))
            row('cars_slope', 'Pendiente natural en estacionamientos', None, f'hasta {comma(100 * natural.max(), 0)} %', None, f'No se ubican autos sobre {comma(100 * CARS, 0)} %, criterio de diseño')
            marked = [(s, v) for s, v in zip(cars, natural) if s['accessible']]
            if marked:
                steepest = max(v for _, v in marked)
                row('accessible_slope', 'Pendiente natural en los accesibles', f'hasta {comma(100 * FLAT, 0)} %', f'{comma(100 * steepest, 1)} %', True if steepest <= FLAT + 5e-4 else None, 'OGUC 2.4.2' if steepest <= FLAT + 5e-4 else 'OGUC 2.4.2: hay que nivelar esa superficie')
                gap = max(min((s['ring'].distance(shape), abs(float(lot.z(np.array([s['ring'].centroid.coords[0]]))[0]) - b['level_m'])) for shape, b in zip(shapes, out))[1] for s, _ in marked)
                row('link', 'De los accesibles al primer piso', None, f'{comma(gap, 1)} m de desnivel', None, f'Una rampa al {comma(100 * RAMP, 0)} % necesita {comma(gap / RAMP, 0)} m, más descansos' if gap > .05 else '')
    return {'buildings': out, 'units': units, 'rows': rows_, 'problems': problems, 'earth_m3': round(cut + fill), 'built_m2': round(built, 1), 'footprint_m2': round(foot, 1),
            'parking': {'total': len(cars), 'accessible': special, 'stalls': [{'ring': ring(s['ring']), 'accessible': s['accessible']} for s in cars],
                        'strips': [ring(s['strip']) for s in cars if s.get('strip') is not None and s['strip'].geom_type == 'Polygon'],
                        'lanes': [[[round(x, 3), round(y, 3)] for x, y in r.coords[:-1]] for g in [*park['aisles'], *park['drive']] for r in (g.exterior,)]}}


def propose(raw):
    """Up to three different ways of using the lot."""
    brief = validate(raw)
    lot = Lot(brief)
    p, limits, t = brief['programme'], brief['site']['limits'], lot.t
    m = site_types.module(t, p['lift'])
    per, gaps = m['units'], GAPS[p['kind']]
    tops = [f for f in range(p['floors_min'], p['floors_max'] + 1) if 'height_m' not in limits or site_types.height(t, f) <= limits['height_m'] + 1e-6]
    if not tops:
        raise ValueError(f"Con {comma(limits['height_m'], 1)} m de altura máxima no cabe un edificio de {p['floors_min']} pisos.")
    ceiling = 4000
    if brief['density_viv_ha']:
        ceiling = min(ceiling, int(brief['density_viv_ha'] * lot.area / 1e4 + .5))
    if 'far' in limits:
        ceiling = min(ceiling, int(limits['far'] * lot.area / (m['width'] * (m['depth'] + .15)) * per))
    target = min(p['units'], ceiling) if p['units'] else ceiling
    if target < 1:
        raise ValueError('Con esta densidad o constructibilidad no cabe ninguna vivienda de esta planta tipo.')
    ways = [np.array([math.cos(a), math.sin(a)]) for a in np.arange(8) * math.pi / 4]
    angles = directions(lot)
    sets = [[a] for a in angles[:6]] + [angles]
    found, tried = [], set()
    if not lot.flat and not any(len(lot.spots(1, p['floors_min'], a)) for a in angles):
        lot.drop, lot.masks = math.inf, {}  # steep everywhere: shown with its cut and fill

    def search(modules, top, wanted):
        """Every distinct arrangement of these modules, with a quick guess of its free ground."""
        out = []
        for parts in bars(modules, p['kind'])[:3 if lot.flat else 6]:
            floors = heights(parts, top, p['floors_min'], wanted)
            key = (tuple(parts), tuple(floors))
            if key in tried:
                continue
            tried.add(key)
            if 'occupancy_pct' in limits and 100 * sum(site_types.gross(t, n, 1, p['lift']) for n in parts) / lot.area > limits['occupancy_pct']:
                continue
            for chosen in sets:
                for way in ways:
                    placed = pack(lot, parts, floors, chosen, way, gaps)
                    if not placed:
                        continue
                    free = lot.shape.difference(unary_union([lot.outline(b, (1.5, 1.5)) for b in placed]))
                    out.append((free.buffer(-7.9).area + .25 * free.buffer(-5.4).area, len(out), placed))
        out.sort(key=lambda r: (-r[0], r[1]))
        return [r[2] for r in out]

    for top in (tops if len(tops) <= 4 else sorted({tops[0], tops[len(tops) // 3], tops[2 * len(tops) // 3], tops[-1]})):
        stacks = math.ceil(target / per)  # dwellings per floor of one stair, stacked
        most = math.ceil(stacks / top)
        if not p['units']:
            room = lot.shape.area / (m['width'] * m['depth'])
            most = min(most, max(1, int(room)))
        good, modules = 0, most
        while modules and good < 3:
            placed = search(modules, top, min(stacks, modules * top))
            if placed:
                good += 1
                found += [(modules * top, b) for b in placed[:8]]
            # Large steps while nothing fits, single ones near the answer.
            modules -= 1 if good or modules <= 6 else max(1, modules // 6)
    if not found:
        raise ValueError('No cabe ningún edificio de esta planta tipo con las distancias y rasantes indicadas. Prueba con menos pisos, otra planta o revisa los deslindes.')
    quick = []
    for _, placed in found:
        units = sum(b['modules'] * b['floors'] * per for b in placed)
        earth = 0 if lot.flat else sum(float(np.abs(u - u.mean()).mean()) * s.area for s in map(lot.outline, placed) for u in lot.under(np.array([s.exterior.coords[:4]])))
        quick.append((units, parking(lot, placed, fast=True), max(b['floors'] for b in placed), placed, earth))
    ratio = p['parking_per_unit'] or 0
    goal = p['units'] or max(q[0] for q in quick)
    full = lambda q: min(q[0], goal)
    # Cars beyond the ones asked for are worth nothing: the ground is better left free.
    autos = lambda q: q[1] if not ratio else min(q[1], math.ceil(goal * ratio) / .88)
    orders = [('completa', 'Todas las viviendas' if any(full(q) >= goal for q in quick) and p['units'] else 'Más viviendas', lambda q: (-full(q), -autos(q) if lot.flat else -min(autos(q), goal * ratio), q[2], q[4])),
              ('equilibrada', 'Viviendas y autos en equilibrio' if ratio else 'Más espacio libre', lambda q: (-min(full(q), .88 * autos(q) / ratio), full(q), q[2], q[4]) if ratio else (-q[1], -full(q), q[2], q[4])),
              ('baja', 'La más baja', lambda q: (q[2], -full(q), -autos(q), q[4]))]
    spread = lambda buildings: sum(b['modules'] for b in buildings)
    free = ('libre', 'Más suelo libre', lambda q: (-full(q), -min(q[1], goal * ratio), spread(q[3]), -q[1], q[4]))  # in place of a third that is not lower
    pool, most = {}, max(full(q) for q in quick)
    kind = lambda placed: tuple(sorted((b['modules'], b['floors'], round(b['angle_deg'] / 10) % 18) for b in placed))
    for _, _, order in (*orders, free):
        kinds, taken = {}, 0
        for n in sorted(range(len(quick)), key=lambda n: order(quick[n])):
            same = kind(quick[n][3])
            if kinds.get(same, 0) >= 3:
                continue
            kinds[same] = kinds.get(same, 0) + 1
            if n not in pool:
                pool[n] = measure(lot, quick[n][3])
            taken += 1
            if taken == 6:
                break
    good, options = [o for o in pool.values() if not o['problems']], []
    top = lambda o: max(b['floors'] for b in o['buildings'])
    for key, name, order in orders:
        if key == 'baja' and options and min(map(top, good)) >= min(map(top, options)) and min(spread(o['buildings']) for o in good) < min(spread(o['buildings']) for o in options):
            key, name, order = free
        left = [o for o in good if all(kind(o['buildings']) != kind(other['buildings']) for other in options) and (key != 'baja' or full((o['units'],)) >= .6 * most)]
        if left:
            best = min(left, key=lambda o: order((o['units'], o['parking']['total'] / (.88 if key == 'equilibrada' else 1), top(o), o['buildings'], o['earth_m3'])))
            if key == 'libre' and spread(best['buildings']) >= min(spread(o['buildings']) for o in options):
                name = 'Otra disposición'
            if options and (key == 'baja' and top(best) >= min(top(o) for o in options) or key == 'equilibrada' and best['parking']['total'] <= options[0]['parking']['total'] and best['units'] >= options[0]['units']):
                name = 'Otra disposición'
            options.append({'id': key, 'name': name, **best})
    if not options:
        raise ValueError('Ninguna ubicación cumplió todas las distancias al medirla con precisión. Prueba con menos pisos u otra planta.')
    return {'options': options, 'type': describe(lot), 'lot': {'area_m2': round(lot.area, 2), 'drawn_m2': round(lot.shape.area, 2), 'flat': lot.flat}, 'notes': notes(lot)}


def typical(t):
    return f"Planta «{t['own']['name']}»" if t['own'] and t['own']['name'] else f"Planta tipo de {site_types.NAMES[t['bedrooms']]}{', dibujada por ti' if t['layout'] else ', con tus medidas' if t['own'] else ''}"


def describe(lot):
    t = lot.t
    # Its measures, when it is not a drawing of the office: what the page lets somebody change.
    return {'bedrooms': t['bedrooms'], **site_types.drawing(t), **({} if t['layout'] else {'plan': {'living_m': round(t['living'], 3), 'beds_m': [round(b, 3) for b in t['beds']], 'depth_m': round(t['depth'], 3)}})}


def custom(lot):
    """Measures that are not the starting ones, in words."""
    used = ('clear_m', 'slab_m', 'sill_m', *(() if lot.t['layout'] else ('window_m', 'corridor_m')), *(('eave_m', 'slope_pct') if lot.p['kind'] == 'casas' else ('terrace_m',) if (site_types.terraces(lot.t['layout']) if lot.t['layout'] else lot.p['terrace']) else ()))
    return [f"{site_types.DETAILS[k][0].lower()}, {comma(v, 0 if k == 'slope_pct' else 2)} {site_types.DETAILS[k][4]}" for k, v in lot.t['d'].items() if k in used and abs(v - site_types.DETAILS[k][1]) > 1e-9]


def notes(lot):
    p, site, out = lot.p, lot.site, []
    if not any(r['kind'].startswith('calle') for r in site['edges']):
        out.append('Ningún lado da a una calle: indica cuál para ubicar el acceso y los estacionamientos.')
    if any(r['kind'] == 'calle' and not r['width_m'] for r in site['edges']):
        out.append('Falta el ancho de alguna calle: su rasante no se consideró.')
    if site['angle_deg'] is None:
        out.append('Falta la región o la rasante del plan: sólo se consideraron las distancias.')
    if lot.flat:
        out.append('El terreno se supuso plano. Carga la topografía, escribe la pendiente o estímala con datos públicos.')
    else:
        if lot.brief['relief_kind'] in site_relief.TOLD:
            out.append(site_relief.TOLD[lot.brief['relief_kind']])
        elif not site.get('relief'):
            out.append('El suelo se interpoló entre los niveles de los vértices: una topografía mostraría lo que pasa al centro.')
        steep = 100 * lot.no_cars.area / lot.shape.area
        if steep >= 1:
            out.append(f'El {comma(steep, 0)} % del terreno supera {comma(100 * CARS, 0)} % de pendiente: ahí no se ubicaron autos. Con muros y terrazas podrías usarlo.')
        if lot.drop == math.inf:
            out.append(f'Ninguna ubicación baja de {comma(DROP, 1)} m de desnivel bajo un edificio: conviene un proyecto escalonado, que esta propuesta no dibuja.')
    if not p['lift'] and p['floors_max'] > 4:
        out.append(f"Se pidieron hasta {p['floors_max']} pisos sin ascensor: confirma que el encargo y la norma lo permiten.")
    own = custom(lot)
    if lot.t['own'] or own:
        out.append('Medidas propias en uso: ' + '; '.join([*([typical(lot.t)] if lot.t['own'] else []), *own]) + '.')
    front = [site_sheet.name(i, len(lot.edges)) for i, r in enumerate(site['edges']) if r['kind'].startswith('calle') and r['setback_m'] is None]
    if front:
        out.append(f"Sin antejardín declarado en {'los lados' if len(front) > 1 else 'el lado'} {', '.join(front)}.")
    return out


def evaluate(raw, buildings):
    lot = Lot(validate(raw))
    return {**measure(lot, clean(buildings, lot)), 'notes': notes(lot)}


# --- model -------------------------------------------------------------------

TALL = {'Cama': .5, 'Mueble de cocina': .9, 'Tina': .5, 'Ducha': .1, 'Inodoro': .4}


def draft(raw, buildings, chosen, project):
    """One building of the proposal as the draft the model writer takes, and the rest as context of its site plan."""
    lot = Lot(validate(raw))
    buildings = clean(buildings, lot)
    if type(chosen) is not int or not 0 <= chosen < len(buildings):
        raise ValueError('Elige un edificio de la propuesta.')
    told = measure(lot, buildings)
    b, p, t = buildings[chosen], lot.p, lot.t
    m, me = site_types.module(t, p['lift']), told['buildings'][chosen]
    a = math.radians(b['angle_deg'])
    half = (m['width'] * b['modules'] / 2, m['depth'] / 2)
    corner = (b['x'] - half[0] * math.cos(a) + half[1] * math.sin(a), b['y'] - half[0] * math.sin(a) - half[1] * math.cos(a))
    spare, levels = p['accessible_units'], []
    for n, other in enumerate(buildings):  # accessible dwellings go to the first floors, in order
        here = min(spare, other['modules'] * m['units'])
        if n == chosen:
            break
        spare -= here
    for level in range(b['floors']):
        plan = site_types.building(t, b['modules'], p['lift'], p['terrace'], level, here if level == 0 else 0)
        plan['staircases'], plan['stairs'] = plan['stairs'] if level < b['floors'] - 1 else [], []
        plan['fixtures'] = [(k, [round(v, 4) for v in r], TALL[k]) for k, r in plan['fixtures']]
        levels.append({'name': f'Piso {level + 1}', **plan})
    site = lot.site
    areas = [{'kind': 'accesible' if s['accessible'] else 'estacionamiento', 'ring': s['ring']} for s in told['parking']['stalls']]
    areas += [{'kind': 'calle_interior', 'ring': r} for r in told['parking']['lanes']] + [{'kind': 'franja', 'ring': r} for r in told['parking']['strips']]
    for n, other in enumerate(told['buildings']):
        if n != chosen:
            one = buildings[n]
            areas.append({'kind': 'edificio', 'ring': other['ring'], 'label': f"{'Casas' if p['kind'] == 'casas' else 'Edificio'} {other['name']}, {one['floors']} {'pisos' if one['floors'] > 1 else 'piso'}",
                          'footprint_m2': round(site_types.gross(t, one['modules'], 1, p['lift']), 2), 'built_m2': round(site_types.gross(t, one['modules'], one['floors'], p['lift']), 2)})
    basis = [f"Edificio {me['name']} de la propuesta: {me['units']} viviendas en {b['floors']} {'pisos' if b['floors'] > 1 else 'piso'}.",
             f"{typical(t)}, {comma(site_types.area(t), 1)} m² interiores, {'dibujada por la oficina' if t['layout'] else 'con la distribución de partida de Trazavera'}. El arquitecto la ajusta.",
             f"Altura entre pisos de {comma(t['floor'])} m y libre de {comma(t['d']['clear_m'])} m.", f"Primer piso en la cota {comma(me['level_m'])}, {'promedio del suelo bajo el edificio' if 'own_level_m' not in b else 'indicada por el arquitecto'}.",
             *[t for k, t in site_relief.TOLD.items() if lot.brief['relief_kind'] == k]]
    return {'draft': {'project': project, 'north_deg': raw.get('north_deg'), 'levels': levels, 'base_z': me['level_m'], 'placed': [round(corner[0], 4), round(corner[1], 4), b['angle_deg']],
                      'heights': {'clear': t['d']['clear_m'], 'slab': t['d']['slab_m']},
                      'roof': {'kind': 'gable', 'slope': t['d']['slope_pct'], 'eave': t['d']['eave_m'], 'axis': 'long' if m['width'] * b['modules'] >= m['depth'] else 'short'} if p['kind'] == 'casas' else {'kind': 'flat'},
                      'source': {'kind': 'Propuesta sobre el terreno', 'file': '', 'sha256': ''}, 'basis': [{'views': ['plan'], 'text': text, 'confirmed': False} for text in basis]},
            'site': {'lot': site['lot'], 'edges': site['edges'], 'ground': site['ground'], 'region': site['region'], 'angle_deg': site['angle_deg'] if site['declared_angle'] else None,
                     'single_family': site['single_family'], 'limits': site['limits'], 'accesses': [], 'source': site['source'], 'areas': areas, **({'relief': site['relief']} if site.get('relief') else {})}}


def model(raw, buildings, chosen=0, project='Proyecto sobre el terreno'):
    from app.core.ifc_runtime import run_json_worker
    import json
    made = draft(raw, buildings, chosen, ' '.join(str(project).split())[:80] or 'Proyecto sobre el terreno')
    result = run_json_worker('plan_source_ifc', json.dumps(made['draft'], ensure_ascii=False).encode())
    if result.get('error'):
        raise ValueError(result['error'])
    return {**result, 'site': made['site']}
