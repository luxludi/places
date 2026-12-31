#!/usr/bin/env python3
"""Convert the Natural Earth populated places GeoJSON into the prototype CSV."""

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELDS = [
    "natural_earth_id", "wikidata_id", "name", "country", "latitude",
    "longitude", "population_estimate", "capital", "label_rank",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Natural Earth populated places GeoJSON")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "places.csv")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8") as source:
        features = json.load(source)["features"]
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for feature in features:
            p = feature["properties"]
            lon, lat = feature["geometry"]["coordinates"]
            writer.writerow({
                "natural_earth_id": p["NE_ID"],
                "wikidata_id": p.get("WIKIDATAID") if p.get("WIKIDATAID") not in (None, "-99") else "",
                "name": p.get("NAME_EN") or p["NAME"],
                "country": p.get("ADM0NAME") or "",
                "latitude": lat,
                "longitude": lon,
                "population_estimate": p.get("POP_MAX") or "",
                "capital": int(p.get("ADM0CAP") == 1),
                "label_rank": p.get("LABELRANK", ""),
            })
    print(f"Wrote {len(features)} candidates to {args.output}")


if __name__ == "__main__":
    main()
