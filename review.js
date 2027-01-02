"use strict";

const STORAGE_KEY = "places-image-review-v1";
const message = document.querySelector("#message");
const results = document.querySelector("#results");
const svg = document.querySelector("#diagram");
const svgNS = "http://www.w3.org/2000/svg";
const category = document.querySelector("#category");
const colors = ["#ff736c", "#62d9f5", "#ffcb4d", "#ac93ff", "#82e587", "#ff91dc", "#ffad65", "#e7f187"];
let images = [], targets = [], capitalIds = new Set(), scores = {}, index = 0, storageAvailable = true, storageReadable = true;

function coordinates(row) {
  if (!row.latitude || !row.longitude) return null;
  const lat = Number(row.latitude), lon = Number(row.longitude);
  return Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
    ? [lat, lon] : null;
}

function distance(a, b) {
  const rad = Math.PI / 180;
  const dLat = (b[0] - a[0]) * rad, dLon = (b[1] - a[1]) * rad;
  const x = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLon / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(Math.min(1, x)));
}

function bearing(a, b) {
  const rad = Math.PI / 180;
  const lat1 = a[0] * rad, lat2 = b[0] * rad, dLon = (b[1] - a[1]) * rad;
  const y = Math.sin(dLon) * Math.cos(lat2);
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
  return Math.atan2(y, x);
}

function isCapital(row) {
  return row.discovery_page === "https://en.wikipedia.org/wiki/List_of_national_capitals"
    || (row.place_id && capitalIds.has(row.place_id));
}

function selectTargets() {
  const mode = category.value;
  targets = images.filter(row => mode === "all" || (mode === "capital" ? isCapital(row) : !isCapital(row)));
  const firstUnscored = targets.findIndex(row => scores[row.file_title] === undefined);
  index = firstUnscored === -1 ? Math.max(0, targets.length - 1) : firstUnscored;
  render();
}

function displayName(row) {
  return row.site_name || row.place_name || row.location_text || row.file_title.replace(/^File:/, "");
}

function exportScores() {
  const entries = Object.entries(scores).sort(([a], [b]) => a.localeCompare(b))
    .map(([file_title, score]) => ({ file_title, score }));
  results.value = JSON.stringify({ version: 1, scores: entries }, null, 2);
}

function saveScores() {
  exportScores();
  if (!storageReadable) return;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(scores));
    storageAvailable = true;
  } catch (error) {
    storageAvailable = false;
    message.textContent = "Could not save scores in this browser. Copy your results before leaving this page.";
  }
}

function scoreCurrent(value) {
  if (!targets.length) return;
  scores[targets[index].file_title] = value;
  saveScores();
  if (index < targets.length - 1) index++;
  render();
}

