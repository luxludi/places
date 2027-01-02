#!/usr/bin/env python3
"""Collect the images shown on a Wikimedia Commons gallery page, with attribution.

Saves each image at up to 640 pixels high (never upscaled or cropped) and
records its metadata and best-guess place in data/images.csv.
"""

import argparse
import csv
import hashlib
import html
import io
import json
import math
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from heritage import SiteTableParser, is_photo, parse_sites

ROOT = Path(__file__).resolve().parent.parent
API = "https://commons.wikimedia.org/w/api.php"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
HERITAGE_PREFIX = "List_of_World_Heritage_Sites_in_"
CAPITALS_PAGE = "List_of_national_capitals"
LARGEST_CITIES_PAGE = "List_of_largest_cities"
USER_AGENT = "places-collector/0.1 (https://github.com/luxludi/places)"
DEFAULT_PAGE = "Commons:Featured_pictures/Places/Settlements"
TARGET_HEIGHT = 640
MINIMUM_HEIGHT = 480
# Wikimedia serves (and expects clients to request) these thumbnail widths.
STANDARD_WIDTHS = (330, 500, 960, 1280, 1920, 3840)
FIELDS = [
    "file_title", "local_file", "source_page", "original_url", "creator",
    "attribution", "uploader", "credit", "license", "license_url", "attribution_required",
    "modifications",
    "description", "latitude", "longitude", "location_source", "place_id",
    "place_name", "country", "match_method", "distance_km", "location_status",
    "original_width", "original_height", "original_bytes", "modified_width",
    "modified_height", "modified_bytes", "image_quality", "notes", "site_name",
    "location_text", "place_article", "discovery_page",
]
MANUAL_LOCATION_FIELDS = (
    "latitude", "longitude", "location_source", "place_id", "place_name",
    "country", "match_method", "distance_km", "location_status",
)
COUNTRY_ALIASES = {
    "united states of america": ("united states", "usa", "u.s."),
    "united kingdom": ("england", "scotland", "wales", "northern ireland"),
    "czechia": ("czech republic",),
}


