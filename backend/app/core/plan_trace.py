"""Recognise walls, openings, stairs and rooms in the lines of a 2D plan.

Input is plain geometry in metres. A wall is a pair of parallel faces 4 to 50 cm
apart; an opening is a gap in it with a door or window symbol. What is not
recognised is returned as a question, never completed.
"""
import math
import re
import unicodedata

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

THIN, THICK = .04, .5
ANGLE, OFFSET = .3, .002  # degrees, metres
ROLES = ('muros', 'puertas', 'ventanas', 'escaleras', 'textos', 'fondo', 'ignorar')
# Checked in this order: "MURO-COTAS" is about dimensions, not about walls.
NAMES = (
    ('ignorar', r'cota|dim|\beje|axis|\bgrid|hatch|achur|ashur|relleno|defpoint|viewport|vport|vineta|marco|lamina|title|nivel'),
    ('fondo', r'mobil|muebl|furn|sanit|artef|equip|vegeta|arbol|planting|electr|ilumin|\bagua|alcant|\bgas\b|proyec|cielo|ceiling|roof|cubierta|techo'),
    ('textos', r'text|nombre|recint|room|anno|rotul|letra|label'),
    ('puertas', r'puert|\bdoor|porta\b|portas'),
    ('ventanas', r'ventan|window|glaz|vidri|janela|cristal'),
    ('escaleras', r'escal|stair|strs|grada|peldan'),
    ('muros', r'muro|\bwall|tabiq|pared|albanil|hormig|parede|partic|ladrill|pilar|\bcol(s|umn)?\b'),
)
NOT_A_PLAN = re.compile(r'\b(corte|seccion|elevacion|fachada|cubierta|techumbre|emplazamiento|ubicacion|detalle|escantillon)\b')
ORDER = ((r'subterraneo|sotano', -1), (r'zocalo', 0), (r'primer|\b1(er|o|°|º)?\s*(piso|nivel)|(piso|nivel)\s*0?1\b|planta baja', 1), (r'segundo|\b2(do|o|°|º)?\s*(piso|nivel)|(piso|nivel)\s*0?2\b|planta alta', 2),
         (r'tercer|\b3(er|o|°|º)?\s*(piso|nivel)|(piso|nivel)\s*0?3\b', 3), (r'cuarto (piso|nivel)|\b4(to|o|°|º)?\s*(piso|nivel)|(piso|nivel)\s*0?4\b', 4), (r'mansarda|altillo', 9))
HINGE = .1  # how far from the wall face a hinge may be drawn


def plain(text):
    return unicodedata.normalize('NFKD', text.lower()).encode('ascii', 'ignore').decode()


def role_of(name):
    """Role a layer or block name declares, or None."""
    words = re.sub(r'[^a-z0-9]+', ' ', plain(name))
    return next((role for role, pattern in NAMES if re.search(pattern, words)), None)


def floor_rank(text):
    return next((rank for pattern, rank in ORDER if re.search(pattern, plain(text).replace('°', 'o'))), None)


# --- walls ---------------------------------------------------------------

def _minus(intervals, cuts):
    for lo, hi in cuts:
        intervals = [p for a, b in intervals for p in ((a, min(b, lo)), (max(a, hi), b)) if p[1] - p[0] > 1e-4]
    return intervals


