"""Pure geometric cuts and slab-clipped projected outlines of input meshes."""
import math

EPS=1e-6

def segment(a,b):
    a=tuple(round(float(x),5) for x in a[:2]);b=tuple(round(float(x),5) for x in b[:2])
    if a==b:return None
    return tuple(sorted((a,b)))

def _at(a,b,z):
    t=(z-a[2])/(b[2]-a[2])
    return (a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),z)

def cut_triangles(vertices,faces,z):
    out=set();coplanar=0
    for face in faces:
        points=[vertices[i] for i in face]
        ds=[p[2]-z for p in points]
        if all(abs(d)<=EPS for d in ds):
            coplanar+=1;continue
        if min(ds)>EPS or max(ds)<-EPS:continue
        hits=[]
        for i,a in enumerate(points):
            b=points[(i+1)%3];da=ds[i];db=ds[(i+1)%3]
            if abs(da)<=EPS:hits.append(a[:2])
            if (da>EPS and db<-EPS) or (da<-EPS and db>EPS):hits.append(_at(a,b,z)[:2])
        uniq=list(dict.fromkeys(tuple(round(float(v),5) for v in p) for p in hits))
        if len(uniq)==2:
            s=segment(*uniq)
            if s:out.add(s)
    return sorted(out),coplanar

def clip_polygon(points,z,keep_above):
    if not points:return []
    out=[]
    def inside(p):return p[2]>=z-EPS if keep_above else p[2]<=z+EPS
    for i,b in enumerate(points):
        a=points[i-1];ina,inb=inside(a),inside(b)
        if ina!=inb and abs(a[2]-b[2])>EPS:out.append(_at(a,b,z))
        if inb:out.append(b)
    return out

def band_outline(vertices,faces,bottom,top):
    """Projected silhouette per object, not visibility, centerlines or clash."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    polys=[];lines=set()
    for face in faces:
        points=[vertices[i] for i in face]
        if min(p[2] for p in points)>top+EPS or max(p[2] for p in points)<bottom-EPS:continue
        clipped=clip_polygon(clip_polygon(points,bottom,True),top,False)
        if len(clipped)<2:continue
        xy=[p[:2] for p in clipped]
        poly=Polygon(xy) if len(xy)>=3 else None
        if poly is not None and poly.is_valid and poly.area>EPS*EPS:
            polys.append(poly)
        else:
            for i,a in enumerate(xy):
                s=segment(a,xy[(i+1)%len(xy)])
                if s:lines.add(s)
    if polys:
        union=unary_union(polys)
        def rings(g):
            if g.geom_type=='Polygon':
                yield g.exterior.coords
                for p in g.interiors:yield p.coords
            elif hasattr(g,'geoms'):
                for item in g.geoms:yield from rings(item)
        # Vertical triangles are often interior projected edges: omit them if
        # a projected area exists, explicitly not wire/piping centerlines.
        lines=set()
        for ring in rings(union):
            for a,b in zip(ring,ring[1:]):
                s=segment(a,b)
                if s:lines.add(s)
    return sorted(lines)

def validate_vertices(vertices):
    return all(len(p)==3 and all(math.isfinite(float(v)) and abs(v)<=1e7 for v in p) for p in vertices)

def room_polygon(segments):
    """Unique closed cut polygon; no guessed area or location."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize,unary_union
    if not segments or len(segments)>1000:return None
    polygons=list(polygonize(unary_union([LineString(s) for s in segments])))
    if len(polygons)!=1 or not polygons[0].is_valid or polygons[0].interiors:return None
    p=polygons[0]
    if p.area<.01:return None
    return [[round(float(x),5),round(float(y),5)] for x,y in p.exterior.coords]
