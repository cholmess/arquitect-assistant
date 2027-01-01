"""The client's side of a shared project. Same keys and rules as the office's routes."""
from functools import lru_cache

from fastapi import APIRouter, Request

from app.api.shared_office import PrivateRoute, answer, body, download, office, person, run, wake
from app.core import client_report_pdf, model_versions
from app.core.drawing_set import slug
from app.core.office_words import history_csv
from app.core.shared_office import OfficeError

router = APIRouter(route_class=PrivateRoute, prefix='/client')


@router.get('/projects/{project}')
async def project(request: Request, project: str):
    me = await person(request)
    wake()
    return answer(await run(office().client_project, me, project))


@router.patch('/projects/{project}')
async def share(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().share, me, project, value)
    return answer({})


@router.post('/projects/{project}/people')
async def invite(request: Request, project: str):
    me, value = await person(request), await body(request)
    return answer({'invite': await run(office().invite_client, me, project, value.get('name'))})


@router.post('/projects/{project}/deliveries')
async def deliver(request: Request, project: str):
    me, value = await person(request), await body(request)
    number = await run(office().deliver, me, project, value)
    wake()
    return answer({'number': number})


@router.post('/projects/{project}/plan')
async def plan(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().propose_plan, me, project, value)
    return answer({})


@router.post('/projects/{project}/papers')
async def paper(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().paper, me, project, value)
    return answer({})


@router.post('/projects/{project}/papers/received')
async def receive_paper(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().receive_paper, me, project, value)
    return answer({})


@router.post('/projects/{project}/payments')
async def request_payment(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().request_payment, me, project, value)
    return answer({})


@router.post('/projects/{project}/questions')
async def ask(request: Request, project: str):
    me, value = await person(request), await body(request)
    return answer({'id': await run(office().ask_office, me, project, value)})


@router.post('/questions/{question}')
async def reply(request: Request, question: str):
    me, value = await person(request), await body(request)
    await run(office().reply_office, me, question, value.get('kind'), value.get('text'))
    return answer({})


@router.post('/changes/{change}/again')
async def present_again(request: Request, change: str):
    me, value = await person(request), await body(request)
    await run(office().present_again, me, change, value)
    return answer({})


@router.post('/payments/{payment}/withdraw')
async def withdraw(request: Request, payment: str):
    await run(office().withdraw_payment, await person(request), payment)
    return answer({})


@router.post('/payments/{payment}/paid')
async def pay(request: Request, payment: str):
    me, value = await person(request), await body(request)
    await run(office().pay, me, payment, value)
    return answer({})


@router.post('/{kind}/{item}/decide')
async def decide(request: Request, kind: str, item: str):
    me, value = await person(request), await body(request)
    work = {'changes': office().decide_change, 'plans': office().decide_plan, 'payments': office().decide_payment}.get(kind)
    if not work:
        raise OfficeError('No existe.', 404)
    await run(work, me, item, value)
    return answer({})


@router.get('/changes/{change}/drawing')
async def change_drawing(request: Request, change: str):
    return answer(await run(office().change_drawing, await person(request), change))


@router.get('/projects/{project}/drawing')
async def contract_drawing(request: Request, project: str):
    return answer(await run(office().client_contract_drawing, await person(request), project))


@router.get('/deliveries/{delivery}/drawing')
async def drawing(request: Request, delivery: str):
    return answer(await run(office().delivery_drawing, await person(request), delivery))


@lru_cache(maxsize=4)  # Drawing a set takes seconds, and several people open the same one.
def plans_of(sha, blob):
    return model_versions.plans_pdf(blob)


@router.get('/deliveries/{delivery}/plans.pdf')
async def plans(request: Request, delivery: str):
    found = await run(office().delivery, await person(request), delivery, 'planos')
    return download(f"{slug(found['name'])}-entrega-{found['number']}.pdf", await run(plans_of, found['after'], found['model']), 'application/pdf')


@router.get('/deliveries/{delivery}/model')
async def model(request: Request, delivery: str):
    found = await run(office().delivery, await person(request), delivery, 'modelo')
    return download(f"{slug(found['name'])}-entrega-{found['number']}.ifc", found['model'], 'application/x-step')


@router.get('/projects/{project}/report.pdf')
async def report(request: Request, project: str):
    found = await run(office().client_record, await person(request), project)
    return download(f"{slug(found['name'])}-{found['today']}.pdf", await run(client_report_pdf.build, found), 'application/pdf')


@router.get('/projects/{project}/history.csv')
async def history(request: Request, project: str):
    found = await run(office().client_record, await person(request), project)
    return download('historial.csv', history_csv(found['events']).encode(), 'text/csv; charset=utf-8')
