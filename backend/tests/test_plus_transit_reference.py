import math

import pytest

from app.core import plus_transit_reference as tr


def test_pinned_public_sample_and_known_reference():
    rows = tr._load()
    assert len(rows) == len({r["osm_node_id"] for r in rows}) == 36
    result = tr.distances_to_sample(-33.4166835, -70.5960656)
    assert result["status"] == "within_sample_bbox_reference_only"
    assert result["source"]["sample_sha256"] == tr._CSV_SHA
    assert result["source"]["snapshot_utc"] == "2026-12-30T00:46:24Z"
    assert result["source"]["sample_count"] == 36
    assert result["source"]["license"] == "ODbL-1.0"
    assert len(result["references"]) == 3
    first = result["references"][0]
    assert first["name"] == "El Golf" and first["osm_node_id"] == 252527596
    assert first["osm_version"] == 22 and first["approx_distance_km"] == 0
    assert first["source_url"].endswith("/252527596/history")
    assert all(not result[key] for key in (
        "complete_transit_inventory", "operational_status_verified",
        "network_distance_or_travel_time", "footfall_or_catchment_estimated",
    ))
    assert result["site_recommendation"] is None and "muestra" in result["scope"]


def test_haversine_reference_not_street_distance():
    assert tr._km(0, 0, 0, 1) == pytest.approx(111.19508, abs=0.0001)
    assert tr._km(-33.4166835, -70.5960656, -33.4166835, -70.5960656) == 0
    result = tr.distances_to_sample(-33.445, -70.64)
    ds = [r["approx_distance_km"] for r in result["references"]]
    assert ds == sorted(ds) and all(math.isfinite(d) and d >= 0 for d in ds)


@pytest.mark.parametrize("lat,lon", [
    (None, -70.6), (-33.4, None), (True, -70.6), (-33.4, False),
    ("-33.4", -70.6), (float("nan"), -70.6), (-33.4, float("inf")),
    (90.1, -70.6), (-33.4, -180.1), (10**1000, -70.6), ([], {}),
])
def test_invalid_coordinates(lat, lon):
    with pytest.raises(ValueError):
        tr.distances_to_sample(lat, lon)


@pytest.mark.parametrize("lat,lon", [(-33.46,-70.6),(-33.40,-70.6),(-33.44,-70.67),(-33.44,-70.54),(0,0)])
def test_outside_abstains(lat, lon):
    out = tr.distances_to_sample(lat, lon)
    assert out["status"] == "outside_sample_bbox"
    assert out["references"] == [] and out["site_recommendation"] is None
    assert out["complete_transit_inventory"] is False


@pytest.mark.parametrize("name", ["manifest.json", "stations.csv"])
def test_changed_bundle_fails_closed(tmp_path, monkeypatch, name):
    for filename in ("manifest.json", "stations.csv"):
        (tmp_path / filename).write_bytes((tr._DATA / filename).read_bytes())
    file = tmp_path / name
    file.write_bytes(file.read_bytes() + b" ")
    monkeypatch.setattr(tr, "_DATA", tmp_path)
    with pytest.raises(ValueError, match="versión fijada"):
        tr.distances_to_sample(-33.44,-70.6)
