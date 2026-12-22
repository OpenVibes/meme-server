// Background, stickers and effects.

import { runJob } from "../store.js";
import { busy, button, fill, h, slider } from "../ui.js";
import { colours, grouped, modelLine, onEnter, section, tiles } from "./parts.js";

const KINDS = [["none", "None"], ["color", "Colour"], ["gradient", "Two colours"], ["blur", "Blurred copy"], ["pattern", "Pattern"], ["picture", "Picture"], ["transparent", "See-through"]];

export function backgroundPanel(S) {
  const el = h("div.panel-body");
  let prompt = "";
  const bg = () => S.book.recipe.background;
  const set = (values, step) => S.edit((r) => { r.background = { ...r.background, ...values }; }, step && `bg-${step}`);
  const theme = S.meme.theme || {};
  const patternLook = (p) => ({ pattern: p.id, ...(p.color ? { color: p.color, color2: p.color2 } : {}) });
  const base = { color: theme.accent || "#F2A59D", color2: theme.panel || "#FFE08A", angle: 90, amount: 0.6 };
  const cut = () => S.assets.find((a) => a.kind === "cutout");
  const sample = (background) => ({ recipe: {
    v: 1, size: background.kind === "transparent" ? { platform: "wa-sticker" } : { width: 200, height: 200 }, background,
    layers: cut() ? [{ id: "p", type: "picture", asset: "cutout", x: 0.5, y: 0.6, w: 0.62 }] : [],
  }, max: 140 });

  const build = () => {
    const now = bg();
    const covered = S.book.recipe.layers.some((l) => l.type === "picture" && l.w >= 1 && !l.rotate && !S.asset(l.asset)?.transparent);
    const pictures = S.assets.filter((a) => a.kind !== "depth" && a.kind !== "cutout");
    const ask = h("input", { type: "text", maxlength: "200", placeholder: "a steamy ramen shop at night", "aria-label": "What to paint", value: prompt, onkeydown: onEnter(() => paint.click()), oninput: () => (prompt = ask.value) });
    const paint = button("Paint", { icon: "effects", disabled: !S.model("background")?.ready, onclick: () => busy(paint, async () => {
      if (!prompt.trim()) return void ask.focus();
      const job = await runJob(`/memes/${S.meme.id}/background`, { prompt: prompt.trim() }, { signal: S.signal });
      await S.loadAssets();
      const made = job.result?.asset_ids?.at(-1);
      if (made) S.edit((r) => { r.background = { kind: "picture", asset: made }; }, null, "job");
      return undefined;
    }) });
    fill(el,
      covered && now.kind !== "none" && section(null, h("p.model-note", "The picture covers it. Use the cutout or make the picture smaller to see it."),
        cut() && button("Use the cutout", { icon: "cutout", onclick: () => S.edit((r) => {
          const l = r.layers.find((x) => x.type === "picture");
          Object.assign(l, { asset: "cutout" });
        }) || build() })),
      section(null, tiles(S, KINDS.map(([id, name]) => ({ id, name })), {
        pressed: (k) => k.id === bg().kind,
        onpick: (k) => {
          const old = bg();
          const picked = { ...base, ...old, kind: k.id };
          if (k.id === "pattern") Object.assign(picked, patternLook(S.catalogue.patterns[0]));
          else if (k.id === "gradient" && old.kind !== "gradient") Object.assign(picked, { color: base.color, color2: base.color2 });
          if (k.id === "picture") picked.asset = S.assets.some((a) => a.id === old.asset) ? old.asset : pictures[0]?.id;
          set(picked);
          build();
        },
        body: (k) => sample({ ...base, kind: k.id, ...(k.id === "pattern" ? patternLook(S.catalogue.patterns[0]) : {}), ...(k.id === "picture" ? { asset: pictures[0]?.id } : {}) }),
      })),
      now.kind === "pattern" && section("Pattern", tiles(S, S.catalogue.patterns, {
        pressed: (p) => bg().pattern === p.id, onpick: (p) => { set(patternLook(p)); build(); },
        body: (p) => sample({ kind: "pattern", ...patternLook(p), amount: 0.6 }),
      })),
      ["color", "gradient", "pattern"].includes(now.kind) && section(null,
        colours(S, now.kind === "color" ? "Colour" : "First", now.color || base.color, (c) => set({ color: c }, "color")),
        now.kind !== "color" && colours(S, "Second", now.color2 || base.color2, (c) => set({ color2: c }, "color2")),
        now.kind === "gradient" && slider("Angle", now.angle ?? 90, { min: 0, max: 360, step: 5, show: (v) => `${v}°`, oninput: (v) => set({ angle: v }, "angle") }),
        now.kind === "pattern" && slider("Strength", now.amount ?? 0.6, { oninput: (v) => set({ amount: v }, "amount") })),
      now.kind === "blur" && section(null, slider("Blur", now.amount ?? 0.6, { oninput: (v) => set({ amount: v }, "amount") })),
      now.kind === "transparent" && S.platform()?.transparent === false && section(null, h("p.model-note", `${S.platform().name} can't be see-through. It goes on white there.`)),
      now.kind === "picture" && pictures.length > 0 && section(null, h("div.assets", pictures.map((a) => h("button.asset", {
        type: "button", "aria-pressed": String(now.asset === a.id), onclick: () => { set({ asset: a.id }); build(); },
      }, h("span.asset-pic", h("img", { src: a.card_url, alt: "", draggable: false })), h("span", a.label))))),
      section("Paint a new one", h("div.row", ask, paint), modelLine(S, "background")));
  };
  build();
  return { el, rebuild: build };
}

