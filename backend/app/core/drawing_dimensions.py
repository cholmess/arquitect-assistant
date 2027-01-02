"""Automatic dimensions: what to measure and where the figure fits.

Every dimension is measured between points of the drawn geometry. A figure that
would cover a label or a wall is moved, or left out and reported.
"""
import math

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

TEXT, TICK, ROW, FIRST, REACH = 2., 1.2, 8., 11., 8.  # paper millimetres


def figure(value):
    return f'{value:.2f}'.replace('.', ',')


def distinct(values, step=.01):
    out = []
    for v in sorted(values):
        if not out or v - out[-1] > step:
            out.append(v)
    return out


def dimension(axis, a, b, at, starts=None, text=None):
    """axis 'x' measures along x with its line at y=at; 'y' the other way round.

    starts: where the extension lines begin; None draws none (inside a room).
    text: centre of the figure when it does not sit in the middle of the line.
    """
    return {'axis': axis, 'a': a, 'b': b, 'at': at, 'starts': starts, 'text': text}


def chain(axis, stops, at, starts, side, k, width):
    """A row of dimensions. side: +1 when the row is above or right of the drawing.

    Figures wider than their gap step to a second height; returns (row, hidden).
    """
    row, hidden, raised = [], [], []
    for a, b in zip(stops, stops[1:]):
        w = (width(figure(b - a), TEXT) + 1) * k
        text = None
        if w > b - a:
            middle = (a + b) / 2
            # Always on the outer side: past the figures that do fit, or past the ticks.
            shared = (axis == 'x') == (side > 0)
            across = at + side * (TEXT / 2 + (TEXT + 1.5 if shared else 1.9)) * k
            spot = next((middle + s * k for s in (0, 1.5, -1.5, 3, -3, 4.5, -4.5, 6, -6)
                         if not any(abs(middle + s * k - m) < (w + n) / 2 for m, n in raised)), None)
            if spot is None:
                hidden.append(figure(b - a))
                continue
            raised.append((spot, w))
            text = (spot, across) if axis == 'x' else (across, spot)
        row.append(dimension(axis, a, b, at, (starts.get(a, starts['*']), starts.get(b, starts['*'])), text))
    return row, hidden


def facade(contour, walls, axis, side):
    """Openings, corners and extent seen from one side of the building.

    Returns (all stops, corner stops, start of the extension line per stop).
    """
    along, across = (0, 1) if axis == 'x' else (1, 0)
    edges = []
    for polygon in contour:
        for ring in polygon[:1]:
            for p, q in zip(ring, ring[1:]):
                if abs(p[across] - q[across]) < .01 and abs(p[along] - q[along]) > .05:
                    lo, hi = sorted((p[along], q[along]))
                    edges.append((lo, hi, (p[across] + q[across]) / 2))
    if not edges:
        return [], [], {}
    corners = distinct([v for lo, hi, _ in edges for v in (lo, hi)])
    stops, starts, seen = [], {}, []
    for lo, hi in zip(corners, corners[1:]):
        middle = (lo + hi) / 2
        over = [e[2] for e in edges if e[0] < middle < e[1]]
        if not over:
            continue
        face = max(over) if side > 0 else min(over)
        seen.append((lo, hi, face))
    merged = []
    for lo, hi, face in seen:
        if merged and abs(merged[-1][1] - lo) < .011 and abs(merged[-1][2] - face) < .02:
            merged[-1] = (merged[-1][0], hi, face)
        else:
            merged.append((lo, hi, face))
    for lo, hi, face in merged:
        inset = face - side * .04
        line = LineString([(lo, inset), (hi, inset)] if axis == 'x' else [(inset, lo), (inset, hi)])
        gaps = line.difference(walls.buffer(.0005))
        for v in (lo, hi):
            stops.append(v)
            starts[v] = face if v not in starts else (max if side > 0 else min)(starts[v], face)
        for g in getattr(gaps, 'geoms', [gaps]):
            if g.length > .05:
                for c in g.coords:
                    v = min((lo, hi, c[along]), key=lambda t: (abs(t - c[along]) > .012, abs(t - c[along])))
                    stops.append(v)
                    starts.setdefault(v, face)
    ends = distinct([v for lo, hi, _ in merged for v in (lo, hi)])
    return distinct(stops), ends, starts


