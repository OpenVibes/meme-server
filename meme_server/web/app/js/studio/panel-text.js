import { runJob } from "../store.js";
import { busy, button, fill, h, noodle, segmented, slider, toggle } from "../ui.js";
import { colours, onEnter, section } from "./parts.js";

const PLACES = { top: 0.1, bottom: 0.9, middle: 0.5 };
const TAKES_BOX = new Set(["bar", "label", "bubble"]);

const styleOf = (S, id) => S.catalogue.text_styles.find((s) => s.id === id);

export function newText(S, text, where) {
  const l = {
    id: S.newId("t"), type: "text", text, style: "classic", ...styleOf(S, "classic")?.defaults,
    x: 0.5, y: PLACES[where], w: 0.92, align: "center", rotate: 0, opacity: 1,
  };
  // A caption bar is there to be written on: the words go in it, dark on light.
  const bars = S.book.recipe.size.bars;
  const bar = bars?.[where];
  if (bar) {
    const total = 1 + (bars.top || 0) + (bars.bottom || 0);
    const y = where === "top" ? bar / 2 / total : 1 - bar / 2 / total;
    Object.assign(l, { style: "plain", ...styleOf(S, "plain")?.defaults, font: "inter", color: "#111111", y, size: Math.min(0.08, (bar / total) * 0.32) });
  }
  // Never on top of words that are already there: the next line down, or up from the bottom.
  const taken = S.book.recipe.layers.filter((x) => x.type === "text").map((x) => x.y);
  const line = (l.size || 0.09) * 1.5 * (where === "bottom" ? -1 : 1);
  for (let i = 0; i < 6 && taken.some((y) => Math.abs(y - l.y) < Math.abs(line) * 0.8); i++) l.y = Number((l.y + line).toFixed(4));
  return l;
}

const loadedFonts = new Set();
function fontName(font) {
  const name = `pick-${font.id}`;
  if (!loadedFonts.has(name)) {
    loadedFonts.add(name);
    const face = new FontFace(name, `url("${font.file}")`, { display: "swap" });
    document.fonts.add(face);
    face.load().catch(() => {});
  }
  return name;
}

