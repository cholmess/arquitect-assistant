"""Opt-in, independent local raster/OCR corroboration of exact native PDF boxes.

A second evidence channel, never a replacement for native verification. Any
native review/mismatch remains blocked, even if OCR happens to read the desired
value. Tesseract receives pixels only (no expected text, whitelist or hints).
"""
import csv
import io
import math
import hashlib
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import time

import fitz
import numpy as np
from PIL import Image,__version__ as PIL_VERSION

from app.core import pdf_change_proof as native, release_closure, release_ledger

SCHEMA="pdf-field-ocr-corroboration/v1"
DPI=360
MAX_FIELDS=8
MAX_SIDE=1800
MAX_PIXELS=1_500_000
MAX_TOTAL_PIXELS=8_000_000
OCR_SECONDS=7
OCR_STDOUT=256*1024
MAX_OUTPUT=4*1024*1024
LANGUAGES={"eng","spa","spa+eng"}
MIN_CONF=85.0
MIN_MEAN_CONF=90.0
MIN_WORD_HEIGHT=18
MIN_CHAR_WIDTH=4.0
MIN_CONTRAST=64
MIN_INK_COVERAGE=.007
MAX_INK_COVERAGE=.55
MIN_WORD_COVERAGE=.70
EDGE_MARGIN=2
THRESHOLDS={"dpi":DPI,"minimum_word_height_px":MIN_WORD_HEIGHT,"minimum_word_width_per_char_px":MIN_CHAR_WIDTH,
            "minimum_word_confidence":MIN_CONF,"minimum_mean_confidence":MIN_MEAN_CONF,
            "minimum_grayscale_p99_p01":MIN_CONTRAST,"minimum_ink_fraction":MIN_INK_COVERAGE,
            "maximum_ink_fraction":MAX_INK_COVERAGE,"minimum_ink_in_word_boxes_fraction":MIN_WORD_COVERAGE,
            "minimum_word_edge_margin_px":EDGE_MARGIN}


def require(test,message):
    if not test:raise ValueError(message)


def _capture(command,payload,seconds,max_output):
    """Bounded child pipes, no inherited secrets; remain in outer worker pgid.

    The outer CAD worker owns process-group cleanup. This inner Tesseract child
    is killed/reaped on error and does not start a new session that could outlive
    the outer worker on timeout. Inputs are pixels only, no temporary files.
    """
    env={"PATH":"/usr/bin:/bin:/usr/local/bin","LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
         "OMP_THREAD_LIMIT":"1","OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}
    deadline=time.monotonic()+seconds
    with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          env=env,close_fds=True) as child:
        succeeded=False
        try:
            output=bytearray();pending=memoryview(payload)
            with selectors.DefaultSelector() as sel:
                for stream,event in ((child.stdin,selectors.EVENT_WRITE),(child.stdout,selectors.EVENT_READ)):
                    os.set_blocking(stream.fileno(),False);sel.register(stream,event)
                while sel.get_map():
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise TimeoutError("Tesseract excedió tiempo.")
                    events=sel.select(remaining)
                    if not events:raise TimeoutError("Tesseract excedió tiempo.")
                    for key,event in events:
                        stream=key.fileobj
                        if event==selectors.EVENT_WRITE:
                            if pending:
                                try:pending=pending[os.write(stream.fileno(),pending[:65536]):]
                                except BlockingIOError:continue
                                except BrokenPipeError:pending=pending[len(pending):]
                            if not pending:sel.unregister(stream);stream.close()
                        else:
                            try:chunk=os.read(stream.fileno(),min(65536,max_output+1-len(output)))
                            except BlockingIOError:continue
                            if not chunk:sel.unregister(stream);stream.close()
                            else:
                                output.extend(chunk)
                                if len(output)>max_output:raise ValueError("Salida OCR fuera de límite.")
            if child.wait(timeout=max(0,deadline-time.monotonic()))!=0 or not output:
                raise ValueError("Tesseract no devolvió datos verificables.")
            succeeded=True
            return bytes(output)
        finally:
            if not succeeded:
                try:child.kill()
                except ProcessLookupError:pass
                child.wait()


