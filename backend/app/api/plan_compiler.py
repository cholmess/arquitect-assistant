import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.plan_compiler import MAX_FILE,MAX_TOTAL,compile_plans

router=APIRouter()

@router.post('/generate')
async def generate(files: list[UploadFile]=File(...),manifest: str=Form(...)):
    try:
        if not 1<=len(files)<=6:raise ValueError('Máximo seis modelos IFC.')
        docs=[];size=0
        for f in files:
            name=PurePath(f.filename or '').name
            blob=await f.read(MAX_FILE+1);size+=len(blob)
            if len(blob)>MAX_FILE or size>MAX_TOTAL:raise HTTPException(413,'Máximo 16 MB por IFC, 60 MB totales.')
            docs.append((name,blob))
        result=await run_in_threadpool(compile_plans,docs,json.loads(manifest))
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="planos-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo compilar el paquete de planos.') from exc
    finally:
        for f in files:await f.close()


async def read_contract(spec):
    data=await spec.read(2*1024*1024+1)
    if len(data)>2*1024*1024:raise HTTPException(413,'Máximo 2 MB de contrato documental.')
    return json.loads(data)


@router.post('/contract/preview')
async def contract_preview(spec: UploadFile=File(...)):
    from app.core.draft_contract import preview_spec
    try:
        return await run_in_threadpool(preview_spec,await read_contract(spec))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'Contrato documental inválido.') from exc
    finally:await spec.close()


@router.post('/contract/generate')
async def contract_generate(spec: UploadFile=File(...),confirmed_sha256: str=Form(...)):
    from app.core.draft_contract import generate_spec
    try:
        data=await run_in_threadpool(generate_spec,await read_contract(spec),confirmed_sha256)
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="planos-contrato-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo producir el paquete del contrato.') from exc
    finally:await spec.close()


@router.post('/contract/preview-sheet')
async def contract_preview_sheet(spec: UploadFile=File(...),level: str=Form(...),discipline: str=Form(...),confirmed_sha256: str=Form(...)):
    from app.core.draft_contract import preview_sheet
    try:
        data=await run_in_threadpool(preview_sheet,await read_contract(spec),level,discipline,confirmed_sha256)
        return Response(data,media_type='image/png',headers={'Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo generar la vista previa.') from exc
    finally:await spec.close()


@router.post('/contract/compare')
async def contract_compare(baseline: UploadFile=File(...),current: UploadFile=File(...)):
    from app.core.draft_contract import compare_contracts
    try:
        return await run_in_threadpool(compare_contracts,await read_contract(baseline),await read_contract(current))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudieron comparar contratos.') from exc
    finally:
        await baseline.close();await current.close()


@router.post('/contract/regenerate')
async def contract_regenerate(baseline: UploadFile=File(...),current: UploadFile=File(...),confirmed_diff_sha256: str=Form(...)):
    from app.core.draft_contract import regenerate_contract
    try:
        data=await run_in_threadpool(regenerate_contract,await read_contract(baseline),await read_contract(current),confirmed_diff_sha256)
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="delta-docs-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudieron regenerar las láminas.') from exc
    finally:
        await baseline.close();await current.close()
