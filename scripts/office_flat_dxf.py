"""A flat as an office would draw it, in DXF: double walls, door leaves with their swing, windows and room names. Fictional."""
import io

import ezdxf
from shapely.geometry import LineString
from shapely.ops import unary_union

# Metres. The facade is at y = 0 and the entrance on the left side.
WALLS = [((0, 0), (8.4, 0), .2), ((8.4, 0), (8.4, 6.6), .2), ((8.4, 6.6), (0, 6.6), .2), ((0, 6.6), (0, 0), .2),
         ((3.9, 0), (3.9, 3.2), .1), ((6.2, 0), (6.2, 3.2), .1), ((3.9, 3.2), (8.4, 3.2), .1), ((5.3, 4.4), (8.4, 4.4), .1), ((5.3, 4.4), (5.3, 6.6), .1)]
DOORS = [((0, 5.2), (0, 6.1), 1), ((4.4, 3.2), (5.2, 3.2), -1), ((6.5, 3.2), (7.3, 3.2), -1), ((5.6, 4.4), (6.3, 4.4), 1)]
WINDOWS = [((.9, 0), (2.9, 0)), ((4.3, 0), (5.7, 0)), ((6.6, 0), (8., 0))]
NAMES = [('ESTAR COMEDOR', (1.9, 2.4)), ('DORMITORIO 1', (5., 1.6)), ('DORMITORIO 2', (7.3, 1.6)), ('BAÑO', (6.9, 5.6))]


def flat():
    doc = ezdxf.new('R2010')
    doc.units = ezdxf.units.M
    page = doc.modelspace()
    for name in ('MUROS', 'PUERTAS', 'VENTANAS', 'TEXTOS'):
        doc.layers.add(name)
    solid = unary_union([LineString((a, b)).buffer(t / 2, cap_style='square', join_style='mitre') for a, b, t in WALLS])
    solid = solid.difference(unary_union([LineString((a, b)).buffer(.2, cap_style='flat') for a, b, *_ in (*DOORS, *WINDOWS)]))
    for part in getattr(solid, 'geoms', [solid]):
        for ring in (part.exterior, *part.interiors):
            page.add_lwpolyline(list(ring.coords)[:-1], close=True, dxfattribs={'layer': 'MUROS'})
    for (ax, ay), (bx, by), side in DOORS:
        w, along = max(abs(bx - ax), abs(by - ay)), ax == bx
        tip = (ax + side * w, ay) if along else (ax, ay + side * w)
        page.add_line((ax, ay), tip, dxfattribs={'layer': 'PUERTAS'})
        start, end = (0, 90) if side > 0 else ((90, 180) if along else (270, 360))
        page.add_arc((ax, ay), w, start, end, dxfattribs={'layer': 'PUERTAS'})
    for (ax, ay), (bx, by) in WINDOWS:
        for off in (-.1, 0, .1):
            page.add_line((ax, ay + off), (bx, by + off), dxfattribs={'layer': 'VENTANAS'})
    for name, at in NAMES:
        page.add_text(name, height=.15, dxfattribs={'layer': 'TEXTOS'}).set_placement(at)
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode()
