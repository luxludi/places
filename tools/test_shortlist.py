import csv
import unittest
from pathlib import Path

from build_shortlist import natural_candidates, settlement_candidates, shortlist
from nearby_places import distance_km, nearby

ROOT = Path(__file__).resolve().parent.parent


def settlement(identifier, country, rank, population, capital=0, wikidata="Q1"):
    return {
        "natural_earth_id": str(identifier), "country": country, "scale_rank": rank,
        "population_estimate": population, "capital": capital, "wikidata_id": wikidata,
        "place_type": "settlement",
    }


class ShortlistTests(unittest.TestCase):
    def test_priority_coverage_and_population(self):
        places = [
            settlement(1, "A", 9, 20, capital=1),
            settlement(2, "A", 2, 100),
            settlement(3, "B", 7, 100),
            settlement(4, "B", 7, 50),
            settlement(5, "A", 6, 1000),
            settlement(6, "A", 6, 10),
            settlement(7, "A", 6, 10000, wikidata=""),
        ]
        result = shortlist(places, [], target=5)
        self.assertEqual({p["natural_earth_id"] for p in result}, {"1", "2", "3", "4", "5"})
        self.assertEqual(result[-1]["selection_reason"], "scale_population_and_country_balance")

    def test_natural_features_require_name_and_id(self):
        def feature(name, wikidata, identifier):
            return {"properties": {"name": name, "wikidataid": wikidata, "ne_id": identifier,
                                   "featurecla": "mountain", "scalerank": 2},
                    "geometry": {"coordinates": [10, 20]}}
        rows = natural_candidates([feature("Peak", "Q1", 1), feature(None, "Q2", 2),
                                   feature("Hill", None, 3)], "source.geojson")
        self.assertEqual([p["name"] for p in rows], ["Peak"])
        self.assertEqual(rows[0]["population_estimate"], "")

    def test_unknown_population_and_wikidata_sentinel(self):
        feature = {"properties": {"NE_ID": 1, "WIKIDATAID": "-99", "NAME": "Test",
                                  "POP_MAX": -99, "SCALERANK": 5},
                   "geometry": {"coordinates": [10, 20]}}
        row = settlement_candidates([feature])[0]
        self.assertEqual(row["population_estimate"], "")
        self.assertEqual(row["wikidata_id"], "")

    def test_checked_in_shortlist(self):
        with (ROOT / "data" / "shortlist.csv").open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        with (ROOT / "data" / "places.csv").open(encoding="utf-8", newline="") as file:
            original = list(csv.DictReader(file))
        self.assertEqual(len(rows), 2000)
        self.assertEqual(len({r["natural_earth_id"] for r in rows}), 2000)
        self.assertEqual(sum(r["capital"] == "1" for r in rows), sum(r["capital"] == "1" for r in original))
        self.assertEqual(sum(r["place_type"] != "settlement" for r in rows), 21)
        self.assertTrue({"Q39231", "Q33910", "Q82613", "Q43278"}.issubset({r["wikidata_id"] for r in rows}))
        self.assertTrue(all(r["image_status"] == "unverified" for r in rows))
        self.assertTrue(all(-90 <= float(r["latitude"]) <= 90 and -180 <= float(r["longitude"]) <= 180 for r in rows))

    def test_nearby_wraps_antimeridian_and_does_not_merge(self):
        points = [{"latitude": 0, "longitude": 179.99}, {"latitude": 0, "longitude": -179.99},
                  {"latitude": 0, "longitude": 170}]
        self.assertLess(distance_km(points[0], points[1]), 3)
        self.assertEqual(len(nearby(points)), 1)


if __name__ == "__main__":
    unittest.main()
