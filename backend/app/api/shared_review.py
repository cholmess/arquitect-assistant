"""The structural engineer's page, and what only the inspector of the works does. Same keys and rules as the office's routes."""
from fastapi import APIRouter, Request

from app.api.shared_client import plans_of
from app.api.shared_office import PrivateRoute, answer, body, download, office, person, run, wake
from app.core import engineer_report_pdf
from app.core.drawing_set import slug
from app.core.office_words import history_csv
from app.core.shared_office import ENGINEER, INSPECTOR

engineer_router = APIRouter(route_class=PrivateRoute, prefix='/engineer')
inspector_router = APIRouter(route_class=PrivateRoute, prefix='/inspector')


def _access(router, kind):
    """Who enters, and what they answer to each review: the same for both."""
    @router.patch('/projects/{project}')
    async def share(request: Request, project: str):
        me, value = await person(request), await body(request)
        await run(office().share_review, me, project, kind, value)
        return answer({})

    @router.post('/projects/{project}/people')
    async def invite(request: Request, project: str):
        me, value = await person(request), await body(request)
        return answer({'invite': await run(office().invite_review, me, project, kind, value.get('name'))})

    @router.post('/reviews/{review}/decide')
    async def decide(request: Request, review: str):
        me, value = await person(request), await body(request)
        await run(office().decide_review, me, kind, review, value)
        return answer({})


_access(engineer_router, ENGINEER)
_access(inspector_router, INSPECTOR)


@engineer_router.get('/projects/{project}')
async def project(request: Request, project: str):
    me = await person(request)
    wake()
    return answer(await run(office().engineer_project, me, project))


@engineer_router.post('/projects/{project}/reviews')
async def send(request: Request, project: str):
    me, value = await person(request), await body(request)
    number = await run(office().send_engineer, me, project, value)
    wake()
    return answer({'number': number})


@engineer_router.post('/projects/{project}/questions')
async def ask(request: Request, project: str):
    me, value = await person(request), await body(request)
    return answer({'id': await run(office().ask_engineer, me, project, value)})


@engineer_router.post('/questions/{question}')
async def reply(request: Request, question: str):
    me, value = await person(request), await body(request)
    await run(office().reply_engineer, me, question, value.get('kind'), value.get('text'))
    return answer({})


@engineer_router.get('/reviews/{review}/drawing')
async def drawing(request: Request, review: str):
    return answer(await run(office().engineer_drawing, await person(request), review))


@engineer_router.get('/reviews/{review}/plans.pdf')
async def plans(request: Request, review: str):
    found = await run(office().engineer_file, await person(request), review, 'planos')
    return download(f"{slug(found['name'])}-revision-{found['number']}.pdf", await run(plans_of, found['after'], found['model']), 'application/pdf')


@engineer_router.get('/reviews/{review}/model')
async def model(request: Request, review: str):
    found = await run(office().engineer_file, await person(request), review, 'modelo')
    return download(f"{slug(found['name'])}-revision-{found['number']}.ifc", found['model'], 'application/x-step')


@engineer_router.get('/projects/{project}/report.pdf')
async def report(request: Request, project: str):
    found = await run(office().engineer_record, await person(request), project)
    return download(f"{slug(found['name'])}-estructura-{found['today']}.pdf", await run(engineer_report_pdf.build, found), 'application/pdf')


@engineer_router.get('/projects/{project}/history.csv')
async def history(request: Request, project: str):
    found = await run(office().engineer_record, await person(request), project)
    return download('historial.csv', history_csv(found['events']).encode(), 'text/csv; charset=utf-8')
