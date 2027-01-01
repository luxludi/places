import tempfile
import unittest
from pathlib import Path

from build_shortlist import keep_curated
from collect_images import gallery_titles, locate, merge_manual, normalise


def place(identifier, name, country, lat, lon, population=0):
    return {"id": identifier, "name": name, "key": normalise(name), "country": country,
            "latitude": lat, "longitude": lon, "population": population}


PLACES = [
    place("1", "Zürich", "Switzerland", 47.38, 8.54),
    place("2", "Paris", "France", 48.85, 2.35),
    place("3", "Paris", "United States of America", 33.66, -95.55),
]


class ImageTests(unittest.TestCase):
    def test_gallery_links_only(self):
        page = ('<a href="/wiki/File:Icon.png">x</a><ul><li class="gallerybox">'
                '<a href="/wiki/File:A_%C3%BC.jpg">a</a></li></ul><a href="/wiki/File:Other.jpg">b</a>')
        self.assertEqual(gallery_titles(page), ["File:A ü.jpg"])

    def test_coordinates_match_nearby_place_or_stay_unmatched(self):
        near = locate(PLACES, (47.37, 8.55), "Zurich old town", "")
        self.assertEqual((near["place_id"], near["match_method"]), ("1", "coordinates_and_name"))
        self.assertEqual(locate(PLACES, (0, 0), "Paris", ""), {"location_status": "located"})

    def test_name_match_needs_country_and_review(self):
        self.assertEqual(locate(PLACES, None, "Paris at night", "")["location_status"], "needs_location")
        match = locate(PLACES, None, "Paris at night", "Texas, USA")
        self.assertEqual((match["place_id"], match["location_status"]), ("3", "needs_review"))

    def test_rerun_keeps_manual_values(self):
        row = merge_manual({"latitude": 1, "image_quality": ""},
                           {"latitude": "5", "location_source": "manual", "image_quality": "4"})
        self.assertEqual((row["latitude"], row["image_quality"]), ("5", "4"))

    def test_rebuild_keeps_curated_and_refuses_to_drop_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shortlist.csv"
            path.write_text("natural_earth_id,noteworthy,importance\n1,Tallest,5\n", encoding="utf-8")
            self.assertEqual(keep_curated([{"natural_earth_id": "1"}], path)[0]["noteworthy"], "Tallest")
            with self.assertRaises(ValueError):
                keep_curated([{"natural_earth_id": "2"}], path)


if __name__ == "__main__":
    unittest.main()
