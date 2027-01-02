"""Fingerprint of what a sheet shows, whatever the order in which it was drawn.

The same outline can start at another corner, run the other way, be cut in two
pieces or come before its neighbour, and the file differs although the paper is
identical. Here every path becomes the set of its edges, with style and colour,
and every letter stays with its place and shape.

Edges alone do not tell a hole from a patch, nor what covers what. So the edges also
give the places where to look: each closed region says with which colour it is
filled, and wherever two colours meet, which one is on top. The places come from the
edges already put in order, never from the order of the file.

Anything unknown is kept as it was written, so a doubt is told as a change and never
hidden. Not told: where the dashes of a line begin, or how the ends of two lines join.
"""
import hashlib
import math
import re
from collections import defaultdict

import numpy as np
import shapely

# Stored with the sheets of a version; fingerprints of another kind are drawn again.
KIND = 3
TAG = re.compile(r'<(/?)([\w:]+)((?:\s+[\w:-]+="[^"]*")*)\s*(/?)>')
ATTRIBUTE = re.compile(r'([\w:-]+)="([^"]*)"')
STEP = re.compile(r'([A-Za-z])|(-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?)')
STRAIGHT = re.compile(r'[MLHVZ\d\s.,e-]*')
NUMBER = re.compile(r'-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?')
# What the sheets are made of. Anything else (opacity, clips, groups) is not understood here.
KNOWN = {'path': {'id', 'd', 'transform', 'fill', 'fill-rule', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-miterlimit', 'stroke-dasharray'},
         'use': {'data-text', 'xlink:href', 'transform', 'fill'}, 'defs': set(), 'svg': None}
NEAR = .02  # points of paper, 0,007 mm: closer than this to the border of a fill, nobody can tell


def lines_of(d):
    """Polylines of a path made of straight steps, or None if it has anything else."""
    if not STRAIGHT.fullmatch(d):
        return None
    out, step, pair, at = [], '', [], (0., 0.)
    for letter, value in STEP.findall(d):
        if letter:
            step = letter
            if step == 'Z' and out:
                out[-1].append(out[-1][0])
                at = out[-1][0]
            continue
        value = float(value)
        if step in 'HV':
            at = (value, at[1]) if step == 'H' else (at[0], value)
            out[-1].append(at)
            continue
        pair.append(value)
        if len(pair) == 2:
            at, pair = tuple(pair), []
            if step == 'M':
                out.append([at])
                step = 'L'
            else:
                out[-1].append(at)
    return out


def straight(a, b, c):
    """Whether b adds nothing between a and c."""
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
    return ux * vx + uy * vy >= 0 and abs(ux * vy - uy * vx) <= .01 * ((c[0] - a[0]) ** 2 + (c[1] - a[1]) ** 2) ** .5


def corners(points):
    points = [p for i, p in enumerate(points) if not i or p != points[i - 1]]
    closed = len(points) > 3 and points[0] == points[-1]
    if closed:
        ring = points[:-1]
        turn = next((i for i in range(len(ring)) if not straight(ring[i - 1], ring[i], ring[(i + 1) % len(ring)])), 0)
        points = ring[turn:] + ring[:turn + 1]
    kept, since = points[:1], 1
    for i in range(1, len(points) - 1):
        # Every corner left out stays on the line, or a fine curve would flatten little by little.
        if not all(straight(kept[-1], p, points[i + 1]) for p in points[since:i + 1]):
            kept.append(points[i])
            since = i + 1
    return kept + points[-1:] if len(points) > 1 else kept * 2


def edges(polylines):
    """Edges without direction; level and upright ones joined where they touch."""
    flat, out = defaultdict(list), set()
    for points in polylines:
        points = [(round(x, 2) + 0., round(y, 2) + 0.) for x, y in corners(points)]
        for a, b in zip(points, points[1:]):
            a, b = sorted((a, b))
            if a[0] == b[0] or a[1] == b[1]:
                axis = int(a[0] == b[0])
                flat[axis, a[1 - axis]].append((a[axis], b[axis]))
            else:
                out.add((a, b))
    for (axis, at), spans in flat.items():
        spans.sort()
        low, high = spans[0]
        for a, b in [*spans[1:], (float('inf'),) * 2]:
            if a > high:
                out.add((axis, at, low, high))
                low, high = a, b
            high = max(high, b)
    return out


def matrix(text):
    """Six numbers of a transform, or None if it is not one matrix."""
    if text is None:
        return 1., 0., 0., 1., 0., 0.
    found = re.fullmatch(r'matrix\(([^()]*)\)', text)
    values = tuple(float(v) for v in NUMBER.findall(found[1])) if found else ()
    return values if len(values) == 6 else None


def moved(points, m):
    points = np.asarray(points, float).reshape(-1, 2)
    return points @ np.array([[m[0], m[1]], [m[2], m[3]]]) + (m[4], m[5])


def box_of(d, m):
    """Box on the paper of a shape with curves; its control points always hold it inside."""
    at, x, y = [], 0., 0.
    for letter, rest in re.findall(r'([A-Za-z])([^A-Za-z]*(?:e-?\d+[^A-Za-z]*)*)', d):
        values = [float(v) for v in NUMBER.findall(rest)]
        if letter == 'H':
            pairs = [(v, y) for v in values]
        elif letter == 'V':
            pairs = [(x, v) for v in values]
        elif letter in 'MLCQSTZ' and len(values) % 2 == 0:
            pairs = list(zip(values[::2], values[1::2]))
        else:
            return None
        at += pairs
        x, y = pairs[-1] if pairs else (x, y)
    if not at:
        return ()
    at = moved(at, m)
    return (*at.min(0), *at.max(0))


def ends_of(found):
    """The edges of `edges` as pairs of points, always in the same order."""
    out = []
    for e in sorted(found, key=repr):
        if len(e) == 4:
            axis, at, low, high = e
            out.append(((at, low), (at, high)) if axis else ((low, at), (high, at)))
        else:
            out.append(e)
    return out


class Paper:
    """What was painted, in order, to ask which colour is seen at a place.

    Places and paints are matched with a tree, and every answer comes as pairs
    (place, paint), so that a sheet with many lines takes little memory."""

    def __init__(self, fills, strokes):
        # fills: [(order, colour, even-odd, rings)]; strokes: [(order, colour, width, segments)]
        self.palette = sorted({c for _, c, _, _ in [*fills, *strokes]})
        code = {c: i for i, c in enumerate(self.palette)}
        self.order, self.code = (np.array([f(x) for x in [*fills, *strokes]], int) for f in (lambda x: x[0], lambda x: code[x[1]]))
        self.even = np.array([x[2] for x in fills], bool)
        self.rings = [r for x in fills for r in x[3]]
        self.ring_of = np.array([i for i, x in enumerate(fills) for _ in x[3]], int)
        self.turn = np.array([1 if shapely.is_ccw(shapely.linearrings(r)) else -1 for r in self.rings], int)
        self.inside = shapely.STRtree([shapely.polygons(r) for r in self.rings])
        sides = [np.stack([r[:-1], r[1:]], 1) for r in self.rings]
        self.border_of = np.repeat(self.ring_of, [len(r) for r in sides])
        self.border = shapely.STRtree(shapely.linestrings(np.concatenate(sides)) if sides else [])
        self.line_of = np.repeat(np.arange(len(fills), len(fills) + len(strokes)), [len(x[3]) for x in strokes])
        self.half = np.repeat([x[2] / 2 for x in strokes], [len(x[3]) for x in strokes])
        self.lines = shapely.linestrings(np.concatenate([x[3] for x in strokes])) if strokes else np.array([], object)
        self.tree = shapely.STRtree(self.lines)
        self.count = max(len(fills) + len(strokes), 1)

    def pairs(self, place, paint):
        """Each pair once, in order of place."""
        return np.divmod(np.unique(place * self.count + paint), self.count)

    def filled(self, shapes):
        """Fills that cover each point. Points on the very border of a fill are not covered."""
        p, ring = self.inside.query(shapes, predicate='intersects')
        both, at = np.unique(p * self.count + self.ring_of[ring], return_inverse=True)
        fill = both % self.count
        rings, turns = np.bincount(at, minlength=len(both)), np.bincount(at, self.turn[ring], len(both))
        covered = np.where(self.even[fill], rings % 2, turns != 0).astype(bool) if len(both) else np.zeros(0, bool)
        q, side = self.border.query(shapes, predicate='dwithin', distance=NEAR)
        return np.divmod(np.setdiff1d(both[covered], q * self.count + self.border_of[side]), self.count)

    def stroked(self, shapes, more=0.):
        """Lines that reach each shape, or pass nearer than `more`."""
        if not len(self.lines):
            return np.zeros((2, 0), int)
        p, line = self.tree.query(shapes, predicate='dwithin', distance=self.half.max() + more)
        reach = shapely.distance(shapes[p], self.lines[line]) <= self.half[line] + more
        return self.pairs(p[reach], self.line_of[line[reach]])

    def top(self, points, strokes=True):
        """Colour on top at each point, and whether another colour lies under it."""
        color, other = np.full(len(points), None, object), np.zeros(len(points), bool)
        for start in range(0, len(points), 50000):
            shapes = shapely.points(points[start:start + 50000])
            p, paint = np.concatenate([self.filled(shapes), *([self.stroked(shapes)] if strokes else [])], 1)
            by = np.lexsort((self.order[paint], p))
            p, code = p[by], self.code[paint[by]]
            last = np.flatnonzero(np.diff(p, append=-1))
            color[start + p[last]] = np.array(self.palette, object)[code[last]]
            highest = np.full(len(shapes), -1)
            highest[p[last]] = code[last]
            other[start + p[code != highest[p]]] = True
        return color, other

    def mixed(self, shapes, near):
        """Whether more than one colour is found on each shape or around it."""
        low, high = np.full(len(shapes), len(self.palette)), np.full(len(shapes), -1)
        q, side = self.border.query(shapes, predicate='dwithin', distance=near)
        r, ring = self.inside.query(shapes, predicate='intersects')
        for p, paint in ((q, self.border_of[side]), (r, self.ring_of[ring]), self.stroked(shapes, near)):
            np.minimum.at(low, p, self.code[paint])
            np.maximum.at(high, p, self.code[paint])
        return high > low

    def over(self, boxes):
        """For each (order, colour, box) of a letter or curve, the other colours painted on it later."""
        out = [set() for _ in boxes]
        if not boxes:
            return out
        corners = np.array([b for *_, b in boxes], float)
        shapes, orders, colors = shapely.box(*corners.T), [b[0] for b in boxes], [b[1] for b in boxes]
        q, side = self.border.query(shapes, predicate='intersects')
        for p, paint in (self.filled(shapely.points((corners[:, :2] + corners[:, 2:]) / 2)), self.pairs(q, self.border_of[side]), self.stroked(shapes)):
            for i, k in zip(p, paint):
                if self.order[k] > orders[i] and self.palette[self.code[k]] != colors[i]:
                    out[i].add(self.palette[self.code[k]])
        for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate='intersects')):
            if orders[j] > orders[i] and colors[j] != colors[i]:
                out[i].add(colors[j])
        return out


