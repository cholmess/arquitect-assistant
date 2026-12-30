"""Offline conversion of one bounded Overpass response; no network or user data."""
import csv
import hashlib
import io
import json
from decimal import Decimal
from pathlib import Path
import sys

MAX_BYTES = 1024 * 1024
BOX = tuple(map(Decimal, ("-33.455", "-70.66", "-33.410", "-70.55")))
FIELDS = (
    "osm_node_id", "osm_version", "osm_edit_timestamp", "name",
    "latitude_wgs84", "longitude_wgs84", "railway", "station", "network",
)


def extract(raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Response exceeds source bound")
    source = json.loads(raw, parse_float=Decimal)
    if source.get("remark") or "ODbL" not in source["osm3s"]["copyright"]:
        raise ValueError("Incomplete or unlicensed response")
    elements = source["elements"]
    if not 0 < len(elements) <= 1000:
        raise ValueError("Unexpected response count")
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(FIELDS)
    seen = set()
    for node in sorted(elements, key=lambda e: e["id"]):
        tags = node["tags"]
        lat, lon = node["lat"], node["lon"]
        if (node["type"] != "node" or type(node["id"]) is not int or node["id"] <= 0
                or node["id"] in seen or type(node["version"]) is not int or node["version"] <= 0
                or not isinstance(node["timestamp"], str) or not tags["name"].strip()
                or tags["railway"] != "station" or tags["station"] != "subway"
                or tags["network"] != "Metro de Santiago"
                or not BOX[0] <= lat <= BOX[2] or not BOX[1] <= lon <= BOX[3]):
            raise ValueError("Unexpected or duplicate source node")
        seen.add(node["id"])
        writer.writerow((node["id"], node["version"], node["timestamp"], tags["name"],
                         lat, lon, tags["railway"], tags["station"], tags["network"]))
    return buf.getvalue().encode("utf-8"), source["osm3s"]["timestamp_osm_base"], len(seen)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python extract.py authorized-response.json > derived.csv")
    with Path(sys.argv[1]).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    data, snapshot, count = extract(raw)
    print(f"Source SHA256 {hashlib.sha256(raw).hexdigest()}; snapshot {snapshot}; rows {count}",
          file=sys.stderr)
    sys.stdout.buffer.write(data)
