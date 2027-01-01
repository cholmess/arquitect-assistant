"""Orthogonal networks over a plan: they follow walls, cross few rooms and share their trunk.

The grid is made of the lines that matter (wall faces, fixtures, source), so runs
come out straight and aligned with the building instead of stepping on a raster.
"""
import heapq
import math

import numpy as np
import shapely

OFF = .08  # distance from a wall face to a run beside it
MAX_LINES = 180
TURN = .35  # metres of detour that one elbow is worth


def lines(required, optional, minimum):
    """Sorted coordinates: every required one, and the optional ones that are not too close to another."""
    out = sorted({round(v, 4) for v in required})
    for v in sorted({round(v, 4) for v in optional}):
        if all(abs(v - o) >= minimum for o in out):
            out.append(v)
    return sorted(out)


class Grid:
    """cost(x, y) -> price of a metre at each point; np arrays in, array out."""
    def __init__(self, points, guides, cost):
        xs, ys, gap = [p[0] for p in points], [p[1] for p in points], .04
        self.x, self.y = lines(xs, guides[0], gap), lines(ys, guides[1], gap)
        while max(len(self.x), len(self.y)) > MAX_LINES and gap < 2:
            gap *= 1.6
            self.x, self.y = lines(xs, guides[0], gap), lines(ys, guides[1], gap)
        x, y = np.array(self.x), np.array(self.y)
        self.nx, self.ny = len(x), len(y)
        t = np.array([.05, .275, .5, .725, .95])

        def price(a, b, other, flip):
            size = b - a
            if not len(size):
                return np.zeros((0, len(other)))
            s = (a[:, None] + size[:, None] * t)[:, None, :] * np.ones((1, len(other), 1))
            o = other[None, :, None] * np.ones_like(s)
            p, q = (o, s) if flip else (s, o)
            return cost(p.ravel(), q.ravel()).reshape(s.shape).mean(axis=2) * size[:, None]
        self.right = price(x[:-1], x[1:], y, False).tolist()
        self.up = price(y[:-1], y[1:], x, True).tolist()

    def node(self, p):
        return min(range(self.nx), key=lambda i: abs(self.x[i] - p[0])) * self.ny + min(range(self.ny), key=lambda j: abs(self.y[j] - p[1]))

    def point(self, n):
        return self.x[n // self.ny], self.y[n % self.ny]

    def steps(self, n):
        i, j = divmod(n, self.ny)
        if i + 1 < self.nx:
            yield n + self.ny, 0, self.right[i][j]
        if i:
            yield n - self.ny, 1, self.right[i - 1][j]
        if j + 1 < self.ny:
            yield n + 1, 2, self.up[j][i]
        if j:
            yield n - 1, 3, self.up[j - 1][i]

    def reach(self, sources, targets):
        """Cheapest path from any source to the first target found."""
        best = {(n, None): 0. for n in sources}
        heap, back = [(0., n, -1) for n in sources], {}
        done = set()
        while heap:
            d, n, way = heapq.heappop(heap)
            if (n, way) in done:
                continue
            done.add((n, way))
            if n in targets:
                path, state = [n], (n, way)
                while state in back:
                    state = back[state]
                    path.append(state[0])
                return path[::-1]
            for m, go, price in self.steps(n):
                if way >= 0 and go // 2 == way // 2 and go != way:
                    continue
                total = d + price + (TURN if way >= 0 and go != way else 0)
                if total < best.get((m, go), math.inf):
                    best[(m, go)] = total
                    back[(m, go)] = (n, way)
                    heapq.heappush(heap, (total, m, go))
        return None


def network(grid, roots, terminals):
    """[{'a': far end, 'b': end towards the root, 'ids', 'far', 'near'}] and the ids nobody could reach.

    terminals: {id: point}. far and near are distances along the run to its root.
    """
    parent = {grid.node(p): None for p in roots}
    holds, missing = {}, []
    for key, p in terminals.items():
        holds.setdefault(grid.node(p), []).append(key)
    left = set(holds) - set(parent)
    while left:
        path = grid.reach(list(parent), left)
        if path is None:
            missing += [k for n in left for k in holds[n]]
            break
        start = max(i for i, n in enumerate(path) if n in parent)
        for a, b in zip(path[start:], path[start + 1:]):
            parent[b] = a
        left -= set(path)
    children = {}
    for n, p in parent.items():
        if p is not None:
            children.setdefault(p, []).append(n)
    ids, away, order = {}, {}, [n for n, p in parent.items() if p is None]
    for n in order:  # grows while it is read: parents before children
        away[n] = 0. if parent[n] is None else away[parent[n]] + math.dist(grid.point(n), grid.point(parent[n]))
        order += children.get(n, [])
    for n in reversed(order):
        ids[n] = frozenset(holds.get(n, [])) | frozenset().union(*(ids[c] for c in children.get(n, [])))
    out = []
    for n in order:
        if parent[n] is None:
            continue
        p = parent[n]
        kids = children.get(n, [])
        straight = len(kids) == 1 and n not in holds and same_way(grid.point(kids[0]), grid.point(n), grid.point(p))
        if straight or not ids[n]:
            continue
        q = p
        while parent[q] is not None and len(children[q]) == 1 and q not in holds and same_way(grid.point(n), grid.point(q), grid.point(parent[q])):
            q = parent[q]
        out.append({'a': grid.point(n), 'b': grid.point(q), 'ids': ids[n], 'far': away[n], 'near': away[q]})
    return out, missing


def same_way(a, b, c):
    return abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) < 1e-9


def eased(runs, cut=.3):
    """Drains turn at 45 degrees: each square corner or junction is cut before the next run."""
    out = []
    for r in runs:
        size = math.dist(r['a'], r['b'])
        u = ((r['b'][0] - r['a'][0]) / size, (r['b'][1] - r['a'][1]) / size)
        after = next((n for n in runs if n is not r and math.dist(n['a'], r['b']) < 1e-6), None)
        if after is not None:
            other = math.dist(after['a'], after['b'])
            v = ((after['b'][0] - after['a'][0]) / other, (after['b'][1] - after['a'][1]) / other)
            if abs(u[0] * v[0] + u[1] * v[1]) < .5:
                c = min(cut, .45 * size, .45 * other)
                p, q = (r['b'][0] - u[0] * c, r['b'][1] - u[1] * c), (after['a'][0] + v[0] * c, after['a'][1] + v[1] * c)
                out += [{**r, 'b': p, 'near': r['near'] + c}, {**r, 'a': p, 'b': q, 'far': r['near'] + c, 'near': r['near'] - c, 'elbow': True}]
                continue
        out.append(r)
    return out

