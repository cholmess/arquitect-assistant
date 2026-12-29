"""Synthetic cross-unit calibration regression; does not measure real plan accuracy."""
import io,json,math,random,sys,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ezdxf
from app.core.cad_scale import calibrate
from app.core.cad_annotations import annotations,annotation_proposal,annotation_export
from app.core.cad_revision import sha
from app.core.cad_base import read_document

def main():
    random.seed(20261229);cases=24;max_error=0.;max_factor_rel=0.;start=time.perf_counter()
    for i in range(cases):
        d=ezdxf.new('R2018');d.units=(0,4,6,1)[i%4];d.layers.new('REF');d.layers.new('TEXTS');m=d.modelspace()
        f=10**random.uniform(-4,0);theta=random.uniform(0,2*math.pi);lengths=(1000.,700.)
        h1=m.add_line((0,0),(lengths[0]*math.cos(theta),lengths[0]*math.sin(theta)),dxfattribs={'layer':'REF'}).dxf.handle
        h2=m.add_line((0,0),(-lengths[1]*math.sin(theta),lengths[1]*math.cos(theta)),dxfattribs={'layer':'REF'}).dxf.handle
        pos=(random.uniform(-500,500),random.uniform(-500,500));m.add_text('Anchor',dxfattribs={'insert':pos,'height':2,'layer':'TEXTS'})
        raw=io.StringIO();d.write(raw);b=raw.getvalue().encode(d.output_encoding)
        r={'schema':'cad-scale/v1','source_sha256':sha(b),'references':[{'handle':h,'length_m':length*f,'source_ref':'Synthetic exact reference '+str(n)} for n,(h,length) in enumerate(zip((h1,h2),lengths))]}
        c=calibrate('case.dxf',b,r);max_factor_rel=max(max_factor_rel,abs(c['m_per_raw_unit']-f)/f)
        cfg={'level':'N1','unit':'calibrated','tag_layer':'TEXTS','confirm_units':True,'calibration':{'request':r,'confirmation_sha256':c['confirmation_sha256']}}
        cat=annotations('case.dxf',b,cfg);offset=[.5*f,-.25*f]
        request={'schema':'cad-text-rule/v1','catalog_sha256':cat['catalog_sha256'],'project':'Regression','revision':'A','paper':'A3','scale':50,'symbols':{'MARK':[{'kind':'circle','center':[0,0],'radius':f}]},
                 'rule':{'discipline':'electricidad','symbol':'MARK','rotation_deg':0,'offset_m':offset,'source_ref':'Explicit test marker','anchor_ids':[cat['anchors'][0]['anchor_id']]}}
        p=annotation_proposal('case.dxf',b,cfg,request)
        z=annotation_export('case.dxf',b,cfg,request,p['confirmation_sha256'])
        with zipfile.ZipFile(io.BytesIO(z)) as a:
            assert a.read('original/base.dxf')==b
            output=read_document(a.read('overlays/electricidad.dxf'));assert output.units==d.units
            ent=output.modelspace().query('INSERT')[0];actual=tuple(ent.dxf.insert)[:2]
        expected=(pos[0]+.5,pos[1]-.25)
        error=math.hypot(actual[0]-expected[0],actual[1]-expected[1]);max_error=max(max_error,error)
        assert error<1e-6
    print(json.dumps({'cases':cases,'headers':[0,4,6,1],'max_relative_factor_error':max_factor_rel,'max_raw_coordinate_error':max_error,'seconds':round(time.perf_counter()-start,3),'scope':'Synthetic exact independent lengths; no accuracy claim for user-supplied measurements or real CAD scale.'},indent=2))
if __name__=='__main__':main()
