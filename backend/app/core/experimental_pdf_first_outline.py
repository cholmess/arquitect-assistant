"""Narrow opt-in first-stroke rectangle proof; default v2 and standalone proof unchanged."""
import math
import re
import zlib
import fitz

from app.core import issue_gate as gate, pdf_change_proof as proof
from app.core.native_first_source_evidence import _combined_pdf_resources

MAX_RAW=4096
MAX_DECODED=4096
MAX_TOTAL_RAW=16*1024**2
MAX_TOTAL_DECODED=32*1024**2
EPS=.02
NUMBER=re.compile(rb"-?(?:[0-9]{1,8}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})\Z")
SCHEMA="experimental-pdf-first-outline-clearance/v1"


def _need(ok):
    if not ok:raise ValueError("Unverified first simple stroke outline.")


def _numbers(values):
    _need(all(NUMBER.fullmatch(v) for v in values))
    floats=tuple(float(v) for v in values)
    _need(all(math.isfinite(v) and abs(v)<=20000 for v in floats))
    return floats


def _box(v):
    r=fitz.Rect(v)
    _need(all(math.isfinite(x) for x in r) and r.width>0 and r.height>0)
    return r


def _points_match(a,b):
    return len(a)==len(b) and all(math.dist(x,y)<=EPS for x,y in zip(sorted(a),sorted(b)))


def _decoded_contents(page,*,first_outline=False):
    """Check only ordinary internal page stream storage, before any rendering."""
    doc=page.parent
    _need(not doc.is_repaired and not doc.is_encrypted and not doc.needs_pass
          and doc.xref_get_key(-1,"Encrypt")==("null","null"))
    kind,value=doc.xref_get_key(page.xref,"Contents")
    _need(len(value)<=512*1024)
    if kind=="array":
        _need(re.fullmatch(r"\[\s*(?:[1-9][0-9]{0,9}\s+0\s+R\s*)+\]",value) is not None)
        refs=[int(v) for v in re.findall(r"([1-9][0-9]{0,9})\s+0\s+R",value)]
    else:
        # A normal single page stream is eligible for structural admission,
        # not for the experimental first-outline exemption.
        _need(not first_outline and kind=="xref" and re.fullmatch(r"[1-9][0-9]{0,9} 0 R",value) is not None)
        refs=[int(value.split()[0])]
    _need(1<=len(refs)<=16000 and len(set(refs))==len(refs)
          and all(0<x<doc.xref_length() and doc.xref_is_stream(x) for x in refs))
    # Every content stream, including later title and model streams, must
    # use internal, ordinary stream storage. An external file, alternate
    # filter chain, decode parameter or optional-content key may change
    # viewer meaning without changing the local extracted paint trace.
    entries=[]
    total_raw=0
    for idx,ref in enumerate(refs):
        keys=set(doc.xref_get_keys(ref))
        _need(keys in ({"Length"},{"Length","Filter"}))
        k,n=doc.xref_get_key(ref,"Length")
        _need(k=="int" and re.fullmatch(r"[1-9][0-9]{0,8}",n) is not None)
        length=int(n);total_raw+=length
        _need(total_raw<=MAX_TOTAL_RAW and (not first_outline or idx!=0 or length<=MAX_RAW))
        f=doc.xref_get_key(ref,"Filter")
        _need(f==(("name","/FlateDecode") if "Filter" in keys else ("null","null")))
        entries.append((ref,length,f))
    total_decoded=0
    body=None
    for idx,(ref,length,f) in enumerate(entries):
        raw=doc.xref_stream_raw(ref)
        _need(isinstance(raw,bytes) and len(raw)==length)
        bound=MAX_TOTAL_DECODED-total_decoded
        if first_outline and idx==0:bound=min(bound,MAX_DECODED)
        _need(bound>0)
        if f==("name","/FlateDecode"):
            decoder=zlib.decompressobj()
            decoded=decoder.decompress(raw,bound+1)
            _need(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail)
        else:decoded=raw
        _need(0<len(decoded)<=bound and (not first_outline or all(v in (9,10,13,32) or 33<=v<=126 for v in decoded)))
        total_decoded+=len(decoded)
        if idx==0:body=decoded
    _need(body is not None)
    # Only after the raw structural admission check ask the renderer's
    # page object to expose its ordered references. Never decode through it.
    _need(page.get_contents()==refs)
    return body


