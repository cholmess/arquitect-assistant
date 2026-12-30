from fastapi import APIRouter, File, UploadFile, HTTPException, Form
from starlette.concurrency import run_in_threadpool
import time
import os
from typing import Optional

from app.core.cip_execution import execute,CIPBusy
from app.core.config import settings

router = APIRouter()


def size_error():
    return f"Archivo demasiado grande. Tamaño máximo: {settings.max_file_size / (1024*1024):.1f}MB"


def busy_error(exc):
    return HTTPException(429,str(exc),headers={'Retry-After':'5'})


@router.post("/certificate", response_model=dict)
async def upload_certificate(
    file: UploadFile = File(...),
    floors: Optional[int] = Form(default=None),
    zone_type: Optional[str] = Form(default=None),
    min_dwelling_area: Optional[float] = Form(default=None),
    floor_height_m: Optional[float] = Form(default=None)
):
    """Sube y procesa un Certificado de Informaciones Previas."""
    start_time = time.time()
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="No se proporcionó ningún archivo")
        extension = os.path.splitext(file.filename)[1].lower()
        if extension not in settings.allowed_extensions:
            raise HTTPException(status_code=400, detail=f"Formato de archivo no permitido. Extensiones permitidas: {settings.allowed_extensions}")
        file_content = await file.read(settings.max_file_size+1)
        if len(file_content) > settings.max_file_size:
            raise HTTPException(status_code=400, detail=size_error())
        result=await run_in_threadpool(execute,'extract',file_content,extension)
        return {
            "success": True,
            "message": "Certificado procesado exitosamente",
            "certificate_data": result['certificate_data'],
            "processing_time": time.time() - start_time,
            "parameters": {key: value for key, value in {"floors": floors, "zone_type": zone_type, "min_dwelling_area": min_dwelling_area, "floor_height_m": floor_height_m}.items() if value is not None}
        }
    except HTTPException:
        raise
    except CIPBusy as exc:
        raise busy_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error procesando el archivo: {str(exc)}") from exc
    finally:
        await file.close()


@router.post("/validate-format", response_model=dict)
async def validate_certificate_format(file: UploadFile = File(...)):
    """Valida si un archivo corresponde a un Certificado de Informaciones Previas válido."""
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="No se proporcionó ningún archivo")
        extension=next((ext for ext in ('.pdf','.jpg','.jpeg','.png') if file.filename.lower().endswith(ext)),'')
        # Keep the legacy supported-format response and validation contract.
        if extension not in ('.pdf','.jpg','.jpeg','.png'):
            return {"valid": False,"message": "Formato de archivo no soportado","supported_formats": settings.allowed_extensions}
        file_content = await file.read(settings.max_file_size+1)
        if len(file_content)>settings.max_file_size:
            return {'valid':False,'message':f'Error validando archivo: {size_error()}'}
        result=await run_in_threadpool(execute,'validate',file_content,extension)
        is_valid=result['valid']
        return {
            "valid": is_valid,
            "message": "Formato válido" if is_valid else "No parece ser un Certificado de Informaciones Previas",
            "preview_data": result['preview_data'] if is_valid else {}
        }
    except CIPBusy as exc:
        raise busy_error(exc) from exc
    except Exception as exc:
        return {"valid": False,"message": f"Error validando archivo: {str(exc)}"}
    finally:
        await file.close()


@router.get("/supported-formats")
async def get_supported_formats():
    return {
        "supported_formats": settings.allowed_extensions,
        "max_file_size_mb": settings.max_file_size / (1024 * 1024),
        "description": "Se aceptan Certificados de Informaciones Previas en formato PDF o imagen"
    }
