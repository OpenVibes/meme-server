// Small controls the Studio's panels share.

import { fill, h } from "../ui.js";
import { icon } from "../icons.js";

export function section(title, ...kids) {
  return h("section.part", title && h("h3", title), kids);
}

const same = (a, b) => (a || "").toLowerCase() === (b || "").toLowerCase();

// Enter in a one-line wish does what the button beside it does.
export const onEnter = (run) => (e) => {
  if (e.key !== "Enter" || e.isComposing) return;
  e.preventDefault();
  run();
};

export function colours(S, label, value, onpick) {
  const t = S.meme.theme || {};
  const set = [...new Set(["#FFFFFF", "#17100C", t.accent, t.soft, t.bg, "#F2A59D", "#FFE08A", "#9CD67A"].filter(Boolean).map((c) => c.toUpperCase()))];
  const own = h("input", { type: "color", "aria-label": `${label}, any colour`, value: value || "#FFFFFF" });
  const wrap = h("label.swatch.own", { title: "Any colour" }, icon("plus", 16), own);
  const all = set.map((c) => h("button.swatch", { type: "button", title: c, "aria-label": `${label} ${c}`, vars: { "--c": c }, onclick: () => { paint(c); onpick(c); } }));
  const paint = (v) => {
    all.forEach((b, i) => b.setAttribute("aria-pressed", String(same(set[i], v))));
    const odd = v && !set.some((c) => same(c, v));
    wrap.classList.toggle("on", Boolean(odd));
    wrap.style.setProperty("--c", odd ? v : "transparent");
  };
  own.addEventListener("input", () => { paint(own.value.toUpperCase()); onpick(own.value.toUpperCase()); });
  paint(value);
  return h("div.colours", h("span.slider-label", label), h("div.swatches", { role: "group", "aria-label": label }, all, wrap));
}

// A grid of little pictures of this very meme, one pressed or several.
export function tiles(S, items, { pressed, onpick, body, shape = "square" }) {
  const el = h("div.tiles", { class: shape });
  const buttons = items.map((it) => {
    const img = body(it) && h("img", { alt: "", draggable: false });
    const b = h("button.tile", { type: "button", "aria-pressed": String(pressed(it)), title: it.hint || it.name, onclick: () => { onpick(it); refresh(); } },
      h("span.tile-pic", img), h("span.tile-name", it.name));
    if (img) S.thumbs.put(img, body(it));
    return b;
  });
  const refresh = () => buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(pressed(items[i]))));
  fill(el, buttons);
  el.refresh = refresh;
  return el;
}

// Why a button is off, said next to it.
export function modelLine(S, id) {
  const m = S.model(id);
  if (!m) return h("p.model-note", "The models are away. Everything else still works.");
  if (m.ready) return null;
  return h("p.model-note", `${m.name} isn't ready. ${m.note || "Everything else still works."}`);
}

export const grouped = (list) => [...Map.groupBy ? Map.groupBy(list, (x) => x.group) : list.reduce((m, x) => m.set(x.group, [...(m.get(x.group) || []), x]), new Map())];