def admit_pdf_page(doc,page_number):
    """Opt-in structural preflight. No native text/paint/render API invoked.

    This is deliberately not proof of a rectangle or field visibility, and
    is independent of the narrower plain-page exemption. The caller must
    run normal strict checks after a successful structural admission.
    """
    try:
        _need(type(page_number) is int and 1<=page_number<=doc.page_count)
        _decoded_contents(doc[page_number-1])
        return True
    except (ValueError,TypeError,RuntimeError,KeyError,AttributeError,IndexError,OverflowError,zlib.error):
        return False


def _stream_rectangle(page):
    doc=page.parent
    _combined_pdf_resources(doc,page)
    _need(page.mediabox==page.cropbox and page.mediabox.x0==page.mediabox.y0==0
          and page.rotation==0 and doc.xref_get_key(page.xref,"UserUnit")==("null","null"))
    transform=page.transformation_matrix
    _need(tuple(transform)[:5]==(1.,0.,0.,-1.,0.) and math.isfinite(transform.f)
          and abs(transform.f-page.rect.height)<=EPS)
    body=_decoded_contents(page,first_outline=True)
    tokens=body.split()
    _need(tokens[:1]==[b"q"] and tokens[-2:]==[b"S",b"Q"] and tokens[-3]==b"RG"
          and tokens[-7]==b"w")
    width,=_numbers(tokens[-8:-7]);color=_numbers(tokens[-6:-3])
    _need(.05<=width<=10 and len(color)==3 and all(0<=v<=1 for v in color))
    path=tokens[1:-8]
    if len(path)==5 and path[-1]==b"re":
        x,y,w,h=_numbers(path[:-1]);_need(w>0 and h>0)
        corners=[(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
    else:
        _need(len(path)==15 and path[2::3]==[b"m",b"l",b"l",b"l",b"l"])
        allpoints=[_numbers(path[i:i+2]) for i in range(0,15,3)]
        _need(allpoints[0]==allpoints[-1]);corners=allpoints[:-1]
        _need(all((a[0]==b[0]) != (a[1]==b[1]) for a,b in zip(corners,corners[1:]+corners[:1])))
    xs=sorted({p[0] for p in corners});ys=sorted({p[1] for p in corners})
    _need(len(xs)==len(ys)==2 and len(set(corners))==4 and set(corners)=={(x,y) for x in xs for y in ys})
    transformed=[tuple(fitz.Point(*p)*transform) for p in corners]
    rect=_box((min(p[0] for p in transformed),min(p[1] for p in transformed),
               max(p[0] for p in transformed),max(p[1] for p in transformed)))
    _need(page.rect.contains(rect))
    return rect,transformed,width,color


def first_outline_clearance(data,field_bbox):
    """Return exact narrow witness, or None. Never infer rendered visibility."""
    page,words,traces,paint,drawings=data
    try:
        rect,points,width,color=_stream_rectangle(page)
        _need(len(paint)>0 and paint[0][0]=="stroke-path")
        hit=[d for d in drawings if d.get("seqno")==0]
        _need(len(hit)==1)
        d=hit[0]
        _need(d.get("type")=="s" and d.get("level")==0 and d.get("layer")=="" and d.get("fill") is None
              and d.get("fill_opacity") is None and d.get("stroke_opacity")==1 and d.get("lineCap")== (0,0,0)
              and d.get("lineJoin")==0 and d.get("dashes")=="[] 0" and abs(d["width"]-width)<=EPS
              and all(abs(x-y)<=EPS for x,y in zip(d["color"],color)) and len(d["color"])==3)
        _need(all(abs(x-y)<=EPS for x,y in zip(d["rect"],rect)))
        items=d["items"]
        if len(items)==1 and items[0][0]=="qu":
            quad=items[0][1];actual=[tuple(quad.ul),tuple(quad.ur),tuple(quad.ll),tuple(quad.lr)]
        elif len(items)==1 and items[0][0]=="re":
            q=items[0][1];actual=[tuple(q.tl),tuple(q.tr),tuple(q.bl),tuple(q.br)]
        else:
            _need(len(items)==4 and all(item[0]=="l" and len(item)==3 for item in items))
            actual=list({tuple(pt) for row in items for pt in row[1:]})
            _need(len(actual)==4)
        _need(_points_match(actual,points))
        # Require conservative bboxlog coverage of this raw path. A hidden
        # extra path cannot be associated with a different observed operation.
        painted=_box(paint[0][1]);_need(painted.contains(rect))
        _need(all(abs(x-y)<=10*width+1 for x,y in zip(painted,rect)))
        envelope=_box(field_bbox)
        relevant=[t for t in traces if _box(t["bbox"]).intersects(envelope)]
        _need(bool(relevant))
        for span in relevant:
            envelope|=_box(span["bbox"])
            for char in span["chars"]:envelope|=_box(char[3])
        clearance=min(envelope.x0-rect.x0,envelope.y0-rect.y0,rect.x1-envelope.x1,rect.y1-envelope.y1)
        _need(clearance>10*width+.5)
        return {"schema":SCHEMA,"stroke_seqno":0,"rectangle_pt":list(rect),"whole_glyph_envelope_pt":list(envelope),
                "width_pt":width,"minimum_edge_clearance_pt":clearance,"required_clearance_pt":10*width+.5,
                "rendered_visibility_proven":False}
    except (ValueError,TypeError,RuntimeError,KeyError,AttributeError,IndexError,OverflowError,zlib.error):
        return None


def read_field(data,region,*,prefix="",value_validator=None):
    """Narrow exemption after the existing authoritative strict reader abstains."""
    baseline=proof._read_field(data,region,prefix=prefix,value_validator=value_validator)
    if baseline.get("status")!="visibility_unverified" or baseline.get("detail")!="background_stroke_unverified":
        return baseline
    page,words,traces,paint,drawings=data
    witness=first_outline_clearance(data,baseline["bbox_pt"])
    if witness is None:return baseline
    # Replace exactly seqno 0's already-proved disjoint stroke classification
    # without removing the index. Keep every other previous/later paint op,
    # all clip/group/fill checks and original complete-token/visibility check.
    amended=[("proved_disjoint_first_outline",paint[0][1]),*paint[1:]]
    try:
        ev=gate.pdf_field(page,region,prefix,words,traces,paint,value_validator=value_validator or (lambda v:proof.literal(v,256)))
        if ev["status"]!="observed":return ev
        reason=proof._extra_visibility(fitz.Rect(ev["bbox_pt"]),traces,amended,drawings)
        if reason:return {k:v for k,v in {**ev,"status":"visibility_unverified","detail":reason}.items() if k!="value"}
        if page.parent.xref_get_key(page.xref,"Annots") not in (("null","null"),("array","[]")):return baseline
        if not proof._safe_font_resources(page) or not proof._glyphs_match(page,region,words,traces):return baseline
        if not proof._raster_contrast_is_not_uniform(page,fitz.Rect(ev["bbox_pt"])):return baseline
        return {**ev,"visibility":"experimental_first_outline_nonintersecting_not_render_proof","outline_witness":witness}
    except (ValueError,TypeError,RuntimeError,KeyError,AttributeError,IndexError,OverflowError):
        return baseline
