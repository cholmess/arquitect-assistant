from fastapi import APIRouter, Response

from app.core.cabida_planar_rules import PlanarCutsRequest, planar_cuts

from app.api.cabida_geometry import StrictEnvelopeJSONRoute

router = APIRouter(route_class=StrictEnvelopeJSONRoute)


@router.post("/planar-cuts")
async def calculate_planar_cuts(request: PlanarCutsRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return planar_cuts(request)
