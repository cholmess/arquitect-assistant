import pytest
from pydantic import ValidationError

from app.core.oguc_calculator import OGUCCalculator, OGUCParameters


def params(**changes):
    values = dict(surface_area=500.0, floors=3, max_height=23.0,
                  constructibility_coef=1.2, occupation_percentage=60.0,
                  zone_type="residencial", floor_height_m=3.0, min_dwelling_area=40.0)
    return OGUCParameters(**{**values, **changes})


def calculate(**changes):
    return OGUCCalculator().calculate_cabida(params(**changes))


def test_two_numerical_bounds_and_no_approval():
    result = calculate()
    assert result.total_surface == 500
    assert result.constructibility_limit_surface == 600
    assert result.occupation_floor_limit_surface == 900
    assert result.max_building_surface == 600
    assert result.max_occupation_surface == 300
    assert result.dwelling_units_max == 15
    assert result.constructibility_utilization == 100
    assert result.compliance_status == "ESTIMACION_PRELIMINAR"
    assert result.professional_approval is False
    assert result.zoning_compliance_verified is False
    assert result.rejection_reasons == []
    assert result.limitations


def test_limited_by_requested_floors_footprint_and_declared_height():
    one = calculate(floors=1)
    assert one.max_building_surface == 300
    assert one.constructibility_utilization == 50
    two = calculate(floors=10, max_height=7.8, floor_height_m=2.6,
                    constructibility_coef=4, occupation_percentage=35)
    assert two.allowed_floors == 3  # exact decimal ratio, not float truncation
    assert two.requested_floors == 10
    assert two.max_building_surface == 525
    assert two.occupation_floor_limit_surface == 525
    assert two.constructibility_limit_surface == 2000
    assert any("10 solicitados" in item for item in two.recommendations)
    zero = calculate(max_height=2)
    assert zero.allowed_floors == 0
    assert zero.max_building_surface == 0
    assert zero.dwelling_units_max == 0
    assert zero.compliance_status == "ESTIMACION_PRELIMINAR"


def test_no_arbitrary_minimum_surface_or_zone_limits():
    result = calculate(surface_area=35, constructibility_coef=5,
                       max_height=60, occupation_percentage=85, floors=6)
    assert result.max_building_surface == 175
    assert result.compliance_status == "ESTIMACION_PRELIMINAR"


@pytest.mark.parametrize("zone", ["comercial", "industrial"])
def test_nonresidential_does_not_estimate_dwelling_units(zone):
    result = calculate(zone_type=zone, min_dwelling_area=None)
    assert result.dwelling_units_max is None
    assert result.zone_type == zone


def test_mixed_unit_quotient_requires_explicit_area():
    with pytest.raises(ValidationError):
        params(zone_type="mixto", min_dwelling_area=None)
    assert calculate(zone_type="mixto", min_dwelling_area=60).dwelling_units_max == 10


@pytest.mark.parametrize(("field", "value"), [
    ("surface_area", 0), ("surface_area", -1), ("surface_area", float("nan")),
    ("floors", 0), ("floors", -3), ("floors", 2.5), ("floors", True),
    ("max_height", 0), ("max_height", float("inf")),
    ("constructibility_coef", -1), ("constructibility_coef", 0),
    ("occupation_percentage", 0), ("occupation_percentage", -1), ("occupation_percentage", 101),
    ("floor_height_m", 0), ("floor_height_m", -1), ("floor_height_m", True),
    ("min_dwelling_area", 0), ("min_dwelling_area", -1), ("zone_type", "inventada"),
])
def test_invalid_params_rejected(field, value):
    with pytest.raises(ValidationError):
        params(**{field: value})


def test_zone_restrictions_do_not_invent_values():
    restrictions = OGUCCalculator().get_zone_restrictions("residencial")
    assert restrictions["max_height"] is None
    assert restrictions["max_constructibility"] is None
    assert restrictions["max_occupation"] is None
    assert not restrictions["zoning_compliance_verified"]
    with pytest.raises(ValueError):
        OGUCCalculator().get_zone_restrictions("inventada")


def test_density_and_explicit_dwelling_threshold():
    calculator = OGUCCalculator()
    assert calculator.calculate_density(500, 300) == 60
    assert calculator.validate_dwelling_requirements(50, 40)
    assert not calculator.validate_dwelling_requirements(35, 40)


def test_provenance_is_explicit_and_not_authenticated():
    result = calculate(source_zone="ZP-4",
                       input_sources={"superficie_terreno": "operator_declared",
                                      "altura_maxima": "certificate_extracted"})
    assert result.source_zone == "ZP-4"
    assert result.input_sources == {
        "superficie_terreno": "operator_declared", "altura_maxima": "certificate_extracted",
        "coeficiente_constructibilidad": "unspecified", "porcentaje_ocupacion": "unspecified",
    }
    assert result.professional_approval is False