def seen(fills, strokes, fill_edges, all_edges):
    """Colour of every closed region, and which colour is on top wherever two of them meet.
    Every place comes from edges in a fixed order: the same edges always give the same places."""
    paper, told = Paper(fills, strokes), []
    shown = lambda points, color: [(round(x, 2) + 0., round(y, 2) + 0., c) for (x, y), c in zip(points.tolist(), color)]
    if fill_edges:
        faces = shapely.get_parts(shapely.polygonize(shapely.get_parts(shapely.union_all(shapely.linestrings(fill_edges)))))
        if len(faces):
            points = shapely.get_coordinates(shapely.point_on_surface(faces))
            told.append(shown(points, paper.top(points, strokes=False)[0]))
    if len(paper.palette) > 1:
        ends = shapely.get_parts(shapely.union_all(shapely.linestrings(all_edges)))
        ends = ends[paper.mixed(ends, max([.1, *(w for _, _, w, _ in strokes)]))]
        a, b = (shapely.get_coordinates(shapely.get_point(ends, i)) for i in (0, -1))
        size = np.hypot(*(b - a).T)
        a, b, size = a[size > 0], b[size > 0], size[size > 0]
        along = (b - a) / size[:, None]
        side, middle = along[:, ::-1] * (-1, 1), (a + b) / 2
        # The line itself and where it crosses others; then its sides and around its ends, for what covers only a part of its width.
        points = [a, b, middle]
        for reach in sorted({w * .45 for _, _, w, _ in strokes}):
            points += [middle + side * reach, middle - side * reach, *(end + (along * x + side * y) * reach for end in (a, b) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (.7, -.7), (-.7, .7), (-.7, -.7)))]
        points = np.unique(np.concatenate(points), axis=0)
        color, other = paper.top(points)
        told.append(sorted(set(shown(points[other], color[other]))))
    return paper, told


