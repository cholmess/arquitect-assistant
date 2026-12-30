"""Typed, bounded declarations for a conditional building-envelope scenario."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

UseCategory = Literal["residencial", "mixto", "comercial", "industrial"]
AreaBasis = Literal["gross_parcel", "net_parcel"]
EnvelopeStatus = Literal["INSUFFICIENT_DATA", "BOUNDED_SCENARIO"]
HousingStatus = Literal["INSUFFICIENT_DATA", "BOUNDED_SCENARIO", "NOT_APPLICABLE"]
ApplicabilityField = Literal["max_floors", "max_height_m", "constructibility_coefficient",
                             "max_occupation_first_pct", "max_occupation_upper_pct"]
ApplicabilityStatus = Literal["DECLARED_LIMIT", "NO_SPECIFIC_LIMIT_DECLARED", "UNKNOWN"]
Area = Annotated[float, Field(ge=0, le=100_000_000, strict=True, allow_inf_nan=False)]
PositiveArea = Annotated[float, Field(gt=0, le=100_000_000, strict=True, allow_inf_nan=False)]
Percent = Annotated[float, Field(ge=0, le=100, strict=True, allow_inf_nan=False)]
Height = Annotated[float, Field(ge=0, le=10_000, strict=True, allow_inf_nan=False)]
FloorHeight = Annotated[float, Field(ge=.001, le=1_000, strict=True, allow_inf_nan=False)]
FractionRatio = Annotated[float, Field(gt=0, le=1, strict=True, allow_inf_nan=False)]
Coordinate = Annotated[float, Field(ge=-10_000, le=10_000, strict=True, allow_inf_nan=False)]
Point = Annotated[list[Coordinate], Field(min_length=2, max_length=2)]
Polygon = Annotated[list[Point], Field(min_length=3, max_length=100)]


class DeclaredEvidence(BaseModel):
    """Operator-supplied reference and date, never independently authenticated."""
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=1, max_length=300, strict=True)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$", strict=True)

    @field_validator("reference")
    @classmethod
    def nonblank_reference(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("La referencia declarada no puede estar vacía.")
        return value

    @field_validator("date")
    @classmethod
    def real_date(cls, value):
        date.fromisoformat(value)
        return value


class CabidaEnvelopeRequest(BaseModel):
    """A missing declaration yields abstention; no implicit regulatory defaults."""
    model_config = ConfigDict(extra="forbid")
    use_category: UseCategory
    gross_parcel_area_m2: PositiveArea | None = None
    net_parcel_area_m2: Area | None = None
    parcel_polygon_m: Polygon | None = None
    net_parcel_polygon_m: Polygon | None = None
    first_floor_buildable_area_m2: Area | None = None
    upper_floor_buildable_area_m2: Area | None = None
    first_floor_buildable_polygon_m: Polygon | None = None
    upper_floor_buildable_polygon_m: Polygon | None = None
    constructibility_coefficient: Annotated[float, Field(ge=0, le=1000, strict=True, allow_inf_nan=False)] | None = None
    constructibility_basis: AreaBasis | None = None
    occupation_basis: AreaBasis | None = None
    max_occupation_first_pct: Percent | None = None
    max_occupation_upper_pct: Percent | None = None
    max_height_m: Height | None = None
    max_floors: Annotated[int, Field(ge=0, le=200, strict=True)] | None = None
    floor_heights_m: Annotated[list[FloorHeight], Field(min_length=1, max_length=200)] | None = None
    additional_height_m: Height | None = None
    computable_fraction: FractionRatio | None = None
    density_limit_dwellings_per_ha: Annotated[float, Field(ge=0, le=10_000_000, strict=True, allow_inf_nan=False)] | None = None
    gross_density_area_m2: Area | None = None
    density_basis: Literal["gross_density_area"] | None = None
    density_limit_max_dwellings: Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)] | None = None
    housing_net_fraction: FractionRatio | None = None
    target_dwelling_area_m2: Annotated[float, Field(ge=.001, le=100_000_000, strict=True, allow_inf_nan=False)] | None = None
    not_applicable: list[ApplicabilityField] = Field(default_factory=list, max_length=5)
    evidence: dict[str, DeclaredEvidence] = Field(default_factory=dict, max_length=26)

    @model_validator(mode="after")
    def evidence_has_known_field(self):
        keys = set(type(self).model_fields) - {"evidence", "not_applicable"}
        if not set(self.evidence).issubset(keys):
            raise ValueError("La evidencia debe corresponder a un campo del escenario.")
        if len(set(self.not_applicable)) != len(self.not_applicable):
            raise ValueError("Declaración de aplicabilidad duplicada.")
        for field in self.not_applicable:
            if getattr(self, field) is not None:
                raise ValueError(f"{field}: no puede existir simultáneamente un límite numérico y una declaración de ausencia de límite específico.")
        return self


class CabidaEnvelopeMissing(BaseModel):
    field: str
    code: Literal["MISSING_VALUE", "MISSING_EVIDENCE", "MISSING_PARENT_GEOMETRY"]
    reason: str


class CabidaEnvelopeBounds(BaseModel):
    """Null means abstained, not zero. All areas are in square metres."""
    gross_parcel_area_m2: float | None = None
    net_parcel_area_m2: float | None = None
    first_floor_occupation_limit_m2: float | None = None
    upper_floor_occupation_limit_m2: float | None = None
    first_floor_footprint_limit_m2: float | None = None
    upper_floor_footprint_limit_m2: float | None = None
    height_modeled_floor_count: int | None = None
    modeled_height_m: float | None = None
    constructibility_limit_computable_m2: float | None = None
    gross_constructibility_cap_m2: float | None = None
    footprint_sum_upper_bound_m2: float | None = None
    gross_upper_bound_m2: float | None = None
    computable_upper_bound_m2: float | None = None
    housing_net_area_upper_bound_m2: float | None = None
    dwelling_area_quotient: int | None = None
    gross_density_area_m2: float | None = None
    density_dwelling_limit: int | None = None
    dwelling_upper_bound: int | None = None


class CabidaEnvelopeResult(BaseModel):
    schema_version: Literal["cabida-declared-envelope/v1"] = "cabida-declared-envelope/v1"
    status: EnvelopeStatus
    geometry_status: EnvelopeStatus
    housing_status: HousingStatus
    missing_inputs: list[CabidaEnvelopeMissing]
    bounds: CabidaEnvelopeBounds
    exact_bounds: dict[str, str]
    scenario_sha256: str
    requested_floor_count: int | None
    requested_height_m: float | None
    active_constraints: list[str]
    # These are submitted local polygons, not independently verified survey data.
    polygon_geometry_verified: bool
    geometry_checks: dict[str, str]
    applicability: dict[ApplicabilityField, ApplicabilityStatus]
    geometry_basis: Literal["DECLARED_AREAS", "DECLARED_POLYGONS", "MIXED_DECLARED_GEOMETRY"]
    assumptions: dict
    input_evidence: dict[str, DeclaredEvidence]
    limitations: list[str]
    professional_approval: Literal[False] = False
    zoning_compliance_verified: Literal[False] = False
