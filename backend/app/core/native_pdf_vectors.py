"""Versioned model-line vector proof for direct native office IFC PDFs only.

Titleblock, text, geometry selection and legacy archive content identity remain
unchanged. Exact endpoint multiplicity is checked at declared paper tolerance;
no pixel, CAD plot or engineering equivalence claim.
"""
from collections import Counter, defaultdict
from itertools import product
import math

V2 = 'native-ifc-pdf-vector-emission/v2'
LEGACY = 'native-ifc-pdf-vector-emission/legacy-shape-v1'
TOL = .002  # PDF points; independent ordinary holdout oracle uses .02 pt
DECIMALS = 8
MAX_LINES = 250_000
MAX_MATCH_COMPARISONS = 2_000_000
# Explicit bound even when most neighbor buckets are empty; a complete
# 100k-line ordinary IFC worker sheet can probe both 81-cell orientations.
MAX_MATCH_PROBES = 20_000_000
MAX_DRAWING_PATHS = MAX_LINES + 1500  # bounded native stationery
NEIGHBORS = tuple(sorted(product((-1,0,1),repeat=4),key=lambda q:sum(abs(v) for v in q)))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def legacy_marker():
    return {'schema':LEGACY,'endpoint_multiset_rechecked':False}


def marker(n):
    return {'schema':V2,'line_occurrences':n,'endpoint_tolerance_pt':TOL,
            'endpoint_multiset_rechecked':True,'pixel_visibility_verified':False}


def valid_marker(value,n):
    return (type(n) is int and 0<n<=MAX_LINES and isinstance(value,dict) and set(value)==set(marker(n))
            and type(value.get('line_occurrences')) is int and value['line_occurrences']==n
            and type(value.get('endpoint_tolerance_pt')) is float and value['endpoint_tolerance_pt']==TOL
            and value.get('schema')==V2 and value.get('endpoint_multiset_rechecked') is True
            and value.get('pixel_visibility_verified') is False)


def append_explicit_lines(doc,page,elements,point,colors):
    """Separate move/line commands; never implicitly close paths or round to
    PyMuPDF Shape's six significant digits. Existing frame/text is untouched."""
    count=sum(len(e['segments']) for e in elements)
    require(0<count<=MAX_LINES,'Límite de trazos PDF nativos excedido.')
    parts=[];height=page.rect.height
    for disc in sorted({e['discipline'] for e in elements}):
        c=colors[disc];width=.7 if disc=='arquitectura' else .85
        parts.append(f'q {c[0]:.8f} {c[1]:.8f} {c[2]:.8f} RG {width:.2f} w\n')
        for e in elements:
            if e['discipline']!=disc:continue
            for a,b in e['segments']:
                ax,ay=point(a);bx,by=point(b)
                require(all(math.isfinite(v) for v in (ax,ay,bx,by)),'Coordenada PDF no finita.')
                parts.append(f'{ax:.8f} {height-ay:.8f} m {bx:.8f} {height-by:.8f} l\n')
        parts.append('S Q\n')
    xref=doc.get_new_xref();doc.update_object(xref,'<<>>');doc.update_stream(xref,''.join(parts).encode('ascii'))
    doc.xref_set_key(page.xref,'Contents','['+' '.join(f'{x} 0 R' for x in [*page.get_contents(),xref])+']')


def _pair(a,b):
    a,b=tuple(a),tuple(b)
    require(len(a)==len(b)==2 and all(type(v) in (int,float) and math.isfinite(v) for v in (*a,*b)),
            'Extremo PDF nativo no finito o no bidimensional.')
    require(a!=b,'Trazo PDF nativo de longitud cero no reproduce una línea.')
    return tuple(sorted((a,b)))


def _flat(item):return (*item[0],*item[1])


def _bin(item):return tuple(math.floor(v/TOL) for v in _flat(item))


def match_lines(expected,actual):
    """Bounded two-orientation matching; preserve exact multiplicities.
    Greedy ambiguity can cause refusal (never acceptance beyond tolerance)."""
    require(len(expected)==len(actual) and len(expected)<=MAX_LINES,'PDF nativo no conserva el número de trazos DXF.')
    bins=defaultdict(Counter)
    for a,b in actual:
        p=_pair(a,b);bins[_bin(p)][p]+=1
    comparisons=probes=0
    def consume(k,q):
        group=bins[k];group[q]-=1
        if not group[q]:del group[q]
        if not group:del bins[k]
    for a,b in expected:
        p=_pair(a,b);k=_bin(p)
        # Exact multiplicity is a constant-time lookup, not a scan of every
        # distinct near-coincident segment sharing this quantized cell.
        if bins.get(k,{}).get(p,0):
            consume(k,p);continue
        best=None
        # Canonical ordering can swap after tiny x rounding for near-vertical
        # segments. A reversed match is impossible if the x gap exceeds 2*TOL.
        orientations=(p,(p[1],p[0])) if p[1][0]-p[0][0]<=2*TOL else (p,)
        for perm in orientations:
            k=_bin(perm);flat=_flat(perm)
            for delta in NEIGHBORS:
                probes+=1
                require(probes<=MAX_MATCH_PROBES,'Límite de búsqueda de extremos PDF nativos excedido.')
                candidate_bin=tuple(v+d for v,d in zip(k,delta))
                group=bins.get(candidate_bin)
                if not group:continue
                for q in group:
                    comparisons+=1
                    require(comparisons<=MAX_MATCH_COMPARISONS,'Límite de comparación de extremos PDF nativos excedido.')
                    distance=max(abs(a-b) for a,b in zip(flat,_flat(q)))
                    if distance<=TOL and (best is None or distance<best[0]):best=(distance,candidate_bin,q)
                if best and best[0]==0:break
            if best and best[0]==0:break
        require(best is not None,'PDF nativo no conserva todos los extremos DXF dentro de tolerancia.')
        _,k,q=best;consume(k,q)
    require(not bins,'PDF nativo contiene trazos no reproducidos.')


