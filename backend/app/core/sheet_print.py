"""Fingerprint of what a sheet shows, whatever the order in which it was drawn.

The same outline can start at another corner, run the other way, be cut in two
pieces or come before its neighbour, and the file differs although the paper is
identical. Here every path becomes the set of its edges, with style and colour,
and every letter stays with its place. Anything unknown is kept as it was written,
so a doubt is told as a change and never hidden.
"""
import hashlib
import re
from collections import defaultdict

# Stored with the sheets of a version; fingerprints of another kind are drawn again.
KIND = 2
TAG = re.compile(r'<(/?)([\w:]+)((?:\s+[\w:-]+="[^"]*")*)\s*(/?)>')
ATTRIBUTE = re.compile(r'([\w:-]+)="([^"]*)"')
STEP = re.compile(r'([A-Za-z])|(-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?)')
STRAIGHT = re.compile(r'[MLHVZ\d\s.,e-]*')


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
    kept = points[:1]
    for i in range(1, len(points) - 1):
        if not straight(kept[-1], points[i], points[i + 1]):
            kept.append(points[i])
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


def fingerprint(svg):
    marks, inside = defaultdict(set), False
    drawn = defaultdict(list)
    for close, tag, rest, _ in TAG.findall(svg.decode() if isinstance(svg, bytes) else svg):
        if tag == 'defs':  # the shapes of the letters; each letter is named where it is used
            inside = not close
        if inside or close or tag == 'defs':
            continue
        found = dict(ATTRIBUTE.findall(rest))
        d = found.pop('d', None)
        polylines = lines_of(d) if d is not None else None
        if polylines is None:
            if d is not None:
                found['d'] = d
            if 'data-text' in found:
                found.pop('xlink:href', None)
            marks[tag].add(tuple(sorted(found.items())))
        else:
            drawn[tuple(sorted(found.items()))] += polylines
    told = [(k, sorted(v)) for k, v in sorted(marks.items())] + [(k, sorted(edges(v), key=repr)) for k, v in sorted(drawn.items())]
    return hashlib.sha256(repr(told).encode()).hexdigest()
