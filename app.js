"use strict";

const canvas = document.querySelector("#globe");
const context = canvas.getContext("2d");
const status = document.querySelector("#status");
const details = document.querySelector("#details");
const heat = document.querySelector("#heat");
const projection = d3.geoOrthographic().clipAngle(90);
const path = d3.geoPath(projection, context);
const sphere = { type: "Sphere" };
let places = [], land, cells = [], visible = [], scaleFactor = 1, rotation = [-10, -20, 0];
let width, height, radius, pointer;

function resize() {
  const box = canvas.getBoundingClientRect();
  width = box.width;
  height = box.height;
  const pixelRatio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * pixelRatio);
  canvas.height = Math.round(height * pixelRatio);
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  radius = Math.min(width, height) * 0.46;
  draw();
}

function makeCells() {
  const counts = Array.from({ length: 18 * 36 }, () => 0);
  for (const p of places) {
    const x = Math.min(35, Math.floor((p.longitude + 180) / 10));
    const y = Math.min(17, Math.floor((Math.sin(p.latitude * Math.PI / 180) + 1) * 9));
    counts[y * 36 + x]++;
  }
  const result = [];
  for (let y = 0; y < 18; y++) {
    const south = Math.asin(y / 9 - 1) * 180 / Math.PI;
    const north = Math.asin((y + 1) / 9 - 1) * 180 / Math.PI;
    for (let x = 0; x < 36; x++) {
      const west = -180 + x * 10, east = west + 10;
      const ring = [[west, south], [west, north]];
      for (let lon = west + 1; lon <= east; lon++) ring.push([lon, north]);
      ring.push([east, south]);
      for (let lon = east - 1; lon >= west; lon--) ring.push([lon, south]);
      result.push({
        count: counts[y * 36 + x],
        geometry: { type: "Polygon", coordinates: [ring] },
      });
    }
  }
  return result;
}

function draw() {
  if (!land || !width || !height) return;
  context.clearRect(0, 0, width, height);
  projection.translate([width / 2, height / 2]).scale(radius * scaleFactor).rotate(rotation);
  context.beginPath(); path(sphere); context.fillStyle = "#183c52"; context.fill();
  context.beginPath(); path(land); context.fillStyle = "#415b58"; context.fill();

  if (heat.checked) {
    for (const cell of cells) {
      context.beginPath(); path(cell.geometry);
      context.fillStyle = cell.count ? d3.interpolateRgb("#406d6b", "#f8b650")(Math.min(1, Math.log1p(cell.count) / Math.log(101))) : "rgba(70, 90, 100, .25)";
      context.fill();
      context.strokeStyle = "rgba(185, 210, 210, .16)"; context.lineWidth = 0.4; context.stroke();
    }
  }
  context.beginPath(); path(sphere); context.strokeStyle = "#6b8994"; context.lineWidth = 1; context.stroke();

  const occupied = new Set();
  visible = [];
  const center = [-rotation[0], -rotation[1]];
  for (const p of places) {
    if (d3.geoDistance(center, [p.longitude, p.latitude]) >= Math.PI / 2) continue;
    const [x, y] = projection([p.longitude, p.latitude]);
    if (x < 0 || y < 0 || x >= width || y >= height) continue;
    const key = `${Math.floor(x / 8)},${Math.floor(y / 8)}`;
    if (occupied.has(key)) continue;
    occupied.add(key);
    visible.push({ ...p, x, y });
    context.beginPath(); context.arc(x, y, p.capital ? 2.8 : 1.8, 0, 2 * Math.PI);
    context.fillStyle = p.capital ? "#ffe39b" : "#f7b779"; context.fill();
  }
  status.textContent = `${places.length.toLocaleString()} candidates · ${visible.length.toLocaleString()} dots shown in this view`;
}

function showPlace(p) {
  details.replaceChildren();
  const title = document.createElement("strong");
  title.textContent = p.name;
  details.append(title);
  const location = document.createElement("div");
  location.textContent = `${p.country} · ${p.latitude.toFixed(3)}, ${p.longitude.toFixed(3)}`;
  details.append(location);
  const population = document.createElement("div");
  population.textContent = p.population ? `Population estimate: ${p.population.toLocaleString()} (year unknown)` : "Population estimate unavailable";
  details.append(population);
  if (p.wikidata && /^Q[1-9]\d*$/.test(p.wikidata)) {
    const link = document.createElement("a");
    link.href = `https://www.wikidata.org/wiki/${p.wikidata}`;
    link.textContent = "Wikidata";
    details.append(link);
  }
}

function zoom(factor) {
  scaleFactor = Math.max(1, Math.min(10, scaleFactor * factor));
  draw();
}

canvas.addEventListener("pointerdown", event => {
  pointer = { x: event.clientX, y: event.clientY, moved: false };
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointermove", event => {
  if (!pointer) return;
  const dx = event.clientX - pointer.x, dy = event.clientY - pointer.y;
  if (Math.abs(dx) + Math.abs(dy) > 0) pointer.moved = true;
  rotation[0] += dx * 90 / (radius * scaleFactor);
  rotation[1] = Math.max(-89.9, Math.min(89.9, rotation[1] - dy * 90 / (radius * scaleFactor)));
  pointer.x = event.clientX; pointer.y = event.clientY;
  draw();
});
canvas.addEventListener("pointerup", event => {
  if (pointer && !pointer.moved) {
    const box = canvas.getBoundingClientRect(), x = event.clientX - box.left, y = event.clientY - box.top;
    let nearest = null, distance = 10;
    for (const p of visible) {
      const d = Math.hypot(p.x - x, p.y - y);
      if (d < distance) { distance = d; nearest = p; }
    }
    if (nearest) showPlace(nearest);
  }
  pointer = null;
});
canvas.addEventListener("pointercancel", () => { pointer = null; });
canvas.addEventListener("wheel", event => { event.preventDefault(); zoom(event.deltaY < 0 ? 1.2 : 1 / 1.2); }, { passive: false });
document.querySelector("#zoom-in").addEventListener("click", () => zoom(1.3));
document.querySelector("#zoom-out").addEventListener("click", () => zoom(1 / 1.3));
document.querySelector("#reset").addEventListener("click", () => { scaleFactor = 1; rotation = [-10, -20, 0]; draw(); });
heat.addEventListener("change", draw);
window.addEventListener("resize", resize);

Promise.all([d3.csv("data/places.csv"), d3.json("data/land.geojson")]).then(([rows, geometry]) => {
  places = rows.map(row => ({
    name: row.name, country: row.country, wikidata: row.wikidata_id,
    latitude: Number(row.latitude), longitude: Number(row.longitude),
    population: Number(row.population_estimate), capital: row.capital === "1",
    rank: Number(row.label_rank),
  })).sort((a, b) => Number(b.capital) - Number(a.capital) || a.rank - b.rank || b.population - a.population || a.name.localeCompare(b.name));
  land = geometry;
  cells = makeCells();
  resize();
}).catch(error => {
  status.textContent = `Could not load data: ${error.message}. Serve this directory over HTTP (see README).`;
  console.error(error);
});
