import { upload } from "../api.js";
import { runJob } from "../store.js";
import { busy, button, fill, h, slider, toast, toggle } from "../ui.js";
import { icon } from "../icons.js";
import { cropSheet, eraseSheet } from "./sheets.js";
import { colours, modelLine, section } from "./parts.js";

export function picturePanel(S) {
  const el = h("div.panel-body");
  const target = () => {
    const l = S.book.layer(S.selected);
    return l?.type === "picture" ? l : S.book.recipe.layers.find((x) => x.type === "picture") || null;
  };
  const edit = (change, step) => {
    const id = target()?.id;
    S.edit((r) => change(r.layers.find((l) => l.id === id), r), step && `${id}-${step}`);
  };
  const use = (ref) => {
    if (target()) edit((l) => { l.asset = ref; delete l.crop; });
    else S.addPicture(ref);
  };

  const fit = (cover) => edit((l) => {
    const a = S.asset(l.asset);
    const crop = l.crop || { w: 1, h: 1 };
    if (!a) return;
    const tall = ((a.height * crop.h) / (a.width * crop.w)) * (S.stage.shape.width / S.stage.shape.height);
    const w = cover ? Math.max(1, 1 / tall) : Math.min(1, 1 / tall);
    Object.assign(l, { x: 0.5, y: 0.5, rotate: 0, w: Number(w.toFixed(4)) });
  });

  // One model job whose picture takes the place of the current one.
  const make = (btn, path, body, done) => busy(btn, async () => {
    const id = target()?.id;
    const job = await runJob(path, body, { signal: S.signal });
    await S.loadAssets();
    const made = job.result?.asset_ids?.at(-1);
    if (!made) return;
    S.edit((r) => {
      const l = r.layers.find((x) => x.id === id);
      if (l) l.asset = S.refOf(made);
    }, null, "job");
    if (done) toast(done);
  });

  const build = () => {
    const l = target();
    const here = l && S.asset(l.asset);
    const file = h("input", { type: "file", accept: "image/*,video/mp4,video/webm", hidden: true, onchange: () => file.files[0] && S.addFiles([file.files[0]]) });
    const pics = h("div.assets", { role: "group", "aria-label": "Which picture" }, S.assets.filter((a) => a.kind !== "depth").map((a) => {
      const ref = S.refOf(a.id);
      return h("button.asset", { type: "button", "aria-pressed": String(l && S.asset(l.asset)?.id === a.id), title: a.made_with ? `${a.label}, made with ${a.made_with}` : a.label, onclick: () => { use(ref); build(); } },
        h("span.asset-pic", { class: a.transparent ? "see-through" : "" }, h("img", { src: a.card_url, alt: "", draggable: false })), h("span", a.label));
    }), h("button.asset", { type: "button", onclick: () => file.click() }, h("span.asset-pic.add", icon("plus", 24)), h("span", "Add one")), file);

    const cutout = S.assets.find((a) => a.kind === "cutout");
    const cut = button("Cut out", { icon: "cutout", disabled: !cutout && !S.model("cutout")?.ready, onclick: () => {
      if (cutout) return void (use("cutout"), build());
      return make(cut, `/memes/${S.meme.id}/cutout`, {});
    } });
    const big = button("Bigger", { icon: "bigger", disabled: !S.model("upscale")?.ready || !l, title: "Redraw it at twice the size", onclick: () =>
      make(big, `/memes/${S.meme.id}/upscale`, { asset: l.asset, scale: 2, style: "art" }, "Twice as big now.") });
    const rub = button("Erase words", { icon: "erase", disabled: !S.model("erase")?.ready || !l, onclick: () => eraseSheet(S, target(), build) });
    const moving = Boolean(here?.seconds);
    fill(el,
      section(null, pics),
      l && section(null, h("div.tools-grid", cut, !moving && big, !moving && rub,
        !moving && button("Crop", { icon: "crop", onclick: () => cropSheet(S, target(), (crop) => edit((x) => { x.crop = crop; })) }),
        button("Flip", { icon: "flip", onclick: () => edit((x) => { x.flip = !x.flip; }) }),
        button("Fill", { icon: "size", title: "Cover the whole canvas", onclick: () => fit(true) }),
        button("Fit", { icon: "picture", title: "Show all of it", onclick: () => fit(false) })),
      ["cutout", "upscale", "erase"].map((id) => S.model(id)?.ready ? null : id).filter(Boolean).slice(0, 1).map((id) => modelLine(S, id))),
      l && section(null,
        slider("Round corners", l.radius || 0, { min: 0, max: 0.5, oninput: (v) => edit((x) => { x.radius = v; }, "radius") }),
        slider("Outline", l.outline?.width || 0, { min: 0, max: 0.05, step: 0.001, show: (v) => `${Math.round(v * 1000)}`, oninput: (v) => edit((x) => { x.outline = v ? { color: x.outline?.color || "#FFFFFF", width: v } : null; }, "outline") }),
        colours(S, "Outline", l.outline?.color || "#FFFFFF", (c) => edit((x) => { x.outline = { width: x.outline?.width || 0.012, color: c }; }, "outline-colour")),
        toggle("Shadow", Boolean(l.shadow), (v) => edit((x) => { x.shadow = v; })),
        slider("Solid", l.opacity ?? 1, { min: 0.1, max: 1, oninput: (v) => edit((x) => { x.opacity = v; }, "opacity") })),
      !l && h("p.muted", "There's no picture on the canvas. Pick one above."));
  };
  build();
  return { el, rebuild: build };
}

export async function uploadAsset(S, file) {
  const form = new FormData();
  form.append("file", file);
  const asset = await upload(`/memes/${S.meme.id}/assets`, form);
  await S.loadAssets();
  return asset;
}

