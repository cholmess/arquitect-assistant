import pytest
from app.core.pdf_processor import PDFProcessor, parse_chilean_number


@pytest.mark.parametrize(("value", "expected"), [
    ("500", 500), ("1.250", 1250), ("12.500", 12500), ("1.250,50", 1250.5),
    ("1.234.567,89", 1234567.89), ("0,60", .60), ("23.5", 23.5),
    ("−10", -10),
])
def test_chilean_numeric_grammar(value, expected):
    assert parse_chilean_number(value) == expected


@pytest.mark.parametrize("value", ["1.250.5", "1,250.50", "1,,2", "1.23,45", "1...", ".5"])
def test_malformed_numbers_are_not_partially_parsed(value):
    with pytest.raises(ValueError):
        parse_chilean_number(value)


def test_conflicting_values_require_review_instead_of_first_match():
    parsed = PDFProcessor().extract_certificate_data(
        "Superficie terreno: 500 m2\nSuperficie terreno: 1.250 m2\n"
        "Altura máxima: 23,5 m\nCoeficiente de constructibilidad: 1.250.5\n"
        "Porcentaje de ocupación: 60,5 %\n")
    assert parsed.superficie_terreno is None
    assert parsed.coeficiente_constructibilidad is None
    assert parsed.altura_maxima == 23.5
    assert parsed.porcentaje_ocupacion == 60.5
    assert set(parsed.additional_data["numeric_extraction_issues"]) == {"superficie_terreno", "coeficiente_constructibilidad"}


def test_zero_integer_dot_fraction_and_field_specific_ambiguity():
    assert parse_chilean_number("0.500") == .5
    assert parse_chilean_number("0.500", field="coeficiente_constructibilidad") == .5
    assert parse_chilean_number("1.250") == 1250
    assert parse_chilean_number("12.500") == 12500
    assert parse_chilean_number("1.250,50", field="altura_maxima") == 1250.5
    assert parse_chilean_number("1.250.000", field="altura_maxima") == 1250000
    for field, literal in (("coeficiente_constructibilidad", "1.250"),
                           ("altura_maxima", "12.500"),
                           ("porcentaje_ocupacion", "60.000")):
        with pytest.raises(ValueError, match="ambiguo"):
            parse_chilean_number(literal, field=field)

    parsed = PDFProcessor().extract_certificate_data(
        "Superficie terreno: 1.250 m2\nAltura máxima: 12.500 m\n"
        "Coeficiente de constructibilidad: 1.250\nPorcentaje de ocupación: 60.000%")
    assert parsed.superficie_terreno == 1250
    assert parsed.altura_maxima is None
    assert parsed.coeficiente_constructibilidad is None
    assert parsed.porcentaje_ocupacion is None
    assert set(parsed.additional_data["numeric_extraction_issues"]) == {
        "altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"
    }


@pytest.mark.parametrize("text,field", [
    ("Superficie terreno: 500 m2xyz", "superficie_terreno"),
    ("Altura máxima: 12 m2", "altura_maxima"),
    ("Coeficiente de constructibilidad: 1 250", "coeficiente_constructibilidad"),
    ("Coeficiente de constructibilidad: 1.250.50", "coeficiente_constructibilidad"),
    ("Porcentaje de ocupación: 60%xyz", "porcentaje_ocupacion"),
])
def test_corrupt_units_or_numbers_are_not_parsed_as_prefix(text, field):
    parsed = PDFProcessor().extract_certificate_data(text)
    assert getattr(parsed, field) is None
