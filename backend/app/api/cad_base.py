import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.cad_base import MAX_DXF,inventory,cad_catalog,export_cad_package,cad_schedule_proposal,cad_schedule_export
from app.core.anchor_drafting import make_overlay

router=APIRouter()

async def read_cad(file):
    data=await file.read(MAX_DXF+1)
    if len(data)>MAX_DXF:raise HTTPException(413,'Máximo 15 MB de DXF.')
    return PurePath(file.filename or '').name,data

@router.post('/inventory')
async def cad_inventory(file:UploadFile=File(...)):
    try:
        _,data=await read_cad(file)
        return await run_in_threadpool(inventory,data)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/catalog')
async def cad_room_catalog(file:UploadFile=File(...),manifest:str=Form(...)):
    try:
        name,data=await read_cad(file)
        return await run_in_threadpool(cad_catalog,name,data,json.loads(manifest))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo obtener catálogo CAD.') from exc
    finally:await file.close()

def propose(name,data,config,rules):
    return make_overlay(cad_catalog(name,data,config),rules)

@router.post('/propose')
async def cad_propose(file:UploadFile=File(...),manifest:str=Form(...),rules:str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,data=await read_cad(file)
        return await run_in_threadpool(propose,name,data,json.loads(manifest),json.loads(rules))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo proponer colocaciones CAD.') from exc
    finally:await file.close()

@router.post('/export')
async def cad_export(file:UploadFile=File(...),manifest:str=Form(...),rules:str=Form(...),confirmation_sha256:str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,data=await read_cad(file)
        result=await run_in_threadpool(export_cad_package,name,data,json.loads(manifest),json.loads(rules),confirmation_sha256)
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-cad-documentales.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo producir copia CAD.') from exc
    finally:await file.close()

async def schedule_args(file,manifest,schedule,templates):
    name,data=await read_cad(file)
    rows=await schedule.read(512*1024+1);temp=await templates.read(256*1024+1)
    if len(rows)>512*1024 or len(temp)>256*1024:raise HTTPException(413,'Cuadro o plantilla demasiado extensos.')
    return name,data,json.loads(manifest),rows,json.loads(temp)

@router.post('/schedule/propose')
async def cad_schedule_preview(file:UploadFile=File(...),manifest:str=Form(...),schedule:UploadFile=File(...),templates:UploadFile=File(...)):
    try:
        args=await schedule_args(file,manifest,schedule,templates)
        return await run_in_threadpool(cad_schedule_proposal,*args)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo generar propuesta por cuadro CAD.') from exc
    finally:
        for f in (file,schedule,templates):await f.close()

@router.post('/schedule/export')
async def cad_schedule_generate(file:UploadFile=File(...),manifest:str=Form(...),schedule:UploadFile=File(...),templates:UploadFile=File(...),confirmation_sha256:str=Form(...)):
    try:
        args=await schedule_args(file,manifest,schedule,templates)
        data=await run_in_threadpool(cad_schedule_export,*args,confirmation_sha256)
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-cad-cuadro.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo generar cuadro CAD.') from exc
    finally:
        for f in (file,schedule,templates):await f.close()


@router.post('/overlay/preview')
async def direct_overlay_preview(file:UploadFile=File(...),spec:UploadFile=File(...),unit:str=Form(...),level:str=Form(...),confirm_coordinates:bool=Form(...)):
    from app.core.cad_base import cad_overlay_preview
    try:
        name,data=await read_cad(file);raw=await spec.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise HTTPException(413,'Contrato demasiado extenso.')
        return await run_in_threadpool(cad_overlay_preview,name,data,unit,level,json.loads(raw),confirm_coordinates)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo preparar superposición CAD.') from exc
    finally:
        await file.close();await spec.close()


@router.post('/overlay/export')
async def direct_overlay_export(file:UploadFile=File(...),spec:UploadFile=File(...),unit:str=Form(...),level:str=Form(...),confirm_coordinates:bool=Form(...),confirmation_sha256:str=Form(...)):
    from app.core.cad_base import cad_overlay_export
    try:
        name,data=await read_cad(file);raw=await spec.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise HTTPException(413,'Contrato demasiado extenso.')
        result=await run_in_threadpool(cad_overlay_export,name,data,unit,level,json.loads(raw),confirm_coordinates,confirmation_sha256)
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-cad-contrato.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo exportar contrato CAD.') from exc
    finally:
        await file.close();await spec.close()
