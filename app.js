"use strict";

const canvas = document.querySelector("#globe");
const context = canvas.getContext("2d");
const status = document.querySelector("#status");
const details = document.querySelector("#details");
const heat = document.querySelector("#heat");
const dataset = document.querySelector("#dataset");
const rotationButton = document.querySelector("#rotation");
const projection = d3.geoOrthographic().clipAngle(90);
const path = d3.geoPath(projection, context);
const sphere = { type: "Sphere" };
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let places = [], land, cells = [], visible = [], scaleFactor = 1, rotation = [-10, -20, 0];
let datasets = {};
let width, height, radius, gutter, pointer;
let paused = reducedMotion.matches, lastFrame, lastDraw = 0;

function updateRotationButton() {
  rotationButton.textContent = paused ? "Resume rotation" : "Pause rotation";
  rotationButton.setAttribute("aria-pressed", String(paused));
}
updateRotationButton();

function resize() {
  const box = canvas.getBoundingClientRect();
  width = box.width;
  height = box.height;
  const pixelRatio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * pixelRatio);
  canvas.height = Math.round(height * pixelRatio);
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  gutter = Math.min(165, Math.max(65, width * 0.17));
  radius = Math.max(1, Math.min(width - 2 * gutter, height - 90) * 0.48);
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
  context.save();
  context.beginPath();
  context.rect(gutter, 0, width - 2 * gutter, height);
  context.clip();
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
    if (x < gutter || y < 0 || x >= width - gutter || y >= height) continue;
    const key = `${Math.floor(x / 8)},${Math.floor(y / 8)}`;
    if (occupied.has(key)) continue;
    occupied.add(key);
    visible.push({ ...p, x, y });
    context.beginPath(); context.arc(x, y, p.capital ? 2.8 : 1.8, 0, 2 * Math.PI);
    context.fillStyle = p.capital ? "#ffe39b" : "#f7b779"; context.fill();
  }
  context.restore();
  drawLabels();
  const message = `${places.length.toLocaleString()} ${dataset.value === "shortlist" ? "shortlist" : "settlement"} candidates · ${visible.length.toLocaleString()} dots shown in this view`;
  if (status.textContent !== message) status.textContent = message;
}

function drawLabels() {
  const middleX = width / 2, middleY = height / 2;
  const candidates = visible.slice().sort((a, b) =>
    Math.hypot(a.x - middleX, a.y - middleY) - Math.hypot(b.x - middleX, b.y - middleY)
  );
  const sides = [[], []];
  const availableHeight = Math.max(0, height - 100);
  const capacity = Math.min(10, Math.floor(availableHeight / 20));
  for (const p of candidates) {
    const side = p.x < middleX ? 0 : 1;
    if (sides[side].length < capacity) sides[side].push(p);
    if (sides[0].length + sides[1].length === 2 * capacity) break;
  }
  context.font = "12px system-ui, sans-serif";
  context.textBaseline = "middle";
  for (const [side, points] of sides.entries()) {
    points.sort((a, b) => a.y - b.y);
    const labelX = side === 0 ? gutter - 8 : width - gutter + 8;
    const elbowX = side === 0 ? gutter + 4 : width - gutter - 4;
    context.textAlign = side === 0 ? "right" : "left";
    points.forEach((p, index) => {
      const y = 50 + availableHeight * (index + 0.5) / points.length;
      context.beginPath();
      context.moveTo(p.x, p.y);
      context.lineTo(elbowX, y);
      context.lineTo(labelX, y);
      context.strokeStyle = "rgba(228, 223, 195, .65)";
      context.lineWidth = 0.8;
      context.stroke();
      context.fillStyle = "#eef4f7";
      const maxWidth = Math.max(1, gutter - 14);
      let label = p.name;
      if (context.measureText(label).width > maxWidth) {
        const characters = Array.from(label);
        while (characters.length && context.measureText(`${characters.join("")}…`).width > maxWidth) characters.pop();
        label = `${characters.join("")}…`;
      }
      context.fillText(label, labelX, y);
    });
  }
}

function animate(time) {
  if (lastFrame !== undefined && !paused && !pointer && !document.hidden) {
    rotation[0] = (rotation[0] + (time - lastFrame) * 360 / 90000) % 360;
    if (time - lastDraw >= 50) {
      draw();
      lastDraw = time;
    }
  }
  lastFrame = time;
  requestAnimationFrame(animate);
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
  population.textContent = p.type !== "settlement" ? `Type: ${p.type}` : p.population ? `Population estimate: ${p.population.toLocaleString()} (year unknown)` : "Population estimate unavailable";
  details.append(population);
  if (p.reason) {
    const note = document.createElement("div");
    note.textContent = `Selection: ${p.reason.replaceAll("_", " ")}. Image not yet verified.`;
    details.append(note);
  }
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
rotationButton.addEventListener("click", () => { paused = !paused; updateRotationButton(); });
document.addEventListener("visibilitychange", () => { lastFrame = undefined; });
heat.addEventListener("change", draw);
dataset.addEventListener("change", () => {
  places = datasets[dataset.value];
  cells = makeCells();
  details.textContent = "Select a place to see its details.";
  draw();
});
window.addEventListener("resize", resize);

function preparePlaces(rows) {
  return rows.map(row => ({
    name: row.name, country: row.country, wikidata: row.wikidata_id,
    latitude: Number(row.latitude), longitude: Number(row.longitude),
    population: Number(row.population_estimate), capital: row.capital === "1",
    rank: Number(row.label_rank), type: row.place_type || "settlement",
    reason: row.selection_reason || "",
  })).sort((a, b) => Number(b.capital) - Number(a.capital) || a.rank - b.rank || b.population - a.population || a.name.localeCompare(b.name));
}

Promise.all([d3.csv("data/places.csv"), d3.csv("data/shortlist.csv"), d3.json("data/land.geojson")]).then(([allRows, shortlistRows, geometry]) => {
  datasets = { all: preparePlaces(allRows), shortlist: preparePlaces(shortlistRows) };
  places = datasets[dataset.value];
  land = geometry;
  cells = makeCells();
  resize();
  requestAnimationFrame(animate);
}).catch(error => {
  status.textContent = `Could not load data: ${error.message}. Serve this directory over HTTP (see README).`;
  console.error(error);
});
