"""Bounded read-only release ledger endpoints."""
import csv
import hashlib
import json
import zipfile
from fastapi import APIRouter, File, HTTPException, UploadFile, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core import release_ledger as ledger, issue_gate
from app.core.cad_execution import run as execute

router = APIRouter()

async def read(f, limit):
    b = await f.read(limit + 1)
    if len(b) > limit:
        raise HTTPException(413, "Archivo excede el límite.")
    return b

@router.post("/template")
async def template(closure: UploadFile = File(...)):
    try:
        return await run_in_threadpool(execute, "release_ledger_template", {}, [await read(closure, ledger.MAX_ZIP)])
    except HTTPException:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError, zipfile.BadZipFile, csv.Error) as exc:
        raise HTTPException(422, str(exc) or "Recibo de cierre no verificable.") from exc
    finally:
        await closure.close()

@router.post("/build")
async def build(closure: UploadFile = File(...), gate: UploadFile = File(...),
                register: UploadFile = File(...), mapping: UploadFile = File(...)):
    try:
        inputs = [await read(closure, ledger.MAX_ZIP), await read(gate, ledger.MAX_JSON),
                  await read(register, issue_gate.MAX_CSV), await read(mapping, ledger.MAX_MAPPING)]
        return await run_in_threadpool(execute, "release_ledger_build", {}, inputs)
    except HTTPException:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError, zipfile.BadZipFile, csv.Error) as exc:
        raise HTTPException(422, str(exc) or "Evidencias no verificables.") from exc
    finally:
        for f in (closure, gate, register, mapping):
            await f.close()

@router.post("/review-package")
async def review_package(request: Request, closure: UploadFile = File(...), gate: UploadFile = File(...),
                         register: UploadFile = File(...), mapping: UploadFile = File(...),
                         ledger_json: UploadFile = File(...)):
    from app.core.release_review_package import LIMITS
    uploads=(closure,gate,register,mapping,ledger_json)
    try:
        form=await request.form()
        entries=form.multi_items()
        wanted=dict(zip(("closure","gate","register","mapping","ledger_json"),uploads))
        if len(entries)!=len(wanted) or any(name not in wanted or value is not wanted[name] for name,value in entries):
            raise HTTPException(422,"Se requieren sólo los cinco archivos exactos, sin duplicados.")
        blobs=[await read(f,bound) for f,bound in zip(uploads,LIMITS)]
        package=await run_in_threadpool(execute,"release_ledger_review_package",{},blobs)
        return Response(package,media_type="application/zip",headers={
            "Content-Disposition":'attachment; filename="paquete-revision-documental.zip"',
            "Cache-Control":"no-store",
            "X-Review-Package-SHA256":hashlib.sha256(package).hexdigest(),
            "X-Review-Ledger-SHA256":hashlib.sha256(blobs[-1]).hexdigest(),
        })
    except HTTPException:
        raise
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,zipfile.BadZipFile,csv.Error) as exc:
        raise HTTPException(422,str(exc) or "Paquete de revisión no verificable.") from exc
    finally:
        for f in uploads:await f.close()

@router.post("/review-archive-replay")
async def review_archive_replay(request: Request, archive: UploadFile = File(...)):
    from app.core.release_review_archive import MAX_ARCHIVE
    try:
        items=(await request.form()).multi_items()
        if len(items)!=1 or items[0][0]!="archive" or items[0][1] is not archive:
            raise HTTPException(422,"Sólo se admite un ZIP exacto.")
        result=await run_in_threadpool(execute,"release_review_archive_replay",{},[await read(archive,MAX_ARCHIVE)])
        return Response(json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False),media_type="application/json",headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,zipfile.BadZipFile,csv.Error) as exc:
        raise HTTPException(422,str(exc) or "Paquete no verificable.") from exc
    finally:await archive.close()

async def _document_review(request,archive,declarations=None):
    from app.core.release_review_archive import MAX_ARCHIVE
    from app.core.document_review_declarations import MAX_DECLARATIONS
    wanted={'archive':archive} if declarations is None else {'archive':archive,'declarations':declarations}
    try:
        entries=(await request.form()).multi_items()
        if len(entries)!=len(wanted) or any(n not in wanted or f is not wanted[n] for n,f in entries):
            raise HTTPException(422,'Archivos exactos de revisión requeridos, sin duplicados.')
        blobs=[await read(archive,MAX_ARCHIVE)]
        if declarations is not None:blobs.append(await read(declarations,MAX_DECLARATIONS))
        result=await run_in_threadpool(execute,'document_review_template' if declarations is None else 'document_review_build',{},blobs)
        return Response(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False),media_type='application/json',headers={'Cache-Control':'no-store'})
    except HTTPException:raise
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,zipfile.BadZipFile,csv.Error) as exc:
        raise HTTPException(422,str(exc) or 'Declaraciones no verificables.') from exc
    finally:
        for f in wanted.values():await f.close()

@router.post('/document-review-template')
async def document_review_template(request:Request,archive:UploadFile=File(...)):
    return await _document_review(request,archive)

@router.post('/document-review-build')
async def document_review_build(request:Request,archive:UploadFile=File(...),declarations:UploadFile=File(...)):
    return await _document_review(request,archive,declarations)