export function stickersPanel(S) {
  const el = h("div.panel-body");
  const layer = () => {
    const l = S.book.layer(S.selected);
    return l?.type === "sticker" ? l : null;
  };
  const put = (sticker) => {
    const n = S.book.recipe.layers.filter((l) => l.type === "sticker").length;
    const spot = [[0.8, 0.8, -12], [0.2, 0.78, 10], [0.8, 0.24, 8], [0.22, 0.24, -10]][n % 4];
    const l = { id: S.newId("s"), type: "sticker", sticker, x: spot[0], y: spot[1], w: 0.2, rotate: spot[2], opacity: 1 };
    S.edit((r) => void r.layers.push(l));
    S.select(l.id);
  };
  const set = (key, v) => S.edit((r) => { r.layers.find((l) => l.id === S.selected)[key] = v; }, `${S.selected}-${key}`);
  const build = () => {
    const l = layer();
    const own = h("input", { type: "text", maxlength: "16", placeholder: "Any emoji", "aria-label": "Any emoji" });
    const any = h("form.row", { onsubmit: (e) => { e.preventDefault(); if (own.value.trim()) put(own.value.trim()); own.value = ""; } }, own, button("Put it on", { type: "submit" }));
    fill(el,
      l && section(null,
        slider("Size", l.w, { min: 0.03, max: 1, oninput: (v) => set("w", v) }),
        slider("Turn", l.rotate || 0, { min: -180, max: 180, step: 1, show: (v) => `${Math.round(v)}°`, oninput: (v) => set("rotate", v) }),
        slider("Solid", l.opacity ?? 1, { min: 0.1, max: 1, oninput: (v) => set("opacity", v) })),
      section(null, any),
      section(null, tiles(S, S.catalogue.stickers, {
        shape: "stickers", pressed: (s) => layer()?.sticker === s.id, onpick: (s) => put(s.id),
        body: (s) => ({ recipe: { v: 1, size: { platform: "wa-sticker" }, background: { kind: "transparent" }, layers: [{ id: "s", type: "sticker", sticker: s.id, x: 0.5, y: 0.5, w: 0.86 }] }, max: 120 }),
      })));
  };
  build();
  return { el, rebuild: build };
}

export function effectsPanel(S) {
  const el = h("div.panel-body");
  // Only a picture layer can carry its own effects in a way that shows, so that is the other choice.
  const layer = () => {
    const l = S.book.layer(S.selected);
    return l?.type === "picture" ? l : null;
  };
  let whole = !layer();
  const list = (r) => (whole ? r.effects : (r.layers.find((l) => l.id === layer()?.id).effects ||= []));
  const now = () => (whole || !layer() ? S.book.recipe.effects : layer().effects || []);
  const info = (id) => S.catalogue.effects.find((e) => e.id === id) || { id, name: id };
  const theme = S.meme.theme || {};
  let grid = [];

  const applied = h("section.part.applied");
  const paintApplied = () => {
    applied.hidden = !now().length;
    fill(applied, now().map((fx) => h("div.fx",
      slider(info(fx.id).name, fx.amount ?? 0.6, { oninput: (v) => S.edit((r) => { list(r).find((x) => x.id === fx.id).amount = v; }, `fx-${whole}-${fx.id}`) }),
      h("button.text-btn", { type: "button", "aria-label": `Remove ${info(fx.id).name}`, onclick: () => flip({ id: fx.id }) }, "Remove"),
      fx.id === "duotone" && h("div.fx-colours",
        colours(S, "Dark", fx.color, (c) => S.edit((r) => { list(r).find((x) => x.id === "duotone").color = c; }, "duo1")),
        colours(S, "Light", fx.color2, (c) => S.edit((r) => { list(r).find((x) => x.id === "duotone").color2 = c; }, "duo2"))))));
  };
  const flip = (fx) => {
    S.edit((r) => {
      const all = list(r);
      const i = all.findIndex((x) => x.id === fx.id);
      if (i >= 0) all.splice(i, 1);
      else all.push({ id: fx.id, amount: info(fx.id).amount ?? 0.6, ...(fx.id === "duotone" ? { color: theme.bg || "#2B1055", color2: theme.accent || "#FFD36E" } : {}) });
    });
    paintApplied();
    grid.forEach((g) => g.refresh());
  };
  const build = () => {
    if (!layer()) whole = true;
    const pick = h("div.segmented", { role: "radiogroup", "aria-label": "Effects on" }, [["Everything", true], ["Just this picture", false]].map(([label, v]) => h("button", {
      type: "button", role: "radio", "aria-checked": String(whole === v), disabled: !v && !layer(), onclick: () => { whole = v; build(); },
    }, label)));
    grid = [];
    const base = S.plainRecipe();
    fill(el, layer() && section(null, pick), applied, grouped(S.catalogue.effects).map(([name, items]) => {
      const t = tiles(S, items, {
        pressed: (fx) => now().some((x) => x.id === fx.id), onpick: flip,
        body: (fx) => ({ recipe: { ...base, effects: [{ id: fx.id, amount: fx.amount ?? 0.6 }] }, max: 160 }),
      });
      grid.push(t);
      return section(name, t);
    }));
    paintApplied();
  };
  build();
  return { el, rebuild: build };
}