def around(view, bounds, k, width):
    """Chains on the four sides of a plan: openings, corners, total."""
    walls = unary_union([Polygon(p['rings'][0], p['rings'][1:]) for p in view['filled'] if p['group'] == 'muros'])
    contour = view['floor']['contour']
    if not contour:
        if walls.is_empty:
            return [], [], [0, 0, 0, 0]
        x0, y0, x1, y1 = walls.bounds
        contour = [[[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]]
        only_total = True
    else:
        only_total = False
    dims, hidden, used = [], [], [0, 0, 0, 0]
    for n, (axis, side, edge) in enumerate((('y', -1, bounds[0]), ('x', -1, bounds[1]), ('y', 1, bounds[2]), ('x', 1, bounds[3]))):
        stops, corners, starts = facade(contour, walls, axis, side)
        if len(corners) < 2:
            continue
        rows = [corners[:1] + corners[-1:]]
        if not only_total:
            if len(corners) > 2:
                rows.insert(0, corners)
            if len(stops) > len(corners):
                rows.insert(0, stops)
        starts['*'] = edge
        for r, stops in enumerate(rows):
            made, lost = chain(axis, stops, edge + side * (FIRST + r * ROW) * k, starts, side, k, width)
            dims += made
            hidden += lost
        used[n] = FIRST + (len(rows) - 1) * ROW + 4
    return dims, hidden, used


def sidestep(dims, cuts, k, width):
    """Slide a figure along its own line when a section line would run through it."""
    for dim in dims:
        cut = cuts[dim['axis']]
        half, middle = (width(figure(dim['b'] - dim['a']), TEXT) / 2 + 1) * k, (dim['a'] + dim['b']) / 2
        if dim['text'] or abs(middle - cut) >= half:
            continue
        options = [v for v in (cut + half, cut - half) if dim['a'] + half <= v <= dim['b'] - half]
        if options:
            at = min(options, key=lambda v: abs(v - middle))
            off = (TEXT / 2 + .8) * k
            dim['text'] = (at, dim['at'] + off) if dim['axis'] == 'x' else (dim['at'] - off, at)
    return dims


def askew(polygon):
    """Whether no side of a room runs along the sheet: a horizontal measure across it would be a false width."""
    ring = list(polygon.exterior.coords)
    a, b = max(zip(ring, ring[1:]), key=lambda s: math.dist(*s))
    return abs(math.remainder(math.atan2(b[1] - a[1], b[0] - a[0]), math.pi / 2)) > math.radians(.5)


def inside(rooms, walls, clutter, avoid, k, width):
    """Clear width and depth of each room, on the calmest line that crosses it."""
    tree, dims, hidden, taken = STRtree(clutter), [], [], list(avoid)
    for room in sorted(rooms, key=lambda r: -(r.get('area_m2') or 0)):
        polygon = Polygon(room['polygon']) if room.get('polygon') else None
        if polygon is None or not polygon.is_valid or polygon.area < .8:
            continue
        if askew(polygon):
            hidden.append(room.get('label') or room.get('name') or 'recinto')
            continue
        x0, y0, x1, y1 = polygon.bounds
        # Nothing past the 4 m a measure may reach changes the result: a floor of many homes costs the same per room.
        about = box(x0 - 5, y0 - 5, x1 + 5, y1 + 5)
        near_walls = walls.intersection(about)
        for axis in ('x', 'y'):
            lo, hi, start, end = (y0, y1, x0, x1) if axis == 'x' else (x0, x1, y0, y1)
            best, close = None, [t for t in taken if t.intersects(about)]
            steps = max(4, min(60, int((hi - lo) / (1.5 * k))))
            for i in range(1, steps):
                at = lo + (hi - lo) * i / steps
                if min(at - lo, hi - at) < 3.6 * k:
                    continue
                line = LineString([(start - 1, at), (end + 1, at)] if axis == 'x' else [(at, start - 1), (at, end + 1)])
                cut = line.intersection(polygon)
                piece = max(getattr(cut, 'geoms', [cut]), key=lambda g: g.length)
                if piece.length < .5:
                    continue
                a, b = sorted(c[0 if axis == 'x' else 1] for c in (piece.coords[0], piece.coords[-1]))
                if piece.intersection(near_walls).length > .02 or any(t.geom_type == 'LineString' and t.intersection(piece.buffer(3.5 * k)).length > 8 * k for t in avoid):
                    continue  # through a wall, or running along a section line
                # A room may end in the open: measure to the wall that is really there.
                far = LineString([(a - 30, at), (b + 30, at)] if axis == 'x' else [(at, a - 30), (at, b + 30)]).intersection(near_walls)
                solid = [sorted(c[0 if axis == 'x' else 1] for c in (g.coords[0], g.coords[-1])) for g in getattr(far, 'geoms', [far]) if g.geom_type == 'LineString' and g.length > .02]
                before, after = [v[1] for v in solid if v[1] < a + .06], [v[0] for v in solid if v[0] > b - .06]
                if not before or not after or max(before) < a - 4 or min(after) > b + 4:
                    continue
                a, b = max(before), min(after)
                piece = LineString([(a, at), (b, at)] if axis == 'x' else [(at, a), (at, b)])
                w = (width(figure(b - a), TEXT) + 1.2) * k
                if w > b - a:
                    continue
                crossings = len(tree.query(piece, 'crosses')) + 6 * sum(piece.intersects(t) for t in close)
                for shift in (0, .25, -.25, .36, -.36):
                    middle = (a + b) / 2 + shift * (b - a)
                    if middle - w / 2 < a or middle + w / 2 > b:
                        continue
                    h = (TEXT + 1.8) * k
                    spot = box(middle - w / 2, at + .3 * k, middle + w / 2, at + h) if axis == 'x' else box(at - h, middle - w / 2, at - .3 * k, middle + w / 2)
                    if len(tree.query(spot, 'intersects')) or any(spot.intersects(t) for t in close):
                        continue
                    cost = 2 * crossings + 3 * abs(shift) + min(at - lo, hi - at) / (hi - lo) - 2 * piece.length / max(end - start, .1)
                    if best is None or cost < best[0] - 1e-9:
                        text = None if not shift else (middle, at + (TEXT / 2 + .8) * k) if axis == 'x' else (at - (TEXT / 2 + .8) * k, middle)
                        best = (cost, dimension(axis, a, b, at, None, text), spot, piece)
            if best is None:
                hidden.append(room.get('label') or room.get('name') or 'recinto')
                continue
            dims.append(best[1])
            taken += [best[2], best[3].buffer(.2 * k)]
    return dims, hidden


def heights(solids, floors, clutter, bounds, k, width):
    """Floor-to-ceiling heights of a section, on one vertical line through it."""
    x0, y0, x1, y1 = bounds
    tree, best = STRtree(clutter), None
    for i in range(3, 98):
        x = x0 + (x1 - x0) * i / 100
        line = LineString([(x, y0 - 1), (x, y1 + 1)])
        solid = line.intersection(solids)
        parts = sorted((min(g.coords[0][1], g.coords[-1][1]), max(g.coords[0][1], g.coords[-1][1])) for g in getattr(solid, 'geoms', [solid]) if g.geom_type == 'LineString' and g.length > .02)
        gaps = [(p[1], q[0]) for p, q in zip(parts, parts[1:]) if 1.8 <= q[0] - p[1] <= 12 and any(abs(p[1] - z) < .12 for z in floors)]
        if not gaps:
            continue
        cost, rows = -12 * len(gaps), []
        for a, b in gaps:
            w, h, middle = (width(figure(b - a), TEXT) + 1.2) * k, (TEXT + 1.) * k, (a + b) / 2
            spot = box(x - h, middle - w / 2, x + .4 * k, middle + w / 2)
            cost += 8 * len(tree.query(spot, 'intersects')) + 40 * spot.intersects(solids) + 2 * len(tree.query(LineString([(x, a + .01), (x, b - .01)]), 'intersects'))
            rows.append(dimension('y', a, b, x))
        middle = (gaps[0][0] + gaps[0][1]) / 2
        cost += 5 * bool(len(tree.query(LineString([(x - 7 * k, middle), (x + 7 * k, middle)]), 'intersects')))
        if best is None or cost < best[0]:
            best = (cost, rows)
    return best[1] if best else []


def parts(dim, k, width):
    """Lines and figure of one dimension: (thin lines, ticks, text, centre, angle)."""
    a, b, at = dim['a'], dim['b'], dim['at']
    place = (lambda s, t: (s, t)) if dim['axis'] == 'x' else (lambda s, t: (t, s))
    lines = [(place(a, at), place(b, at))]
    if dim['starts']:
        for v, start in zip((a, b), dim['starts']):
            way = 1 if at > start else -1
            near = start + way * 1.5 * k
            if abs(at - near) > REACH * k:  # short extension lines keep the drawing clean
                near = at - way * REACH * k
            lines.append((place(v, near), place(v, at + way * 1.5 * k)))
    ticks = []
    for v in (a, b):
        x, y = place(v, at)
        ticks.append(((x - TICK * k, y - TICK * k), (x + TICK * k, y + TICK * k)))
    off = (TEXT / 2 + .8) * k
    middle = dim['text'] or (((a + b) / 2, at + off) if dim['axis'] == 'x' else (at - off, (a + b) / 2))
    return lines, ticks, figure(b - a), middle, 0 if dim['axis'] == 'x' else 90


def outline(rings, walls, bounds, k, width, sides=(('y', -1), ('x', -1))):
    """Corner and total chains of a plain outline, on the left and below."""
    dims, hidden = [], []
    for axis, side in sides:
        edge = bounds[0 if axis == 'y' else 1] if side < 0 else bounds[2 if axis == 'y' else 3]
        _, corners, starts = facade(rings, walls, axis, side)
        if len(corners) < 2:
            continue
        starts['*'] = edge
        for n, row in enumerate(([corners] if len(corners) > 2 else []) + [corners[:1] + corners[-1:]]):
            made, lost = chain(axis, row, edge + side * (FIRST - 3 + n * ROW) * k, starts, side, k, width)
            dims += made
            hidden += lost
    return dims, hidden


def upright(angle):
    """The same line read from below or from the right."""
    return round(100 - (100 - angle) % 180, 6)


def aligned_parts(dim, k, width):
    """Like parts(), for a dimension between two points at any angle.

    dim: (point, point, direction the line is moved to, distance in paper mm).
    """
    (ax, ay), (bx, by), (nx, ny), away = dim
    size = math.dist((ax, ay), (bx, by))
    ux, uy = (bx - ax) / size, (by - ay) / size
    move = lambda p, t: (p[0] + nx * t * k, p[1] + ny * t * k)
    a, b = move((ax, ay), away), move((bx, by), away)
    lines = [(a, b)]
    if away:
        lines += [(move(p, 1.5), move(p, away + 1.5)) for p in ((ax, ay), (bx, by))]
    angle = upright(math.degrees(math.atan2(uy, ux)))
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    slash = ((c - s) * TICK * k, (s + c) * TICK * k)
    ticks = [((x - slash[0], y - slash[1]), (x + slash[0], y + slash[1])) for x, y in (a, b)]
    off = (TEXT / 2 + .8) * k
    middle = ((a[0] + b[0]) / 2 - s * off, (a[1] + b[1]) / 2 + c * off)
    return lines, ticks, figure(size), middle, angle
