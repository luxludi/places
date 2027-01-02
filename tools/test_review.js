"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function reviewContext() {
  const nodes = new Map();
  function node(tagName = "div") {
    return {
      tagName: tagName.toUpperCase(), attributes: {}, children: [], dataset: {}, value: "",
      setAttribute(key, value) { this.attributes[key] = String(value); },
      getAttribute(key) { return this.attributes[key]; },
      append(...children) { this.children.push(...children); },
      replaceChildren() { this.children = []; },
      addEventListener() {},
    };
  }
  const document = {
    querySelector(selector) {
      if (!nodes.has(selector)) nodes.set(selector, node());
      return nodes.get(selector);
    },
    querySelectorAll() { return []; },
    createElement: node,
    createElementNS(namespace, tag) { return node(tag); },
    addEventListener() {},
  };
  document.querySelector("#category").value = "all";
  const localStorage = { getItem() { return null; }, setItem() {} };
  const context = vm.createContext({ document, localStorage, Image: class {}, console,
    d3: { csv() { return new Promise(() => {}); } } });
  const script = fs.readFileSync(path.join(__dirname, "..", "review.js"), "utf8");
  vm.runInContext(script, context);
  return { context, nodes };
}

test("bearings point north, east, south and west including across the date line", () => {
  const { context } = reviewContext();
  const angles = vm.runInContext(
    "[bearing([0,0],[1,0]), bearing([0,0],[0,1]), bearing([0,0],[-1,0]), bearing([0,179],[0,-179])]",
    context);
  assert.ok(Math.abs(angles[0]) < 1e-10);
  assert.ok(Math.abs(angles[1] - Math.PI / 2) < 1e-10);
  assert.ok(Math.abs(angles[2] - Math.PI) < 1e-10);
  assert.ok(Math.abs(angles[3] - Math.PI / 2) < 1e-10);
});

test("category filters targets, not neighbors, and rejected images leave counts", () => {
  const { context, nodes } = reviewContext();
  vm.runInContext(`
    images = [
      {file_title:"capital", local_file:"images/a.jpg", latitude:"0", longitude:"0", place_id:"1"},
      {file_title:"other", local_file:"images/b.jpg", latitude:"0.5", longitude:"0"},
      {file_title:"far", local_file:"images/c.jpg", latitude:"5", longitude:"0"}
    ];
    capitalIds = new Set(["1"]);
    category.value = "capital";
    selectTargets();
  `, context);
  assert.equal(vm.runInContext("targets.length", context), 1);
  assert.equal(nodes.get("#counts").textContent, "1 within 100 km · 2 within 1,000 km");
  const svg = nodes.get("#diagram");
  assert.equal(svg.children.filter(child => child.tagName === "LINE").length, 2);
  assert.deepEqual(svg.children.filter(child => child.tagName === "LINE").map(child => child.getAttribute("stroke")),
    svg.children.filter(child => child.tagName === "RECT").map(child => child.getAttribute("stroke")));
  vm.runInContext('scores.other = 0; render()', context);
  assert.equal(nodes.get("#counts").textContent, "0 within 100 km · 1 within 1,000 km");
  vm.runInContext('category.value = "other"; selectTargets()', context);
  assert.equal(vm.runInContext("targets.length", context), 2);
});