export function textPanel(S) {
  const el = h("div.panel-body");
  const cat = S.catalogue;
  const layer = () => {
    const l = S.book.layer(S.selected);
    return l?.type === "text" ? l : null;
  };
  const set = (key, value, step) => S.edit((r) => { r.layers.find((l) => l.id === S.selected)[key] = value; }, `${S.selected}-${step || key}`);
  let ideas = [];
  let language = "en";
  let hint = "";

  const addText = (where, text) => {
    const l = newText(S, text, where);
    S.edit((r) => void r.layers.push(l));
    S.select(l.id, { edit: true });
  };

  const useIdea = (idea) => {
    S.edit((r) => {
      const texts = r.layers.filter((l) => l.type === "text");
      const at = (where) => texts.find((l) => (where === "top" ? l.y < 0.4 : l.y > 0.6));
      for (const where of ["top", "bottom"]) {
        const old = at(where);
        const words = (idea[where] || "").trim();
        if (old && words) old.text = words;
        else if (old) r.layers.splice(r.layers.indexOf(old), 1);
        else if (words) r.layers.push({ ...newText(S, words, where), id: S.newId("t") });
      }
    });
  };

  const ideasPart = () => {
    const list = h("div.ideas");
    const field = h("input", { type: "text", maxlength: "200", placeholder: "What about? Optional", "aria-label": "What the captions should be about", value: hint, onkeydown: onEnter(() => ask.click()), oninput: () => (hint = field.value) });
    const ask = button("Idea?", { icon: "idea", onclick: () => busy(ask, async () => {
      fill(list, noodle(null));
      try {
        const job = await runJob(`/memes/${S.meme.id}/captions`, { ...(hint.trim() ? { hint: hint.trim() } : {}), language, count: 6 }, { signal: S.signal });
        ideas = job.result?.captions || [];
      } finally {
        show();
      }
    }) });
    const show = () => fill(list, ideas.map((i) => h("button.idea", { type: "button", onclick: () => useIdea(i) }, i.top && h("span", i.top), i.bottom && h("span", i.bottom))));
    show();
    return section("Captions from the model",
      h("div.row", field, ask),
      segmented("Language", [{ value: "en", label: "English" }, { value: "hi", label: "Hindi" }, { value: "hinglish", label: "Hinglish" }], language, (v) => (language = v)),
      list);
  };

  const build = (focus) => {
    const l = layer();
    if (!l) {
      const texts = S.book.recipe.layers.filter((x) => x.type === "text");
      fill(el,
        section(null, h("div.row.wide-buttons",
          button("At the top", { icon: "plus", onclick: () => addText("top", "TOP TEXT") }),
          button("At the bottom", { icon: "plus", onclick: () => addText("bottom", "BOTTOM TEXT") }),
          button("In the middle", { icon: "plus", onclick: () => addText("middle", "TEXT") }))),
        texts.length > 0 && section("On the picture", texts.map((t) => h("button.text-pick", { type: "button", onclick: () => S.select(t.id, { edit: true }) }, t.text.replace(/\n/g, " ") || "Empty text"))),
        ideasPart());
      return;
    }
    const words = h("textarea.words", { rows: 2, maxlength: "500", "aria-label": "Text", placeholder: "Type something", value: l.text, oninput: () => set("text", words.value) });
    const style = h("div.styles", { role: "group", "aria-label": "Style" }, cat.text_styles.map((s) => {
      const { id } = s;
      const img = h("img", { alt: "", draggable: false });
      S.thumbs.put(img, { recipe: {
        v: 1, size: { width: 240, height: 120 }, background: { kind: "color", color: "#5B4032" },
        layers: [{ id: "s", type: "text", text: "Aa", x: 0.5, y: 0.5, w: 0.9, style: id, ...s.defaults, size: 0.42, upper: false }],
      }, max: 180 });
      return h("button.style", { type: "button", "aria-pressed": String(l.style === id), title: s.name, "aria-label": s.name, onclick: () => {
        S.edit((r) => {
          const t = r.layers.find((x) => x.id === S.selected);
          // A style brings its own colours and font; the size only changes when it was never touched.
          const old = styleOf(S, t.style)?.defaults;
          const { size, ...rest } = s.defaults || {};
          Object.assign(t, rest, { style: id });
          if (size && old?.size === t.size) t.size = size;
          if (id === "bubble") t.tail ||= "left";
        });
        build();
      } }, img);
    }));
    const fonts = h("div.fonts", { role: "group", "aria-label": "Font" }, cat.fonts.map((f) => h("button.font", {
      type: "button", "aria-pressed": String(l.font === f.id), vars: { "font-family": `"${fontName(f)}", Fredoka` }, onclick: (e) => {
        set("font", f.id);
        fonts.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget)));
      },
    }, f.name)));
    fill(el,
      section(null, words),
      section(null, style),
      section(null, fonts),
      section(null,
        slider("Size", l.size, { min: 0.02, max: 0.35, step: 0.005, oninput: (v) => set("size", v) }),
        colours(S, "Letters", l.color, (c) => set("color", c)),
        TAKES_BOX.has(l.style) && colours(S, "Box", l.box || "#FFFFFF", (c) => set("box", c)),
        !TAKES_BOX.has(l.style) && l.style !== "plain" && colours(S, l.style === "neon" ? "Light" : "Outline", l.stroke, (c) => set("stroke", c)),
        l.style === "classic" && slider("Outline width", l.stroke_width ?? 0.08, { min: 0, max: 0.25, oninput: (v) => set("stroke_width", v) }),
        h("div.row", segmented("Align", ["left", "center", "right"].map((v) => ({ value: v, icon: "align" + v, title: `Align ${v}` })), l.align || "center", (v) => set("align", v)),
          toggle("Capitals", l.upper !== false, (v) => set("upper", v))),
        l.style === "bubble" && segmented("Tail", [{ value: "left", label: "Tail left" }, { value: "right", label: "Right" }, { value: "none", label: "None" }], l.tail || "none", (v) => set("tail", v)),
        slider("Solid", l.opacity ?? 1, { min: 0.1, max: 1, oninput: (v) => set("opacity", v) })),
      section(null, button("Another text", { icon: "plus", onclick: () => S.select(null) })),
      ideasPart());
    if (focus) {
      words.focus({ preventScroll: true });
      words.select();
    }
  };
  build();
  return { el, rebuild: build };
}
