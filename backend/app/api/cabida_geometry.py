"""Local, stateless declared-envelope calculation; no permit or zoning verdict."""
import json

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from app.core.cabida_geometry import evaluate_cabida_envelope
from app.models.cabida_geometry import CabidaEnvelopeRequest, CabidaEnvelopeResult

MAX_ENVELOPE_BODY = 128 * 1024  # narrower than existing calculate-family admission cap
NO_STORE = {"Cache-Control": "no-store"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON contains a duplicate key")
        result[key] = value
    return result


def _invalid_constant(_):
    raise ValueError("JSON non-finite number")


class StrictEnvelopeJSONRoute(APIRoute):
    """Reject ambiguous JSON before standard FastAPI/Pydantic parsing.

    One declared constraint must not be silently overwritten by another with
    the same name. The existing outer middleware enforces aggregate body and
    concurrency limits before this cached parse.
    """
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def checked(request: Request):
            types = [v for k, v in request.scope.get("headers", []) if k.lower() == b"content-type"]
            if len(types) != 1 or types[0].split(b";", 1)[0].strip().lower() != b"application/json":
                raise HTTPException(415, detail="Se requiere JSON del escenario declarado.", headers=NO_STORE)
            raw = await request.body()
            if len(raw) > MAX_ENVELOPE_BODY:
                raise HTTPException(413, detail="El escenario supera 128 KiB.", headers=NO_STORE)
            try:
                data = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
                if not isinstance(data, dict):
                    raise ValueError("JSON object required")
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise HTTPException(422, detail="JSON inválido, ambiguo o fuera de los límites del escenario.", headers=NO_STORE) from exc
            try:
                return await handler(request)
            except RequestValidationError as exc:
                # Preserve field-level feedback, without reflecting raw source
                # values, unknown field strings of arbitrary size or contexts.
                errors = [{"loc": [str(loc)[:100] for loc in error["loc"]],
                           "type": error["type"], "msg": error["msg"][:200]}
                          for error in exc.errors()[:30]]
                raise HTTPException(422, detail=errors, headers=NO_STORE) from exc

        return checked


router = APIRouter(route_class=StrictEnvelopeJSONRoute)


@router.post("/cabida-envelope", response_model=CabidaEnvelopeResult)
async def calculate_declared_envelope(request: CabidaEnvelopeRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await run_in_threadpool(evaluate_cabida_envelope, request)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc), headers=NO_STORE) from exc