def _union(intervals, gap=.003):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def directions(segments):
    """Segments grouped by direction: [(unit vector, [[offset, intervals]])]."""
    s = np.asarray(segments, dtype=float).reshape(-1, 4)
    d = s[:, 2:] - s[:, :2]
    size = np.hypot(d[:, 0], d[:, 1])
    s, d, size = s[size > .01], d[size > .01], size[size > .01]
    if not len(s):
        return []
    angle = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    angle[angle > 180 - ANGLE] -= 180
    order = np.argsort(angle, kind='stable')
    groups, start = [], 0
    for i in range(1, len(order) + 1):
        if i == len(order) or angle[order[i]] - angle[order[i - 1]] > ANGLE:
            groups.append(order[start:i])
            start = i
    out = []
    for group in groups:
        a = math.radians(np.average(angle[group], weights=size[group]))
        u = np.array([math.cos(a), math.sin(a)])
        n = np.array([-u[1], u[0]])
        along = np.sort(np.stack([s[group, :2] @ u, s[group, 2:] @ u], axis=1), axis=1)
        offset = (s[group, :2] @ n + s[group, 2:] @ n) / 2
        faces = []
        for k in np.argsort(offset, kind='stable'):
            if faces and offset[k] - faces[-1][0] <= OFFSET:
                faces[-1][1].append(tuple(along[k]))
            else:
                faces.append([float(offset[k]), [tuple(along[k])]])
        out.append((u, [[c, _union(v)] for c, v in faces]))
    return out


def strips(segments):
    """Rectangles between neighbouring parallel faces: (u, start, end, middle, thickness)."""
    found = []
    for u, faces in directions(segments):
        for i, (c, intervals) in enumerate(faces):
            rest = intervals
            for other, spans in faces[i + 1:]:
                t = other - c
                if t > THICK or not rest:
                    break
                if t >= THIN:
                    for a, b in rest:
                        for x, y in spans:
                            lo, hi = max(a, x), min(b, y)
                            if hi - lo > max(.05, .5 * t):
                                found.append((u, float(lo), float(hi), c + t / 2, t))
                rest = _minus(rest, spans)
    # A short pier reads as a strip both ways: keep the longer reading.
    found.sort(key=lambda s: s[1] - s[2])
    shapes = [strip_shape(s) for s in found]
    tree, kept = shapely.STRtree(shapes), []
    dropped = set()
    for i, shape in enumerate(shapes):
        if any(j < i and j not in dropped and shape.intersection(shapes[j]).area > .9 * shape.area for j in tree.query(shape)):
            dropped.add(i)
        else:
            kept.append(found[i])
    return kept


def strip_shape(s, extra=0.):
    u, a, b, c, t = s
    n = np.array([-u[1], u[0]])
    p, q, h = u * (a - extra) + n * c, u * (b + extra) + n * c, n * t / 2
    return Polygon([p - h, q - h, q + h, p + h])


def unit_score(segments, arcs, factor):
    """How much this unit makes the drawing look like a building."""
    if not len(segments):
        return 0.
    found = strips([[v * factor for v in s] for s in segments])
    if not found:
        return 0.
    length = sum(s[2] - s[1] for s in found if .06 <= s[4] <= .4)
    total = sum(math.dist(s[:2], s[2:]) for s in segments) * factor
    area = unary_union([strip_shape(s) for s in found])
    x0, y0, x1, y1 = area.bounds
    size = max(x1 - x0, y1 - y0)
    if not 3 <= size <= 2000:
        return 0.
    leaves = [a for a in arcs if 60 <= a['sweep'] <= 120]
    doors = sum(.55 <= a['r'] * factor <= 1.25 for a in leaves) / len(leaves) if leaves else .5
    return min(1., 2 * length / max(total, 1e-9)) * .6 + doors * .4


# --- symbols and openings ------------------------------------------------

def clusters(items, reach=.06):
    """Loose symbol lines that touch each other are one symbol."""
    shapes = [i['shape'].buffer(reach) for i in items]
    if not shapes:
        return []
    joined = unary_union(shapes)
    groups = [[] for _ in getattr(joined, 'geoms', [joined])]
    tree = shapely.STRtree(list(getattr(joined, 'geoms', [joined])))
    for item, shape in zip(items, shapes):
        groups[int(tree.nearest(shape.representative_point()))].append(item)
    return [{'kind': g[0]['kind'], 'shape': unary_union([i['shape'] for i in g]), 'arcs': [a for i in g for a in i['arcs']]} for g in groups if g]


