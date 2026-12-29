"""One bounded source, read-only inventory and explicit mapping check."""
import json
from fastapi import APIRouter,File,Form,HTTPException,UploadFile,Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.core.cad_execution import run as execute
from app.core.office_format_triage import MAX_SELECTION
from app.core.release_closure import MAX_BYTES
from app.api.release_closure import unique_dict

router=APIRouter()

@router.post("/inspect")
async def inspect(source:UploadFile=File(...),selection:str=Form("{}")):
    try:
        blob=await source.read(MAX_BYTES+1)
        if not 0<len(blob)<=MAX_BYTES or len(selection.encode())>MAX_SELECTION:raise HTTPException(413,"Fuente o selección supera límite de triage.")
        def reject(_):raise ValueError("Constante no admitida.")
        selected=json.loads(selection,object_pairs_hook=unique_dict,parse_constant=reject)
        result=await run_in_threadpool(execute,"office_format_triage",{"name":source.filename,"selection":selected},[blob])
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise HTTPException(422,str(exc) or "Selección de triage no admitida.") from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar el inventario de sólo lectura.") from exc
    finally:await source.close()

@router.post("/derive")
async def derive(source:UploadFile=File(...),selection:str=Form(...)):
    try:
        blob=await source.read(MAX_BYTES+1)
        if not 0<len(blob)<=MAX_BYTES or len(selection.encode())>MAX_SELECTION:raise HTTPException(413,"Fuente o selección supera límite de derivación.")
        def reject(_):raise ValueError("Constante no admitida.")
        selected=json.loads(selection,object_pairs_hook=unique_dict,parse_constant=reject)
        result=await run_in_threadpool(execute,"office_literal_register",{"name":source.filename,"selection":selected},[blob])
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise HTTPException(422,str(exc) or "Selección literal no admitida.") from exc
    except Exception as exc:raise HTTPException(422,"No se pudo derivar el alcance literal.") from exc
    finally:await source.close()

@router.post("/reverify")
async def reverify(source:UploadFile=File(...),derivative:UploadFile=File(...),proof:UploadFile=File(...)):
    from app.core.office_literal_reverify import MAX_PROOF
    from app.core.office_literal_register import MAX_CSV
    try:
        blobs=[]
        for upload,cap in ((source,MAX_BYTES),(derivative,MAX_CSV),(proof,MAX_PROOF)):
            blob=await upload.read(cap+1)
            if not 0<len(blob)<=cap:raise HTTPException(413,"Archivo supera límite de reverificación.")
            blobs.append(blob)
        result=await run_in_threadpool(execute,"office_literal_reverify",{"source_name":source.filename,"derivative_name":derivative.filename},blobs)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise HTTPException(422,str(exc) or "Reverificación no admitida.") from exc
    except Exception as exc:raise HTTPException(422,"No se pudo reverificar la procedencia literal.") from exc
    finally:
        for upload in (source,derivative,proof):await upload.close()

@router.post('/mapping-candidates')
async def mapping_candidates(request:Request, source:UploadFile=File(...),selection:str=Form(...)):
    from app.core.office_mapping_candidates import MAX_SELECTION
    try:
        items=(await request.form()).multi_items()
        if len(items)!=2 or {k for k,_ in items}!={'source','selection'}:raise HTTPException(422,'Fuente y solicitud exactas requeridas, sin duplicados.')
        blob=await source.read(MAX_BYTES+1)
        if not 0<len(blob)<=MAX_BYTES or len(selection.encode())>MAX_SELECTION:raise HTTPException(413,'Fuente o selección excede límite.')
        def reject(_):raise ValueError('Constante no admitida.')
        selected=json.loads(selection,object_pairs_hook=unique_dict,parse_constant=reject)
        result=await run_in_threadpool(execute,'office_mapping_candidates',{'name':source.filename,'selection':selected},[blob])
        return JSONResponse(result,headers={'Cache-Control':'no-store'})
    except HTTPException:raise
    except (ValueError,TypeError,UnicodeError,KeyError,AttributeError,RecursionError) as exc:raise HTTPException(422,str(exc) or 'Solicitud de candidatos inválida.') from exc
    finally:await source.close()
