"""Bounded single sheet raster preview; output PNG only, never execute PDF actions."""
import sys,math
MAX_PDF=24*1024*1024
MAX_EDGE=1800
try:
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(10,10))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
except ImportError:pass

def run():
    import fitz
    blob=sys.stdin.buffer.read(MAX_PDF+1)
    if not 1<=len(blob)<=MAX_PDF or not blob.startswith(b'%PDF-'):raise ValueError
    with fitz.open(stream=blob,filetype='pdf') as doc:
        if doc.needs_pass or doc.page_count!=1:raise ValueError
        page=doc[0];w,h=page.rect.width,page.rect.height
        if not all(math.isfinite(x) and 0<x<=100_000 for x in (w,h)):raise ValueError
        scale=min(2.,MAX_EDGE/max(w,h));pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False,annots=False)
        if pix.width*pix.height>(MAX_EDGE+2)**2:raise ValueError
        out=pix.tobytes('png')
        if len(out)>8*1024*1024:raise ValueError
        sys.stdout.buffer.write(out)
if __name__=='__main__':
    try:run()
    except Exception:sys.exit(1)