def _engine(language):
    binary=shutil.which("tesseract",path="/usr/bin:/bin:/usr/local/bin")
    if not binary:return None,{"status":"ocr_engine_unavailable","language":language}
    try:
        version=_capture([binary,"--version"],b"",3,16*1024).decode("utf-8","strict").splitlines()[0]
        langs=_capture([binary,"--list-langs"],b"",3,16*1024).decode("utf-8","strict").splitlines()
        if not all(l in langs for l in language.split("+")):
            return None,{"status":"ocr_language_unavailable","language":language,"tesseract_version":version}
        # Bind exact installed traineddata without allowing a caller-provided
        # engine or path. The installed executable advertises its data dir.
        matched=re.search(r'List of available languages in "([^"]+)"',langs[0])
        if not matched:return None,{"status":"ocr_model_identity_unverified","language":language,"tesseract_version":version}
        directory=Path(matched.group(1)).resolve(strict=True)
        model_hashes={}
        for l in language.split("+"):
            path=(directory/(l+".traineddata")).resolve(strict=True)
            if path.parent!=directory or not path.is_file() or not 0<path.stat().st_size<=64*1024*1024:
                return None,{"status":"ocr_model_identity_unverified","language":language,"tesseract_version":version}
            digest=hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda:f.read(1024*1024),b""):digest.update(chunk)
            model_hashes[l]=digest.hexdigest()
    except (ValueError,UnicodeError,TimeoutError,OSError,subprocess.TimeoutExpired,IndexError):
        return None,{"status":"ocr_engine_unavailable","language":language}
    return binary,{"status":"available","language":language,"tesseract_version":version,"pymupdf_version":fitz.VersionBind,
                   "traineddata_sha256":model_hashes,"pillow_version":PIL_VERSION,"numpy_version":np.__version__,
                   "page_segmentation_mode":7,"engine_mode":1,"pixels_only_no_expected_text":True}


def _render(blob,binding,remaining):
    with fitz.open(stream=blob,filetype="pdf") as doc:
        if doc.needs_pass or doc.is_encrypted or doc.is_repaired or not 1<=binding["page"]<=doc.page_count:
            return None,{"status":"unsupported_pdf_source"}
        page=doc[binding["page"]-1];r=page.rect;x1,y1,x2,y2=binding["box"]
        clip=fitz.Rect(r.x0+x1*r.width,r.y0+y1*r.height,r.x0+x2*r.width,r.y0+y2*r.height)
        scale=DPI/72
        w,h=math.ceil(clip.width*scale)+2,math.ceil(clip.height*scale)+2
        if w>MAX_SIDE or h>MAX_SIDE or w*h>MAX_PIXELS or w*h>remaining:
            return None,{"status":"raster_budget_exceeded","required_pixels_upper_bound":w*h}
        pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=clip,colorspace=fitz.csGRAY,alpha=False,annots=True)
        if pix.width<1 or pix.height<1 or pix.width*pix.height>MAX_PIXELS or pix.width*pix.height>remaining:
            return None,{"status":"raster_budget_exceeded"}
        displayed=Image.frombytes("L",(pix.width,pix.height),pix.samples)
        # The declared PDF page rotation is known, not inferred by OCR.
        # Derotate the *already clipped displayed pixels* once, not search
        # orientations for the expected value.
        reading=displayed.rotate(page.rotation,expand=True) if page.rotation else displayed
        out=io.BytesIO();reading.save(out,format="PNG",dpi=(DPI,DPI))
        data=out.getvalue()
        evidence={"display_clip_pt":list(clip),"display_width_px":pix.width,"display_height_px":pix.height,
                  "display_pixel_sha256":release_closure.sha(pix.samples),"page_rotation":page.rotation,
                  "reading_width_px":reading.width,"reading_height_px":reading.height,
                  "reading_png_sha256":release_closure.sha(data),"dpi":DPI,
                  "rendered_pixels":pix.width*pix.height}
        return (reading,data),evidence


def _ink(image):
    pixels=np.asarray(image)
    counts=np.bincount(pixels.ravel(),minlength=256)
    cumulative=np.cumsum(counts);n=pixels.size
    low=int(np.searchsorted(cumulative,max(1,math.ceil(n*.01))))
    high=int(np.searchsorted(cumulative,max(1,math.ceil(n*.99))))
    contrast=high-low
    background=int(np.argmax(counts))
    threshold=max(32,round(contrast*.35))
    ink=np.abs(pixels.astype(np.int16)-background)>=threshold
    fraction=float(ink.sum()/n)
    return ink,{"grayscale_p01":low,"grayscale_p99":high,"contrast":contrast,
                "dominant_background":background,"ink_fraction":fraction,
                "foreground_threshold":threshold}