def leaf(arcs, p, q, u):
    """Hinge end and swing side from the arcs of a hinged door between p and q."""
    width, found = math.dist(p, q), []
    for arc in arcs:
        if not 50 <= arc['sweep'] <= 130:
            continue
        near = min((math.dist(arc['c'], p), 'a'), (math.dist(arc['c'], q), 'b'))
        for leaves in (1, 2):
            if near[0] < .16 + .1 * width and abs(arc['r'] - width / leaves) < .16:
                middle = np.subtract(arc['mid'], p)
                found.append((leaves, near[1], 1 if middle @ np.array([-u[1], u[0]]) > 0 else -1))
                break
    ends = {h for n, h, _ in found if n == 2}
    if len(ends) == 2:
        return {'swing': 'double', 'hinge': 'a', 'side': next(s for n, _, s in found if n == 2)}
    single = next((f for f in found if f[0] == 1), None)
    return {'swing': 'single', 'hinge': single[1], 'side': single[2]} if single else None


def doors_along(symbols, tree, band, origin, u, width, t):
    """Hinged doors that share one gap, when only short pieces of wall are left between them."""
    n, found = np.array([-u[1], u[0]]), []
    for j in tree.query(band.buffer(HINGE)):
        arcs = [a for a in symbols[int(j)]['arcs'] if 70 <= a['sweep'] <= 110]
        if len(arcs) != 1:
            continue
        away = np.subtract(arcs[0]['c'], origin)
        foot, reach = float(away @ u), float(np.subtract(arcs[0]['mid'], arcs[0]['c']) @ u)
        lo, hi = sorted((foot, foot + math.copysign(arcs[0]['r'], reach)))
        if abs(away @ n) > t / 2 + HINGE or lo < -.05 or hi > width + .05 or hi - lo < .5:
            continue
        lo, hi = max(lo, 0.), min(hi, width)
        door = leaf(arcs, (np.asarray(origin) + u * lo).tolist(), (np.asarray(origin) + u * hi).tolist(), u)
        if door:
            found.append((lo, hi, door, int(j)))
    found.sort(key=lambda f: f[:2])
    edges = [0., *(v for f in found for v in f[:2]), width]
    return found if found and all(-.01 <= b - a <= .5 for a, b in zip(edges[::2], edges[1::2])) else []


def bridge(symbol, walls, openings):
    """A leaf between the end of a wall and a pier too short to read as one: the wall goes on to the pier."""
    arcs = [a for a in symbol['arcs'] if 70 <= a['sweep'] <= 110]
    if len(arcs) != 1:
        return
    for i, wall in enumerate(walls):
        p, q = np.array(wall['a']), np.array(wall['b'])
        size = math.dist(p, q)
        u = (q - p) / size
        away, turn = np.subtract(arcs[0]['c'], p), float(np.subtract(arcs[0]['mid'], arcs[0]['c']) @ u)
        foot = float(away @ u)
        lo, hi = sorted((foot, foot + math.copysign(arcs[0]['r'], turn)))
        if size < .5 or hi - lo < .5 or abs(away @ np.array([-u[1], u[0]])) > wall['t'] / 2 + HINGE:
            continue
        if abs(lo - size) < .06:
            near, far, end = q, p + u * hi, 'b'
        elif abs(hi) < .06:
            near, far, end = p, p + u * lo, 'a'
        else:
            continue
        if not any(j != i and wall_union([w]).distance(Point(far)) < .12 for j, w in enumerate(walls)):
            continue
        first, last = (near, far) if end == 'b' else (far, near)
        door = leaf(arcs, first.tolist(), last.tolist(), u)
        if door:
            wall[end] = far.tolist()
            openings.append({'kind': 'door', 'p': ((near + far) / 2).tolist(), 'width': round(math.dist(near, far), 3), 'wall': i, **door})
            return


def match(symbols, tree, band, p, q, u):
    """Best symbol lying in one stretch p-q of a wall band."""
    width = math.dist(p, q)
    best = None
    for j in tree.query(band.buffer(HINGE)):  # a leaf may be drawn against the face, not inside the wall
        symbol = symbols[int(j)]
        inside, covered = symbol['shape'].intersection(band), 0
        if not inside.is_empty:
            s = shapely.get_coordinates(inside) @ u
            start = min(np.dot(p, u), np.dot(q, u))
            covered = (min(s.max(), start + width) - max(s.min(), start)) / width
        door = leaf(symbol['arcs'], p, q, u) if symbol['kind'] != 'window' or symbol['arcs'] else None
        score = 2 if door else covered
        if score >= .6 and (best is None or score > best[0]):
            best = (score, 'door' if door else symbol['kind'], door or {}, int(j))
    return best


