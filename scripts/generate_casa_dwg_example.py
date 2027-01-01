"""Write the fictional two-storey house as an ordinary 2D drawing, in DWG and DXF.

    python scripts/generate_casa_dwg_example.py           # rewrite the DWG
    python scripts/generate_casa_dwg_example.py --check   # verify the committed file

Two plans side by side in centimetres, as an office without BIM draws them:
double wall lines interrupted at each opening, door and window blocks, treads,
room names, dimensions and furniture. Original synthetic drawing, not a real site.
"""
import argparse
import io
import math
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend/public/examples/casa-en-dwg/casa-en-dwg.dwg'
W, D, OUTER, INNER = 9.6, 7.2, .2, .1
LAYERS = {'A-MUROS': 7, 'A-PUERTAS': 3, 'A-VENTANAS': 4, 'A-ESCALERA': 6, 'A-MOBILIARIO': 8, 'A-TEXTOS': 2, 'A-COTAS': 1, 'A-EJES': 9}


def plan(floor):
    """Walls as (axis start, axis end, thickness, openings); metres."""
    h, i = OUTER / 2, INNER / 2
    ground = floor == 0
    door = lambda at, width, hinge, side: ('door', at, width, hinge, side)
    window = lambda at, width: ('window', at, width)
    walls = [
        ((0, h), (W, h), OUTER, [window(2.2, 2.4), door(5.6, .95, 'a', 1), window(8.2, 1.4)] if ground else [window(1.7, 1.8), window(8.2, 1.4)]),
        ((0, D - h), (W, D - h), OUTER, [window(2.2, 1.8), window(8.4, .8)]),
        ((h, OUTER), (h, D - OUTER), OUTER, [window(3.4, 1.6)] if ground else []),
        ((W - h, OUTER), (W - h, D - OUTER), OUTER, [window(1.6, 1.2)]),
        ((6.8, OUTER), (6.8, D - OUTER), INNER, [door(2.0, .8, 'a', -1), door(5.2, .7, 'b', -1)]),
        ((6.8 + i, 3.6), (W - OUTER, 3.6), INNER, []),
    ]
    if not ground:
        walls += [((OUTER, 3.6), (4.6 - i, 3.6), INNER, []), ((4.6, OUTER), (4.6, D - OUTER), INNER, [door(2.4, .8, 'b', 1), door(4.6, .8, 'a', 1)])]
    names = [((3.0, 3.6), 'ESTAR COMEDOR'), ((8.1, 1.8), 'COCINA'), ((8.1, 5.3), 'BAÑO')] if ground else \
        [((2.3, 1.8), 'DORMITORIO 1'), ((2.3, 5.4), 'DORMITORIO 2'), ((8.1, 1.8), 'ESTUDIO'), ((8.1, 5.3), 'BAÑO'), ((5.7, 1.2), 'PASILLO')]
    furniture = [(1.0, 4.9, 1.8, 6.8), (2.4, 5.3, 3.1, 6.4), (1.8, 1.4, 3.8, 2.3), (8.8, .2, 9.4, 3.0)] if ground else [(.3, .9, 2.3, 2.5), (.3, 4.4, 2.3, 6.0), (8.8, .6, 9.4, 2.6)]
    return walls, names, furniture


