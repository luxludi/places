#!/usr/bin/env python3
"""Build a reproducible, provisional shortlist from Natural Earth GeoJSON."""

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVISION = "ca96624a56bd078437bca8184e78163e5039ad19"
SOURCE = f"https://github.com/nvkelso/natural-earth-vector/blob/{REVISION}/geojson/"
FIELDS = [
    "natural_earth_id", "wikidata_id", "name", "country", "latitude",
    "longitude", "population_estimate", "capital", "label_rank", "place_type",
    "scale_rank", "selection_reason", "source_url", "image_status",
    "noteworthy", "importance",
]
CURATED_FIELDS = ("noteworthy", "importance")
ADDITIONAL_NATURAL_IDS = {"Q39231", "Q33910", "Q82613", "Q43278"}


def load_features(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)["features"]


def keep_curated(rows, existing_path):
    """Carry hand-entered values across a rebuild."""
    existing = {}
    if existing_path.exists():
        with existing_path.open(encoding="utf-8", newline="") as file:
            existing = {row["natural_earth_id"]: row for row in csv.DictReader(file)}
    result = []
    for row in rows:
        old = existing.pop(row["natural_earth_id"], {})
        result.append({**row, **{field: old.get(field) or "" for field in CURATED_FIELDS}})
    dropped = [key for key, old in existing.items() if any(old.get(f) for f in CURATED_FIELDS)]
    if dropped:
        raise ValueError(f"Rebuild would drop curated values for IDs: {', '.join(dropped)}")
    return result


def natural_candidates(features, source_file):
    result = []
    for feature in features:
        p = feature["properties"]
        if not p.get("name") or not p.get("wikidataid"):
            continue
        lon, lat = feature["geometry"]["coordinates"]
        result.append({
            "natural_earth_id": str(p["ne_id"]),
            "wikidata_id": p["wikidataid"],
            "name": p.get("name_en") or p["name"],
            "country": p.get("region") or "",
            "latitude": lat,
            "longitude": lon,
            "population_estimate": "",
            "capital": 0,
            "label_rank": 9,
            "place_type": p["featurecla"],
            "scale_rank": p["scalerank"],
            "selection_reason": "natural_feature_110m",
            "source_url": SOURCE + source_file,
            "image_status": "unverified",
        })
    return result


def settlement_candidates(features):
    result = []
    for feature in features:
        p = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"]
        result.append({
            "natural_earth_id": str(p["NE_ID"]),
            "wikidata_id": p.get("WIKIDATAID") if p.get("WIKIDATAID") not in (None, "-99") else "",
            "name": p.get("NAME_EN") or p["NAME"],
            "country": p.get("ADM0NAME") or "",
            "latitude": lat,
            "longitude": lon,
            "population_estimate": p["POP_MAX"] if p.get("POP_MAX", 0) > 0 else "",
            "capital": int(p.get("ADM0CAP") == 1),
            "label_rank": p.get("LABELRANK") if p.get("LABELRANK") is not None else 9,
            "place_type": "settlement",
            "scale_rank": p["SCALERANK"],
            "selection_reason": "",
            "source_url": SOURCE + "ne_10m_populated_places.geojson",
            "image_status": "unverified",
        })
    return result


def shortlist(settlements, natural, target=2000):
    chosen = []
    selected_ids = set()
    counts = Counter()

    def add(place, reason):
        if place["natural_earth_id"] in selected_ids:
            return
        selected_ids.add(place["natural_earth_id"])
        chosen.append({**place, "selection_reason": reason})
        if place["place_type"] == "settlement":
            counts[place["country"]] += 1

    for place in natural:
        add(place, place["selection_reason"])
    for place in settlements:
        if place["capital"]:
            add(place, "national_capital")
        elif place["scale_rank"] <= 4:
            add(place, "natural_earth_scale_rank_0_to_4")

    # Keep small countries and islands represented before filling by prominence.
    by_country = {}
    for place in settlements:
        if place["country"] and place["wikidata_id"] and place["natural_earth_id"] not in selected_ids:
            by_country.setdefault(place["country"], []).append(place)
    for country in sorted(by_country):
        candidates = sorted(by_country[country], key=lambda p: (
            p["scale_rank"], -int(p["population_estimate"] or 0), p["natural_earth_id"]
        ))
        for place in candidates:
            if counts[country] >= 2:
                break
            add(place, "country_coverage")

    if len(chosen) > target:
        raise ValueError(f"{len(chosen)} priority places exceed target {target}")

    # The penalty gently spreads additions across countries without imposing a cap.
    remaining = [p for p in settlements if p["wikidata_id"] and p["natural_earth_id"] not in selected_ids]
    while len(chosen) < target and remaining:
        place = max(remaining, key=lambda p: (
            -p["scale_rank"],
            math.log10(int(p["population_estimate"] or 0) + 1) - counts[p["country"]] * 0.02,
            -int(p["natural_earth_id"]),
        ))
        remaining.remove(place)
        add(place, "scale_population_and_country_balance")
    if len(chosen) != target:
        raise ValueError(f"Only {len(chosen)} eligible candidates for target {target}")
    return chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("populated_places", type=Path)
    parser.add_argument("elevation_points", type=Path)
    parser.add_argument("geography_points", type=Path)
    parser.add_argument("detailed_elevation_points", type=Path)
    parser.add_argument("detailed_geography_points", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "shortlist.csv")
    args = parser.parse_args()
    natural = natural_candidates(load_features(args.elevation_points), "ne_110m_geography_regions_elevation_points.geojson")
    natural += natural_candidates(load_features(args.geography_points), "ne_110m_geography_regions_points.geojson")
    detailed = natural_candidates(load_features(args.detailed_elevation_points), "ne_10m_geography_regions_elevation_points.geojson")
    detailed += natural_candidates(load_features(args.detailed_geography_points), "ne_10m_geography_regions_points.geojson")
    additions = [p for p in detailed if p["wikidata_id"] in ADDITIONAL_NATURAL_IDS]
    if {p["wikidata_id"] for p in additions} != ADDITIONAL_NATURAL_IDS or len(additions) != len(ADDITIONAL_NATURAL_IDS):
        raise ValueError("Selected natural features missing or duplicated in source")
    natural += [{**p, "selection_reason": "notable_natural_feature_10m"} for p in additions]
    result = shortlist(settlement_candidates(load_features(args.populated_places)), natural)
    result = keep_curated(result, args.output)
    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
    print(f"Wrote {len(result)} provisional places to {args.output}")


if __name__ == "__main__":
    main()
