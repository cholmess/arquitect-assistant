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


async def _read_preview_pdf(file):
    if not (file.filename or '').lower().endswith('.pdf'):
        raise HTTPException(422, 'Solo se admiten PDF.')
    blob = await file.read(MAX_FILE_BYTES + 1)
    if len(blob) > MAX_FILE_BYTES:
        raise HTTPException(413, 'Límite de 15 MB por PDF.')
    return blob


@router.post('/alignment/preview')
async def alignment_preview(file: UploadFile = File(...), page: int = Form(...)):
    from app.core.coordination_alignment import render_preview
    try:
        data = await _read_preview_pdf(file)
        preview = await run_in_threadpool(render_preview, data, page)
        return preview.payload()
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudo renderizar esta página PDF.') from exc
    finally:
        await file.close()


@router.post('/alignment/overlay')
async def alignment_overlay(base: UploadFile = File(...), moving: UploadFile = File(...), manifest: str = Form(...)):
    from app.core.coordination_alignment import render_preview, overlay_previews
    try:
        config = json.loads(manifest)
        if not isinstance(config,dict) or any(type(config.get(k)) is not int for k in ('base_page','moving_page')):
            raise ValueError('Selecciona las páginas a comparar.')
        base_bytes, moving_bytes = await _read_preview_pdf(base), await _read_preview_pdf(moving)
        def process():
            a = render_preview(base_bytes,config['base_page'])
            b = render_preview(moving_bytes,config['moving_page'])
            return overlay_previews(a,b,config.get('base_anchors'),config.get('moving_anchors'),config.get('base_fingerprint'),config.get('moving_fingerprint'))
        return await run_in_threadpool(process)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudo comparar este par de páginas PDF.') from exc
    finally:
        await base.close()
        await moving.close()


@router.post('/editions/compare')
async def editions_compare(baseline: list[UploadFile] = File(...), current: list[UploadFile] = File(...),
                           manifest: str = Form(...)):
    from app.core.coordination_editions import compare_editions
    try:
        config = json.loads(manifest)
        if not isinstance(config, dict):
            raise ValueError('Manifiesto inválido.')
        expected, ocr = config.get('expected'), config.get('ocr', False)
        if not isinstance(expected, list) or not all(isinstance(x, str) for x in expected) or type(ocr) is not bool:
            raise ValueError('Declara el alcance de las dos emisiones.')
        total = 0
        async def documents(files, disciplines):
            nonlocal total
            if not 1 <= len(files) <= MAX_FILES or not isinstance(disciplines, list) or len(disciplines) != len(files) or not all(isinstance(x, str) for x in disciplines):
                raise ValueError('Declara una especialidad por archivo en cada emisión.')
            docs = []
            for file, discipline in zip(files, disciplines):
                name = PurePath(file.filename or '').name
                if not name.lower().endswith('.pdf'):
                    raise ValueError('Solo se admiten PDF.')
                data = await _read_preview_pdf(file)
                total += len(data)
                if total > MAX_TOTAL_BYTES:
                    raise HTTPException(413, 'Límite de 50 MB entre ambas emisiones.')
                docs.append(Document(name, discipline, data))
            return docs
        before = await documents(baseline, config.get('baseline_disciplines'))
        after = await documents(current, config.get('current_disciplines'))
        return await run_in_threadpool(compare_editions, before, after, expected,
                                       config.get('baseline_corrections'), config.get('current_corrections'), ocr)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudieron comparar las emisiones PDF.') from exc
    finally:
        for file in baseline + current:
            await file.close()
