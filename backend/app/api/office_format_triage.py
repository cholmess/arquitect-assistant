"""One bounded source, read-only inventory and explicit mapping check."""
import json
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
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
