import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("path,field", [
    ("calculate/cabida", "floors"), ("validate/compliance", "floors"),
    ("reports/generate-pdf", "parameters"), ("reports/generate-summary", "calculations"),
])
@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", '{"a":[NaN]}'])
def test_nonfinite_json_is_rejected_not_a_server_error(path, field, literal):
    response = client.post(f"/api/v1/{path}", content=f'{{"{field}":{literal}}}',
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 422, response.text
    assert response.json()["detail"]


def test_ordinary_validation_body_is_unchanged():
    response = client.post("/api/v1/calculate/cabida", json={"certificate_data": {}, "floors": 0,
                                                              "zone_type": "residencial", "floor_height_m": 2.5})
    assert response.status_code == 422
    assert response.json()["detail"] == [{"type": "greater_than", "loc": ["body", "floors"], "input": 0,
                                          "msg": "Input should be greater than 0", "ctx": {"gt": 0}}]
