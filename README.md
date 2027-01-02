# Places: coverage prototype

An offline-capable globe for exploring a provisional shortlist of 2,000 places.
The shortlist is **not yet a photo-verified or manually curated collection**.
It contains 1,979 settlements and 21 natural features. The original 7,342
settlements remain available in the viewer for comparison.

## Run locally

From this directory, run `python3 -m http.server 8000`, then open
<http://localhost:8000/>. No build or network connection is needed after
checkout. Drag the globe, scroll or use the buttons to zoom, and click a dot for
its details. Dots are screen-space thinned, prioritizing capitals and the
source's label ranks; zoom in to see more. The count shown is the number of
dots rendered, not the number of candidates in the visible hemisphere.
The globe rotates once every 90 seconds; use Pause rotation to stop it. Rotation
also pauses while dragging, and starts paused if the browser requests reduced
motion. Up to 20 displayed dots nearest the center are labeled, with up to 10
names on each side; on smaller screens fewer labels may fit.
Switch between the shortlist and all settlements using the selector. The grid
and counts reflect the selected dataset.

## Image collection

Run the **Collect images** workflow from the Actions tab (or
`python3 tools/collect_images.py`, which needs Pillow). It takes the gallery
thumbnails on a Commons page and reads each file's metadata through the Commons
API. The workflow commits `data/images.csv` and `images/` to the
`image-review` branch, not `main`.

Images are scaled to at most 640 pixels high, never upscaled and not yet
cropped, so panoramas are wider than 960. `original_*` columns describe the
Commons file and `modified_*` the saved copy. `location_status` is:

- `located`: has coordinates; `place_id` is filled if a known place matches.
- `needs_review`: no coordinates; guessed from place and country names.
- `needs_location`: unusable until a location is added.

To add a location by hand, set `latitude`, `longitude`,
`location_source=manual` and `location_status=reviewed`. Reruns keep manual
locations, `image_quality` and `notes`. Reuse must follow each row's license,
including creator credit and noting modifications. NoDerivatives (ND) and
NonCommercial (NC) images are excluded because images will be cropped.
ShareAlike (SA) images are fine with attribution; adapted copies stay under the
same license.

`data/shortlist.csv` has empty `noteworthy` and `importance` columns for later
curation; rebuilding the shortlist keeps their values.

## GitHub Pages

The site is static and works under a GitHub Pages project subpath. In repository
**Settings → Pages**, choose **GitHub Actions** as the source. The
`Deploy GitHub Pages` workflow publishes on pushes to `main` and can also be run
manually from the Actions tab. Pages availability for a private repository
depends on the account's plan and settings. Check the site's visibility before
enabling it: publishing can make repository content publicly accessible. The
relative asset paths also work on other static hosts.

The optional grid divides longitude into 10-degree bands and latitude into 18
equal increments of sine(latitude), producing 648 equal-surface-area cells.
The rendered cell edges approximate parallels with short geodesic segments.
Its colors represent all candidate counts, not just displayed dots. Empty
cells include oceans and uninhabited areas: they are not automatically gaps
to fill. The grid is a coverage aid, not a population density or geographic
fairness measure.

## Data and caveats

`data/shortlist.csv` records the selection reason, place type, source URL and
image verification status per candidate. To produce the current 2,000:

1. Include all 200 Natural Earth national-capital-flagged settlements and
   settlements with scale rank 0–4 (the source's broad-scale map priorities).
2. Add named natural features with Wikidata IDs from the 1:110m elevation and
   physical geography point layers, plus Mount Fuji, Uluru, Krakatoa and
   Victoria Falls from the 1:10m layers. These are starting points, not a
   complete list of natural wonders, and map-label coordinates may be approximate.
3. Give each source country or territory up to two settlements if eligible
   candidates exist. Fill the remaining places in scale-rank order, using
   estimated population and a modest country-count penalty to break ties.
   The latter two stages require a Wikidata ID to aid future research.

The rules are reproducible heuristics, **not** measures of global importance,
photographic quality or image availability. The source's capital flags and
country classifications are not authoritative. Population figures are old
and inconsistent, and geographic and population bias remains. All image
statuses are `unverified`; a Wikidata ID does not guarantee a usable photograph.
UNESCO sites, architecture and image licensing remain future work. Names and
coordinates should be reviewed before a final collection is assembled.
The `country` field holds the source's region instead of a country for natural
features; it is not a geopolitical classification.
`data/nearby-review.csv` flags pairs within 5 km for manual review; proximity
does not imply the places should be merged. Regenerate it with
`python3 tools/nearby_places.py`.

To regenerate the shortlist alongside the existing populated-places download:

```sh
BASE=https://raw.githubusercontent.com/nvkelso/natural-earth-vector/ca96624a56bd078437bca8184e78163e5039ad19/geojson
curl -L -o /tmp/ne-places.geojson "$BASE/ne_10m_populated_places.geojson"
curl -L -o /tmp/ne-elevation.geojson "$BASE/ne_110m_geography_regions_elevation_points.geojson"
curl -L -o /tmp/ne-geography.geojson "$BASE/ne_110m_geography_regions_points.geojson"
curl -L -o /tmp/ne-elevation-10m.geojson "$BASE/ne_10m_geography_regions_elevation_points.geojson"
curl -L -o /tmp/ne-geography-10m.geojson "$BASE/ne_10m_geography_regions_points.geojson"
python3 tools/build_shortlist.py /tmp/ne-places.geojson /tmp/ne-elevation.geojson /tmp/ne-geography.geojson /tmp/ne-elevation-10m.geojson /tmp/ne-geography-10m.geojson
```

`data/places.csv` contains 7,342 Natural Earth 1:10m populated-place records.
Every row is a candidate; `natural_earth_id` identifies the source record,
while `wikidata_id` is the source's suggested Wikidata match when available.
Coordinates come from the source point geometry. `population_estimate` is
Natural Earth's `POP_MAX`; its year and geographic boundary are not recorded
consistently and it should not be used as a current, comparable population
figure. Empty population fields are unknown. `capital` is the source's
`ADM0CAP` flag, not a guarantee of complete or uncontested capital coverage.
Country names reflect the source's classifications.

Natural Earth is public domain: [terms of use](https://www.naturalearthdata.com/about/terms-of-use/).
The populated places, natural feature layers and 1:110m land basemap were taken from
[natural-earth-vector](https://github.com/nvkelso/natural-earth-vector) at
revision `ca96624a56bd078437bca8184e78163e5039ad19`. To regenerate the CSV:

```sh
curl -L -o /tmp/ne-places.geojson https://raw.githubusercontent.com/nvkelso/natural-earth-vector/ca96624a56bd078437bca8184e78163e5039ad19/geojson/ne_10m_populated_places.geojson
python3 tools/import_natural_earth.py /tmp/ne-places.geojson
```

Records have **not** been merged or verified. Some share a Wikidata ID; nearby
points can also refer either to the same place or to distinct sites. Use
identity, coordinates and human review before merging, retaining provenance.
Coordinates alone must not merge a city with a landmark.

The bundled [D3](https://d3js.org/) 7.8.5 distribution is under the ISC license; see
`vendor/d3-LICENSE`. It is used to render the globe and geographic grid.

## Next sources and decisions

Future discovery sources include capital cities, most populous cities,
[most-visited palaces and monuments](https://en.wikipedia.org/wiki/List_of_most-visited_palaces_and_monuments),
[Wikipedia popular buildings and cities](https://en.wikipedia.org/wiki/Wikipedia:Popular_pages),
and [UNESCO World Heritage sites](https://whc.unesco.org/en/list/).
For image selection, consider Commons featured
[settlements](https://commons.wikimedia.org/wiki/Commons:Featured_pictures/Places/Settlements)
and [cityscapes](https://commons.wikimedia.org/wiki/Commons:Featured_pictures/Places/Architecture/Cityscapes).
None of these sources has been imported yet.

Prioritize gap review in Africa, Central Asia and islands while allowing Europe
to be substantially denser. The approximate 10:1 density preference is a
guide, not a hard threshold. Images are deferred: before downloading, record
each file's source, creator, license, attribution and any modification
requirements, and evaluate repository size and image storage.