def glazing(lines, tree, band, u, width, t):
    """Unnamed lines that run along a gap, some of them inside the wall: a window."""
    n, middle = np.array([-u[1], u[0]]), np.array(band.centroid.coords[0])
    inner, total = 0, 0
    for j in tree.query(band) if tree is not None else ():
        p, q = np.array(lines[int(j)][:2]), np.array(lines[int(j)][2:])
        size = math.dist(p, q)
        if size > 1.3 * width or size < .85 * width or abs((q - p) @ n) > .02 * size or band.intersection(LineString([p, q])).length < .8 * width:
            continue
        total += 1
        inner += abs((p - middle) @ n) < .4 * t
    return inner >= 1 and total >= 2


def trace(segments, symbols, lines=()):
    """Walls with openings from wall faces, door/window symbols and unnamed lines."""
    found = strips(segments)
    if not found:
        return [], [], []
    symbols = [s for s in symbols if not s['shape'].is_empty]
    tree = shapely.STRtree([s['shape'] for s in symbols])
    shapes = [strip_shape(s) for s in found]
    walls_tree = shapely.STRtree(shapes)
    used, walls, openings, gaps = set(), [], [], []
    lines_tree = shapely.STRtree(shapely.linestrings(np.asarray(lines, dtype=float).reshape(-1, 2, 2))) if len(lines) else None
    rows = {}
    for i, (u, a, b, c, t) in enumerate(found):
        rows.setdefault((round(float(u[0]), 6), round(float(u[1]), 6)), []).append((c, a, b, t, i))
    for (ux, uy), pieces in sorted(rows.items()):
        u, n = np.array([ux, uy]), np.array([-uy, ux])
        lanes = []
        for c, a, b, t, i in sorted(pieces):
            lane = next((l for l in lanes if abs(l[0][0] - c) < .025 and abs(l[0][3] - t) < .04), None)
            lane.append((c, a, b, t, i)) if lane else lanes.append([(c, a, b, t, i)])
        for lane in lanes:
            lane.sort(key=lambda p: p[1])
            c = sum(p[0] * (p[2] - p[1]) for p in lane) / sum(p[2] - p[1] for p in lane)
            t = sum(p[3] * (p[2] - p[1]) for p in lane) / sum(p[2] - p[1] for p in lane)
            at = lambda s: (u * s + n * c)
            start, end, holes = lane[0][1], lane[0][2], []

            def close():
                walls.append({'a': at(start).tolist(), 'b': at(end).tolist(), 't': round(t, 3)})
                openings.extend({**h, 'wall': len(walls) - 1} for h in holes)
            for _, a, b, _, i in lane[1:]:
                gap = a - end
                if gap <= .02:
                    end = max(end, b)
                    continue
                band = strip_shape((u, end, a, c, t))
                hit = match(symbols, tree, band, at(end), at(a), u) if gap <= 8 and len(symbols) else None
                if hit and gap >= .25:
                    used.add(hit[3])
                    holes.append({'kind': hit[1], 'p': at((end + a) / 2).tolist(), 'width': round(gap, 3), **hit[2]})
                    end = b
                    continue
                several = doors_along(symbols, tree, band, at(end), u, gap, t) if .5 <= gap <= 8 and len(symbols) else []
                if several:
                    for lo, hi, door, j in several:
                        used.add(j)
                        holes.append({'kind': 'door', 'p': at(end + (lo + hi) / 2).tolist(), 'width': round(hi - lo, 3), **door})
                    end = b
                    continue
                if .3 <= gap <= 8 and glazing(lines, lines_tree, band, u, gap, t):
                    holes.append({'kind': 'window', 'p': at((end + a) / 2).tolist(), 'width': round(gap, 3)})
                    end = b
                    continue
                crossed = any(shapes[int(j)].intersection(band).area > .3 * band.area for j in walls_tree.query(band) if abs(found[int(j)][0] @ u) < .99)
                if gap <= THICK + .02 and (crossed or gap < .12):
                    end = b
                    continue
                ends = sum(any(shapes[int(j)].distance(Point(at(s))) < t / 2 + .03 and abs(found[int(j)][0] @ u) < .99 for j in walls_tree.query(Point(at(s)).buffer(t / 2 + .03))) for s in (end, a))
                if gap <= 4 and not crossed and ends < 2:  # between two cross walls it is just a room
                    gaps.append({'a': at(end).tolist(), 'b': at(a).tolist(), 't': round(t, 3)})
                close()
                start, end, holes = a, b, []
            close()
    # Offices also draw the symbol over a wall whose faces run through.
    for j, symbol in enumerate(symbols):
        if j in used:
            continue
        options = []
        for i, wall in enumerate(walls):
            p, q = np.array(wall['a']), np.array(wall['b'])
            size = math.dist(p, q)
            u = (q - p) / size
            band = strip_shape((u, float(p @ u), float(q @ u), float(p @ np.array([-u[1], u[0]])), wall['t']))
            inside = symbol['shape'].intersection(band)
            if inside.is_empty:
                continue
            s = shapely.get_coordinates(inside) @ u - p @ u
            lo, hi, extra = max(0., float(s.min())), min(size, float(s.max())), {}
            for arc in symbol['arcs']:
                foot = float((np.array(arc['c']) - p) @ u)
                away = abs(float((np.array(arc['c']) - p) @ np.array([-u[1], u[0]])))
                reach = (np.array(arc['mid']) - arc['c']) @ u
                if 50 <= arc['sweep'] <= 130 and away < wall['t'] / 2 + .08 and -.05 < foot < size + .05:
                    lo, hi = sorted((foot, foot + math.copysign(arc['r'], reach)))
                    extra = leaf([arc], (p + u * lo).tolist(), (p + u * hi).tolist(), u) or {}
            if .3 <= hi - lo <= 8 and lo > -.05 and hi < size + .05:
                options.append((bool(extra), hi - lo, i, lo, hi, extra, u, p))
        if not options:
            bridge(symbol, walls, openings)
            continue
        _, _, i, lo, hi, extra, u, p = max(options, key=lambda o: o[:2])
        taken = any(o['wall'] == i and abs((np.array(o['p']) - p) @ u - (lo + hi) / 2) < (o['width'] + hi - lo) / 2 for o in openings)
        if not taken:
            openings.append({'kind': 'door' if extra else symbol['kind'], 'p': (p + u * (lo + hi) / 2).tolist(), 'width': round(hi - lo, 3), 'wall': i, **extra})
    join(walls)
    # A pier or a line pair floating alone is furniture, not a wall.
    return walls, openings, [g for g in gaps if math.dist(g['a'], g['b']) >= .5]


