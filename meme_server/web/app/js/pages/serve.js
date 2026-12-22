import { get } from "../api.js";
import { bytes, describeVersion, limitFor, plural, seconds } from "../fmt.js";
import { go } from "../router.js";
import { loadDraft } from "../studio/draft.js";
import { tidy } from "../studio/book.js";
import { Thumbs } from "../studio/preview.js";
import { runJob, store } from "../store.js";
import { busy, button, complain, fill, h, noodle, toast } from "../ui.js";
import { icon } from "../icons.js";
import { fileUrl } from "../versions.js";
import { withMeme } from "./meme.js";

const LAST = "memeserver.last-served";
const lastServed = () => {
  try {
    return JSON.parse(localStorage.getItem(LAST)) || [];
  } catch {
    return [];
  }
};

export function servePage(ctx) {
  return withMeme(ctx, (meme, el) => {
    el.classList.add("serve-page");
    const thumbs = new Thumbs(meme.id);
    const picked = new Set(lastServed());
    let made = [];
    let versions = [];
    let source = "plain";
    let platforms = [];

    const head = h("header.serve-head",
      h("a.icon-btn", { href: `#/m/${meme.slug}`, "aria-label": "Back to the meme", title: "Back to the meme" }, icon("back")),
      h("div", h("h1", "Serve"), h("p.muted", meme.title || "Untitled")));
    const sources = h("div.sources", { role: "radiogroup", "aria-label": "What to serve" });
    const grid = h("div.platforms");
    const results = h("section.results", { "aria-label": "Served", hidden: true });
    const say = h("div.serve-say", { role: "status" });
    const send = button("Serve", { icon: "serve", kind: "primary big", onclick: () => serve() });
    const bar = h("div.serve-bar", say, send);

    const recipe = () => {
      if (source === "draft") return tidy(loadDraft(meme.id));
      if (source === "plain") return tidy({ layers: [{ id: "pic", type: "picture", asset: "original", x: 0.5, y: 0.5, w: 1 }] });
      return versions.find((v) => v.id === source)?.recipe;
    };

    const paintSources = () => {
      const all = [
        loadDraft(meme.id) && { id: "draft", name: "Your draft" },
        { id: "plain", name: "The meme as it is", src: meme.urls.poster },
        ...versions.map((v) => ({ id: v.id, name: v.name || "Version", src: v.urls.poster })),
      ].filter(Boolean);
      sources.hidden = all.length < 2;
      fill(sources, all.map((s) => {
        const img = h("img", { alt: "", draggable: false, class: s.src ? "on" : "", src: s.src });
        if (!s.src) thumbs.put(img, { recipe: tidy(loadDraft(meme.id)), max: 160 });
        return h("button.source", { type: "button", role: "radio", "aria-checked": String(s.id === source), onclick: () => {
          source = s.id;
          paintSources();
          paintGrid();
        } }, img, h("span", s.name));
      }));
    };

    const count = () => {
      const n = platforms.filter((p) => picked.has(p.id)).length;
      send.disabled = n === 0;
      send.querySelector("span").textContent = n ? `Serve ${n}` : "Serve";
      if (!send.hasAttribute("aria-busy")) say.textContent = n ? "Each one in its own size, under its own limit." : "Tick the places it should go.";
    };

    const paintGrid = () => {
      const r = recipe();
      const version = versions.find((v) => v.id === source);
      const moves = r ? Boolean(r.motion) || meme.kind !== "image" : version?.kind !== "image";
      fill(grid, platforms.map((p) => {
        const [w, hgt] = p.width ? [p.width, p.height] : [r?.size.width || version?.width || meme.width, r?.size.height || version?.height || meme.height];
        const img = h("img", { alt: "", draggable: false });
        if (r) thumbs.put(img, { recipe: r, platform: p.id, max: 260 });
        else {
          img.src = version.urls.poster;
          img.classList.add("on");
        }
        const box = h("input", { type: "checkbox", onchange: () => {
          if (box.checked) picked.add(p.id);
          else picked.delete(p.id);
          count();
        } });
        box.checked = picked.has(p.id);
        const kind = moves && p.animated ? p.animated.toUpperCase() : p.formats[0].toUpperCase();
        const most = limitFor(p, moves && p.animated);
        return h("label.platform", { title: p.hint }, box,
          h("span.platform-stage", h("span.platform-shape", { class: p.transparent ? "see-through" : "", vars: { "--r": String(w / hgt) } }, img)),
          h("span.platform-words", h("b", p.name), h("small", [kind, most ? `up to ${bytes(most)}` : null].filter(Boolean).join(", "))),
          h("i.tick", icon("check", 18)));
      }));
      count();
    };

    const serve = () => busy(send, async () => {
      const ids = platforms.filter((p) => picked.has(p.id)).map((p) => p.id);
      localStorage.setItem(LAST, JSON.stringify(ids));
      const line = noodle(0);
      const note = h("span");
      fill(say, line, note);
      try {
        const body = source === "plain" || source === "draft" ? { recipe: recipe() } : { version_id: source };
        const job = await runJob(`/memes/${meme.id}/serve`, { ...body, platforms: ids }, { signal: ctx.signal, onchange: (j) => {
          line.set(j.progress || null);
          note.textContent = j.note || "";
        } });
        const all = await get(`/memes/${meme.id}/versions`, { signal: ctx.signal });
        made = (job.result?.version_ids || []).map((id) => all.find((v) => v.id === id)).filter(Boolean);
        versions = all.filter((v) => !made.includes(v) && (v.kind !== "sticker" || v.id === source));
        paintResults();
        store.meme(meme.id).then((m) => store.update(m), () => {});
      } finally {
        send.removeAttribute("aria-busy");
        count();
      }
    });

    const paintResults = () => {
      results.hidden = !made.length;
      const zip = `/api/v1/memes/${meme.id}/serve.zip?versions=${made.map((v) => v.id).join(",")}`;
      fill(results, h("header", h("h2", { tabIndex: -1 }, `${plural(made.length, "file")}, ready`),
        made.length > 1 && h("a.btn.primary", { href: zip, download: `${meme.slug}.zip` }, icon("download"), h("span", "Download all"))),
      h("div.result-list", made.map((v) => {
        const p = platforms.find((x) => x.id === v.platform) || { name: v.name };
        const most = limitFor(p, v.seconds);
        const part = most ? Math.min(1, v.bytes / most) : 0;
        return h("article.result", { class: v.over_limit ? "over" : "" },
          h("a.result-pic", { href: v.urls.file, target: "_blank", rel: "noopener", title: "Open, or drag it out" }, h("img", { src: v.urls.card, alt: v.name || p.name })),
          h("div.result-words", h("b", p.name), h("span", `${v.format.toUpperCase()}, ${v.width}×${v.height}${v.seconds ? `, ${seconds(v.seconds)}` : ""}`),
            most ? h("span.limit", h("i", { vars: { "--part": `${Math.max(2, part * 100)}%` } }), `${bytes(v.bytes)} of ${bytes(most)}`) : h("span", bytes(v.bytes)),
            v.over_limit && h("span.bad", "Still over the limit at the smallest setting that looks right.")),
          h("a.icon-btn", { href: fileUrl(v), download: v.file_name || "", "aria-label": `Download for ${p.name}`, title: `Download, ${describeVersion(v)}` }, icon("download")));
      })));
      results.scrollIntoView({ block: "start", behavior: "smooth" });
      results.querySelector("h2")?.focus({ preventScroll: true });
      if (made.some((v) => v.over_limit)) toast("One of them is over its limit.", { kind: "bad" });
    };

    fill(el, head, sources, results, grid, bar);
    return {
      theme: undefined, show: () => {},
      start: async () => {
        fill(grid, noodle(null));
        try {
          const [cat, all] = await Promise.all([store.loadCatalogue(), get(`/memes/${meme.id}/versions`, { signal: ctx.signal })]);
          platforms = cat.platforms;
          versions = all.filter((v) => v.kind !== "sticker").slice(0, 12);
          const asked = ctx.query.get("v");
          if (asked && !versions.some((v) => v.id === asked)) versions = [...versions, ...all.filter((v) => v.id === asked)];
          source = asked && versions.some((v) => v.id === asked) ? asked : loadDraft(meme.id) && ctx.query.has("draft") ? "draft" : "plain";
          for (const id of [...picked]) if (!platforms.some((p) => p.id === id)) picked.delete(id);
          paintSources();
          paintGrid();
        } catch (e) {
          if (e.name !== "AbortError") {
            complain(e);
            go(`/m/${meme.slug}`);
          }
        }
      },
      leave: () => thumbs.stop(),
    };
  });
}
