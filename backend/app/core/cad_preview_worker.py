"""Independent, bounded local DXF renderer, scaled to preview page only."""
import io,sys
from pathlib import Path
import tempfile

def run():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU,(20,20))
        resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
    except ImportError:
        pass
    import ezdxf,fitz
    from ezdxf.addons.drawing import Frontend,RenderContext,layout
    from ezdxf.addons.drawing.svg import SVGBackend
    data=sys.stdin.buffer.read(15*1024*1024+1)
    if len(data)>15*1024*1024:raise ValueError
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'base.dxf';p.write_bytes(data);doc=ezdxf.readfile(p)
    # Do not render drawings with external reference/image/underlay declarations.
    if any(e.dxftype() in ('IMAGE','IMAGEDEF','PDFUNDERLAY','PDFDEFINITION','DGNUNDERLAY','DGNDEFINITION','DWFUNDERLAY','DWFDEFINITION','OLE2FRAME') for e in doc.entitydb.values() if e.is_alive):
        raise ValueError('External resource')
    if any(b.block.dxf.flags & (4|8|16|32|64) for b in doc.blocks):raise ValueError('External reference')
    if any(any(c in str(s.dxf.font or '') for c in ('/','\\',':')) for s in doc.styles):raise ValueError('External font path')
    backend=SVGBackend();Frontend(RenderContext(doc),backend).draw_layout(doc.modelspace())
    svg=backend.get_string(layout.Page(420,297),settings=layout.Settings(fit_page=True))
    # PyMuPDF renders SVG without loading external references; source generated locally.
    with fitz.open(stream=svg.encode(),filetype='svg') as d:
        pdf=d.convert_to_pdf()
    with fitz.open(stream=pdf,filetype='pdf') as d:
        d[0].insert_text((12,15),'VISTA DOCUMENTAL AJUSTADA - NO EMISION NI IMPRESION A ESCALA',fontsize=9,color=(.8,0,0))
        return d.tobytes()
if __name__=='__main__':
    try:sys.stdout.buffer.write(run())
    except Exception:sys.exit(1)
