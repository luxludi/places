import tempfile
import unittest
from pathlib import Path

from build_shortlist import keep_curated
from collect_images import (apply_capital, capital_rows, gallery_titles, largest_city_rows, locate,
                            merge_manual, normalise, place_text, usable_license)
from heritage import parse_sites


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

    def test_license_and_stated_place(self):
        self.assertTrue(usable_license("CC BY-SA 4.0"))
        for name in ("CC BY-ND 2.0", "CC BY-NC-SA 3.0", ""):
            self.assertFalse(usable_license(name))
        self.assertEqual(place_text("Ground in Kishtwar, Jammu, India (crop)", {normalise("India")}),
                         "Jammu, India")

    def test_site_table(self):
        page = ('<table class="wikitable"><tr><td>intro</td></tr></table>'
                '<h2 id="World_Heritage_Sites">x</h2><table class="wikitable">'
                '<tr><th>Site</th><th>Image</th><th>Location (region)</th></tr>'
                '<tr><th><a href="/wiki/Kizhi_Pogost">Kizhi Pogost</a><sup>[1]</sup></th>'
                '<td><a href="/wiki/File:Kizhi.jpg"><img></a></td><td>Karelia<br>'
                '<span class="geo-inline"><span class="geo">62.07; 35.22</span></span></td></tr></table>'
                '<table class="wikitable"><tr><th>Tentative</th></tr></table>')
        self.assertEqual(parse_sites(page), [{
            "name": "Kizhi Pogost", "article": "Kizhi Pogost", "image": "File:Kizhi.jpg",
            "location": "Karelia", "coordinates": (62.07, 35.22)}])

    def test_capitals_table(self):
        page = ('<table class="wikitable"><tr><td>other</td></tr></table>'
                '<h2 id="List">List</h2><table class="wikitable">'
                '<tr><th>City/Town</th><th>Country/Territory</th><th>Notes</th></tr>'
                '<tr><td><a href="/wiki/Paris">Paris</a><sup>[1]</sup></td>'
                '<td rowspan="2"><a href="/wiki/France">France</a></td><td>Note</td></tr>'
                '<tr><td><a href="/wiki/Lyon">Lyon</a></td><td>Another note</td></tr>'
                '</table><table class="wikitable"><tr><td>not included</td></tr></table>')
        self.assertEqual(capital_rows(page), [
            {"name": "Paris", "country": "France", "article": "Paris"},
            {"name": "Lyon", "country": "France", "article": "Lyon"}])
        with self.assertRaises(ValueError):
            capital_rows(page.replace("<th>Country/Territory</th>", "<th>Continent</th>"))

    def test_capital_location_conflict_requires_review(self):
        capital = {"name": "Paris", "country": "France", "article": "Paris",
                   "location_text": "Paris, France", "coordinates": (48.85, 2.35),
                   "source": "wikipedia_article_coordinates"}
        row = {"latitude": 10, "longitude": 10, "location_source": "commons_file_coordinates"}
        result = apply_capital(row, capital, PLACES)
        self.assertEqual(result["location_status"], "needs_review")
        self.assertEqual(result["place_name"], "Paris")
        self.assertIn("Commons coordinates", result["notes"])
        capital["coordinates"] = None
        self.assertEqual(apply_capital(row, capital, PLACES)["location_status"], "needs_coordinates")

    def test_largest_cities_table(self):
        row = ('<tr><th><a href="/wiki/Jakarta">Jakarta</a></th><td>Indonesia</td>'
               '<td>41,913,860<sup>[1]</sup></td><td>Special region</td></tr>')
        page = ('<table class="wikitable"><tr><th>City</th><th>Country</th>'
                '<th>UN population</th></tr>' + row * 50 + '</table>')
        cities = largest_city_rows(page)
        self.assertEqual(len(cities), 50)
        self.assertEqual(cities[0], {"name": "Jakarta", "country": "Indonesia", "article": "Jakarta"})
        with self.assertRaises(ValueError):
            largest_city_rows(page.replace("41,913,860", "4,000"))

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
