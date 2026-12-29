"""Synthetic external metadata acceptance benchmark with planted discrepancies.
No real office drawings or engineering validation; intentionally different
PDF and DXF producers. Counts sheet metadata discrepancies only.
"""
import io,json,time,sys,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import fitz,ezdxf
from app.core.issue_gate import verify

def main():
    d=fitz.open();cad=ezdxf.new('R2018');block=cad.blocks.new('TITLE');block.add_attdef('SHEET',(0,0),height=3);block.add_attdef('REV',(0,5),height=3)
    n=24;planted={2:'pdf_stale_revision',4:'cad_stale_revision',6:'pdf_wrong_code',8:'cad_wrong_code',10:'pdf_ambiguous',12:'cad_duplicate_block',14:'pdf_missing_revision',16:'cad_missing_revision'}
    register=['sheet_id,discipline,sheet_revision'];binding=['sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout']
    for i in range(1,n+1):
        sid=f'E{i:03d}';register.append(f'{sid},electricidad,B');binding.append(f'{sid},batch.pdf,{i},batch.dxf,{sid}')
        page=d.new_page(width=400,height=300);page.insert_text((280,260),'SHEET '+('E999' if i==6 else sid),fontsize=10)
        if i!=14:page.insert_text((280,282),'REV '+('A' if i==2 else 'B'),fontsize=10)
        if i==10:page.insert_text((280,250),'SHEET E998',fontsize=8)
        page.insert_text((20,30),'REV B E001',fontsize=8) # irrelevant reference outside fields
        l=cad.layouts.new(sid)
        insert=l.add_blockref('TITLE',(0,0));insert.add_auto_attribs({'SHEET':'E999' if i==8 else sid,'REV':'A' if i==4 else 'B'})
        if i==12:l.add_blockref('TITLE',(10,10)).add_auto_attribs({'SHEET':sid,'REV':'B'})
        if i==16:insert.delete_attrib('REV')
    p=d.tobytes();d.close();s=io.StringIO();cad.write(s);q=s.getvalue().encode(cad.output_encoding)
    config={'pdf_code_box':[.68,.79,.99,.9],'pdf_revision_box':[.68,.90,.99,.99],'pdf_code_prefix':'SHEET','pdf_revision_prefix':'REV','dxf_block':'TITLE','dxf_code_tag':'SHEET','dxf_revision_tag':'REV'}
    start=time.perf_counter();r=verify(('\n'.join(register)+'\n').encode(),('\n'.join(binding)+'\n').encode(),[('batch.pdf',p),('batch.dxf',q)],config);elapsed=time.perf_counter()-start
    predicted={int(s['expected']['sheet_id'][1:]) for s in r['sheets'] if s['status']=='review_required'};truth=set(planted)
    print(json.dumps({'sheets':n,'planted_discrepancies':len(truth),'true_positive':len(predicted&truth),'false_positive':len(predicted-truth),'false_negative':len(truth-predicted),
      'report_counts':r['counts'],'seconds':round(elapsed,3),'scope':'Synthetic metadata only: no human time, geometry QA, engineering or commercial validation.'},indent=2))
    assert predicted==truth
if __name__=='__main__':main()
