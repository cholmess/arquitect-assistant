import io,json,fitz,ezdxf,pytest,httpx
from app.core.issue_gate import verify
from app.core.cad_revision import sha
from main import app

CFG={'pdf_code_box':[.68,.79,.99,.9],'pdf_revision_box':[.68,.90,.99,.99],'pdf_code_prefix':'SHEET','pdf_revision_prefix':'REV',
     'dxf_block':'TITLE','dxf_code_tag':'SHEET','dxf_revision_tag':'REV'}

def pdf(code='A101',rev='B',extra=False,ambiguous=False):
    d=fitz.open();p=d.new_page(width=400,height=300)
    p.insert_text((280,260),'SHEET '+code,fontsize=10);p.insert_text((280,282),'REV '+rev,fontsize=10)
    p.insert_text((20,30),'SHEET A101 REV B',fontsize=10) # unrelated reference outside region
    if ambiguous:p.insert_text((280,250),'SHEET WRONG',fontsize=8)
    if extra:d.new_page(width=400,height=300)
    b=d.tobytes();d.close();return b

def dxf(code='A101',rev='B',extra=False,duplicate=False):
    d=ezdxf.new('R2018');d.modelspace().add_line((0,0),(2,3))
    b=d.blocks.new('TITLE');b.add_attdef('SHEET',(0,0),height=3);b.add_attdef('REV',(0,5),height=3)
    l=d.layouts.new('SHEET')
    l.add_blockref('TITLE',(0,0)).add_auto_attribs({'SHEET':code,'REV':rev})
    if duplicate:l.add_blockref('TITLE',(100,0)).add_auto_attribs({'SHEET':code,'REV':rev})
    if extra:d.layouts.new('Other').add_text('Extra')
    out=io.StringIO();d.write(out);return out.getvalue().encode(d.output_encoding)

def reg(code='A101',rev='B',sha_pdf=None):
    if sha_pdf:return f'sheet_id,discipline,sheet_revision,pdf_sha256\n{code},arquitectura,{rev},{sha_pdf}\n'.encode()
    return f'sheet_id,discipline,sheet_revision\n{code},arquitectura,{rev}\n'.encode()
BIND=b'sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\nA101,a.pdf,1,a.dxf,SHEET\n'

def test_matched_fields_in_independent_files():
    p=pdf();q=dxf();r=verify(reg(sha_pdf=sha(p)),BIND,[('a.pdf',p),('a.dxf',q)],CFG)
    assert r['status']=='document_metadata_verified',r
    assert r['counts']['metadata_verified']==1
    ev=r['sheets'][0]['evidence']
    assert ev['pdf']['code']['value']=='A101' and ev['pdf']['revision']['value']=='B' and ev['pdf']['code']['bbox_pt']
    assert ev['dxf']['revision']['attribute_handle'] and ev['dxf']['block_handle']

def test_stale_and_wrong_code_no_false_pass_from_other_region():
    r=verify(reg(),BIND,[('a.pdf',pdf(code='A999',rev='A')),('a.dxf',dxf(rev='A'))],CFG)
    assert r['status']=='document_metadata_review_required'
    assert {(x['format'],x['reason']) for x in r['sheets'][0]['issues']}=={('pdf','code_mismatch'),('pdf','revision_mismatch'),('dxf','revision_mismatch')}

def test_ambiguous_titleblock_fails_closed():
    r=verify(reg(),BIND,[('a.pdf',pdf(ambiguous=True)),('a.dxf',dxf(duplicate=True))],CFG)
    assert r['counts']['review_required']==1
    assert {'code_ambiguous','ambiguous_titleblock'}<={x['reason'] for x in r['sheets'][0]['issues']}

def test_unmapped_page_and_layout_and_digest():
    r=verify(reg(sha_pdf='0'*64),BIND,[('a.pdf',pdf(extra=True)),('a.dxf',dxf(extra=True))],CFG)
    assert r['counts']['unmapped_pages_layouts']==2
    assert r['sheets'][0]['issues']==[{'format':'pdf','reason':'file_hash_mismatch'}]

