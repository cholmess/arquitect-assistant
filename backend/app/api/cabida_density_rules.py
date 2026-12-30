from fastapi import APIRouter, Response
from app.core.cabida_density_rules import DensityEquivalenceRequest, density_equivalence

from app.api.cabida_geometry import StrictEnvelopeJSONRoute

router = APIRouter(route_class=StrictEnvelopeJSONRoute)


@router.post("/density-equivalence")
async def calculate_density_equivalence(request: DensityEquivalenceRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return density_equivalence(request)
