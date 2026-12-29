"""Deterministic room labels from explicit IFC metadata inside closed cut polygons."""
from collections import Counter
import math
import fitz
from shapely.geometry import Polygon,box

FONT_PT=7.5
PT_PER_MM=72/25.4

def place_room_labels(rooms,scale):
    """Fit text rectangles entirely inside a unique space; do not guess metadata."""
    placed=[];omitted=[];occupied=[]
    ids=Counter(r.get('name') for r in rooms);guids=Counter(r.get('guid') for r in rooms)
    factor=1000*PT_PER_MM/scale
    candidates=[]
    for r in rooms:
        base={k:r.get(k) for k in ('guid','step_id','name','label','source_sha256')}
        name,label=r.get('name'),r.get('label')
        if (not all(isinstance(v,str) and v.strip()==v and 0<len(v)<=80 and all(c.isprintable() for c in v) for v in (name,label))
                or not r.get('guid') or ids[name]!=1 or guids[r['guid']]!=1):
            omitted.append({**base,'reason':'missing_or_ambiguous_label_metadata'});continue
        try:
            name.encode('cp1252');label.encode('cp1252')
            p=Polygon(r['polygon'])
            if not p.is_valid or p.area<=0 or not math.isfinite(p.area):raise ValueError
        except (UnicodeError,ValueError,TypeError):
            omitted.append({**base,'reason':'unsupported_label_or_polygon'});continue
        width=(max(fitz.get_text_length(name,fontname='helv',fontsize=FONT_PT),fitz.get_text_length(label,fontname='helv',fontsize=FONT_PT))+4)/factor
        height=(FONT_PT*2.7+4)/factor
        candidates.append((p.area,base,p,width,height))
    # Smaller rooms first; deterministic tie breaker.
    for area,base,p,w,h in sorted(candidates,key=lambda x:(x[0],x[1]['name'],x[1]['guid'])):
        anchor=p.representative_point();center=p.centroid
        xmin,ymin,xmax,ymax=p.bounds
        points=[(anchor.x,anchor.y),(center.x,center.y)]
        points.extend((xmin+(xmax-xmin)*i/6,ymin+(ymax-ymin)*j/6) for i in range(1,6) for j in range(1,6))
        points=sorted(set(points),key=lambda q:((q[0]-anchor.x)**2+(q[1]-anchor.y)**2,q))
        ok=None
        for x,y in points:
            b=box(x-w/2,y-h/2,x+w/2,y+h/2)
            if p.contains(b) and not any(b.intersects(other) for other in occupied):
                ok=(x,y,b);break
        if not ok:
            omitted.append({**base,'reason':'label_does_not_fit_without_overlap'});continue
        x,y,b=ok;occupied.append(b)
        placed.append({**base,'anchor_m':[x,y],'box_m':list(b.bounds),'section_polygon_area_m2':round(area,3),
                       'font_pt':FONT_PT,'text_height_m':FONT_PT/factor})
    return placed,omitted