def test_duplicate_bindings_rejected():
    register=b'sheet_id,discipline,sheet_revision\nA101,arquitectura,B\nA102,arquitectura,B\n'
    with pytest.raises(ValueError,match='dos láminas'):
        verify(register,BIND+b'A102,a.pdf,1,a.dxf,SHEET\n',[('a.pdf',pdf())],CFG)

def test_pdf_rotation_display_box_coordinates():
    d=fitz.open(stream=pdf(),filetype='pdf');d[0].set_rotation(90);b=d.tobytes();d.close()
    # Display rotation transforms normalized rectangles: x'=1-y, y'=x.
    config={**CFG,'pdf_code_box':[.10,.68,.21,.99],'pdf_revision_box':[.01,.68,.10,.99]}
    r=verify(reg(),BIND,[('a.pdf',b),('a.dxf',dxf())],config)
    assert r['status']=='document_metadata_verified',r

@pytest.mark.asyncio
async def test_external_acceptance_api_process_isolated():
    files=[('register',('register.csv',reg())),('bindings',('bindings.csv',BIND)),('files',('a.pdf',pdf())),('files',('a.dxf',dxf()))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        r=await c.post('/api/v1/issue-gate/verify',files=files,data={'config':json.dumps(CFG)})
        assert r.status_code==200,r.text
        assert r.headers['content-type']=='application/json; charset=utf-8'
        assert r.content==json.dumps(r.json(),ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
        assert r.json()['status']=='document_metadata_verified'

def test_hidden_cad_titleblock_blocks_not_passes():
    with io.StringIO(dxf().decode()) as f:d=ezdxf.read(f)
    d.layers.new('HIDDEN').off()
    d.layouts.get('SHEET').query('INSERT')[0].dxf.layer='HIDDEN'
    out=io.StringIO();d.write(out)
    r=verify(reg(),BIND,[('a.pdf',pdf()),('a.dxf',out.getvalue().encode())],CFG)
    assert 'hidden_titleblock' in {i['reason'] for i in r['sheets'][0]['issues']}

@pytest.mark.asyncio
async def test_gate_setup_helpers():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        r=await c.post('/api/v1/issue-gate/register',files={'register':('register.csv',reg())})
        assert r.status_code==200 and 'A101' in r.json()['binding_template_csv']
        q=await c.post('/api/v1/issue-gate/cad-inspect',files={'file':('a.dxf',dxf())})
        assert q.status_code==200,q.text
        assert any(b['name']=='TITLE' for l in q.json()['layouts'] for b in l['blocks'])
        p=await c.post('/api/v1/issue-gate/pdf-preview',files={'file':('a.pdf',pdf())},data={'page':'1'})
        assert p.status_code==200 and p.json()['width']>0


@pytest.mark.parametrize("mode", ["invisible", "transparent", "covered", "partial", "white", "annotation"])
def test_pdf_native_text_is_not_necessarily_visible_or_complete(mode):
    d=fitz.open();p=d.new_page(width=400,height=300)
    p.insert_text((280,260),"SHEET A101"+("X" if mode=="partial" else ""),fontsize=10,
                  render_mode=3 if mode=="invisible" else 0, fill_opacity=0 if mode=="transparent" else 1,
                  color=(1,1,1) if mode=="white" else (0,0,0))
    p.insert_text((280,282),"REV B",fontsize=10)
    if mode=="covered":p.draw_rect(fitz.Rect(275,245,350,265),color=None,fill=(1,1,1),overlay=True)
    if mode=="annotation":p.add_rect_annot(fitz.Rect(275,245,350,265))
    config={**CFG}
    if mode=="partial":config["pdf_code_box"]=[.68,.81,339/400,.9]
    b=d.tobytes();d.close()
    r=verify(reg(),BIND,[("a.pdf",b),("a.dxf",dxf())],config)
    assert r["status"]=="document_metadata_review_required"
    assert r["sheets"][0]["evidence"]["pdf"]["code"]["status"]==("partial_evidence" if mode=="partial" else "visibility_unverified")


def test_rotated_cropped_native_complete_tokens_pass():
    d=fitz.open(stream=pdf(),filetype="pdf")
    p=d[0];p.set_cropbox(fitz.Rect(20,30,380,300));p.set_rotation(90)
    b=d.tobytes();d.close()
    # Cropped unrotated coordinates, transformed into display boxes.
    d=fitz.open(stream=b,filetype="pdf");p=d[0]
    def normalized(x0,y0,x1,y1):
        r=fitz.Rect(x0,y0,x1,y1)*p.rotation_matrix
        return [r.x0/p.rect.width,r.y0/p.rect.height,r.x1/p.rect.width,r.y1/p.rect.height]
    config={**CFG,"pdf_code_box":normalized(250,213,350,238),"pdf_revision_box":normalized(250,239,350,260)}
    d.close()
    r=verify(reg(),BIND,[("a.pdf",b),("a.dxf",dxf())],config)
    assert r["status"]=="document_metadata_verified",r


@pytest.mark.parametrize("target", ["parent", "attribute"])
def test_nonplot_cad_layer_blocks_title_block_or_attribute(target):
    d=ezdxf.read(io.StringIO(dxf().decode()))
    d.layers.new("NOPLOT",dxfattribs={"plot":0})
    e=d.layouts.get("SHEET").query("INSERT")[0]
    if target=="parent":e.dxf.layer="NOPLOT"
    else:e.attribs[0].dxf.layer="NOPLOT"
    out=io.StringIO();d.write(out)
    r=verify(reg(),BIND,[("a.pdf",pdf()),("a.dxf",out.getvalue().encode())],CFG)
    assert r["status"]=="document_metadata_review_required"
    ev=r["sheets"][0]["evidence"]["dxf"]
    assert ev["status"]=="hidden_titleblock" if target=="parent" else ev["code"]["status"]=="unrecognized"


def test_viewport_only_paperspace_is_unmapped_not_silently_ignored():
    d=ezdxf.read(io.StringIO(dxf().decode()))
    l=d.layouts.new("Other")
    l.add_viewport(center=(5,5),size=(10,10),view_center_point=(0,0),view_height=10)
    out=io.StringIO();d.write(out)
    r=verify(reg(),BIND,[("a.pdf",pdf()),("a.dxf",out.getvalue().encode())],CFG)
    assert r["status"]=="document_metadata_review_required"
    assert {"filename":"a.dxf","layout":"Other"} in r["unmapped"]


def test_bad_unbound_file_stops_whole_package():
    r=verify(reg(),BIND,[("a.pdf",pdf()),("a.dxf",dxf()),("extra.pdf",b"bad")],CFG)
    assert r["sheets"][0]["status"]=="metadata_verified"
    assert r["status"]=="document_metadata_review_required"
    assert r["counts"]["unsupported_files"]==1


@pytest.mark.asyncio
async def test_duplicate_config_keys_are_rejected():
    files=[("register",("register.csv",reg())),("bindings",("bindings.csv",BIND)),("files",("a.pdf",pdf())),("files",("a.dxf",dxf()))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        config=json.dumps(CFG)[:-1]+',"pdf_code_prefix":"SHEET"}'
        response=await c.post("/api/v1/issue-gate/verify",files=files,data={"config":config})
        assert response.status_code==422


@pytest.mark.parametrize("target",["entity","layer"])
def test_transparent_cad_gate_attribute_is_not_observed(target):
    d=ezdxf.read(io.StringIO(dxf().decode()))
    e=d.layouts.get("SHEET").query("INSERT")[0].attribs[0]
    if target=="entity":e.transparency=1.0
    else:
        l=d.layers.new("TRANSPARENT");l.transparency=1.0;e.dxf.layer=l.dxf.name
    out=io.StringIO();d.write(out)
    r=verify(reg(),BIND,[("a.pdf",pdf()),("a.dxf",out.getvalue().encode())],CFG)
    assert r["status"]=="document_metadata_review_required"
    assert r["sheets"][0]["evidence"]["dxf"]["code"]["status"]=="unrecognized"


@pytest.mark.parametrize("target",["code","revision"])
def test_strict_identity_gate_rejects_forged_tounicode_visible_old(target):
    # Separate Base14 fonts isolate the hostile CMap to exactly one field.
    with fitz.open() as doc:
        p=doc.new_page(width=400,height=300)
        p.insert_text((280,260),"SHEET A101" if target=="revision" else "SHEET A101",fontname="helv",fontsize=10)
        p.insert_text((280,282),"REV A" if target=="revision" else "REV B",fontname="tiro",fontsize=10)
        before=p.get_pixmap().samples
        ref=doc.get_new_xref();doc.update_object(ref,"<<>>")
        cmap=b'''/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Demo def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<41> <0042>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end'''
        doc.update_stream(ref,cmap)
        font=next(f[0] for f in p.get_fonts() if f[3]==("Times-Roman" if target=="revision" else "Helvetica"))
        doc.xref_set_key(font,"ToUnicode",f"{ref} 0 R")
        raw=doc.tobytes()
    with fitz.open(stream=raw,filetype="pdf") as doc:
        assert doc[0].get_pixmap().samples==before
        assert ("REV B" if target=="revision" else "SHEET B101") in doc[0].get_text()
    code="A101" if target=="revision" else "B101"
    bind=BIND.replace(b"A101",code.encode())
    report=verify(reg(code=code),bind,[("a.pdf",raw),("a.dxf",dxf(code=code))],CFG)
    from app.core.issue_gate import PDF_IDENTITY_POLICY
    assert report["pdf_identity_policy"]==PDF_IDENTITY_POLICY
    assert report["status"]=="document_metadata_review_required"
    e=report["sheets"][0]["evidence"]["pdf"][target]
    assert e["status"]=="visibility_unverified" and e["detail"]=="font_encoding_unverified"
    assert "value" not in e


@pytest.mark.parametrize("mode",["softmask","clip","prior_stroke","tiny","horizontal","ocg","link_appearance"])
def test_strict_identity_gate_abstains_visibility_uncertain(mode):
    with fitz.open() as doc:
        p=doc.new_page(width=400,height=300)
        if mode=="prior_stroke":p.draw_line((275,255),(360,255),width=12,color=(0,0,0))
        p.insert_text((280,260),"SHEET A101",fontsize=10)
        p.insert_text((280,282),"REV B",fontsize=10)
        x=p.get_contents()[0]
        raw=doc.xref_stream(x)
        if mode=="softmask":
            mask=doc.get_new_xref()
            doc.update_object(mask,"<< /Type /XObject /Subtype /Form /BBox [0 0 400 300] /Group << /S /Transparency /CS /DeviceGray >> /Resources <<>> >>")
            doc.update_stream(mask,b"0 g 0 0 400 300 re f")
            gs=doc.get_new_xref();doc.update_object(gs,f"<< /Type /ExtGState /SMask << /S /Luminosity /G {mask} 0 R >> >>")
            res=int(doc.xref_get_key(p.xref,"Resources")[1].split()[0]);doc.xref_set_key(res,"ExtGState",f"<< /HIDE {gs} 0 R >>")
            doc.update_stream(x,b"q /HIDE gs\n"+raw+b"\nQ")
        elif mode=="clip":doc.update_stream(x,b"q 0 0 10 10 re W n\n"+raw+b"\nQ")
        elif mode=="tiny":doc.update_stream(x,raw.replace(b"10 Tf",b"0.01 Tf"))
        elif mode=="horizontal":doc.update_stream(x,raw.replace(b"10 Tf",b"10 Tf 0.01 Tz"))
        elif mode=="ocg":doc.add_ocg("other layer")
        elif mode=="link_appearance":
            p.insert_link({"kind":fitz.LINK_URI,"from":fitz.Rect(275,245,355,265),"uri":"https://example.invalid"})
        data=doc.tobytes()
    report=verify(reg(),BIND,[("a.pdf",data),("a.dxf",dxf())],CFG)
    assert report["status"]=="document_metadata_review_required",report
    ev=report["sheets"][0]["evidence"]["pdf"]
    assert ev.get("code",{}).get("status")!="observed"


def test_new_gate_identity_marker_and_declared_discipline_boundary():
    from app.core.issue_gate import PDF_IDENTITY_POLICY,STRICT_PDF_VISIBILITY
    r=verify(reg(),BIND,[("a.pdf",pdf()),("a.dxf",dxf())],CFG)
    assert r["status"]=="document_metadata_verified" and r["pdf_identity_policy"]==PDF_IDENTITY_POLICY
    assert {r["sheets"][0]["evidence"]["pdf"][f]["visibility"] for f in ("code","revision")}=={STRICT_PDF_VISIBILITY}
    assert any("Especialidad/rol se declara" in s for s in r["limitations"])