def join(walls):
    """Extend wall axes to the axes of the walls they meet."""
    axes = [(np.array(w['a']), np.array(w['b']), w['t']) for w in walls]
    tree = shapely.STRtree([LineString([a, b]).buffer(t / 2 + .3) for a, b, t in axes]) if axes else None
    for i, (a, b, t) in enumerate(axes):
        size = math.dist(a, b)
        u = (b - a) / size
        for key, end, way in (('a', a, -1), ('b', b, 1)):
            best = None
            for j in tree.query(Point(end)):
                p, q, other = axes[int(j)]
                v = (q - p) / math.dist(p, q)
                cross = u[0] * v[1] - u[1] * v[0]
                if j == i or abs(cross) < .1:
                    continue
                reach = ((p - end)[0] * v[1] - (p - end)[1] * v[0]) / cross  # signed distance along u
                on = (end + u * reach - p) @ v
                slack = t / 2 / abs(cross) + .06
                if abs(reach) <= other / 2 / abs(cross) + .06 and -slack <= on <= math.dist(p, q) + slack and size + way * reach > .05:
                    if best is None or abs(reach) < abs(best):
                        best = reach
            if best is not None:
                walls[i][key] = (end + u * best).tolist()


def wall_union(walls):
    """Solid of all walls, openings closed, with square corners."""
    parts, ends = [], {}
    for i, w in enumerate(walls):
        a, b = np.array(w['a'], dtype=float), np.array(w['b'], dtype=float)
        if math.dist(a, b) < .01:
            continue
        parts.append(LineString([a, b]).buffer(w['t'] / 2, cap_style='flat'))
        for key, p, q in (('a', a, b), ('b', b, a)):
            ends.setdefault((round(p[0], 2), round(p[1], 2)), []).append((p, (q - p) / math.dist(p, q), w['t']))
    keys = list(ends)
    for k in keys:
        near = [e for dx in (-.01, 0, .01) for dy in (-.01, 0, .01) for e in ends.get((round(k[0] + dx, 2), round(k[1] + dy, 2)), [])]
        for n, (p, u, t) in enumerate(near):
            for _, v, s in near[n + 1:]:
                if abs(u[0] * v[1] - u[1] * v[0]) > .05:
                    parts.append(corner(p, u, t, v, s))
    return unary_union(parts).buffer(.001, join_style='mitre').buffer(-.001, join_style='mitre') if parts else Polygon()


