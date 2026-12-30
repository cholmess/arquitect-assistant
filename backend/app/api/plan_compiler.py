import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile,Request
from fastapi.responses import Response
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartException
from python_multipart.exceptions import MultipartParseError
from starlette.concurrency import run_in_threadpool
from app.core.plan_compiler import MAX_FILE,MAX_TOTAL,compile_plans

router=APIRouter()


class NativeReissueRoute(APIRoute):
    """Retain the declared 2 MiB native-reissue manifest contract only here.

    Patched Starlette defaults to 1 MiB for each non-file multipart part.
    Parse once with the route's explicit cap; Request.form caches the result
    for FastAPI's standard argument handling. The outer upload admission
    middleware still limits total body bytes and concurrency before parsing.
    """
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def bounded_manifest(request: Request):
            try:
                form = await request.form(max_part_size=2 * 1024 * 1024)
            except StarletteHTTPException:
                raise
            except (MultiPartException, MultipartParseError) as exc:
                raise HTTPException(400, 'Formulario de reemisión inválido.') from exc
            try:
                return await handler(request)
            finally:
                # Also cover errors before FastAPI's argument handling starts.
                await form.close()

        return bounded_manifest


_native_reissue_router = APIRouter(route_class=NativeReissueRoute)

async def read_native_template(upload):
    if upload is None:return None
    from app.core.cad_base import MAX_DXF
    try:
        blob=await upload.read(MAX_DXF+1)
        if len(blob)>MAX_DXF:raise HTTPException(413,'Máximo 15 MB de DXF plantilla.')
        return blob
    finally:await upload.close()

@router.post('/generate')
async def generate(files: list[UploadFile]=File(...),manifest: str=Form(...),native_template: UploadFile|None=File(None)):
    try:
        if not 1<=len(files)<=6:raise ValueError('Máximo seis modelos IFC.')
        docs=[];size=0
        for f in files:
            name=PurePath(f.filename or '').name
            blob=await f.read(MAX_FILE+1);size+=len(blob)
            if len(blob)>MAX_FILE or size>MAX_TOTAL:raise HTTPException(413,'Máximo 16 MB por IFC, 60 MB totales.')
            docs.append((name,blob))
        result=await run_in_threadpool(compile_plans,docs,json.loads(manifest),native_template_blob=await read_native_template(native_template))
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="planos-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo compilar el paquete de planos.') from exc
    finally:
        for f in files:await f.close()
        if native_template is not None:await native_template.close()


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


async def get_order(baseline,order,commands,revision,source_ref):
    from app.core.change_order import make_controlled_order
    if bool(order)==bool(commands):
        raise ValueError('Proporciona orden JSON o instrucciones controladas, no ambas.')
    if order:
        if len(order)>256*1024:raise ValueError('Orden JSON demasiado grande.')
        return json.loads(order)
    return await run_in_threadpool(make_controlled_order,baseline,revision,source_ref,commands)


@router.post('/order/preview')
async def order_preview(baseline: UploadFile=File(...),order: str=Form(''),commands: str=Form(''),revision: str=Form(''),source_ref: str=Form('')):
    from app.core.change_order import apply_order
    try:
        base=await read_contract(baseline)
        resolved=await get_order(base,order,commands,revision,source_ref)
        return await run_in_threadpool(apply_order,base,resolved)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo interpretar la orden documental.') from exc
    finally:await baseline.close()


@router.post('/order/import-preview')
async def imported_order_preview(request: Request,baseline: UploadFile=File(...),order_file: UploadFile=File(...),
                                 baseline_sha256: str=Form(...),order_sha256: str=Form(...)):
    """Strict raw selected-order review, deliberately no derivative/export."""
    from app.core.imported_change_order import review,BASE_CAP,ORDER_CAP
    from app.core.local_agent_jsonrpc import ident
    try:
        parts=await request.form()
        if sorted(k for k,_ in parts.multi_items())!=["baseline","baseline_sha256","order_file","order_sha256"]:
            raise ValueError("Campos de importación ambiguos.")
        base_raw=await baseline.read(BASE_CAP+1);order_raw=await order_file.read(ORDER_CAP+1)
        if len(base_raw)>BASE_CAP or len(order_raw)>ORDER_CAP:raise HTTPException(413,'Contrato máximo 2 MB y orden máximo 256 KiB.')
        body,_,_,_=await run_in_threadpool(review,base_raw,order_raw,baseline_sha256,order_sha256)
        return Response(body,media_type='application/json',headers={'Cache-Control':'no-store','X-Order-Review-SHA256':ident(body)['sha256']})
    except HTTPException:raise
    except (ValueError,TypeError,KeyError,UnicodeError,OverflowError,RecursionError) as exc:
        raise HTTPException(422,'Orden importada inválida, obsoleta o no controlada; revisa los dos archivos exactos.') from exc
    except Exception as exc:raise HTTPException(422,'No se pudo revisar la orden importada.') from exc
    finally:await baseline.close();await order_file.close()


