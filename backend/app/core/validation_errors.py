"""FastAPI's 422 body, also when the rejected input holds NaN or infinity.

Python's JSON reader accepts those constants but the response encoder does not,
so reflecting such an input turned an ordinary rejection into a 500.
"""
import math

from fastapi.encoders import jsonable_encoder
from starlette.responses import JSONResponse


def _finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite(item) for item in value]
    return value


async def request_validation_error(_request, exc):
    return JSONResponse({"detail": _finite(jsonable_encoder(exc.errors()))}, status_code=422)