class GalleryParser(HTMLParser):
    """Find the file titles linked from gallery thumbnails."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.titles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "li" and (self.depth or "gallerybox" in (attrs.get("class") or "").split()):
            self.depth += 1
        elif tag == "a" and self.depth:
            href = urllib.parse.unquote(attrs.get("href") or "")
            if href.startswith("/wiki/File:"):
                title = href[len("/wiki/"):].replace("_", " ")
                if title not in self.titles:
                    self.titles.append(title)

    def handle_endtag(self, tag):
        if tag == "li" and self.depth:
            self.depth -= 1


def gallery_titles(page_html):
    parser = GalleryParser()
    parser.feed(page_html)
    return parser.titles


def fetch(url, attempts=5):
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503) or attempt == attempts - 1:
                raise
            retry = error.headers.get("Retry-After", "")
            time.sleep(min(120, int(retry)) if retry.isdigit() else 5 * 2 ** attempt)
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(5 * 2 ** attempt)


def api(endpoint=API, **params):
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": 2, "maxlag": 5})
    for attempt in range(5):
        data = json.loads(fetch(f"{endpoint}?{query}"))
        if data.get("error", {}).get("code") != "maxlag":
            break
        time.sleep(5 * (attempt + 1))
    if "error" in data:
        raise RuntimeError(f"API error: {data['error']}")
    return data


def query_pages(titles, endpoint=API, **props):
    """Return {requested title: page data}, following API continuation."""
    result = {}
    for start in range(0, len(titles), 25):
        batch = titles[start:start + 25]
        params = {"action": "query", "titles": "|".join(batch), "redirects": 1, **props}
        pages, aliases, extra = {}, {}, {}
        while True:
            data = api(endpoint, **params, **extra)
            query = data["query"]
            for change in query.get("normalized", []) + query.get("redirects", []):
                aliases[change["from"]] = change["to"]
            for page in query.get("pages", []):
                merged = pages.setdefault(page["title"], {})
                for key, value in page.items():
                    if key == "coordinates":
                        merged.setdefault(key, []).extend(value)
                    else:
                        merged[key] = value
            if "continue" not in data:
                break
            extra = data["continue"]
        for title in batch:
            resolved = title
            while resolved in aliases:
                resolved = aliases[resolved]
            result[title] = pages.get(resolved, {})
        time.sleep(1)
    return result


def file_metadata(titles):
    return query_pages(
        titles, prop="imageinfo|coordinates", iiprop="url|size|user|extmetadata",
        iiextmetadatalanguage="en", coprop="type", coprimary="all", colimit="max",
    )


def usable_license(license_name):
    """Allow free licences that permit cropping; ND and NC are excluded."""
    text = license_name.casefold()
    if re.search(r"\b(nd|nc)\b", text):
        return False
    return text.startswith(("cc by", "cc-by", "cc0", "cc-zero", "public domain", "pd", "fal",
                            "gfdl", "attribution", "copyrighted free use"))


def place_text(title_text, countries):
    """Return "<place>, <country>" when a title states one."""
    parts = [re.sub(r"\(.*?\)|\d{4}.*", "", part).strip() for part in title_text.split(",")]
    for place, country in zip(parts, parts[1:]):
        if place and normalise(country) in countries:
            return f"{place}, {country}"
    return ""


def site_candidates(page, limit=0):
    """Return ({file title: site}) for the table photo and article photo of each site."""
    parsed = api(WIKIPEDIA_API, action="parse", page=page, prop="text", redirects=1)
    sites = parse_sites(parsed["parse"]["text"])
    print(f"Found {len(sites)} sites on {page}")
    if not sites:
        raise SystemExit("No site table found")
    if limit:
        sites = sites[:limit]
    articles = query_pages(
        [s["article"] for s in sites if s["article"]], WIKIPEDIA_API,
        prop="coordinates|pageimages", piprop="name", pilimit="max", colimit="max",
    )
    country = page.split(HERITAGE_PREFIX, 1)[1].replace("_", " ").removeprefix("the ")
    candidates = {}
    for site in sites:
        article = articles.get(site["article"], {})
        coordinates, source = site["coordinates"], "wikipedia_table_coordinates"
        if article.get("coordinates"):
            point = article["coordinates"][0]
            coordinates, source = (point["lat"], point["lon"]), "wikipedia_article_coordinates"
        lead = article.get("pageimage", "").replace("_", " ")
        lead = f"File:{lead}" if lead and is_photo(lead) else ""
        details = {
            "name": site["name"], "country": country, "coordinates": coordinates, "source": source,
            "location_text": ", ".join(filter(None, (site["location"] or site["name"], country))),
        }
        titles = [title for title in (site["image"], lead) if title]
        print(f"  {site['name']} | {site['location']} | {coordinates} | {len(set(titles))} photo(s)")
        for title in titles:
            candidates.setdefault(title, details)
    return candidates


def capital_rows(page_html):
    parser = SiteTableParser(section_id="List")
    parser.feed(page_html)
    if not parser.rows:
        raise ValueError("National capitals list table not found")
    headers = [cell["text"].strip().casefold() for cell in parser.rows[0]]
    if (len(headers) < 2 or headers[0] not in ("capital", "capital city", "city/town")
            or not headers[1].startswith("country")):
        raise ValueError(f"Unexpected national capitals table headers: {headers}")
    result = []
    inherited = {}
    for raw_cells in parser.rows[1:]:
        cells = []
        index = 0
        while raw_cells or index in inherited:
            if index in inherited:
                cell, remaining = inherited[index]
                if remaining == 1:
                    del inherited[index]
                else:
                    inherited[index] = (cell, remaining - 1)
            else:
                cell = raw_cells.pop(0)
                if cell["rowspan"] > 1:
                    inherited[index] = (cell, cell["rowspan"] - 1)
            cells.append(cell)
            index += 1
        if len(cells) < 2 or not cells[0]["links"]:
            continue
        name = cells[0]["links"][0]
        country = " ".join(cells[1]["text"].split())
        result.append({"name": name, "country": country, "article": cells[0]["links"][0]})
    return result


def capital_candidates(limit=0):
    parsed = api(WIKIPEDIA_API, action="parse", page=CAPITALS_PAGE, prop="text", redirects=1)
    capitals = capital_rows(parsed["parse"]["text"])
    print(f"Found {len(capitals)} capital rows")
    if not capitals:
        raise ValueError("National capitals table has no capital rows")
    return city_candidates(capitals, limit)


def largest_city_rows(page_html):
    parser = SiteTableParser(section_id=None)
    parser.feed(page_html)
    result = []
    for cells in parser.rows:
        if len(cells) < 3 or not cells[0]["links"]:
            continue
        population = "".join(cells[2]["text"].split()).replace(",", "")
        if not population.isdigit() or int(population) < 5_000_000:
            continue
        name = cells[0]["links"][0]
        country = " ".join(cells[1]["text"].split())
        if country:
            result.append({"name": name, "country": country, "article": name})
    if len(result) < 50:
        raise ValueError(f"Expected a large cities table; found only {len(result)} rows")
    return result


def largest_city_candidates(limit=0):
    parsed = api(WIKIPEDIA_API, action="parse", page=LARGEST_CITIES_PAGE, prop="text", redirects=1)
    cities = largest_city_rows(parsed["parse"]["text"])
    print(f"Found {len(cities)} largest city rows")
    return city_candidates(cities, limit)


def city_candidates(capitals, limit=0):
    if limit:
        capitals = capitals[:limit]
    articles = query_pages(
        list(dict.fromkeys(capital["article"] for capital in capitals)), WIKIPEDIA_API,
        prop="coordinates|pageimages", piprop="name", pilimit="max", colimit="max",
        coprimary="primary",
    )
    candidates = {}
    for capital in capitals:
        article = articles.get(capital["article"], {})
        lead = article.get("pageimage", "").replace("_", " ")
        if not lead or not is_photo(lead):
            print(f"No suitable lead image: {capital['name']}, {capital['country']}")
            continue
        point = next(iter(article.get("coordinates", [])), None)
        details = {
            **capital,
            "coordinates": (point["lat"], point["lon"]) if point else None,
            "source": "wikipedia_article_coordinates",
            "location_text": f"{capital['name']}, {capital['country']}",
        }
        title = f"File:{lead}"
        if title in candidates:
            print(f"Shared image (keeping first location for review): {title}")
        else:
            candidates[title] = details
            print(f"  {capital['name']} | {capital['country']} | {title}")
    print(f"Found {len(candidates)} distinct lead images")
    return candidates


def apply_capital(row, capital, places, source_page=CAPITALS_PAGE):
    row.update(site_name=capital["name"], location_text=capital["location_text"],
               place_article="https://en.wikipedia.org/wiki/" + urllib.parse.quote(
                   capital["article"].replace(" ", "_"), safe="()_,"),
               discovery_page="https://en.wikipedia.org/wiki/" + source_page,
               country=capital["country"])
    coordinates = capital["coordinates"]
    if coordinates:
        lat, lon = coordinates
        file_coordinates = None
        if row["location_source"].startswith("commons_") and row["latitude"] != "" and row["longitude"] != "":
            file_coordinates = (float(row["latitude"]), float(row["longitude"]))
        conflict = file_coordinates and distance_km(lat, lon, *file_coordinates) > 30
        row.update(latitude=lat, longitude=lon, location_source=capital["source"],
                   place_id="", place_name="", match_method="", distance_km="")
        row.update(locate(places, coordinates, capital["name"], ""), country=capital["country"])
        if conflict:
            row["location_status"] = "needs_review"
            row["notes"] = "Commons coordinates differ from the capital article by over 30 km."
    else:
        row.update(latitude="", longitude="", location_source="", place_id="", place_name="",
                   match_method="", distance_km="", location_status="needs_coordinates")
    return row


def apply_site(row, site, places):
    row.update(site_name=site["name"], location_text=site["location_text"], country=site["country"])
    if site["coordinates"]:
        lat, lon = site["coordinates"]
        match = locate(places, site["coordinates"], site["name"], "")
        row.update(latitude=lat, longitude=lon, location_source=site["source"],
                   place_id="", place_name="", match_method="", distance_km="")
        row.update(match, country=site["country"])
    elif row["location_source"].startswith("commons_"):
        row["location_status"] = "located"
    else:
        row.update(latitude="", longitude="", location_source="", place_id="", place_name="",
                   match_method="", distance_km="", location_status="needs_coordinates")
    return row


def plain(value):
    text = re.sub(r"<(style|script)\b.*?</\1>", " ", str(value or ""), flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[email removed]", text)
    return " ".join(text.split())


def normalise(text):
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " " + " ".join(re.findall(r"[a-z0-9]+", stripped.casefold())) + " "


def distance_km(lat1, lon1, lat2, lon2):
    a, b = math.radians(lat1), math.radians(lat2)
    value = (math.sin((b - a) / 2) ** 2
             + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(min(1, value)))


def load_places(paths):
    places = {}
    for path in paths:
        with path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                places.setdefault(row["natural_earth_id"], {
                    "id": row["natural_earth_id"], "name": row["name"],
                    "key": normalise(row["name"]), "country": row["country"],
                    "latitude": float(row["latitude"]), "longitude": float(row["longitude"]),
                    "population": int(row["population_estimate"] or 0),
                })
    return list(places.values())


def locate(places, coordinates, title_text, context_text):
    """Match an image to a place. Name-only matches are flagged for review."""
    title_key, context_key = normalise(title_text), normalise(context_text)
    if coordinates:
        lat, lon = coordinates
        near = sorted(
            ((distance_km(lat, lon, p["latitude"], p["longitude"]), p) for p in places
             if abs(p["latitude"] - lat) < 0.5),
            key=lambda pair: pair[0],
        )
        named = [(d, p) for d, p in near if d <= 30 and p["key"] in title_key + context_key]
        if named:
            distance, place = named[0]
            method = "coordinates_and_name"
        elif near and near[0][0] <= 5:
            distance, place = near[0]
            method = "nearest_within_5km"
        else:
            return {"location_status": "located"}
        return {"place_id": place["id"], "place_name": place["name"], "country": place["country"],
                "match_method": method, "distance_km": f"{distance:.2f}", "location_status": "located"}

    matches = []
    for place in places:
        if len(place["key"].strip()) < 4 or place["key"] not in title_key + context_key:
            continue
        country = place["country"].casefold()
        names = (country, *COUNTRY_ALIASES.get(country, ()))
        if any(name and normalise(name) in title_key + context_key for name in names):
            matches.append(place)
    if not matches:
        return {"location_status": "needs_location"}
    place = max(matches, key=lambda p: (p["key"] in title_key, len(p["key"]), p["population"]))
    return {"latitude": place["latitude"], "longitude": place["longitude"],
            "location_source": "matched_place", "place_id": place["id"], "place_name": place["name"],
            "country": place["country"], "match_method": "name_and_country",
            "location_status": "needs_review"}


def choose_coordinates(entries):
    """Prefer where the subject is over where the camera stood."""
    if not entries:
        return None, ""
    best = min(entries, key=lambda c: (c.get("type") != "object", not c.get("primary")))
    kind = "object" if best.get("type") == "object" else "file"
    return (best["lat"], best["lon"]), f"commons_{kind}_coordinates"


def download_url(info):
    """Smallest standard thumbnail that is at least TARGET_HEIGHT high."""
    width, height = info["width"], info["height"]
    if height <= TARGET_HEIGHT:
        return info["url"]
    needed = math.ceil(width * TARGET_HEIGHT / height)
    chosen = next((w for w in STANDARD_WIDTHS if w >= needed), None)
    if chosen is None or chosen >= width:
        return info["url"]
    data = api(action="query", titles=info["title"], prop="imageinfo", iiprop="url", iiurlwidth=chosen)
    return data["query"]["pages"][0]["imageinfo"][0]["thumburl"]


def save_resized(data, destination):
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 500_000_000
    with Image.open(io.BytesIO(data)) as source:
        profile = source.info.get("icc_profile")
        image = ImageOps.exif_transpose(source)
        if image.mode not in ("RGB", "L", "CMYK"):
            image = image.convert("RGB")
        if image.height > TARGET_HEIGHT:
            width = round(image.width * TARGET_HEIGHT / image.height)
            image = image.resize((width, TARGET_HEIGHT), Image.Resampling.LANCZOS)
        image.save(destination, "JPEG", quality=82, optimize=True, progressive=True,
                   icc_profile=profile)
        return image.size


def local_name(title):
    stem = title.removeprefix("File:").rsplit(".", 1)[0]
    slug = "-".join(normalise(stem).split())[:80] or "image"
    return f"{slug}-{hashlib.sha1(title.encode()).hexdigest()[:8]}.jpg"


def build_row(title, page, places):
    info = page["imageinfo"][0]
    meta = {key: plain(value.get("value")) for key, value in info.get("extmetadata", {}).items()}
    coordinates, source = choose_coordinates(page.get("coordinates"))
    if not coordinates and meta.get("GPSLatitude") and meta.get("GPSLongitude"):
        coordinates = (float(meta["GPSLatitude"]), float(meta["GPSLongitude"]))
        source = "commons_metadata"
    row = dict.fromkeys(FIELDS, "")
    row.update({
        "file_title": title, "source_page": info["descriptionurl"], "original_url": info["url"],
        "creator": meta.get("Artist", ""), "credit": meta.get("Credit", ""),
        "attribution": meta.get("Attribution", ""), "uploader": info.get("user", ""),
        "license": meta.get("LicenseShortName", ""), "license_url": meta.get("LicenseUrl", ""),
        "attribution_required": meta.get("AttributionRequired", ""),
        "description": meta.get("ImageDescription", "")[:600],
        "original_width": info["width"], "original_height": info["height"],
        "original_bytes": info["size"],
    })
    if coordinates:
        row.update(latitude=coordinates[0], longitude=coordinates[1], location_source=source)
    title_text = title.removeprefix("File:").rsplit(".", 1)[0]
    context = " ".join(meta.get(k, "") for k in ("ObjectName", "ImageDescription", "Categories"))
    row.update(locate(places, coordinates, title_text, context.replace("|", " ")))
    countries = {normalise(p["country"]) for p in places}
    row["location_text"] = place_text(title_text, countries)
    if row["location_text"] and row["location_status"] == "needs_location":
        row["location_status"] = "needs_coordinates"
    return row


def merge_manual(row, old):
    """Keep the reviewer's ratings, notes and hand-entered locations."""
    if not old:
        return row
    for field in ("image_quality", "notes"):
        row[field] = old.get(field, "")
    for field in ("site_name", "location_text"):
        row[field] = row.get(field) or old.get(field, "")
    if old.get("location_source") == "manual" or old.get("location_status") == "reviewed":
        for field in MANUAL_LOCATION_FIELDS:
            row[field] = old.get(field, "")
    return row


