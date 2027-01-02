"""Parse the site table of a Wikipedia "List of World Heritage Sites in ..." page."""

import re
import urllib.parse
from html.parser import HTMLParser

SECTION_ID = "World_Heritage_Sites"
VOID_TAGS = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png", ".tif", ".tiff")


class SiteTableParser(HTMLParser):
    """Collect the cells of the first wikitable after the section heading."""

    def __init__(self, section_id=SECTION_ID):
        super().__init__()
        self.section_id = section_id
        self.in_section = section_id is None
        self.done = False
        self.stack = []  # (tag, classes) for open elements inside the table
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if self.done:
            return
        if not self.stack:
            if self.section_id is not None and attrs.get("id") == self.section_id:
                self.in_section = True
            elif tag == "table" and self.in_section and "wikitable" in classes:
                self.stack.append((tag, classes))
            return
        nested = any(open_tag == "table" for open_tag, _ in self.stack[1:])
        if not nested and tag == "tr":
            self.rows.append([])
        elif not nested and tag in ("td", "th") and self.rows:
            self.cell = {"text": "", "links": [], "files": [], "geo": "",
                         "rowspan": int(attrs.get("rowspan") or 1)}
            self.rows[-1].append(self.cell)
        elif tag == "a" and self.cell is not None:
            href = urllib.parse.unquote(attrs.get("href") or "")
            if href.startswith("/wiki/"):
                title = href[len("/wiki/"):].split("#")[0].replace("_", " ")
                if title.startswith("File:"):
                    self.cell["files"].append(title)
                elif not re.match(r"(Help|Wikipedia|Template|Special|Category|Portal):", title):
                    self.cell["links"].append(title)
        elif tag == "br" and self.cell is not None:
            self.cell["text"] += " "
        if tag not in VOID_TAGS:
            self.stack.append((tag, classes))

    def handle_endtag(self, tag):
        if not self.stack:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break
        if not self.stack:
            self.done = True

    def handle_data(self, data):
        if self.cell is None or not self.stack:
            return
        classes = {name for _, names in self.stack for name in names}
        if "geo" in self.stack[-1][1]:
            self.cell["geo"] = data
        hidden = any(tag in ("style", "sup", "script") for tag, _ in self.stack)
        if not hidden and not classes & {"geo-inline", "geo-inline-hidden", "geo-default", "geo-nondefault"}:
            self.cell["text"] += data


def parse_sites(page_html):
    """Return one dict per site row: name, article, image, location, coordinates."""
    parser = SiteTableParser()
    parser.feed(page_html)
    if not parser.rows:
        return []
    header = [cell["text"].strip().casefold() for cell in parser.rows[0]]
    location_column = next((i for i, text in enumerate(header) if text.startswith("location")), None)
    sites = []
    for cells in parser.rows[1:]:
        if len(cells) < 2 or not cells[0]["text"].strip():
            continue
        name = " ".join(cells[0]["text"].split()).rstrip("*†‡ ")
        location = ""
        if location_column is not None and location_column < len(cells):
            location = " ".join(cells[location_column]["text"].split()).strip(" ,;")
        geo = next((cell["geo"] for cell in cells if cell["geo"]), "")
        match = re.fullmatch(r"\s*(-?[\d.]+)\s*;\s*(-?[\d.]+)\s*", geo)
        files = [f for cell in cells[1:] for f in cell["files"] if is_photo(f)]
        sites.append({
            "name": name,
            "article": cells[0]["links"][0] if cells[0]["links"] else "",
            "image": files[0] if files else "",
            "location": location,
            "coordinates": (float(match[1]), float(match[2])) if match else None,
        })
    return sites


def is_photo(title):
    lower = title.casefold()
    return lower.endswith(PHOTO_SUFFIXES) and not re.search(r"\b(map|locator|logo|flag)\b",
                                                            lower.replace("_", " "))
