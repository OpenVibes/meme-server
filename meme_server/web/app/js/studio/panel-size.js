import { fill, h, slider } from "../ui.js";
import { colours, grouped, section } from "./parts.js";

// Bars make the canvas taller. Everything already on it stays where it was on the picture.
function rebar(recipe, bars) {
  const old = { top: 0, bottom: 0, ...recipe.size.bars };
  const next = { top: 0, bottom: 0, color: "#FFFFFF", ...bars };
  const [was, will] = [1 + old.top + old.bottom, 1 + next.top + next.bottom];
  if (was !== will || old.top !== next.top) {
    for (const l of recipe.layers) {
      l.y = Number(((l.y * was - old.top + next.top) / will).toFixed(4));
      if (l.type === "text") l.size = Number(((l.size * was) / will).toFixed(4));
    }
  }
  if (next.top || next.bottom) recipe.size.bars = next;
  else delete recipe.size.bars;
}

export function sizePanel(S) {
  const el = h("div.panel-body");
  const now = () => S.book.recipe.size;
  const pick = (size) => {
    S.edit((r) => {
      rebar(r, {});
      r.size = size;
    });
    build();
  };
  const outline = (p) => {
    const [w, hgt] = p.width && p.height ? [p.width, p.height] : [S.meme.width, S.meme.height];
    const k = 40 / Math.max(w, hgt);
    return h("i.outline", { vars: { width: `${Math.max(9, w * k)}px`, height: `${Math.max(9, hgt * k)}px` } });
  };
  const option = (p) => h("button.size", { type: "button", "aria-pressed": String(now().platform === p.id), title: p.hint || p.name, onclick: () => pick({ platform: p.id }) },
    h("span.size-box", outline(p)), h("span.size-name", p.name), h("span.size-px", p.width ? `${p.width}×${p.height}` : p.id === "original" ? `${S.meme.width}×${S.meme.height}` : "As it is"));

  const build = () => {
    const size = now();
    const own = !size.platform;
    const w = h("input", { type: "number", min: "64", max: "2160", step: "1", "aria-label": "Width", value: own ? size.width : S.stage.shape.width });
    const hgt = h("input", { type: "number", min: "64", max: "2160", step: "1", "aria-label": "Height", value: own ? size.height : S.stage.shape.height });
    const clamp = (v) => Math.max(64, Math.min(2160, Math.round(Number(v) || 0)));
    const custom = () => pick({ width: clamp(w.value), height: clamp(hgt.value) });
    w.addEventListener("change", custom);
    hgt.addEventListener("change", custom);
    const bars = { top: 0, bottom: 0, color: "#FFFFFF", ...size.bars };
    const setBars = (values, step) => S.edit((r) => rebar(r, { ...r.size.bars, ...values }), `bars-${step}`);
    const groups = grouped(S.catalogue.platforms.filter((p) => p.id !== "original"));
    const original = S.catalogue.platforms.find((p) => p.id === "original") || { id: "original", name: "Original" };
    fill(el,
      section(null, h("div.sizes", option(original)),
        size.platform === "original" && h("div.bars",
          slider("Bar above", bars.top, { min: 0, max: 0.6, oninput: (v) => setBars({ top: v }, "top") }),
          slider("Bar below", bars.bottom, { min: 0, max: 0.6, oninput: (v) => setBars({ bottom: v }, "bottom") }),
          colours(S, "Bars", bars.color, (c) => setBars({ color: c }, "color")))),
      groups.map(([name, list]) => section(name, h("div.sizes", list.map(option)))),
      section("Your own", h("div.row.own-size", { class: own ? "on" : "" }, w, h("span", "×"), hgt, h("span.muted", "px"))));
  };
  build();
  return { el, rebuild: build };
}
