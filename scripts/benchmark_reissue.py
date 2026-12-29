"""Constructed PDF text formats + CAD-generated plot; not human-time benchmark."""
import io,json,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
import fitz,ezdxf
from app.core.cad_revision import preview,apply
from app.core.reissue import verify_reissue
from test_schedule_revision import drawing
from test_reissue import pdf

def main():
    rooms=[(f'R{i:02}','Sala '+str(i)) for i in range(30)]
    dxf=drawing('ROOM','KEY','LABEL',rooms)
    docs=[('electricidad.dxf',dxf),('sanitario.dxf',dxf)]
    config={'block':'ROOM','id_tag':'KEY','label_tag':'LABEL','changes':[{'id':k,'before':v,'after':'Archivo '+str(i)} for i,(k,v) in enumerate(rooms)]}
    r=preview(docs,config)
    archive=apply(docs,{**config,'approved_ids':[p['proposal_id'] for p in r['proposals']]})
    def fixture(name):
        lines=[];truth={}
        for i,(k,v) in enumerate(rooms):
            new='Archivo '+str(i)
            variant=i%5
            if variant==0:lines.append(k+': '+new);truth[k]='new_pair_found'
            elif variant==1:lines.append(k+' '+v);truth[k]='old_pair_found'
            elif variant==2:lines.extend([k+' '+new,k+' '+v]);truth[k]='mixed_pairs'
            elif variant==3:lines.extend([k,new]);truth[k]='pair_not_located'
            else:lines.extend([k+' '+new,k+' '+new]);truth[k]='ambiguous_pairs'
        # paginate so each constructed line is on page
        with fitz.open() as doc:
            for start in range(0,len(lines),25):
                p=doc.new_page()
                for j,line in enumerate(lines[start:start+25]):p.insert_text((30,30+20*j),line)
            return (name,doc.tobytes()),truth
    e,truth=fixture('ele.pdf');s,_=fixture('san.pdf')
    mapping={'electricidad.dxf':'ele.pdf','sanitario.dxf':'san.pdf'}
    t=time.perf_counter();report=verify_reissue(archive,[e,s],mapping);elapsed=time.perf_counter()-t
    assert len(report['results'])==60 and all(x['status']==truth[x['id']] for x in report['results'])
    result={'constructed_pairs':60,'statuses':report['summary'],'classification_matches_fixture':60,'engine_seconds':round(elapsed,3)}
    # Optional authentic DXF rendering path; uses a separate local CAD renderer.
    try:
        from ezdxf.addons.drawing import Frontend,RenderContext,layout
        from ezdxf.addons.drawing.pymupdf import PyMuPdfBackend
        rendered=[]
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            for i,name in enumerate(['ele.pdf','san.pdf'],1):
                d=ezdxf.read(io.StringIO(z.read(f'copies/{i:02}.dxf').decode()))
                backend=PyMuPdfBackend()
                Frontend(RenderContext(d),backend).draw_layout(d.modelspace())
                rendered.append((name,backend.get_pdf_bytes(layout.Page(0,0))))
        actual=verify_reissue(archive,rendered,mapping)
        result['actual_renderer_statuses']=actual['summary']
        result['actual_renderer_blanks']=sum(len(p['pages_without_native_text']) for p in actual['pdfs'])
    except (ImportError,AttributeError,RuntimeError,NameError) as exc:
        result['actual_renderer_unverified']=type(exc).__name__
    result['scope']='Constructed text fixture; optional ezdxf/PyMuPDF rendering of synthetic DXF, not native AutoCAD DWG, real project or measured labor saving.'
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
