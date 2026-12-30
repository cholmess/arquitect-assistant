"""Offline, pinned ODbL reference points, not transit/site recommendations."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path

_DATA = Path(__file__).resolve().parents[3] / "examples/edivetra-plus-public/osm-santiago-metro"
_CSV_SHA = "76a026f712841b099277b8fed0e38544b2ff10bcaa5804cb3eacbc105e99b94b"
_MANIFEST_SHA = "d9afd62506e7e795a1a1c4ec24b34b206d74eb63adaf3894611dba4fbd9e5d15"
_SNAPSHOT = "2026-12-30T00:46:24Z"
_BBOX = (-33.455, -70.66, -33.410, -70.55)
_FIELDS = (
    "osm_node_id", "osm_version", "osm_edit_timestamp", "name",
    "latitude_wgs84", "longitude_wgs84", "railway", "station", "network",
)


def _read_pinned(name, expected_sha):
    # This is bundled public data only, not a user-supplied path or network fetch.
    with (_DATA / name).open("rb") as stream:
        raw = stream.read(16_385)
    if len(raw) > 16_384 or hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError("Referencia territorial local no coincide con la versión fijada.")
    return raw


def _inside(lat, lon):
    return _BBOX[0] <= lat <= _BBOX[2] and _BBOX[1] <= lon <= _BBOX[3]


def _load():
    manifest = json.loads(_read_pinned("manifest.json", _MANIFEST_SHA))
    raw = _read_pinned("stations.csv", _CSV_SHA)
    if (manifest["schema"] != "public-reference-sample/v1" or manifest["data_file"] != "stations.csv"
            or manifest["sha256"] != _CSV_SHA or manifest["bytes"] != len(raw)
            or manifest["row_count"] != 36 or manifest["osm_snapshot_utc"] != _SNAPSHOT
            or manifest["license"] != "ODbL-1.0"
            or tuple(manifest["query_bbox_south_west_north_east"]) != _BBOX
            or manifest["operational_status_verified"] is not False):
        raise ValueError("Manifiesto territorial inconsistente.")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    if tuple(reader.fieldnames or ()) != _FIELDS:
        raise ValueError("Columnas de referencia inesperadas.")
    rows = list(reader)
    if len(rows) != 36:
        raise ValueError("Número de referencias inesperado.")
    result = []
    seen = set()
    for row in rows:
        lat, lon = float(row["latitude_wgs84"]), float(row["longitude_wgs84"])
        node_id, version = int(row["osm_node_id"]), int(row["osm_version"])
        if (node_id <= 0 or version <= 0 or node_id in seen or not row["name"].strip()
                or not _inside(lat, lon) or row["railway"] != "station"
                or row["station"] != "subway" or row["network"] != "Metro de Santiago"):
            raise ValueError("Referencia territorial inválida.")
        seen.add(node_id)
        result.append({
            "osm_node_id": node_id, "osm_version": version,
            "osm_edit_timestamp": row["osm_edit_timestamp"],
            "name": row["name"], "latitude_wgs84": lat, "longitude_wgs84": lon,
            "source_url": f"https://www.openstreetmap.org/node/{node_id}/history",
        })
    return result


def _coordinate(value, bound):
    if type(value) not in (int, float) or not -bound <= value <= bound or not math.isfinite(value):
        raise ValueError("Coordenadas WGS84 numéricas y finitas requeridas.")
    return float(value)


def _km(lat, lon, ref_lat, ref_lon):
    """Spherical Haversine with mean Earth radius, no street-network model."""
    phi1, phi2 = math.radians(lat), math.radians(ref_lat)
    dphi, dlambda = phi2-phi1, math.radians(ref_lon-lon)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2*6371.0088*math.asin(math.sqrt(min(1.0, max(0.0, a))))


def distances_to_sample(latitude, longitude):
    """First three distances to this fixed sample; outside bbox abstains.

    No network, location acquisition, metadata persistence, candidate ranking,
    estimate of actual transit access or complete-station inventory.
    """
    lat, lon = _coordinate(latitude, 90), _coordinate(longitude, 180)
    rows = _load()
    out = {
        "schema": "plus-transit-reference/v1",
        "source": {
            "publisher": "OpenStreetMap contributors",
            "license": "ODbL-1.0",
            "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
            "attribution_url": "https://www.openstreetmap.org/copyright",
            "sample_sha256": _CSV_SHA,
            "snapshot_utc": _SNAPSHOT,
            "sample_count": len(rows),
            "query_bbox_south_west_north_east": list(_BBOX),
            "coordinate_crs": "EPSG:4326",
        },
        "complete_transit_inventory": False,
        "operational_status_verified": False,
        "network_distance_or_travel_time": False,
        "footfall_or_catchment_estimated": False,
        "site_recommendation": None,
        "scope": "Distancia aproximada en línea recta a puntos de esta muestra cartográfica; no transporte más cercano.",
        "limitations": [
            "Nodos cartografiados de Metro dentro de un rectángulo; cobertura incompleta, sin entradas ni otros modos.",
            "No se verificó precisión, servicio actual, acceso caminable ni accesibilidad universal.",
            "No permite inferir afluencia, demanda, disponibilidad de predios ni recomendar sitios.",
        ],
        "references": [],
    }
    if not _inside(lat, lon):
        out["status"] = "outside_sample_bbox"
        out["scope"] = "Fuera del rectángulo de la muestra; no se calculan referencias."
        return out
    ranked = sorted(((_km(lat, lon, r["latitude_wgs84"], r["longitude_wgs84"]), r) for r in rows),
                    key=lambda pair: (pair[0], pair[1]["osm_node_id"]))
    out["status"] = "within_sample_bbox_reference_only"
    out["references"] = [
        {**r, "approx_distance_km": round(distance, 1)} for distance, r in ranked[:3]
    ]
    return out