def corner(p, u, t, v, s):
    """Quadrilateral that fills the outside of a corner between two walls."""
    cross = u[0] * v[1] - u[1] * v[0]
    un, vn = np.array([-u[1], u[0]]) * -math.copysign(t / 2, cross), np.array([-v[1], v[0]]) * math.copysign(s / 2, cross)
    # Outer faces p+un+x*u and p+vn+y*v meet at the outer corner.
    d = vn - un
    x = (d[0] * v[1] - d[1] * v[0]) / cross
    tip = p + un + x * u
    if math.dist(tip, p) > 3 * max(t, s):  # very sharp angle: bevel it
        tip = p + (un + vn) / 2
    shape = Polygon([p, p + un, tip, p + vn])
    return shape if shape.is_valid else shape.buffer(0)


def rooms(walls, minimum=.6):
    """Closed spaces between walls, largest first."""
    solid = wall_union(walls).buffer(.015, join_style='mitre').buffer(-.015, join_style='mitre')
    shapes = [Polygon(r) for p in getattr(solid, 'geoms', [solid]) for r in p.interiors]
    masses = [p for p in getattr(solid, 'geoms', [solid]) if not p.is_empty]
    out = []
    for shape in shapes:
        rest = shape.difference(unary_union([Polygon(m.exterior) for m in masses if shape.contains(m)]))
        out += [g for g in getattr(rest, 'geoms', [rest]) if g.geom_type == 'Polygon' and g.area >= minimum and not g.buffer(-.2).is_empty]
    return sorted(out, key=lambda r: -r.area)


# --- stairs --------------------------------------------------------------

def flights(segments):
    """Runs of four or more equal parallel lines spaced like treads."""
    out = []
    for u, faces in directions(segments):
        n = np.array([-u[1], u[0]])
        lines = [(c, a, b) for c, spans in faces for a, b in spans if .6 <= b - a <= 3]
        while lines:
            c, a, b = lines.pop(0)
            run, step = [(c, a, b)], None
            for line in list(lines):
                gap = line[0] - run[-1][0]
                if abs(line[1] - a) > .06 or abs(line[2] - b) > .06 or gap < .2:
                    continue
                if gap > .36 or step and abs(gap - step) > .03:
                    break
                step = step or gap
                run.append(line)
                lines.remove(line)
            if len(run) >= 4:
                middle = u * (a + b) / 2
                out.append({'a': (middle + n * run[0][0]).tolist(), 'b': (middle + n * run[-1][0]).tolist(), 'width': round(b - a, 3), 'risers': len(run)})
    return out