def _words(tsv,w,h,ink):
    reader=csv.DictReader(io.StringIO(tsv.decode("utf-8","strict")),delimiter='\t')
    required=["level","page_num","block_num","par_num","line_num","word_num","left","top","width","height","conf","text"]
    if reader.fieldnames!=required:raise ValueError("TSV OCR no verificable.")
    rows=list(reader)
    if len(rows)>1000 or any(None in r or any(v is None for v in r.values()) for r in rows):raise ValueError("Resultado OCR demasiado complejo.")
    words=[];groups=set();mask=np.zeros((h,w),dtype=bool)
    for r in rows:
        if r.get("level")!="5":continue
        if r.get("page_num")!="1":return {"status":"ocr_invalid_word_evidence"}
        text=r.get("text")
        if not text:continue
        if not native.literal(text,160):return {"status":"ocr_uncomparable_text"}
        x,y,ww,hh=(int(r[k]) for k in ("left","top","width","height"))
        confidence=float(r["conf"])
        if (not math.isfinite(confidence) or not 0<=confidence<=100 or ww<=0 or hh<=0
                or x<0 or y<0 or x+ww>w or y+hh>h):
            return {"status":"ocr_invalid_word_evidence"}
        groups.add((r["block_num"],r["par_num"],r["line_num"]))
        words.append({"text":text,"bbox_px":[x,y,x+ww,y+hh],"confidence":confidence,
                      "height_px":hh,"width_per_character_px":ww/len(text)})
        mask[y:y+hh,x:x+ww]=True
    if not words:return {"status":"ocr_no_visible_text"}
    if len(words)>20 or sum(len(v["text"]) for v in words)>256 or len(groups)!=1:
        return {"status":"ocr_ambiguous_text"}
    text=" ".join(word["text"] for word in words)
    covered=float(np.count_nonzero(ink&mask)/max(1,int(ink.sum())))
    metrics={"text":text,"words":words,"minimum_confidence":min(v["confidence"] for v in words),
             "mean_confidence":sum(v["confidence"] for v in words)/len(words),
             "ink_in_word_boxes_fraction":round(covered,6)}
    if any(v["bbox_px"][0]<EDGE_MARGIN or v["bbox_px"][1]<EDGE_MARGIN or
           w-v["bbox_px"][2]<EDGE_MARGIN or h-v["bbox_px"][3]<EDGE_MARGIN for v in words):
        return {"status":"ocr_partial_box_evidence",**metrics}
    if any(v["height_px"]<MIN_WORD_HEIGHT or v["width_per_character_px"]<MIN_CHAR_WIDTH for v in words):
        return {"status":"ocr_text_too_small",**metrics}
    if metrics["minimum_confidence"]<MIN_CONF or metrics["mean_confidence"]<MIN_MEAN_CONF:
        return {"status":"ocr_low_confidence",**metrics}
    if covered<MIN_WORD_COVERAGE:
        return {"status":"ocr_insufficient_ink_coverage",**metrics}
    return {"status":"ocr_readable_candidate",**metrics}


def observe(blob,binding,binary,language,remaining):
    data,evidence=_render(blob,binding,remaining)
    if data is None:return evidence
    image,png=data
    ink,metrics=_ink(image);evidence.update(metrics)
    if metrics["contrast"]<MIN_CONTRAST or metrics["ink_fraction"]<MIN_INK_COVERAGE or metrics["ink_fraction"]>MAX_INK_COVERAGE:
        return {"status":"ocr_insufficient_visible_ink",**evidence}
    try:
        tsv=_capture([binary,"stdin","stdout","--dpi",str(DPI),"-l",language,"--psm","7","--oem","1","tsv"],
                     png,OCR_SECONDS,OCR_STDOUT)
        result=_words(tsv,image.width,image.height,ink)
        return {"ocr_tsv_sha256":release_closure.sha(tsv),**evidence,**result}
    except (UnicodeError,ValueError,TimeoutError,OSError,subprocess.TimeoutExpired,KeyError,TypeError,csv.Error):
        return {"status":"ocr_unverified_or_timeout",**evidence}


def _classify(native_row,ocr):
    # No policy relaxation: even a perfect pixel result cannot override a
    # blocked native field or repair stale/ambiguous/mismatched evidence.
    ns=native_row["status"]
    if ocr["status"]!="ocr_readable_candidate":
        return "ocr_manual_review_required"
    actual=ocr["text"];expected=native_row["expected"]
    claimed=native_row.get("evidence",{}).get("text")
    if isinstance(claimed,str) and actual!=claimed:
        return "native_ocr_disagreement_review_required"
    target="new" if actual==expected["new_text"] else "old" if actual==expected["old_text"] else "conflict"
    if ns=="new_value_observed" and target=="new":
        return "native_new_ocr_corroborated"
    if ns=="old_value_observed" and target=="old":
        return "native_old_ocr_corroborated"
    if ns=="conflicting_value" and target=="conflict":
        return "native_and_ocr_conflicting_value_review_required"
    if ns in ("new_value_observed","old_value_observed","conflicting_value"):
        return "native_ocr_disagreement_review_required"
    if target in ("new","old"):
        return f"ocr_matches_expected_{target}_native_review_required"
    return "ocr_conflicting_visible_text_review_required"