def fingerprint(svg):
    svg = svg.decode() if isinstance(svg, bytes) else svg
    as_written = lambda: hashlib.sha256(svg.encode()).hexdigest()
    found = TAG.findall(svg)
    if len(found) != len(re.findall(r'<(?![?!])', svg)):  # something that is not read here
        return as_written()
    marks, glyphs, inside, letters = [], {}, False, []
    drawn, fills, strokes = defaultdict(list), [], []
    solid = defaultdict(list)
    for order, (close, tag, rest, _) in enumerate(found):
        if tag not in KNOWN:
            return as_written()
        if tag == 'defs':  # the shapes of the letters
            inside = not close
        if close or tag == 'defs':
            continue
        has = dict(ATTRIBUTE.findall(rest))
        if tag == 'svg':
            marks.append((tag, sorted(has.items())))
            continue
        m = matrix(has.get('transform'))
        if set(has) - KNOWN[tag] or m is None or tag == 'path' and 'd' not in has:
            return as_written()
        if inside:
            if tag != 'path' or 'id' not in has:
                return as_written()
            glyphs['#' + has['id']] = has['d']
            continue
        if tag == 'use':
            d = glyphs.get(has.pop('xlink:href', None))
            if d is None:
                return as_written()
            letters.append((order, has.get('fill', '#000000'), box_of(d, m), (tag, *sorted(has.items()), d)))
            continue
        d, scale = has.pop('d'), math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
        paint, line = has.get('fill', '#000000'), has.get('stroke', 'none')
        polylines = lines_of(d)
        if polylines is None:
            letters += [(order, c, box_of(d, m), (tag, *sorted(has.items()), d)) for c in (paint, line) if c != 'none']
            continue
        style = tuple(sorted(has.items()))
        drawn[style] += polylines
        if paint != 'none':
            rings = [moved([*p, p[0]], m) for p in polylines if len(p) > 2]
            if rings:
                fills.append((order, paint, has.get('fill-rule') == 'evenodd', rings))
                solid[style] += [[*p, p[0]] for p in polylines if len(p) > 2]
        if line != 'none':
            pieces = [np.stack([r[:-1], r[1:]], 1) for r in (moved(p if len(p) > 1 else p * 2, m) for p in polylines)]
            if pieces:
                strokes.append((order, line, float(has.get('stroke-width', 1)) * scale, np.concatenate(pieces)))
    if any(box is None for _, _, box, _ in letters):
        return as_written()
    # Each style apart, so that a line which goes on in another colour keeps the point where it changes.
    place = lambda groups: [tuple(map(tuple, moved(e, matrix(dict(style).get('transform'))).round(3).tolist())) for style, rows in sorted(groups.items()) for e in ends_of(edges(rows))]
    paper, told = seen(fills, strokes, place(solid), place(drawn)) if drawn else (Paper([], []), [])
    boxed = [x for x in letters if x[2]]
    covered = paper.over([x[:3] for x in boxed])
    written = {repr((x[3], sorted(c))) for x, c in zip(boxed, covered)} | {repr(x[3]) for x in letters if not x[2]}
    told = [marks, sorted(written), [(k, sorted(edges(v), key=repr)) for k, v in sorted(drawn.items())], told]
    return hashlib.sha256(repr(told).encode()).hexdigest()
