"""The construction company's side of a shared project. Same keys and rules as the office's routes."""
from fastapi import APIRouter, Request

from app.api.shared_client import plans_of
from app.api.shared_office import PrivateRoute, answer, body, download, office, person, run, wake
from app.core import builder_report_pdf
from app.core.drawing_set import slug
from app.core.office_words import history_csv

router = APIRouter(route_class=PrivateRoute, prefix='/builder')


@router.get('/projects/{project}')
async def project(request: Request, project: str):
    me = await person(request)
    wake()
    return answer(await run(office().builder_project, me, project))


@router.patch('/projects/{project}')
async def share(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().share_builder, me, project, value)
    return answer({})


@router.post('/projects/{project}/people')
async def invite(request: Request, project: str):
    me, value = await person(request), await body(request)
    return answer({'invite': await run(office().invite_builder, me, project, value.get('name'))})


@router.post('/projects/{project}/deliveries')
async def deliver(request: Request, project: str):
    me, value = await person(request), await body(request)
    number = await run(office().deliver_builder, me, project, value)
    wake()
    return answer({'number': number})


@router.post('/projects/{project}/contract')
async def contract(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().propose_contract, me, project, value)
    return answer({})


@router.post('/projects/{project}/questions')
async def ask(request: Request, project: str):
    me, value = await person(request), await body(request)
    return answer({'id': await run(office().ask_builder, me, project, value)})


@router.post('/questions/{question}')
async def reply(request: Request, question: str):
    me, value = await person(request), await body(request)
    await run(office().reply_builder, me, question, value.get('kind'), value.get('text'))
    return answer({})


@router.post('/deliveries/{delivery}/decide')
async def decide_delivery(request: Request, delivery: str):
    me, value = await person(request), await body(request)
    await run(office().decide_builder, me, delivery, value)
    return answer({})


@router.post('/contracts/{contract}/decide')
async def decide_contract(request: Request, contract: str):
    me, value = await person(request), await body(request)
    await run(office().decide_contract, me, contract, value)
    wake()
    return answer({})


@router.get('/projects/{project}/drawing')
async def contract_drawing(request: Request, project: str):
    return answer(await run(office().contract_drawing, await person(request), project))


@router.get('/deliveries/{delivery}/drawing')
async def drawing(request: Request, delivery: str):
    return answer(await run(office().builder_drawing, await person(request), delivery))


@router.get('/deliveries/{delivery}/plans.pdf')
async def plans(request: Request, delivery: str):
    found = await run(office().builder_delivery, await person(request), delivery, 'planos')
    return download(f"{slug(found['name'])}-entrega-{found['number']}.pdf", await run(plans_of, found['after'], found['model']), 'application/pdf')


@router.get('/deliveries/{delivery}/model')
async def model(request: Request, delivery: str):
    found = await run(office().builder_delivery, await person(request), delivery, 'modelo')
    return download(f"{slug(found['name'])}-entrega-{found['number']}.ifc", found['model'], 'application/x-step')


@router.get('/projects/{project}/report.pdf')
async def report(request: Request, project: str):
    found = await run(office().builder_record, await person(request), project)
    return download(f"{slug(found['name'])}-contrato-{found['today']}.pdf", await run(builder_report_pdf.build, found), 'application/pdf')


@router.get('/projects/{project}/history.csv')
async def history(request: Request, project: str):
    found = await run(office().builder_record, await person(request), project)
    return download('historial.csv', history_csv(found['events']).encode(), 'text/csv; charset=utf-8')