def verify(closure_zip,files,request):
    require(isinstance(request,dict) and set(request)=={"schema","opt_in_local_ocr","language","native_proof_sha256","native_request","binding_sha256s"}
            and request["schema"]==SCHEMA and request["opt_in_local_ocr"] is True,
            "Se requiere autorización explícita de OCR local y vínculo a prueba nativa exacta.")
    require(isinstance(request["language"],str) and request["language"] in LANGUAGES and release_ledger.good_hash(request["native_proof_sha256"]),
            "Idioma OCR o huella nativa inválidos.")
    selected=request["binding_sha256s"]
    require(isinstance(selected,list) and 1<=len(selected)<=MAX_FIELDS and all(release_ledger.good_hash(s) for s in selected)
            and len(set(selected))==len(selected),"Selecciona entre 1 y 8 cajas exactas para OCR local.")
    # Recompute native proof with current policy, exact closure bytes and PDFs.
    checked=native.verify(closure_zip,files,request["native_request"])
    require(checked["proof_sha256"]==request["native_proof_sha256"],
            "Prueba nativa obsoleta o política cambió; verifica nuevamente antes de OCR.")
    by_id={r["binding"]["binding_sha256"]:r for r in checked["fields"]}
    require(set(selected)<=by_id.keys(),"Vínculos OCR no pertenecen a la prueba nativa.")
    binary,engine=_engine(request["language"]);files_by_name=dict(files);remaining=MAX_TOTAL_PIXELS;results=[]
    for key in selected:
        row=by_id[key];b=row["binding"];data=files_by_name.get(b["pdf_file"])
        if data is None or row.get("actual_pdf_sha256")!=b["pdf_sha256"] or release_closure.sha(data)!=b["pdf_sha256"]:
            ocr={"status":"source_unverified"}
        elif not binary:ocr={"status":engine["status"]}
        else:
            try:ocr=observe(data,b,binary,request["language"],remaining)
            except (ValueError,RuntimeError,TypeError,KeyError,IndexError,OverflowError,OSError):
                ocr={"status":"ocr_raster_unverified"}
        remaining-=ocr.get("rendered_pixels",0)
        results.append({"binding":b,"native_status":row["status"],"native_evidence_sha256":release_closure.digest(row["evidence"]),"native_observed_text":row["evidence"].get("text"),
                        "expected":row["expected"],"ocr":ocr,"status":_classify(row,ocr)})
    out={"schema":"pdf-field-ocr-corroboration-evidence/v1","status":"ocr_corroboration_recorded_review_required",
         "professional_approval":False,"whole_drawing_content_verified":False,"native_policy_overridden":False,
         "source_bindings":{"native_proof_sha256":checked["proof_sha256"],**checked["source_bindings"],
                            "ocr_request_sha256":release_closure.digest(request)},
         "native_proof_status":checked["status"],"engine":engine,"thresholds":THRESHOLDS,
         "selected_fields":len(results),"unselected_native_fields":len(checked["fields"])-len(results),
         "rendered_pixels":MAX_TOTAL_PIXELS-remaining,"fields":results,
         "counts":{"native_new_ocr_corroborated":sum(r["status"]=="native_new_ocr_corroborated" for r in results),
                   "native_old_ocr_corroborated":sum(r["status"]=="native_old_ocr_corroborated" for r in results),
                   "manual_review_required":sum(r["status"] not in ("native_new_ocr_corroborated","native_old_ocr_corroborated") for r in results)},
         "limitations":["OCR local optativo de píxeles únicamente, sin buscar ni inferir contenido, en cajas exactas y presupuesto fijo. No se elige orientación o idioma automáticamente ni se da texto esperado a Tesseract.",
                        "Coincidencia OCR independiente no reemplaza estados nativos ocultos, ambiguos, no soportados o conflictivos; toda discrepancia y evidencia débil exige revisión. La confianza OCR es heurística, no probabilidad calibrada.",
                        "No prueba geometría, correspondencia PDF/DXF, identidad profesional, normativa ni aprobación. No se guardan imágenes ni PDF entre peticiones."]}
    out["ocr_evidence_sha256"]=release_closure.digest(out)
    return out
