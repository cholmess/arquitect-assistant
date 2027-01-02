"""Isolated process: one architecture IFC in, exact plan/section/elevation/roof views out.

Hidden lines come from the OpenCASCADE algorithm inside IfcOpenShell's SVG
serializer; nothing is drawn by hand or inferred. Every view is returned in
metres in its own (u, v) frame. In plans u, v are project x, y unless the
building is rotated; in sections and elevations v is always the project z.
"""
import json
import math
import re
import sys

import numpy as np
from drawing_plan_geometry import FURNITURE, floor_plan, polygons, roof_slopes, sound, stair_paths
import site_geometry
from plan_geometry import cut_triangles, room_polygon

MAX_ELEMENTS = 5000
MAX_TRIANGLES = 500_000
MAX_SEGMENTS = 150_000
MAX_LEVELS = 8
EXCLUDED = ('IfcOpeningElement', 'IfcVirtualElement', 'IfcGeographicElement', 'IfcReinforcingElement', 'IfcFeatureElementSubtraction')
# Pipes, ducts and cables belong to the sheets of each speciality.
SERVICES = ('IfcFlowSegment', 'IfcFlowFitting')
OPENINGS = ('IfcDoor', 'IfcWindow')
LEVEL_MARKERS = ('IfcWall', 'IfcColumn', 'IfcCurtainWall', 'IfcSpace')


class InputError(ValueError):
    """Message written for the person who uploaded the model."""


def is_type(name, *kinds):
    return any(name == k or name.startswith(k) for k in kinds)


