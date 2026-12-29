"""Explicit office sheet register for documentary drafts, never official signatures."""
import csv,io,datetime,re
import fitz
from app.core.cad_revision import proposal_id

TOKEN=re.compile(r'[A-Za-z0-9_.-]{1,48}\Z')
def plain(v,n):
    if not isinstance(v,str) or not 1<=len(v)<=n or v.strip()!=v or not all(c.isprintable() for c in v):
        raise ValueError('Texto de viñeta inválido.')
    try:v.encode('cp1252')
    except UnicodeError as exc:raise ValueError('Texto de viñeta no compatible con fuente documental.') from exc
    return v
def ident(v):
    if not isinstance(v,str) or not TOKEN.fullmatch(v) or v in ('.','..'):raise ValueError('Código de lámina o revisión inválido.')
    return v
def validate_profile(profile,levels,disciplines):
    if profile is None:return {}
    if not isinstance(profile,dict) or set(profile)!={'schema','project_code','project_title','office','purpose','sheets'} or profile['schema']!='office-sheet-profile/v1':
        raise ValueError('Perfil de oficina inválido: office-sheet-profile/v1.')
    ident(profile['project_code']);plain(profile['project_title'],90);plain(profile['office'],60);plain(profile['purpose'],50)
    sheets=profile['sheets']
    if not isinstance(sheets,list) or not 1<=len(sheets)<=72:raise ValueError('Registro de 1–72 láminas.')
    result={};codes=set()
    for s in sheets:
        if not isinstance(s,dict) or set(s)!={'level','discipline','sheet_id','title','revision','date','prepared_by'}:raise ValueError('Cada lámina requiere nivel, especialidad, código, título, revisión propia, fecha y preparado por.')
        if not isinstance(s['level'],str) or not isinstance(s['discipline'],str):raise ValueError('Nivel y especialidad inválidos.')
        k=(s['level'],s['discipline']);code=ident(s['sheet_id']).casefold()
        if k[0] not in levels or k[1] not in disciplines or k in result or code in codes:raise ValueError('Identidad de registro repetida o nivel/especialidad desconocidos.')
        plain(s['title'],95);ident(s['revision']);plain(s['prepared_by'],60)
        if not isinstance(s['date'],str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s['date']):raise ValueError('Fecha de lámina debe ser AAAA-MM-DD.')
        datetime.date.fromisoformat(s['date'])
        codes.add(code);result[k]={**s,**{t:profile[t] for t in ('project_code','project_title','office','purpose')}}
    return result

def header_lines(meta,scale):
    return [
        f"{meta['sheet_id']} | {meta['title']} | REV {meta['revision']}",
        f"{meta['project_code']} | {meta['project_title']} | {meta['office']}",
        f"{meta['discipline'].upper()} | {meta['level']} | 1:{scale} | {meta['date']} | {meta['purpose']}",
        f"Preparado por: {meta['prepared_by']} | BORRADOR DOCUMENTAL - REVISION PROFESIONAL"
    ]
def fitted_header(meta,scale,paper_width_mm,pt):
    lines=header_lines(meta,scale);sizes=[13,9,9,8]
    limit=(paper_width_mm-30)*pt
    if any(fitz.get_text_length(t,fontname='helv',fontsize=s)>limit for t,s in zip(lines,sizes)):
        raise ValueError('Viñeta no cabe en el papel; acorta los campos o elige papel mayor.')
    return list(zip(lines,sizes))

def csv_register(sheets,default_origin=None):
    def safe(v):
        s=str(v or '')
        return "'"+s if s.startswith(('=','+','-','@','\t','\r','\n')) else s
    out=io.StringIO(newline='');w=csv.writer(out,lineterminator='\n')
    w.writerow(['sheet_id','level','discipline','title','sheet_revision','date','prepared_by','project_code','artifact_revision','source_sha256','dxf','pdf','content_sha256'])
    for s in sheets:
        m=s.get('sheet_metadata')
        if not m:continue
        origin=s.get('artifact_origin',default_origin or {})
        paths=s['files'];row=[m['sheet_id'],s['level'],s['discipline'],m['title'],m['revision'],m['date'],m['prepared_by'],m['project_code'],origin.get('revision',''),origin.get('source_sha256',''),
            next((p for p in paths if p.endswith('.dxf')),''),next((p for p in paths if p.endswith('.pdf')),''),s['content_sha256']]
        w.writerow([safe(v) for v in row])
    return out.getvalue().encode('utf-8-sig')
