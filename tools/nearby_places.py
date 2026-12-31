#!/usr/bin/env python3
"""Flag close shortlist candidates for human review, without merging them."""

import csv
import math
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def distance_km(a, b):
    lat1, lat2 = math.radians(float(a["latitude"])), math.radians(float(b["latitude"]))
    dlat = lat2 - lat1
    dlon = math.radians(float(b["longitude"]) - float(a["longitude"]))
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, value)))


def nearby(rows, threshold_km=5):
    return [(a, b, distance) for a, b in combinations(rows, 2)
            if (distance := distance_km(a, b)) <= threshold_km]


def main():
    with (ROOT / "data" / "shortlist.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    pairs = sorted(nearby(rows), key=lambda pair: pair[2])
    output = ROOT / "data" / "nearby-review.csv"
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["id_1", "name_1", "type_1", "id_2", "name_2", "type_2", "distance_km"])
        for a, b, distance in pairs:
            writer.writerow([a["natural_earth_id"], a["name"], a["place_type"],
                             b["natural_earth_id"], b["name"], b["place_type"], f"{distance:.2f}"])
    print(f"Wrote {len(pairs)} pairs within 5 km to {output}")


if __name__ == "__main__":
    main()