def primitives(unit):
    """(kind, layer, data) for both floors, in drawing units."""
    k = 1 / unit
    out = []
    for floor in (0, 1):
        dx, dy = 40 + floor * 15, 25  # nobody draws at the origin
        P = lambda x, y: ((x + dx) * k, (y + dy) * k)
        line = lambda layer, p, q: out.append(('line', layer, (P(*p), P(*q))))
        walls, names, furniture = plan(floor)
        faces = {}
        for n, (a, b, t, openings) in enumerate(walls):
            size = math.dist(a, b)
            u = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
            v = (-u[1], u[0])
            at = lambda s, o: (a[0] + u[0] * s + v[0] * o, a[1] + u[1] * s + v[1] * o)
            holes = sorted((o[1] - (a[0] * u[0] + a[1] * u[1]) - o[2] / 2, o[1] - (a[0] * u[0] + a[1] * u[1]) + o[2] / 2, o) for o in openings)
            faces[n] = (at, size, t, holes)
            # Perimeter faces stop where a partition meets them.
            for side in (-1, 1):
                cuts = [(lo, hi) for lo, hi, _ in holes]
                for m, (c, d, other, _) in enumerate(walls):
                    for end in (c, d):
                        rel = (end[0] - a[0], end[1] - a[1])
                        along, off = rel[0] * u[0] + rel[1] * u[1], rel[0] * v[0] + rel[1] * v[1]
                        crossing = abs((d[0] - c[0]) * u[0] + (d[1] - c[1]) * u[1]) < 1e-6
                        if m != n and crossing and abs(off - side * t / 2) < .011 and other / 2 < along < size - other / 2:
                            cuts.append((along - other / 2, along + other / 2))
                s = 0.
                corner = OUTER if n < 2 and side == (1 if n == 0 else -1) else 0.
                s = corner
                for lo, hi in sorted(cuts) + [(size - corner, None)]:
                    if lo - s > 1e-6:
                        line('A-MUROS', at(s, side * t / 2), at(lo, side * t / 2))
                    s = hi
            if n < 2:
                for s in (0, size):
                    line('A-MUROS', at(s, -t / 2), at(s, t / 2))
            for lo, hi, opening in holes:
                for s in (lo, hi):
                    line('A-MUROS', at(s, -t / 2), at(s, t / 2))
                angle = math.degrees(math.atan2(u[1], u[0]))
                if opening[0] == 'window':
                    out.append(('block', 'A-VENTANAS', ('VENTANA', P(*at(lo, 0)), ((hi - lo), t, 1), angle)))
                else:
                    hinge, side = opening[3:]
                    mirror = 1 if hinge == 'a' else -1
                    out.append(('block', 'A-PUERTAS', ('PUERTA', P(*at(lo if hinge == 'a' else hi, 0)), (mirror * (hi - lo), side * (hi - lo), 1), angle)))
        for i in range(15):  # 15 risers, one straight flight
            y = 3.0 + i * .27
            line('A-ESCALERA', (5.75, y), (6.75, y))
        out.append(('text', 'A-TEXTOS', ('SUBE' if floor == 0 else 'BAJA', P(6.25, 2.6 if floor == 0 else 6.9), .12 * k)))
        for at, name in names:
            out.append(('text', 'A-TEXTOS', (name, P(*at), .18 * k)))
        out.append(('text', 'A-TEXTOS', ('PLANTA PRIMER PISO' if floor == 0 else 'PLANTA SEGUNDO PISO', P(W / 2, -2.4), .3 * k)))
        for x0, y0, x1, y1 in furniture:
            out.append(('box', 'A-MOBILIARIO', [P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1)]))
        for x in (OUTER / 2, 6.8, W - OUTER / 2):
            line('A-EJES', (x, -.9), (x, D + .9))
        out.append(('dimension', 'A-COTAS', (P(0, -1.3), P(0, 0), P(W, 0), 0)))
        out.append(('dimension', 'A-COTAS', (P(-1.3, 0), P(0, 0), P(0, D), 90)))
    return out


WINDOW = [((0, -.5), (1, -.5)), ((0, .5), (1, .5)), ((0, -.1), (1, -.1)), ((0, .1), (1, .1))]
DOOR = [((0, 0), (0, 1)), ((0, 1), (.045, 1)), ((.045, 1), (.045, 0))]


def write(doc, unit):
    """The same drawing through ezdxf or ezdwg, which share these method names."""
    k = 1 / unit
    for name, lines in (('VENTANA', WINDOW), ('PUERTA', DOOR)):
        block = doc.blocks.new(name)
        for a, b in lines:
            block.add_line([v * k for v in a], [v * k for v in b])
        if name == 'PUERTA':
            block.add_arc((0, 0), k, 0, 90)
    return doc


def dxf(unit=.01, insunits=5, version='R2010'):
    import ezdxf
    doc = write(ezdxf.new(version), unit)
    doc.units = insunits
    for name, color in LAYERS.items():
        doc.layers.new(name, dxfattribs={'color': color})
    m = doc.modelspace()
    for kind, layer, data in primitives(unit):
        a = {'layer': layer}
        if kind == 'line':
            m.add_line(*data, dxfattribs=a)
        elif kind == 'box':
            m.add_lwpolyline(data, close=True, dxfattribs=a)
        elif kind == 'text':
            m.add_text(data[0], height=data[2], dxfattribs=a).set_placement(data[1], align=ezdxf.enums.TextEntityAlignment.CENTER)
        elif kind == 'block':
            m.add_blockref(data[0], data[1], dxfattribs={**a, 'xscale': data[2][0], 'yscale': data[2][1], 'rotation': data[3]})
        else:
            m.add_linear_dim(base=data[0], p1=data[1], p2=data[2], angle=data[3], override={'dimlfac': unit, 'dimtxt': .15 / unit}, dxfattribs=a).render()
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode()


def dwg(unit=.01, version='AC1015'):
    import ezdwg
    doc = write(ezdwg.new(version), unit)
    for name, color in LAYERS.items():
        doc.layers[name] = {'color_index': color}
    doc.header['insunits'] = 5
    m = doc.modelspace()
    for kind, layer, data in primitives(unit):
        if kind == 'line':
            m.add_line(*data, layer=layer)
        elif kind == 'box':
            m.add_lwpolyline(data, closed=True, layer=layer)
        elif kind == 'text':
            width = len(data[0]) * data[2] * .8
            m.add_text(data[0], (data[1][0] - width / 2, data[1][1]), height=data[2], layer=layer)
        elif kind == 'block':
            m.add_blockref(data[0], data[1], scale=data[2], rotation=data[3], layer=layer)
        else:
            m.add_linear_dim(base=data[0], p1=data[1], p2=data[2], angle=data[3], layer=layer)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'casa.dwg'
        doc.save(str(path))
        return path.read_bytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    data = dwg()
    if parser.parse_args().check:
        assert OUT.read_bytes() == data, 'casa-en-dwg.dwg differs from its generator'
        print('PASS: DWG example matches its generator')
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data)
    print(OUT, len(data))


if __name__ == '__main__':
    main()