def without_treads(segments, found):
    """Wall candidates without the treads of the flights found among them."""
    areas = [LineString([f['a'], f['b']]).buffer(f['width'] / 2 + .03, cap_style='flat').buffer(.03) for f in found]
    def tread(s):
        for f, area in zip(found, areas):
            along = np.subtract(f['b'], f['a']) / math.dist(f['a'], f['b'])
            size = math.dist(s[:2], s[2:])
            if abs(size - f['width']) < .07 and abs((s[2] - s[0]) * along[0] + (s[3] - s[1]) * along[1]) < .02 * size and area.contains(LineString([s[:2], s[2:]])):
                return True
        return False
    return [s for s in segments if not tread(s)] if found else segments


def order_flights(found, texts):
    """Walking order of the flights; the start is known only if a text says so."""
    if not found:
        return [], False
    word = lambda pattern: [t for t in texts if re.fullmatch(pattern + r'\.?( \d+.*)?', plain(t['value']).strip())]
    up = word('(s|sube|suben|up|arriba)')
    down = [] if up else word('(b|baja|bajan|down|dn)')
    if down:  # walked from the top, then turned round
        way, known = order_flights(found, [{**t, 'value': 'sube'} for t in down])
        return [{**f, 'a': f['b'], 'b': f['a']} for f in reversed(way)], known
    ends = [(i, k) for i in range(len(found)) for k in ('a', 'b')]
    known, start = False, (0, 'a')
    if up:
        d, start = min((math.dist(found[i][k], t['at']), (i, k)) for i, k in ends for t in up)
        known = d < 1.5
        start = start if known else (0, 'a')
    left, out = dict(enumerate(found)), []
    i, k = start
    while True:
        f = left.pop(i)
        out.append(f if k == 'a' else {**f, 'a': f['b'], 'b': f['a']})
        if not left:
            return out, known
        _, i, k = min((math.dist(out[-1]['b'], g[e]), n, e) for n, g in left.items() for e in ('a', 'b'))


# --- texts ---------------------------------------------------------------

def room_name(value):
    """Lines of a text that can name a room."""
    lines = []
    for line in value.splitlines():
        line = ' '.join(line.split())
        words = plain(line)
        if len(re.sub(r'[^a-z]', '', words)) < 3 or len(line) > 40:
            continue
        if re.search(r'\d\s*(m2|m²|mt|cm)\b|\bn\.?p\.?t|^(sup|area|superficie|nivel|esc|h)\b[ .:=]|^(sube|baja|up|down|norte)\b', words + ' '):
            continue
        if floor_rank(line) is not None and re.search(r'planta|piso|nivel', words) or NOT_A_PLAN.search(words):
            continue
        lines.append(line)
    return ' '.join(lines)[:60]


def name_rooms(shapes, texts):
    labels, unnamed = [], []
    for shape in shapes:
        inside = [t for t in texts if shape.contains(Point(t['at'])) and room_name(t['value'])]
        if not inside:
            p = shape.representative_point()
            unnamed.append([p.x, p.y])
            continue
        size = max(t['height'] for t in inside)
        big = sorted((t for t in inside if t['height'] > .85 * size), key=lambda t: (-t['at'][1], t['at'][0]))
        close = [t for t in big if math.dist(t['at'], big[0]['at']) < 4 * size + .4][:3]
        p = Point(big[0]['at'])
        labels.append({'name': ' '.join(dict.fromkeys(room_name(t['value']) for t in close))[:60], 'at': [p.x, p.y]})
    return labels, unnamed


def align(base, shape):
    """Move that places one floor over another, from shared corners."""
    if base.is_empty or shape.is_empty:
        return (0., 0.), 0.
    a, b = base.bounds, shape.bounds
    options = {(round(a[i] - b[i], 4), round(a[j] - b[j], 4)) for i in (0, 2) for j in (1, 3)}
    score = lambda o: base.intersection(shapely.affinity.translate(shape, *o)).area
    best = max(sorted(options), key=score)
    return best, score(best) / min(base.area, shape.area)
