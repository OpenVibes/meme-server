// The mascot, inlined so its eyes can blink and its noodles can move.

import { h } from "./ui.js";

const cache = new Map();

export function slurp(mood = "full", size = 220) {
  const el = h("div.slurp", { class: mood, vars: { width: `${size}px` }, "aria-hidden": "true" });
  const file = mood === "empty" ? "img/slurp-empty.svg" : "img/slurp.svg";
  if (!cache.has(file)) cache.set(file, fetch(file).then((r) => (r.ok ? r.text() : "")));
  cache.get(file).then((text) => {
    const svg = new DOMParser().parseFromString(text, "image/svg+xml").documentElement;
    if (svg.nodeName === "svg") el.append(document.importNode(svg, true));
  }, () => {});
  return el;
}