@router.post('/order/import-export')
async def imported_order_export(request: Request,baseline: UploadFile=File(...),order_file: UploadFile=File(...),
                                baseline_sha256: str=Form(...),order_sha256: str=Form(...),preview_sha256: str=Form(...),
                                confirmation_sha256: str=Form(...),confirm_documentary_copy: str=Form(...)):
    from app.core.imported_change_order import BASE_CAP,ORDER_CAP,valid_transport
    from app.core.cad_execution import run
    from app.core.local_agent_jsonrpc import ident
    try:
        parts=await request.form();keys=['baseline','baseline_sha256','order_file','order_sha256','preview_sha256','confirmation_sha256','confirm_documentary_copy']
        if sorted(k for k,_ in parts.multi_items())!=sorted(keys) or confirm_documentary_copy!='true':raise ValueError('Confirmación explícita requerida.')
        a=await baseline.read(BASE_CAP+1);b=await order_file.read(ORDER_CAP+1)
        if len(a)>BASE_CAP or len(b)>ORDER_CAP:raise HTTPException(413,'Contrato máximo 2 MB y orden máximo 256 KiB.')
        opts={'baseline_sha256':baseline_sha256,'order_sha256':order_sha256,'preview_sha256':preview_sha256,
              'confirmation_sha256':confirmation_sha256,'confirm_documentary_copy':True}
        if not valid_transport(opts,[len(a),len(b)]):raise ValueError('Orden fuera de límites.')
        frame=await run_in_threadpool(run,'imported_order_export',opts,[a,b])
        return Response(frame,media_type='application/octet-stream',headers={'Cache-Control':'no-store','X-Order-Export-SHA256':ident(frame)['sha256']})
    except HTTPException:raise
    except Exception as exc:raise HTTPException(422,'No se produjo el delta: confirma la revisión exacta vigente y verifica los archivos seleccionados.') from exc
    finally:await baseline.close();await order_file.close()


@router.post('/order/export')
async def order_export(baseline: UploadFile=File(...),order: str=Form(...),confirmation_sha256: str=Form(...)):
    from app.core.change_order import export_order
    try:
        base=await read_contract(baseline)
        resolved=await get_order(base,order,'','','')
        data=await run_in_threadpool(export_order,base,resolved,confirmation_sha256)
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="orden-documental-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo producir la orden documental.') from exc
    finally:await baseline.close()


@router.post('/overlay/preview')
async def overlay_preview(spec: UploadFile=File(...)):
    from app.core.draft_contract import preview_overlay
    try:
        return await run_in_threadpool(preview_overlay,await read_contract(spec))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'Contrato de superposición inválido.') from exc
    finally:await spec.close()


@router.post('/generate-hybrid')
async def generate_hybrid(files: list[UploadFile]=File(...),manifest: str=Form(...),spec: UploadFile=File(...),confirmed_sha256: str=Form(...),native_template: UploadFile|None=File(None)):
    try:
        if not 1<=len(files)<=6:raise ValueError('Máximo seis modelos IFC.')
        docs=[];size=0
        for f in files:
            blob=await f.read(MAX_FILE+1);size+=len(blob)
            if len(blob)>MAX_FILE or size>MAX_TOTAL:raise HTTPException(413,'Máximo 16 MB por IFC, 60 MB totales.')
            docs.append((PurePath(f.filename or '').name,blob))
        result=await run_in_threadpool(compile_plans,docs,json.loads(manifest),await read_contract(spec),confirmed_sha256,native_template_blob=await read_native_template(native_template))
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="planos-hibridos-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo compilar el paquete híbrido.') from exc
    finally:
        await spec.close()
        for f in files:await f.close()
        if native_template is not None:await native_template.close()


async def anchor_input(model,manifest):
    blob=await model.read(MAX_FILE+1)
    if len(blob)>MAX_FILE:raise HTTPException(413,'Máximo 16 MB por IFC.')
    return PurePath(model.filename or '').name,blob,json.loads(manifest)