def read_existing(path):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as file:
        return {row["file_title"]: row for row in csv.DictReader(file)}


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[title] for title in sorted(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", default=DEFAULT_PAGE)
    parser.add_argument("--limit", type=int, default=0, help="0 means every image")
    args = parser.parse_args()

    sites = {}
    page_name = args.page.replace(" ", "_")
    city_mode = page_name in (CAPITALS_PAGE, LARGEST_CITIES_PAGE)
    if city_mode:
        sites = (capital_candidates(args.limit) if page_name == CAPITALS_PAGE
                 else largest_city_candidates(args.limit))
        titles = list(sites)
    elif args.page.startswith(HERITAGE_PREFIX):
        sites = site_candidates(args.page, args.limit)
        titles = list(sites)
    else:
        parsed = api(action="parse", page=args.page, prop="text", redirects=1)
        titles = gallery_titles(parsed["parse"]["text"])
        print(f"Found {len(titles)} gallery images on {args.page}")
        if args.limit:
            titles = titles[:args.limit]
    if not titles:
        raise SystemExit("No images found")

    places = load_places([ROOT / "data" / "shortlist.csv", ROOT / "data" / "places.csv"])
    output = ROOT / "data" / "images.csv"
    rows = read_existing(output)
    folder = ROOT / "images"
    folder.mkdir(exist_ok=True)
    failures = []
    for number, (title, page) in enumerate(file_metadata(titles).items(), 1):
        try:
            if city_mode and title in rows:
                print(f"Already collected: {title}")
                continue
            if "imageinfo" not in page:
                print(f"SKIPPED {title}: not on Commons (likely non-free)")
                continue
            info = {**page["imageinfo"][0], "title": page["title"]}
            row = build_row(title, page, places)
            if not usable_license(row["license"]):
                print(f"SKIPPED {title}: licence '{row['license']}'")
                continue
            if city_mode and not (row["creator"] or row["attribution"]):
                print(f"SKIPPED {title}: no creator or attribution")
                continue
            if info["height"] < MINIMUM_HEIGHT:
                print(f"SKIPPED {title}: only {info['height']} high")
                continue
            if title in sites:
                row = (apply_capital(row, sites[title], places, page_name) if city_mode
                       else apply_site(row, sites[title], places))
            row = merge_manual(row, rows.get(title))
            name = local_name(title)
            destination = folder / name
            if destination.exists():
                from PIL import Image

                with Image.open(destination) as image:
                    size = image.size
            else:
                size = save_resized(fetch(download_url(info)), destination)
                time.sleep(1)
            row.update({
                "local_file": f"images/{name}", "modified_width": size[0],
                "modified_height": size[1], "modified_bytes": destination.stat().st_size,
                "modifications": "resized and re-encoded as JPEG"
                                 if size[1] < row["original_height"] else "re-encoded as JPEG",
            })
            rows[title] = row
        except Exception as error:  # one bad file must not lose the whole run
            failures.append(title)
            print(f"FAILED {title}: {error}")
        if number % 25 == 0:
            write_rows(output, rows)
            print(f"Processed {number}/{len(titles)}", flush=True)
    write_rows(output, rows)

    statuses = [row["location_status"] for row in rows.values()]
    print("Rows:", len(rows), "failures:", len(failures))
    for status in sorted(set(statuses)):
        print(f"  {status}: {statuses.count(status)}")
    print("Below minimum height:",
          sum(int(row["modified_height"]) < MINIMUM_HEIGHT for row in rows.values()))
    if len(failures) > len(titles) / 10:
        raise SystemExit("More than 10% of images failed")


if __name__ == "__main__":
    main()
