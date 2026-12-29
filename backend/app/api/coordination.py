import json
from pathlib import PurePath

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.coordination import Document, review_package

router = APIRouter()
MAX_FILES = 24
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024


@router.post('/review')
async def review(files: list[UploadFile] = File(...), manifest: str = Form(...)):
    """Review an explicitly scoped PDF package without retaining its bytes."""
    try:
        config = json.loads(manifest)
        if not isinstance(config, dict):
            raise ValueError('Manifiesto inválido.')
        disciplines = config.get('disciplines')
        expected = config.get('expected')
        ocr = config.get('ocr', False)
        corrections = config.get('corrections', [])
        if type(ocr) is not bool or not isinstance(corrections, list):
            raise ValueError('OCR o correcciones inválidos.')
        if (not isinstance(disciplines, list) or not isinstance(expected, list)
                or len(disciplines) != len(files) or not all(isinstance(v, str) for v in disciplines + expected)):
            raise ValueError('Declara una especialidad por archivo y el alcance esperado.')
        if not 1 <= len(files) <= MAX_FILES:
            raise ValueError(f'Adjunta entre 1 y {MAX_FILES} archivos PDF.')
        docs, total = [], 0
        for file, discipline in zip(files, disciplines):
            name = PurePath(file.filename or '').name
            if not name or not name.lower().endswith('.pdf'):
                raise ValueError('Solo se admiten archivos PDF.')
            blob = await file.read(MAX_FILE_BYTES + 1)
            total += len(blob)
            if len(blob) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
                raise HTTPException(413, 'Límite: 15 MB por archivo y 50 MB por paquete.')
            docs.append(Document(name, discipline, blob))
        return await run_in_threadpool(review_package, docs, expected, ocr, corrections)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, 'No se pudo interpretar el paquete PDF. Verifica que los archivos sean válidos.') from exc
    finally:
        for file in files:
            await file.close()