def verify(pdf,dxf_doc,component,paper_mm,*,expected_palette_only=False):
    """Read actual generated/reuploaded PDF and DXF modelspace; never certify
    vector paths solely from expected in-memory geometry or manifest counts."""
    import fitz
    from app.core.plan_compiler import PT,PDF_COLORS
    pw,ph=paper_mm;rect=component['viewport_rect_mm'];cx,cy=component['view_center_m'];scale=component['scale']
    factor=1000*PT/scale
    viewport=(rect[0]*PT,(ph-rect[3])*PT,rect[2]*PT,(ph-rect[1])*PT)
    vx=(viewport[0]+viewport[2])/2;vy=(viewport[1]+viewport[3])/2
    def point(v):return (vx+(v[0]-cx)*factor,vy-(v[1]-cy)*factor)
    from app.core.native_model_evidence import _appearance
    require(dxf_doc.units==6,'Modelo DXF nativo debe estar en metros.')
    expected=defaultdict(list);total=0
    for line in dxf_doc.modelspace().query('LINE'):
        total+=1;require(total<=MAX_LINES,'Trazos de modelo DXF fuera de límite.')
        ds=[d for d in PDF_COLORS if line.dxf.layer.startswith(d+'_')]
        require(len(ds)==1,'Capa de trazo DXF nativo no reconocida.')
        _appearance(dxf_doc,line,'LINE')
        require(line.dxf.start.z==line.dxf.end.z==0,'Trazo DXF nativo no plano.')
        expected[ds[0]].append(_pair(point(line.dxf.start),point(line.dxf.end)))
    require(total>0,'Trazos de modelo DXF fuera de límite.')
    # Distinct typed source-view drafts may restrict RGB matching to their
    # exact, independently verified emitted DXF palette. Historic callers
    # retain their previous all-palette matching contract. Two expected
    # colors whose validation bands overlap are still ambiguous and refused.
    palette=PDF_COLORS if not expected_palette_only else {d:PDF_COLORS[d] for d in expected}
    if expected_palette_only:
        colors=list(palette.values())
        require(all(any(abs(a-b)>=.002 for a,b in zip(c,other)) for i,c in enumerate(colors) for other in colors[i+1:]),
                'Paleta PDF nativa esperada ambigua para una lámina.')
    actual=defaultdict(list);actual_count=0
    with fitz.open(stream=pdf,filetype='pdf') as f:
        require(len(f)==1 and not f[0].rotation and abs(f[0].rect.width-pw*PT)<.05 and abs(f[0].rect.height-ph*PT)<.05,'Formato PDF nativo no coincide.')
        # MuPDF materializes this list. Uploaded prior PDFs are read inside
        # the existing CAD CPU/AS/wall-limited worker; generated ones are
        # from the already bounded compiler. Bound post-parse traversal too.
        drawings=f[0].get_drawings()
        require(len(drawings)<=MAX_DRAWING_PATHS,'Cantidad de trayectos PDF nativos fuera de límite.')
        for path in drawings:
            r=path['rect'];x1,y1,x2,y2=viewport
            if r.x1<x1-TOL or r.x0>x2+TOL or r.y1<y1-TOL or r.y0>y2+TOL:continue
            require(r.x0>=x1-TOL and r.x1<=x2+TOL and r.y0>=y1-TOL and r.y1<=y2+TOL,'Trazo PDF nativo cruza viewport.')
            color=path.get('color')
            ds=[d for d,c in palette.items() if color is not None and len(color)==3 and all(abs(a-b)<.001 for a,b in zip(color,c))]
            require(len(ds)==1 and ds[0] in expected and path.get('type')=='s' and path.get('fill') is None,'Trazo ajeno al modelo PDF en viewport nativo.')
            width=.7 if ds[0]=='arquitectura' else .85
            require(path.get('stroke_opacity')==1 and abs(path.get('width',0)-width)<.005 and path.get('dashes')=='[] 0'
                    and tuple(path.get('lineCap',()))==(0,0,0) and path.get('lineJoin')==0
                    and path.get('layer')=='','Apariencia de trazo PDF nativo no reproducida.')
            items=path['items']
            require(items and len(items)<=total-actual_count,'Límite o trayecto PDF nativo vacío.')
            require(not path.get('closePath') or all(i[0]=='re' for i in items),'Cierre de trayecto PDF nativo inesperado.')
            for item in items:
                actual_count+=4 if item[0]=='re' else 1
                require(actual_count<=total,'Límite de trazos PDF nativos excedido.')
                if item[0]=='l':actual[ds[0]].append(_pair(item[1],item[2]))
                elif item[0]=='re':
                    r=item[1];ps=[r.tl,r.tr,r.br,r.bl]
                    actual[ds[0]].extend(_pair(a,b) for a,b in zip(ps,ps[1:]+ps[:1]))
                else:raise ValueError('Comando vectorial PDF nativo no admitido.')
    require(set(actual)==set(expected),'Capas PDF nativas no reproducidas.')
    for disc,lines in expected.items():match_lines(lines,actual[disc])
    return marker(total)