def dominant_angle(meshes):
    """Wall direction with the largest vertical face area, in (-45, 45] degrees."""
    bins = {}
    for mesh in meshes:
        if not is_type(mesh['type'], 'IfcWall', 'IfcCurtainWall'):
            continue
        a, b, c = (mesh['v'][mesh['f'][:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        area = np.linalg.norm(n, axis=1)
        ok = (area > 1e-6) & (np.abs(n[:, 2]) < .01 * np.maximum(area, 1e-12))
        for angle, weight in zip(np.degrees(np.arctan2(n[ok, 1], n[ok, 0])), area[ok]):
            angle = (angle + 45) % 90 - 45
            bins[round(angle * 10) % 900] = bins.get(round(angle * 10) % 900, 0) + weight
    if not bins:
        return 0.
    best = max(bins, key=lambda k: (bins[k], -k)) / 10
    best = best - 90 if best > 45 else best
    return 0. if abs(best) < .15 else best


def views_basis(angle):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return np.array([c, s, 0.]), np.array([-s, c, 0.]), np.array([0., 0., 1.])


def parse_svg(svg):
    """Cut rings per element and visible edges, from the serializer's own frame."""
    start = svg.find('<g ifc:name="')
    if start < 0:
        return [], []
    body = svg[start:]
    m = json.loads(re.search(r'ifc:matrix3="([^"]+)"', body).group(1))
    sx, ox, sy, oy = m[0][0], m[0][2], m[1][1], m[1][2]
    cut_part, _, projected = body.partition('<g class="projection">')
    number = re.compile(r'([ML])\s*([-+.\deE]+)[ ,]([-+.\deE]+)')

    def rings(path):
        out = []
        for op, x, y in number.findall(path):
            p = ((float(x) - ox) / sx, (oy - float(y)) / sy)
            if op == 'M':
                out.append([p])
            else:
                out[-1].append(p)
        return out
    cuts = []
    for head, content in re.findall(r'<g (id="product-[^>]*)>(.*?)</g>', cut_part, re.S):
        guid = re.search(r'ifc:guid="([^"]*)"', head)
        kind = re.search(r'class="(\w+)', head)
        found = [r for d in re.findall(r'<path[^>]* d="([^"]*)"', content) for r in rings(d)]
        if kind and found:
            cuts.append({'type': kind.group(1), 'guid': guid.group(1) if guid else '', 'rings': found})
    lines = [(r[i], r[i + 1]) for d in re.findall(r'<path[^>]* d="([^"]*)"', projected) for r in rings(d) for i in range(len(r) - 1)]
    return cuts, lines


def merge_collinear(lines, tolerance=.001):
    """Join pieces of the same line and drop duplicates.

    Each result is (points along one line, in order): the ends and the places
    where the serializer had split it, which is where its surroundings change.
    """
    groups = {}
    for a, b in lines:
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < tolerance:
            continue
        dx, dy = dx / length, dy / length
        if dx < -1e-9 or abs(dx) <= 1e-9 and dy < 0:
            dx, dy = -dx, -dy
        angle = round(math.atan2(dy, dx), 4)
        dx, dy = math.cos(angle), math.sin(angle)
        offset = -a[0] * dy + a[1] * dx
        s = sorted((a[0] * dx + a[1] * dy, b[0] * dx + b[1] * dy))
        groups.setdefault((angle, round(offset / tolerance)), []).append((s[0], s[1], offset))
    out = []
    for (angle, _), pieces in sorted(groups.items()):
        dx, dy = math.cos(angle), math.sin(angle)
        pieces.sort()
        _, end, offset = pieces[0]
        stops = [pieces[0][0], pieces[0][1]]
        for s, e, o in pieces[1:] + [(math.inf, math.inf, 0)]:
            if s <= end + tolerance:
                stops += [s, e]
                end = max(end, e)
                continue
            stops.sort()
            kept = [stops[0]]
            for t in stops[1:]:
                if t - kept[-1] > .01:
                    kept.append(t)
            kept[-1] = max(kept[-1], stops[-1]) if len(kept) > 1 else kept[-1]
            if len(kept) == 1:
                kept.append(stops[-1])
            out.append([(t * dx - offset * dy, t * dy + offset * dx) for t in kept])
            stops, end, offset = [s, e], e, o
    return out


class Surfaces:
    """Nearest visible face behind a point of a view, to recognise model seams."""
    def __init__(self, meshes, origin, u, v, normal):
        import shapely
        self.shapely = shapely
        tri = np.concatenate([m['v'][m['f']] for m in meshes])
        kinds = np.concatenate([np.full(len(m['f']), i) for i, m in enumerate(meshes)])
        rel = tri - origin
        flat = np.stack([rel @ u, rel @ v], axis=2)
        depth = rel @ normal
        e1, e2 = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
        area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        keep = (np.abs(area) > 1e-8) & (depth.min(axis=1) < 1e-6)
        self.flat, self.depth, self.area, self.e1, self.e2 = flat[keep], depth[keep], area[keep], e1[keep], e2[keep]
        self.kind = np.array([m['type'] for m in meshes], dtype=object)[kinds[keep]]
        self.part = kinds[keep]
        self.rank = np.unique(self.kind.astype(str), return_inverse=True)[1]
        closed = np.concatenate([self.flat, self.flat[:, :1]], axis=1)
        self.polygons = shapely.polygons(closed)
        self.tree = shapely.STRtree(self.polygons)

    def outline(self):
        return self.shapely.union_all(self.polygons)

    def glass(self):
        """Visible part of windows and glazed panels."""
        out = []
        glazed = np.array([str(k).startswith(('IfcWindow', 'IfcPlate')) for k in self.kind])
        # One element at a time: a window on the far side never borrows the depth of a nearer one.
        for part in np.unique(self.part[glazed]):
            mine = self.part == part
            for shape in polygons(self.shapely.union_all(self.polygons[mine]).buffer(.002, join_style='mitre').buffer(-.002, join_style='mitre'), .02) if mine.any() else []:
                near = self.tree.query(shape, predicate='intersects')
                own = near[mine[near]]
                front = self.depth[own].max()
                hidden = near[~glazed[near] & (self.depth[near].min(axis=1) > front - .001)]
                rest = shape.difference(self.shapely.union_all(self.polygons[hidden])) if len(hidden) else shape
                out += polygons(rest.simplify(.001), .02)
        return polygons(self.shapely.union_all(out).buffer(.002, join_style='mitre').buffer(-.002, join_style='mitre'), .02)

    def nearest(self, points):
        """Visible face at each point: triangle index (-1 for none), depth and slopes."""
        size = len(points)
        face, depth, slope = np.full(size, -1), np.full(size, -np.inf), np.zeros((size, 2))
        pi, ti = self.tree.query(self.shapely.points(points), predicate='intersects')
        d1 = (self.depth[ti, 1] - self.depth[ti, 0]) / self.area[ti]
        d2 = (self.depth[ti, 2] - self.depth[ti, 0]) / self.area[ti]
        gu = d1 * self.e2[ti, 1] - d2 * self.e1[ti, 1]
        gv = d2 * self.e1[ti, 0] - d1 * self.e2[ti, 0]
        rel = points[pi] - self.flat[ti, 0]
        z = self.depth[ti, 0] + gu * rel[:, 0] + gv * rel[:, 1]
        ok = z <= 1e-6
        pi, ti, z, gu, gv = pi[ok], ti[ok], z[ok], gu[ok], gv[ok]
        # Where two faces touch, as a door on its floor, the order of the file must not decide which one is seen.
        order = np.lexsort((self.rank[ti], -np.round(z, 4), pi))
        first = order[np.unique(pi[order], return_index=True)[1]]
        face[pi[first]], depth[pi[first]] = ti[first], z[first]
        slope[pi[first]] = np.stack([gu[first], gv[first]], axis=1)
        return face, depth, slope

    def classify(self, chains):
        """Visible lines as (a, b, strong).

        Edges where two elements of one class meet flush in one plane are model
        seams and are dropped. An edge is strong when what lies behind it is
        clearly further away, which gives a drawing its depth.
        """
        pieces = [(n, a, b) for n, chain in enumerate(chains) for a, b in zip(chain, chain[1:])]
        if not pieces:
            return []
        a = np.array([[p, q] for _, p, q in pieces])
        d = a[:, 1] - a[:, 0]
        n = np.stack([-d[:, 1], d[:, 0]], axis=1) / np.linalg.norm(d, axis=1)[:, None] * .004
        flush, jumps = np.ones(len(pieces), bool), np.zeros(len(pieces), int)
        soft = np.array([str(k).startswith(FURNITURE) for k in self.kind])
        for t in (.2, .5, .8):  # one shared plane along the whole edge, not at one spot
            middle = a[:, 0] + d * t
            (f1, z1, s1), (f2, z2, s2) = self.nearest(middle + n), self.nearest(middle - n)
            both = (f1 >= 0) & (f2 >= 0)
            same = both & (self.kind[f1] == self.kind[f2])
            with np.errstate(invalid='ignore'):
                flush &= same & (np.abs(z1 - z2) < .002) & (np.abs(s1 - s2) < .01).all(axis=1)
                front = np.where(z1 >= z2, f1, f2)
                jumps += ((np.abs(z1 - z2) > .3) | (both != ((f1 >= 0) | (f2 >= 0)))) & ~soft[front]
        out, last = [], None
        for (chain, p, q), skip, jump in zip(pieces, flush, jumps):
            if skip:
                last = None
                continue
            strong = bool(jump >= 2)
            if last == (chain, strong):
                out[-1] = (out[-1][0], q, strong)
            else:
                out.append((p, q, strong))
            last = (chain, strong)
        return out


def wall_polygons(meshes, z):
    from shapely.ops import polygonize, unary_union
    from shapely.geometry import LineString
    parts = []
    for mesh in meshes:
        if not is_type(mesh['type'], 'IfcWall', 'IfcCurtainWall', 'IfcColumn') or not mesh['low'] <= z <= mesh['high']:
            continue
        lines, _ = cut_triangles(mesh['v'].tolist(), mesh['f'].tolist(), z)
        if lines:
            parts.extend(polygonize(unary_union([LineString(s) for s in lines])))
    return unary_union(parts) if parts else None


def door_swings(model, doors, cut, turn):
    """Leaf and arc from the declared operation type and the door's own frame."""
    import ifcopenshell.util.element as element
    import ifcopenshell.util.placement as placement
    out = []
    for mesh in doors:
        if not mesh['low'] < cut < mesh['high']:
            continue
        door = model.by_id(mesh['step'])
        kind = element.get_type(door)
        operation = next((str(v) for v in (getattr(door, 'OperationType', None), getattr(kind, 'OperationType', None)) if v and v not in ('NOTDEFINED', 'USERDEFINED')), '')
        if 'SWING' not in operation or not door.ObjectPlacement:
            continue
        frame = np.array(placement.get_local_placement(door.ObjectPlacement), dtype=float)
        rotation = frame[:3, :3]
        if abs(rotation[2, 2]) < .999:
            continue
        # Mesh vertices are metres; only directions come from the placement.
        local = mesh['v'] @ rotation
        (xa, ya), (xb, yb) = local[:, :2].min(axis=0), local[:, :2].max(axis=0)
        width, y = xb - xa, (ya + yb) / 2
        if not .4 <= width <= 4 or yb - ya > .4:
            continue  # the leaf is already modelled open, or it is not a hinged door
        left = (xa, 1)
        right = (xb, -1)
        if operation.startswith('DOUBLE_DOOR'):
            leaves, size = [left, right], width / 2
        elif operation.startswith('SINGLE_SWING'):
            leaves, size = [left if operation.endswith('LEFT') else right], width
        else:
            continue
        for hinge, way in leaves:
            points = [(hinge, y)] + [(hinge + way * size * math.sin(math.radians(a)), y + size * math.cos(math.radians(a))) for a in range(0, 91, 5)]
            world = np.array([[px, py, 0.] for px, py in points]) @ rotation.T
            out.append((world @ turn).tolist())
    return out


def choose_section(meshes, levels, basis, along, extent):
    """Cut line that stays out of walls and crosses stairs and openings.

    along: 0 cuts parallel to the first building axis, 1 to the second.
    Returns the position on the other axis, relative to the project origin.
    """
    from shapely.geometry import LineString
    from shapely import affinity
    angle = -math.degrees(math.atan2(basis[0][1], basis[0][0]))
    walls = [affinity.rotate(w, angle, origin=(0, 0)) for w in (wall_polygons(meshes, l['cut']) for l in levels) if w is not None]
    thick = [w.buffer(.12) for w in walls]  # a cut grazing a wall face is as poor as one inside it
    boxes = []
    for mesh in meshes:
        kind = 'stair' if is_type(mesh['type'], 'IfcStair') else 'opening' if is_type(mesh['type'], *OPENINGS) else None
        if kind:
            p = mesh['v'] @ np.stack([basis[0], basis[1]], axis=1)
            boxes.append((kind, p.min(axis=0), p.max(axis=0)))
    other = 1 - along
    lo, hi = extent[0][other], extent[1][other]
    if walls:  # inside the walls: terraces and eaves reach further than the building
        lo, hi = min(w.bounds[other] for w in walls), max(w.bounds[2 + other] for w in walls)
    middle, best = (lo + hi) / 2, None
    for position in np.arange(lo + .15 * (hi - lo), hi - .15 * (hi - lo) + 1e-9, max(.05, (hi - lo) / 400)):
        ends = [[extent[0][along] - 1, position], [extent[1][along] + 1, position]]
        line = LineString(ends if along == 0 else [p[::-1] for p in ends])
        inside = sum(w.intersection(line).length for w in thick)
        covered = sum(LineString(line.intersection(w.envelope)).length if not line.intersection(w.envelope).is_empty and line.intersection(w.envelope).geom_type == 'LineString' else 0 for w in walls)
        hits = [k for k, low, high in boxes if low[other] + .05 < position < high[other] - .05]
        cost = inside + .1 * abs(position - middle) - .05 * covered - 3 * ('stair' in hits) - .25 * min(6, hits.count('opening'))
        if best is None or cost < best[0] - 1e-9:
            best = (cost, float(position))
    return round(best[1] if best else middle, 3)


def storeys(model, scale, meshes):
    """Levels declared in the model, checked against where their elements really are."""
    import ifcopenshell.util.element as element
    import ifcopenshell.util.placement as placement
    by_step = {m['step']: m for m in meshes}
    contained = {}
    for item in [*model.by_type('IfcElement'), *model.by_type('IfcSpace')]:
        if not is_type(item.is_a(), *LEVEL_MARKERS):
            continue
        parent = element.get_aggregate(item) if item.is_a('IfcSpace') else element.get_container(item)
        if parent is not None and parent.is_a('IfcBuildingStorey'):
            contained.setdefault(parent.id(), []).append(item.id())
    found, skipped = [], []
    for storey in model.by_type('IfcBuildingStorey'):
        name = (storey.Name or storey.LongName or 'Nivel').strip()[:60]
        items = contained.get(storey.id(), [])
        if not items:
            skipped.append({'level': name, 'reason': 'sin muros, pilares ni recintos asignados'})
            continue
        candidates = []
        if storey.ObjectPlacement:
            candidates.append(float(placement.get_local_placement(storey.ObjectPlacement)[2][3]) * scale)
        if storey.Elevation is not None:
            candidates.append(float(storey.Elevation) * scale)
        lows = sorted(by_step[i]['low'] for i in items if i in by_step)
        base = lows[len(lows) // 2] if lows else None
        if base is None:
            if not candidates:
                skipped.append({'level': name, 'reason': 'sin geometría ni altura declarada'})
                continue
            z, source = candidates[0], 'declarada'
        elif candidates and min(abs(c - base) for c in candidates) <= .8:
            z, source = min(candidates, key=lambda c: abs(c - base)), 'declarada'
        else:
            z, source = base, 'base de sus muros'
        found.append({'name': name, 'z': round(z, 4), 'elevation_source': source})
    found.sort(key=lambda l: (l['z'], l['name']))
    return found, skipped


def true_north(model):
    for context in model.by_type('IfcGeometricRepresentationContext', include_subtypes=False):
        north = getattr(context, 'TrueNorth', None)
        if north and len(north.DirectionRatios) >= 2 and math.hypot(*north.DirectionRatios[:2]) > 1e-6:
            return [float(v) for v in north.DirectionRatios[:2]]
    return None


def modelled_ground(model, settings):
    """Triangles of the terrain in metres, or None. Never needed to draw the building."""
    import ifcopenshell.geom as geom
    found = [e for e in model.by_type('IfcSite') if e.Representation]
    if model.schema != 'IFC2X3':
        found += [e for e in model.by_type('IfcGeographicElement') if e.Representation and getattr(e, 'PredefinedType', None) == 'TERRAIN']
    rows, count = [], 0
    for item in found[:20]:
        try:
            made = geom.create_shape(settings, item)  # held: its geometry is freed with it
        except RuntimeError:
            continue
        shape = made.geometry
        v, f = np.array(shape.verts, dtype=float).reshape(-1, 3), np.array(shape.faces, dtype=int).reshape(-1, 3)
        count += len(f)
        if count > MAX_TRIANGLES or not np.isfinite(v).all():
            return None
        if len(f):
            rows.append(v[f])
    return np.concatenate(rows) if rows else None


def hosts_of(model, meshes):
    """Wall or roof that holds each window and door."""
    by_step, out = {m['step']: m for m in meshes}, {}
    for fill in model.by_type('IfcRelFillsElement'):
        cut = fill.RelatingOpeningElement
        for void in getattr(cut, 'VoidsElements', ()) or ():
            host = by_step.get(void.RelatingBuildingElement.id())
            if host is not None:
                out[fill.RelatedBuildingElement.id()] = host
    return out


def plan_statements(model):
    """Statements a model made from a 2D plan carries about what the plan did not say."""
    for building in model.by_type('IfcBuilding')[:20]:
        for definition in getattr(building, 'IsDefinedBy', None) or ():
            pset = getattr(definition, 'RelatingPropertyDefinition', None)
            if pset is None or not pset.is_a('IfcPropertySet') or pset.Name not in ('Origen_del_plano', 'Edivetra_Origen'):
                continue
            rows = [(p.Name or '', p.Description or '', str(p.NominalValue.wrappedValue)) for p in pset.HasProperties or () if p.is_a('IfcPropertySingleValue') and p.NominalValue]
            return {'source': next((v for n, _, v in rows if n == 'Fuente'), ''),
                    'statements': [{'text': v[:240], 'views': d.split(','), 'confirmed': n.startswith('Indicado')} for n, d, v in rows if n.startswith(('Indicado', 'Supuesto'))][:12]}
    return None


def run():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (280, 280))
    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024 ** 3, 4 * 1024 ** 3))
    import ifcopenshell
    import ifcopenshell.geom as geom
    import ifcopenshell.ifcopenshell_wrapper as wrapper
    import ifcopenshell.util.unit as unit
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    from shapely.prepared import prep
    config = json.loads(sys.stdin.buffer.readline(32768))
    raw = sys.stdin.buffer.read(16 * 1024 * 1024 + 1)
    text = raw.decode('utf-8-sig')
    if len(raw) > 16 * 1024 * 1024 or not text.lstrip().startswith('ISO-10303-21;') or not text.rstrip().endswith('END-ISO-10303-21;'):
        raise InputError('El archivo no es un IFC STEP completo.')
    model = ifcopenshell.file.from_string(text)
    products = [e for e in model.by_type('IfcElement') if not any(e.is_a(k) for k in EXCLUDED if k != 'IfcGeographicElement' or model.schema != 'IFC2X3')]
    services = [e for e in products if any(e.is_a(k) for k in SERVICES)]
    products = [e for e in products if e not in set(services)]
    drawable = [e for e in products if e.Representation]
    omitted = [{'guid': e.GlobalId, 'type': e.is_a(), 'reason': 'sin geometría propia'} for e in products if not e.Representation]
    if len(drawable) > MAX_ELEMENTS:
        raise InputError(f'El modelo tiene {len(drawable)} elementos con geometría; el máximo es {MAX_ELEMENTS}. Exporta sólo arquitectura.')
    if not drawable:
        raise InputError('El modelo no tiene muros, losas ni otros elementos con geometría.')
    if not model.by_type('IfcBuildingStorey'):
        raise InputError('El modelo no declara niveles (IfcBuildingStorey). Expórtalo con sus pisos.')
    spaces = [s for s in model.by_type('IfcSpace') if s.Representation][:2000]

    # First pass: triangles in metres, for levels, extents and cut positions.
    settings = geom.settings()
    settings.set('use-world-coords', True)
    settings.set('convert-back-units', False)
    meshes, rooms, triangles = [], [], 0
    iterator = geom.iterator(settings, model, 1, include=[*drawable, *spaces])
    if iterator.initialize():
        while True:
            shape = iterator.get()
            entity = model.by_id(shape.id)
            v = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            f = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
            triangles += len(f)
            if triangles > MAX_TRIANGLES:
                raise InputError('El modelo supera 500.000 triángulos. Exporta sólo arquitectura, con menos detalle.')
            if len(v) and len(f) and np.isfinite(v).all() and np.abs(v).max() < 1e7:
                row = {'step': entity.id(), 'guid': entity.GlobalId, 'type': entity.is_a(), 'v': v, 'f': f, 'low': float(v[:, 2].min()), 'high': float(v[:, 2].max())}
                if entity.is_a('IfcSpace'):
                    rooms.append({**row, 'name': entity.Name, 'label': entity.LongName})
                else:
                    meshes.append({**row, 'name': entity.Name, 'predefined': getattr(entity, 'PredefinedType', None)})
            if not iterator.next():
                break
    done = {m['step'] for m in meshes}
    omitted += [{'guid': e.GlobalId, 'type': e.is_a(), 'reason': 'geometría no compatible'} for e in drawable if e.id() not in done]
    if not meshes:
        raise InputError('El motor no pudo leer la geometría del modelo.')
    scale = unit.calculate_unit_scale(model)
    terrain = modelled_ground(model, settings)
    levels, skipped = storeys(model, scale, [*meshes, *rooms])
    height = config['cut_height_m']
    marks = [{'name': l['name'], 'z': l['z']} for l in levels]
    lived = [m for m in meshes if is_type(m['type'], *OPENINGS)] + rooms
    usable = []
    for level in levels:
        level['cut'] = round(level['z'] + height, 4)
        walls = wall_polygons(meshes, level['cut'])
        if walls is None or walls.area < .01:
            skipped.append({'level': level['name'], 'reason': f'sin muros a {height:g} m sobre el piso'})
        else:
            usable.append(level)
    inhabited = [l for l in usable if any(m['low'] < l['cut'] < m['high'] for m in lived)]
    if inhabited:  # an attic between gables is shown by the sections, not by a plan
        skipped += [{'level': l['name'], 'reason': 'sin puertas, ventanas ni recintos a la altura de corte'} for l in usable if l not in inhabited]
        usable = inhabited
    if not usable:
        raise InputError('Ningún nivel del modelo tiene muros a la altura de corte.')
    if len(usable) > MAX_LEVELS:
        raise InputError(f'El modelo tiene {len(usable)} niveles con muros; el máximo es {MAX_LEVELS}.')
    levels = usable

    angle = dominant_angle(meshes)
    e1, e2, up = views_basis(angle)
    every = np.concatenate([m['v'] for m in meshes])
    flat = every @ np.stack([e1, e2], axis=1)
    extent = (flat.min(axis=0), flat.max(axis=0))
    low, high = float(every[:, 2].min()), float(every[:, 2].max())
    requested = config.get('sections') or {}
    cuts = {}
    for mark, along in (('A', 0), ('B', 1)):
        lo, hi = float(extent[0][1 - along]), float(extent[1][1 - along])
        if mark in requested:
            position = lo + requested[mark]
            if not lo + .01 < position < hi - .01:
                raise InputError(f'El corte {mark} debe quedar entre 0 y {hi - lo:.2f} m.')
        else:
            position = choose_section(meshes, levels, (e1, e2), along, extent)
        cuts[mark] = {'position': position, 'offset_m': round(position - lo, 3), 'range_m': round(hi - lo, 3), 'automatic': mark not in requested}

    # u, v, normal towards the viewer; u x v = normal in every view.
    planes = []
    for i, level in enumerate(levels):
        planes.append({'id': f'plan-{i}', 'kind': 'plan', 'level': level, 'origin': level['cut'] * up, 'u': e1, 'v': e2, 'n': up})
    planes.append({'id': 'roof', 'kind': 'roof', 'origin': (high + 1) * up, 'u': e1, 'v': e2, 'n': up})
    for mark, origin, u, n in (('A', cuts['A']['position'] * e2, e1, -e2), ('B', cuts['B']['position'] * e1, e2, e1)):
        planes.append({'id': 'section-' + mark, 'kind': 'section', 'mark': mark, 'origin': origin, 'u': u, 'v': up, 'n': n})
    for i, (origin, u, n) in enumerate((((extent[0][1] - 1) * e2, e1, -e2), ((extent[1][0] + 1) * e1, e2, e1),
                                        ((extent[1][1] + 1) * e2, -e1, e2), ((extent[0][0] - 1) * e1, -e2, -e1)), 1):
        planes.append({'id': f'elevation-{i}', 'kind': 'elevation', 'number': i, 'origin': origin, 'u': u, 'v': up, 'n': n})

    # Draw squared to the axes and around the origin: behind a cut plane the
    # hidden-line algorithm loses edges of a building that is rotated or far away.
    centre = float(extent[0][0] + extent[1][0]) / 2 * e1 + float(extent[0][1] + extent[1][1]) / 2 * e2
    centre = np.round(centre, 3)
    for plane in planes:  # projected lines are only right when the plane's own origin is in front of it
        plane['origin'] = plane['origin'] + centre - (centre @ plane['n']) * plane['n']

    # Second pass: exact shapes streamed into one hidden-line drawing per view.
    settings = geom.settings()
    settings.set('element-hierarchy', True)
    settings.set('dimensionality', wrapper.SURFACES_AND_SOLIDS)
    settings.set('iterator-output', wrapper.NATIVE)
    straight = np.stack([e1, e2, up])  # rows: project to drawing axes
    half = math.radians(-angle) / 2
    settings.set('model-rotation', (0., 0., math.sin(half), math.cos(half)))
    settings.set('model-offset', tuple(map(float, -(straight @ centre))))
    drawings = []
    for plane in planes:
        buffer = geom.serializers.buffer()
        writer = geom.serializers.svg(buffer, settings, geom.serializer_settings())
        writer.setFile(model)
        writer.setPolygonal(True)
        writer.setUseNamespace(True)
        writer.setAlwaysProject(True)
        writer.setUseHlrPoly(True)
        writer.setBoundingRectangle(10000, 10000)
        writer.setScale(1.)
        writer.setWithoutStoreys(True)
        frame = [tuple(np.round(straight @ v, 9).tolist()) for v in (plane['origin'] - centre, plane['n'], plane['u'])]
        writer.addDrawing(*frame, plane['id'], True)
        writer.writeHeader()
        drawings.append((plane, buffer, writer))
    exact = geom.iterator(settings, model, 1, include=drawable)
    for shape in exact:
        for _, _, writer in drawings:
            writer.write(shape)
    views, total = [], 0
    for plane, buffer, writer in drawings:
        writer.finalize()
        cut, lines = parse_svg(buffer.get_value())
        # The serializer measures from the plane origin; return project values.
        du, dv = float(plane['origin'] @ plane['u']), float(plane['origin'] @ plane['v'])
        solids, open_parts, elements = {}, [], []
        for item in cut:
            rings = [[(x + du, y + dv) for x, y in ring] for ring in item['rings']]
            elements.append({'guid': item['guid'], 'type': item['type']})
            group = 'muros' if is_type(item['type'], 'IfcWall', 'IfcColumn', 'IfcPile', 'IfcChimney') else \
                'losas' if is_type(item['type'], 'IfcSlab', 'IfcRoof', 'IfcFooting', 'IfcBeam', 'IfcStair', 'IfcRamp', 'IfcPlate', 'IfcMember', 'IfcCovering', 'IfcBuildingElementProxy') else None
            if is_type(item['type'], 'IfcPlate', 'IfcMember', 'IfcStair', 'IfcRamp') and plane['kind'] == 'plan':
                group = None  # glazing, mullions and flights read as lines in a plan
            if group is None:
                open_parts.append({'type': item['type'], 'rings': rings})
                continue
            shape = None  # even-odd: inner rings are voids
            for ring in rings:
                if len(ring) < 4:
                    continue
                polygon = Polygon(ring).buffer(0)
                shape = polygon if shape is None else shape.symmetric_difference(polygon)
            if shape is not None and not shape.is_empty:
                solids.setdefault(group, []).append(shape)
        filled, boundary = [], []
        for group, shapes in sorted(solids.items()):
            union = unary_union([s.buffer(.0005, join_style='mitre') for s in shapes]).buffer(-.0005, join_style='mitre')
            for polygon in getattr(union, 'geoms', [union]):
                if polygon.geom_type != 'Polygon' or polygon.area < 1e-5:
                    continue
                for polygon in sound(polygon.simplify(.0005)):
                    boundary.append(polygon)
                    filled.append({'group': group, 'rings': [[(x, y) for x, y in r.coords] for r in (polygon.exterior, *polygon.interiors)]})
        surfaces = Surfaces(meshes, plane['origin'], plane['u'], plane['v'], plane['n'])
        lines = [((a[0] + du, a[1] + dv), (b[0] + du, b[1] + dv), strong and plane['kind'] != 'plan') for a, b, strong in surfaces.classify(merge_collinear(lines))]
        if boundary:
            # The cut outline is drawn once, by the section itself.
            solid = unary_union(boundary).buffer(.002)
            near = prep(solid)
            kept = []
            for a, b, strong in lines:
                segment = LineString((a, b))
                if near.intersects(segment):
                    rest = segment.difference(solid)
                    kept += [(*g.coords, strong) for g in getattr(rest, 'geoms', [rest]) if g.length > .005]
                else:
                    kept.append((a, b, strong))
            lines = kept
        outline = []
        if plane['kind'] in ('elevation', 'roof'):
            shape = surfaces.outline().buffer(.001, join_style='mitre').buffer(-.001, join_style='mitre')
            for polygon in getattr(shape, 'geoms', [shape]):
                if polygon.geom_type == 'Polygon' and polygon.area > .01:
                    outline.append([(x + du, y + dv) for x, y in polygon.simplify(.001).exterior.coords])
        total += len(lines) + sum(len(r) for p in filled for r in p['rings']) + sum(len(r) for p in open_parts for r in p['rings'])
        if total > MAX_SEGMENTS:
            raise InputError('El juego supera 150.000 líneas. Exporta el modelo con menos detalle.')
        clean = lambda points: [[round(x, 4), round(y, 4)] for x, y in points]
        view = {'id': plane['id'], 'kind': plane['kind'], 'filled': [{**p, 'rings': [clean(r) for r in p['rings']]} for p in filled],
                'open': [{**p, 'rings': [clean(r) for r in p['rings']]} for p in open_parts], 'lines': [clean(s[:2]) for s in lines if not s[2]],
                'edges': [clean(s[:2]) for s in lines if s[2]],
                'outline': [clean(r) for r in outline], 'cut_elements': elements}
        turn = np.stack([e1, e2], axis=1)
        if plane['kind'] == 'plan':
            level = plane['level']
            view['level'], view['rooms'] = level, []
            view['swings'] = [clean(p) for p in door_swings(model, [m for m in meshes if is_type(m['type'], 'IfcDoor')], level['cut'], turn)]
            for room in rooms:
                if not room['low'] <= level['cut'] <= room['high']:
                    continue
                segments, _ = cut_triangles(np.column_stack([room['v'] @ turn, room['v'][:, 2]]).tolist(), room['f'].tolist(), level['cut'])
                view['rooms'].append({'guid': room['guid'], 'step_id': room['step'], 'name': room['name'], 'label': room['label'], 'polygon': room_polygon(segments)})
            for room in view['rooms']:
                shape = Polygon(room['polygon']) if room['polygon'] else None
                room['shape'] = shape if shape is not None and shape.is_valid and shape.area > .05 else None
                room['area_m2'] = room['shape'].area if room['shape'] is not None else None
            walls = unary_union([Polygon(p['rings'][0], p['rings'][1:]) for p in filled if p['group'] == 'muros'])
            following = next((l['z'] for l in marks if l['z'] > level['cut']), None)
            floor, found = floor_plan(level, walls, meshes, view['rooms'], turn, following, level is levels[0])
            if floor['rooms_from_walls']:
                view['rooms'] = [{**r, 'step_id': None, 'polygon': clean(r['polygon'])} for r in found]
            for room in view['rooms']:
                room.pop('shape', None)
            for key in ('contour', 'voids', 'patios', 'open_covered'):
                floor[key] = [[clean(r.coords) for r in (p.exterior, *p.interiors)] for p in floor[key]]
            view['floor'] = floor
            view['stairs'] = [{**s, 'path': clean(s['path'])} for s in stair_paths(level, meshes, turn)]
        if plane['kind'] == 'roof':
            view['slopes'] = roof_slopes(meshes, turn)
        if plane['kind'] == 'elevation':
            view['glass'] = [[clean([(x + du, y + dv) for x, y in r.coords]) for r in (p.exterior, *p.interiors)] for p in surfaces.glass()]
        if plane['kind'] == 'section':
            view['mark'] = plane['mark']
        if plane['kind'] == 'elevation':
            view['number'], view['facing'] = plane['number'], [float(plane['n'][0]), float(plane['n'][1])]
        views.append(view)
    site, wanted = None, config.get('site')
    turn = np.stack([e1, e2], axis=1)
    if wanted:
        contours = []
        for view in views:
            if view['kind'] == 'plan':
                shape = unary_union([Polygon(r[0], r[1:]) for r in view['floor']['contour']])
                for ring in view['floor']['patios']:
                    shape = shape.difference(Polygon(ring[0]))
                if not shape.is_empty:
                    contours.append((view['level']['cut'], shape))
        try:
            site = site_geometry.analyse({**wanted, 'cut': height}, meshes, terrain, turn, contours, [m['z'] for m in marks], hosts_of(model, meshes))
        except ValueError as exc:
            raise InputError(str(exc))
        ground = site.pop('ground')
        for view in views:  # natural ground on the line of each section
            if view['kind'] == 'section':
                along = 0 if view['mark'] == 'A' else 1
                line = np.linspace(float(extent[0][along]) - .3, float(extent[1][along]) + .3, 2 if ground.level is not None else 60)
                at = np.full(len(line), cuts[view['mark']]['position'])
                view['ground'] = [[round(float(x), 4), round(float(z), 4)] for x, z in zip(line, ground.z(np.stack([line, at] if along == 0 else [at, line], axis=1)))]
    project = (model.by_type('IfcProject') or [None])[0]
    building = (model.by_type('IfcBuilding') or [None])[0]
    name = next((n.strip() for n in (getattr(project, 'LongName', None), getattr(project, 'Name', None), getattr(building, 'Name', None)) if n and n.strip()), 'Proyecto')
    return {'schema': model.schema, 'project': name[:80], 'levels': levels, 'storeys': marks, 'skipped_levels': skipped, 'sections': cuts, 'angle_deg': angle,
            'extent': [*map(float, extent[0]), *map(float, extent[1])], 'height': [low, high], 'true_north': true_north(model), 'views': views,
            'site': site, 'terrain': None if terrain is None else {'low': float(terrain[:, :, 2].min()), 'high': float(terrain[:, :, 2].max()), 'outline': site_geometry.lot_candidate(terrain)},
            'origin': plan_statements(model), 'services': len(services), 'elements': len(drawable), 'triangles': triangles, 'omitted': omitted}


if __name__ == '__main__':
    try:
        result = run()
    except InputError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': 'El motor no pudo dibujar este modelo. Revisa que el IFC abra en tu programa y vuelve a exportarlo.'}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
