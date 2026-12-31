# Places: coverage prototype

An initial, offline-capable globe for exploring whether a worldwide collection
of approximately 10,000 places has useful geographic coverage. This is a
candidate set, **not yet a curated collection**. It contains settlements only,
so it cannot yet assess coverage of landmarks, natural sites or heritage sites.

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
Both the populated places and 1:110m land basemap were taken from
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