function element(name, attributes = {}) {
  const node = document.createElementNS(svgNS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

function drawNearby(current) {
  const location = coordinates(current);
  const counts = document.querySelector("#counts");
  const nearbyMessage = document.querySelector("#nearby-message");
  svg.replaceChildren();
  if (!location) {
    counts.textContent = "Distances unavailable: this image has no valid coordinates.";
    nearbyMessage.textContent = "";
    return;
  }
  const nearby = images.filter(row => row.file_title !== current.file_title
      && scores[row.file_title] !== 0 && coordinates(row))
    .map(row => ({ row, km: distance(location, coordinates(row)) }))
    .sort((a, b) => a.km - b.km);
  const within100 = nearby.filter(item => item.km <= 100).length;
  const within1000 = nearby.filter(item => item.km <= 1000).length;
  counts.textContent = `${within100} within 100 km · ${within1000} within 1,000 km`;
  nearbyMessage.textContent = nearby.length ? `Showing ${Math.min(8, nearby.length)} of ${nearby.length} located images.` : "No other located images.";
  const centerX = 240, centerY = 290;
  const selected = nearby.slice(0, 8);
  selected.forEach(({ row, km }, i) => {
    if (km < 0.001) return;
    const angle = bearing(location, coordinates(row));
    const length = 88 - i * 6;
    svg.append(element("line", { x1: centerX, y1: centerY,
      x2: centerX + length * Math.sin(angle), y2: centerY - length * Math.cos(angle),
      stroke: colors[i], "stroke-width": 3, "stroke-linecap": "round" }));
  });
  const north = element("text", { x: centerX, y: centerY - 103, fill: "#b6cad2", "font-size": 13, "text-anchor": "middle" });
  north.textContent = "N";
  svg.append(north);
  if (selected.some(item => item.km < 0.001)) {
    nearbyMessage.textContent += " Images at the same coordinates have no direction.";
  }
  selected.forEach(({ row, km }, i) => {
    const left = i % 2 === 0;
    const x = left ? 5 : 350, y = 20 + Math.floor(i / 2) * 137;
    const image = element("image", { x, y, width: 125, height: 76, preserveAspectRatio: "xMidYMid meet", href: row.local_file });
    const title = element("title");
    title.textContent = displayName(row);
    image.append(title);
    svg.append(image);
    const border = element("rect", { x: x - 4, y: y - 4, width: 133, height: 84,
      fill: "none", stroke: colors[i], "stroke-width": 2 });
    svg.append(border);
    const preview = new Image();
    preview.onload = () => {
      const scale = Math.min(125 / preview.naturalWidth, 76 / preview.naturalHeight);
      const width = preview.naturalWidth * scale, height = preview.naturalHeight * scale;
      const imageX = x + (125 - width) / 2, imageY = y + (76 - height) / 2;
      image.setAttribute("x", imageX);
      image.setAttribute("y", imageY);
      image.setAttribute("width", width);
      image.setAttribute("height", height);
      border.setAttribute("x", imageX - 4);
      border.setAttribute("y", imageY - 4);
      border.setAttribute("width", width + 8);
      border.setAttribute("height", height + 8);
    };
    preview.src = row.local_file;
    const label = element("text", { x, y: y + 95, fill: "#eef4f7", "font-size": 12 });
    const name = displayName(row);
    label.textContent = name.length > 18 ? `${name.slice(0, 17)}…` : name;
    svg.append(label);
    const dist = element("text", { x, y: y + 112, fill: "#b6cad2", "font-size": 12 });
    dist.textContent = `${km < 1 ? km.toFixed(1) : Math.round(km).toLocaleString()} km`;
    svg.append(dist);
  });
  svg.append(element("circle", { cx: centerX, cy: centerY, r: 7, fill: "#ffe39b" }));
  const label = element("text", { x: centerX, y: centerY + 27, fill: "#eef4f7", "font-size": 12, "text-anchor": "middle" });
  label.textContent = "Current";
  svg.append(label);
}

function renderMetadata(row) {
  const metadata = document.querySelector("#metadata");
  metadata.replaceChildren();
  for (const [key, value] of Object.entries(row)) {
    if (!value || key === "local_file") continue;
    const term = document.createElement("dt");
    term.textContent = key.replaceAll("_", " ");
    const description = document.createElement("dd");
    if (["source_page", "original_url", "license_url", "place_article", "discovery_page"].includes(key)
        && /^https:\/\/(commons\.wikimedia\.org|upload\.wikimedia\.org|en\.wikipedia\.org|creativecommons\.org)\//.test(value)) {
      const link = document.createElement("a");
      link.href = value;
      link.textContent = value;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      description.append(link);
    } else {
      description.textContent = value;
    }
    metadata.append(term, description);
  }
}

function render() {
  document.querySelector("#review").hidden = !targets.length;
  document.querySelector("#empty").hidden = Boolean(targets.length);
  if (!targets.length) return;
  const row = targets[index], currentScore = scores[row.file_title];
  document.querySelector("#image-title").textContent = displayName(row);
  document.querySelector("#progress").textContent = `${index + 1} / ${targets.length} · ${Object.keys(scores).length} scored overall`;
  const image = document.querySelector("#image");
  image.src = row.local_file;
  image.alt = displayName(row);
  document.querySelector("#current-score").textContent = currentScore === undefined
    ? "Not scored" : currentScore === 0 ? "Rejected" : `Score: ${currentScore}`;
  document.querySelector("#previous").disabled = index === 0;
  document.querySelector("#next").disabled = index === targets.length - 1;
  document.querySelectorAll("#rating-buttons button").forEach(button => {
    button.setAttribute("aria-pressed", String(Number(button.dataset.score) === currentScore));
  });
  renderMetadata(row);
  drawNearby(row);
  if (storageAvailable) message.textContent = "Scores are saved locally in this browser.";
}

for (let value = 0; value <= 5; value++) {
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.score = value;
  button.textContent = value === 0 ? "0 Reject" : String(value);
  button.addEventListener("click", () => scoreCurrent(value));
  document.querySelector("#rating-buttons").append(button);
}
document.querySelector("#previous").addEventListener("click", () => { if (index > 0) { index--; render(); } });
document.querySelector("#next").addEventListener("click", () => { if (index < targets.length - 1) { index++; render(); } });
category.addEventListener("change", selectTargets);
document.addEventListener("keydown", event => {
  if (event.ctrlKey || event.altKey || event.metaKey || event.repeat
      || /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName) || event.target.isContentEditable) return;
  if (/^[0-5]$/.test(event.key)) { event.preventDefault(); scoreCurrent(Number(event.key)); }
});
document.querySelector("#copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(results.value);
    message.textContent = "Scores copied. Paste them into the chat.";
  } catch (error) {
    results.focus();
    results.select();
    message.textContent = "Clipboard access failed. The scores are selected; copy them manually.";
  }
});

try {
  const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
  if (!saved || Array.isArray(saved) || typeof saved !== "object"
      || Object.values(saved).some(value => !Number.isInteger(value) || value < 0 || value > 5)) {
    throw new Error("Invalid saved scores");
  }
  scores = saved;
} catch (error) {
  storageAvailable = false;
  storageReadable = false;
  message.textContent = "Could not read saved scores. Copy any results before leaving this page.";
}
exportScores();
Promise.all([d3.csv("data/images.csv"), d3.csv("data/places.csv")]).then(([rows, places]) => {
  images = rows.filter(row => row.file_title && /^images\/[a-z0-9-]+\.jpg$/.test(row.local_file));
  if (!images.length) throw new Error("No usable images found in the collection.");
  capitalIds = new Set(places.filter(place => place.capital === "1").map(place => place.natural_earth_id));
  selectTargets();
}).catch(error => {
  message.textContent = `Unable to load the image collection: ${error.message}`;
});