@router.post('/anchors/catalog')
async def anchors_catalog(model: UploadFile=File(...),manifest: str=Form(...)):
    from app.core.anchor_drafting import catalog
    try:
        name,blob,config=await anchor_input(model,manifest)
        return await run_in_threadpool(catalog,name,blob,config)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo extraer catálogo de recintos IFC.') from exc
    finally:await model.close()


def anchor_proposal(name,blob,config,request):
    from app.core.anchor_drafting import catalog,make_overlay
    return make_overlay(catalog(name,blob,config),request)


@router.post('/anchors/propose')
async def anchors_propose(model: UploadFile=File(...),manifest: str=Form(...),rules: str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,blob,config=await anchor_input(model,manifest)
        return await run_in_threadpool(anchor_proposal,name,blob,config,json.loads(rules))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo proponer colocaciones.') from exc
    finally:await model.close()


def anchor_export(name,blob,config,rules,confirmation_sha256,build):
    from app.core.anchor_drafting import catalog,make_overlay
    catalogue=catalog(name,blob,config)
    proposal=make_overlay(catalogue,rules)
    if proposal['confirmation_sha256']!=confirmation_sha256:raise ValueError('Colocaciones cambiaron o no fueron confirmadas.')
    spec=proposal['overlay_contract']
    if not build:return json.dumps(spec,ensure_ascii=False,indent=2).encode()
    # The catalog and overlay are recomputed against these very source bytes.
    manifest={**config,'scale':spec['scale'],'paper':spec['paper'],'disciplines':{name:'arquitectura'},'confirm_common_coordinates':True}
    package=compile_plans([(name,blob)],manifest,spec,proposal['overlay_spec_sha256'])
    import io,zipfile
    buffer=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as old,zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
        for path in old.namelist():z.writestr(path,old.read(path))
        z.writestr('anchor-review.json',json.dumps(proposal,ensure_ascii=False,indent=2))
        from app.core.anchor_revision import baseline_recipe
        z.writestr('reissue-recipe.json',json.dumps(baseline_recipe(catalogue,config,proposal),ensure_ascii=False,indent=2))
    return buffer.getvalue()


@router.post('/anchors/export')
async def anchors_export(model: UploadFile=File(...),manifest: str=Form(...),rules: str=Form(...),confirmation_sha256: str=Form(...),build: bool=Form(False)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,blob,config=await anchor_input(model,manifest)
        result=await run_in_threadpool(anchor_export,name,blob,config,json.loads(rules),confirmation_sha256,build)
        filename='planos-anclados-borrador.zip' if build else 'overlay-contract.json'
        return Response(result,media_type='application/zip' if build else 'application/json',headers={'Content-Disposition':f'attachment; filename="{filename}"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo exportar colocaciones documentales.') from exc
    finally:await model.close()


async def schedule_inputs(model,manifest,schedule,templates):
    name,blob,config=await anchor_input(model,manifest)
    rows=await schedule.read(512*1024+1)
    template_blob=await templates.read(256*1024+1)
    if len(rows)>512*1024 or len(template_blob)>256*1024:raise HTTPException(413,'Cuadro o biblioteca demasiado extensos.')
    return name,blob,config,rows,json.loads(template_blob)


def schedule_proposal(name,blob,config,rows,templates):
    from app.core.anchor_drafting import catalog,schedule_to_rules
    return schedule_to_rules(catalog(name,blob,config),rows,templates)


@router.post('/anchors/schedule/propose')
async def anchors_schedule_propose(model: UploadFile=File(...),manifest: str=Form(...),schedule: UploadFile=File(...),templates: UploadFile=File(...)):
    try:
        inputs=await schedule_inputs(model,manifest,schedule,templates)
        return await run_in_threadpool(schedule_proposal,*inputs)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo interpretar cuadro de equipos.') from exc
    finally:
        for f in (model,schedule,templates):await f.close()


def schedule_export(name,blob,config,rows,templates,confirmation_sha256):
    from app.core.anchor_drafting import catalog,schedule_to_rules
    catalogue=catalog(name,blob,config)
    proposal=schedule_to_rules(catalogue,rows,templates)
    if proposal['confirmation_sha256']!=confirmation_sha256:raise ValueError('Cuadro o plantillas cambiaron; recalcula propuesta.')
    p=proposal['placement_proposal'];spec=p['overlay_contract']
    manifest={**config,'scale':spec['scale'],'paper':spec['paper'],'disciplines':{name:'arquitectura'},'confirm_common_coordinates':True}
    package=compile_plans([(name,blob)],manifest,spec,p['overlay_spec_sha256'])
    import io,zipfile
    buffer=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as old,zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
        for path in old.namelist():z.writestr(path,old.read(path))
        z.writestr('schedule-review.json',json.dumps(proposal,ensure_ascii=False,indent=2))
        z.writestr('source-schedule.csv',rows)
        z.writestr('placement-templates.json',json.dumps(templates,ensure_ascii=False,indent=2))
        if not proposal['schedule_blockers']:
            from app.core.anchor_revision import baseline_recipe
            z.writestr('reissue-recipe.json',json.dumps(baseline_recipe(catalogue,config,p),ensure_ascii=False,indent=2))
    return buffer.getvalue()


@router.post('/anchors/schedule/export')
async def anchors_schedule_export(model: UploadFile=File(...),manifest: str=Form(...),schedule: UploadFile=File(...),templates: UploadFile=File(...),confirmation_sha256: str=Form(...)):
    try:
        inputs=await schedule_inputs(model,manifest,schedule,templates)
        result=await run_in_threadpool(schedule_export,*inputs,confirmation_sha256)
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="planos-cuadro-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo producir cuadro de equipos.') from exc
    finally:
        for f in (model,schedule,templates):await f.close()


async def _native_reissue_previous(previous):
    from app.core.native_reissue import MAX_ARCHIVE
    data=await previous.read(MAX_ARCHIVE+1)
    if len(data)>MAX_ARCHIVE:raise HTTPException(413,'Máximo 48 MB de emisión anterior.')
    return data


async def _native_reissue_models(files):
    if not 1<=len(files)<=6:raise ValueError('Máximo seis modelos IFC por versión.')
    docs=[];size=0
    for f in files:
        blob=await f.read(MAX_FILE+1);size+=len(blob)
        if len(blob)>MAX_FILE or size>MAX_TOTAL:raise HTTPException(413,'Máximo 16 MB por IFC y 60 MB por versión.')
        docs.append((PurePath(f.filename or '').name,blob))
    return docs


@router.post('/native-reissue/inspect')
async def native_reissue_inspect(previous: UploadFile=File(...)):
    from app.core.native_reissue import inspect_package,pdf_emission_schema
    try:
        parsed=await run_in_threadpool(inspect_package,await _native_reissue_previous(previous))
        return {'status':'previous_manifest_inspected','package_sha256':parsed['package_sha256'],'source_bindings':parsed['source_bindings'],
                'config':parsed['manifest']['config'],'sheets':[{'level':s['level'],'discipline':s['discipline'],'sheet_metadata':s['sheet_metadata'],'native_pdf_emission_schema_declared':pdf_emission_schema(s)} for s in parsed['sheets'].values()],
                'limitations':['Solo inventario y hashes internos del ZIP; aún no se ha reproducido la emisión con fuentes exactas.']}
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await previous.close()


async def _native_reissue_args(previous,old_files,new_files,native_template,manifest):
    if len(manifest)>2*1024*1024:raise HTTPException(413,'Máximo 2 MB de configuración.')
    return (await _native_reissue_previous(previous),await _native_reissue_models(old_files),await _native_reissue_models(new_files),
            await read_native_template(native_template),json.loads(manifest))


async def _native_reissue_close(previous,old_files,new_files,native_template):
    for f in [previous,*old_files,*new_files,native_template]:await f.close()


@_native_reissue_router.post('/native-reissue/preview')
async def native_reissue_preview(previous: UploadFile=File(...),old_files: list[UploadFile]=File(...),new_files: list[UploadFile]=File(...),
                                 native_template: UploadFile=File(...),manifest: str=Form(...)):
    from app.core.native_reissue import preview_reissue
    try:
        args=await _native_reissue_args(previous,old_files,new_files,native_template,manifest)
        return await run_in_threadpool(preview_reissue,*args)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo verificar la reemisión nativa.') from exc
    finally:await _native_reissue_close(previous,old_files,new_files,native_template)


@_native_reissue_router.post('/native-reissue/export')
async def native_reissue_export(previous: UploadFile=File(...),old_files: list[UploadFile]=File(...),new_files: list[UploadFile]=File(...),
                                native_template: UploadFile=File(...),manifest: str=Form(...),confirmed_sha256: str=Form(...)):
    from app.core.native_reissue import export_reissue
    try:
        args=await _native_reissue_args(previous,old_files,new_files,native_template,manifest)
        data=await run_in_threadpool(export_reissue,*args,confirmed_sha256)
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="reemision-nativa-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo producir la reemisión nativa.') from exc
    finally:await _native_reissue_close(previous,old_files,new_files,native_template)


router.include_router(_native_reissue_router)
