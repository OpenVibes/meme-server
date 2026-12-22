import { get } from "../api.js";
import { borrowFiles } from "../add.js";
import { lost } from "../pages/meme.js";
import { go, repaint } from "../router.js";
import { runJob, store } from "../store.js";
import { avatar, busy, button, complain, debounce, dialog, field, fill, h, iconButton, menu, modKey, noodle, reduced, toast, typing } from "../ui.js";
import { icon } from "../icons.js";
import { fileUrl } from "../versions.js";
import { describeVersion } from "../fmt.js";
import { Book } from "./book.js";
import { loadDraft } from "./draft.js";
import { backgroundPanel, effectsPanel, stickersPanel } from "./panel-look.js";
import { movePanel } from "./panel-move.js";
import { picturePanel, uploadAsset } from "./panel-picture.js";
import { sizePanel } from "./panel-size.js";
import { textPanel } from "./panel-text.js";
import { Preview, Thumbs } from "./preview.js";
import { Stage } from "./stage.js";

const TOOLS = [
  ["text", "Text", textPanel], ["picture", "Picture", picturePanel], ["background", "Background", backgroundPanel],
  ["stickers", "Stickers", stickersPanel], ["effects", "Effects", effectsPanel], ["move", "Move", movePanel], ["size", "Size", sizePanel],
];
const TOOL_OF = { text: "text", picture: "picture", sticker: "stickers" };
const FORMATS = [["auto", "Whatever fits"], ["png", "PNG"], ["jpg", "JPG"], ["webp", "WebP"], ["gif", "GIF"], ["mp4", "MP4"]];
const small = matchMedia("(max-width: 979px)");

export function studioPage(ctx) {
  const el = h("div.studio");
  const slug = ctx.params.slug;
  const known = store.peek(slug);
  fill(el, h("div.waiting", noodle(null)));
  let S = null;
  (async () => {
    try {
      const meme = await store.meme(slug, ctx.signal);
      const [catalogue, assets, start] = await Promise.all([
        store.loadCatalogue(), get(`/memes/${meme.id}/assets`, { signal: ctx.signal }),
        loadDraft(meme.id) || get(`/memes/${meme.id}/recipe`, { signal: ctx.signal }),
      ]);
      if (ctx.signal.aborted) return;
      S = build(ctx, el, meme, catalogue, assets, start.recipe || start);
      repaint(ctx, { title: `${meme.title || "Meme"}, Studio` });
    } catch (e) {
      if (e.name === "AbortError") return;
      if (e.status === 404) fill(el, lost("No meme here", "It may be in the trash, or the link is old."));
      else fill(el, lost("The Studio didn't open", e.message));
    }
  })();
  return { el, title: known ? `${known.title || "Meme"}, Studio` : "Studio", leave: () => S?.stop() };
}

function build(ctx, el, meme, catalogue, assets, start) {
  const book = new Book(meme.id, start);
  let tool = "text";
  let panel = null;
  let playing = !reduced.matches;

  const S = {
    meme, catalogue, assets, book, signal: ctx.signal, selected: null,
    model: (id) => store.model(id),
    newId: (p) => `${p}${Math.random().toString(36).slice(2, 7)}`,
    asset: (ref) => S.assets.find((a) => (ref === "original" || ref === "cutout" ? a.kind === ref : a.id === ref)) || null,
    refOf: (id) => {
      const a = S.assets.find((x) => x.id === id);
      return a && (a.kind === "original" || a.kind === "cutout") ? a.kind : id;
    },
    loadAssets: async () => (S.assets = await get(`/memes/${meme.id}/assets`, { signal: ctx.signal })),
    mainPicture: () => {
      const l = book.layer(S.selected);
      return l?.type === "picture" ? l : book.recipe.layers.find((x) => x.type === "picture");
    },
    platform: () => catalogue.platforms.find((p) => p.id === book.recipe.size.platform) || null,
    nameOf: (l) => (l.type === "text" ? `Text: ${l.text.replace(/\n/g, " ") || "empty"}` : l.type === "sticker" ? `Sticker ${l.sticker}` : S.asset(l.asset)?.label || "Picture"),
    // What a picker shows an effect or a motion on: this meme's picture alone, small.
    plainRecipe: () => {
      const l = S.mainPicture();
      const asset = l && !S.asset(l.asset)?.seconds ? l.asset : "original";
      return { v: 1, size: { platform: "original" }, background: { kind: "none" }, layers: [{ id: "p", type: "picture", asset, x: 0.5, y: 0.5, w: 1 }], effects: [], motion: null };
    },
    edit: (change, step, from) => book.edit(change, step, from),
    select: (id, { edit = false } = {}) => {
      const layer = id && book.layer(id);
      const changed = S.selected !== (layer ? id : null);
      S.selected = layer ? id : null;
      const wanted = layer && TOOL_OF[layer.type];
      // Picking a layer opens its own tool, unless the open one works on it too.
      const keep = tool === "effects" || tool === "move" || tool === "size" || tool === "background";
      if (wanted && (edit || !keep) && (edit || !small.matches || isOpen())) openTool(wanted, edit);
      else if (changed && panel) panel.rebuild();
      stage.place();
      paintLayers();
    },
    play: (on) => {
      playing = on;
      paintPlay();
      settle();
    },
    addPicture: (ref) => {
      const id = S.newId("p");
      const first = !book.recipe.layers.some((l) => l.type === "picture");
      S.edit((r) => {
        const l = { id, type: "picture", asset: ref, x: 0.5, y: 0.5, w: first ? 1 : 0.45, rotate: 0, flip: false, opacity: 1, radius: 0, shadow: false, effects: [] };
        if (first) r.layers.unshift(l);
        else r.layers.push(l);
      }, null, "job");
      S.select(id);
    },
    addFiles: async (files) => {
      for (const file of files) {
        try {
          const asset = await uploadAsset(S, file);
          S.addPicture(asset.id);
        } catch (e) {
          complain(e);
        }
      }
    },
  };

  const thumbs = (S.thumbs = new Thumbs(meme.id));
  const stage = (S.stage = new Stage(S));
  const spinner = h("div.stage-busy", { hidden: true, "aria-hidden": "true" }, noodle(null));
  stage.el.append(spinner);
  let showBusy = 0;
  const preview = new Preview(meme.id, {
    onframe: (f) => stage.frame(f),
    onerror: (e) => stage.say(e ? e.message : "", Boolean(e)),
    sharp: () => Math.round(stage.pixels()),
    onbusy: (on) => {
      clearTimeout(showBusy);
      if (on) showBusy = setTimeout(() => (spinner.hidden = false), 350);
      else spinner.hidden = true;
    },
  });

  // Layers, in the order they are drawn.
  const strip = h("div.layers", { role: "group", "aria-label": "Layers, front to back" });
  const moveLayer = (id, by) => S.edit((r) => {
    const i = r.layers.findIndex((l) => l.id === id);
    const to = i + by;
    if (to < 0 || to >= r.layers.length) return false;
    r.layers.splice(to, 0, r.layers.splice(i, 1)[0]);
    return true;
  });
  const removeLayer = (id) => {
    if (!id) return;
    S.edit((r) => { r.layers = r.layers.filter((l) => l.id !== id); });
    S.select(null);
  };
  const duplicate = (id) => {
    const l = book.layer(id);
    if (!l) return;
    const copy = { ...structuredClone(l), id: S.newId(l.type[0]), x: Math.min(0.95, l.x + 0.05), y: Math.min(0.95, l.y + 0.05) };
    S.edit((r) => void r.layers.splice(r.layers.findIndex((x) => x.id === id) + 1, 0, copy));
    S.select(copy.id);
  };
  const chip = (l) => {
    const a = l.type === "picture" && S.asset(l.asset);
    const b = h("button.layer", { type: "button", "data-id": l.id, "aria-pressed": String(l.id === S.selected), onclick: () => !b.dragged && S.select(l.id === S.selected ? null : l.id) },
      l.type === "text" ? icon("text", 18) : l.type === "sticker" ? h("span.layer-emoji", stickerFace(l.sticker)) : a ? h("img", { src: a.card_url, alt: "", draggable: false }) : icon("picture", 18),
      h("span", l.type === "text" ? l.text.replace(/\n/g, " ") || "Empty text" : l.type === "sticker" ? stickerName(l.sticker) : a?.label || "Picture"));
    dragToReorder(b, l.id);
    return b;
  };
  const sticker = (id) => catalogue.stickers.find((s) => s.id === id);
  const stickerFace = (id) => (sticker(id) ? icon("stickers", 18) : id);
  const stickerName = (id) => sticker(id)?.name || "Emoji";
  const dragToReorder = (b, id) => {
    b.addEventListener("pointerdown", (e) => {
      if (e.button || e.pointerType === "touch") return;
      const from = e.clientX;
      b.dragged = false;
      const onmove = (ev) => {
        const dx = ev.clientX - from;
        if (!b.dragged && Math.abs(dx) < 6) return;
        b.dragged = true;
        b.style.transform = `translateX(${dx}px)`;
        b.classList.add("lifted");
      };
      const end = (ev) => {
        removeEventListener("pointermove", onmove);
        removeEventListener("pointerup", end);
        b.style.transform = "";
        b.classList.remove("lifted");
        if (!b.dragged) return;
        // The strip reads front to back, the recipe back to front.
        const others = [...strip.querySelectorAll(".layer")].filter((x) => x !== b);
        const at = others.filter((x) => x.getBoundingClientRect().left + x.offsetWidth / 2 < ev.clientX).length;
        S.edit((r) => {
          const i = r.layers.findIndex((l) => l.id === id);
          const [l] = r.layers.splice(i, 1);
          r.layers.splice(r.layers.length - at, 0, l);
        });
        setTimeout(() => (b.dragged = false));
        paintLayers();
      };
      addEventListener("pointermove", onmove);
      addEventListener("pointerup", end);
    });
  };
  const paintLayers = () => {
    const all = book.recipe.layers;
    const id = S.selected;
    const i = all.findIndex((l) => l.id === id);
    const hadFocus = strip.contains(document.activeElement);
    fill(strip, h("div.layers-row", [...all].reverse().map(chip)),
      id && h("div.layer-tools",
        iconButton("left", "Bring forward", () => moveLayer(id, 1), { disabled: i === all.length - 1 }),
        iconButton("right", "Send back", () => moveLayer(id, -1), { disabled: i === 0 }),
        iconButton("copy", "Duplicate", () => duplicate(id)),
        iconButton("trash", "Remove", () => removeLayer(id))));
    if (hadFocus) strip.querySelector('.layer[aria-pressed="true"]')?.focus({ preventScroll: true });
  };

  // Tools: tabs on the panel's edge, or a bar with a sheet on a small screen.
  const host = h("div.panel", { id: "studio-panel" });
  const tabs = h("div.tools", { role: "tablist", "aria-label": "Tools", "aria-orientation": small.matches ? "horizontal" : "vertical" }, TOOLS.map(([id, label]) => h("button.tool", {
    type: "button", role: "tab", id: `tool-${id}`, "data-id": id, "aria-controls": "studio-panel", onclick: () => (small.matches && tool === id && isOpen() ? closeSheet() : openTool(id)),
  }, icon(id, 22), h("span", label))));
  tabs.addEventListener("keydown", (e) => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    e.stopPropagation();
    const i = TOOLS.findIndex(([id]) => id === tool);
    openTool(TOOLS[(i + step + TOOLS.length) % TOOLS.length][0]);
    tabs.querySelector('[aria-selected="true"]').focus();
  });
  const isOpen = () => el.classList.contains("sheet-open");
  const closeSheet = () => {
    el.classList.remove("sheet-open");
    paintTabs();
  };
  const paintTabs = () => [...tabs.children].forEach((b) => {
    const on = b.dataset.id === tool && (!small.matches || isOpen());
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = b.dataset.id === tool ? 0 : -1;
  });
  const openTool = (id, focus = false) => {
    const again = panel && tool === id;
    tool = id;
    el.classList.add("sheet-open");
    if (again) panel.rebuild(focus);
    else {
      const [, label, make] = TOOLS.find(([t]) => t === id);
      panel = make(S);
      fill(host, h("header.panel-head", h("h2", label), iconButton("down", "Close the panel", closeSheet, { kind: "panel-close" })), panel.el);
      host.scrollTop = 0;
      host.setAttribute("aria-labelledby", `tool-${id}`);
      host.setAttribute("role", "tabpanel");
      if (focus) panel.rebuild(true);
    }
    paintTabs();
  };

  // Header
  const undo = iconButton("undo", `Undo (${modKey}Z)`, () => book.undo());
  const redo = iconButton("redo", "Redo", () => book.redo());
  const play = iconButton("play", "Play", () => S.play(!playing), { kind: "play" });
  const moves = () => {
    const r = book.recipe;
    return Boolean(r.motion) || r.layers.some((l) => l.type === "picture" && (S.asset(l.asset)?.seconds || (l.asset === "original" && meme.kind !== "image")));
  };
  const paintPlay = () => {
    play.hidden = !moves();
    play.replaceChildren(icon(playing ? "pause" : "play"));
    play.title = playing ? "Pause" : "Play";
    play.setAttribute("aria-label", play.title);
  };
  const settle = debounce(() => {
    if (playing && moves()) preview.play(book.recipe);
    else preview.draw(book.recipe);
  }, 500);
  const serve = button("Serve", { icon: "serve", kind: "primary", onclick: () => go(`/m/${meme.slug}/serve?draft=1`) });
  const save = button("Save", { icon: "check", kind: "save", title: "Save", onclick: () => saveSheet(S, moves()) });
  const more = iconButton("dots", "More", (e) => menu(e.currentTarget, [
    { label: "Start over", icon: "refresh", run: startOver },
    { label: "Last saved version", icon: "clock", run: lastSaved },
  ]), { "aria-haspopup": "menu", "aria-expanded": "false" });
  const startOver = () => {
    S.edit((r) => {
      Object.assign(r, { size: { platform: "original" }, background: { kind: "none" }, effects: [], motion: null,
        layers: [{ id: "pic", type: "picture", asset: "original", x: 0.5, y: 0.5, w: 1, rotate: 0, flip: false, opacity: 1, radius: 0, shadow: false, effects: [] }] });
    }, null, "history");
    S.select(null);
    toast("Back to the plain picture.", { action: "Undo", onaction: () => book.undo() });
  };
  const lastSaved = async () => {
    try {
      const r = await get(`/memes/${meme.id}/recipe`);
      S.edit((now) => {
        for (const k of Object.keys(now)) delete now[k];
        Object.assign(now, { effects: [], motion: null, background: { kind: "none" }, ...structuredClone(r.recipe || r) });
      }, null, "history");
      S.select(null);
    } catch (e) {
      complain(e);
    }
  };

  const head = h("header.studio-head",
    h("a.icon-btn", { href: `#/m/${meme.slug}`, "aria-label": "Back to the meme", title: "Back to the meme" }, icon("back")),
    h("h1", { "data-focus": true }, meme.title || "Untitled", meme.friend && avatar(meme.friend, 26)),
    h("div.head-mid", undo, redo, play), h("div.head-end", more, save, serve));
  fill(el, head, h("div.studio-main", stage.el, strip), h("div.studio-side", tabs, host));

  book.addEventListener("change", (e) => {
    if (S.selected && !book.layer(S.selected)) S.selected = null;
    stage.place();
    paintLayers();
    paintPlay();
    undo.disabled = !book.canUndo;
    redo.disabled = !book.canRedo;
    preview.draw(book.recipe);
    if (playing && moves()) settle();
    if (e.detail !== "hand") panel?.rebuild();
  });

  const keys = (e) => {
    if (document.querySelector("dialog[open], .menu")) return;
    const mod = e.metaKey || e.ctrlKey;
    const key = e.key.toLowerCase();
    if (mod && key === "z" && !(typing(e) && !e.target.closest(".panel"))) {
      e.preventDefault();
      if (e.shiftKey) book.redo();
      else book.undo();
      return;
    }
    if (typing(e) || (mod && key !== "d")) return;
    const step = e.shiftKey ? 0.02 : 0.004;
    const arrow = { arrowleft: [-step, 0], arrowright: [step, 0], arrowup: [0, -step], arrowdown: [0, step] }[key];
    const inStage = stage.el.contains(e.target) || e.target === document.body || strip.contains(e.target);
    if (arrow && S.selected && inStage) {
      e.preventDefault();
      S.edit((r) => {
        const l = r.layers.find((x) => x.id === S.selected);
        l.x = Number((l.x + arrow[0]).toFixed(4));
        l.y = Number((l.y + arrow[1]).toFixed(4));
      }, `nudge-${S.selected}`);
    } else if ((key === "delete" || key === "backspace") && S.selected && inStage) {
      e.preventDefault();
      removeLayer(S.selected);
    } else if (mod && key === "d" && S.selected) {
      e.preventDefault();
      duplicate(S.selected);
    } else if (key === "escape") S.select(null);
    else if (key === " " && inStage && moves()) {
      e.preventDefault();
      S.play(!playing);
    }
  };
  document.addEventListener("keydown", keys, { signal: ctx.signal });
  small.addEventListener("change", paintTabs, { signal: ctx.signal });

  const giveBack = borrowFiles((files) => S.addFiles(files), "Drop to put it on this meme");
  store.on("job", async (job) => {
    // A cutout that finishes on its own while the Studio is open becomes pickable right away.
    if (job.meme_id !== meme.id || job.state !== "done" || !job.result?.asset_ids?.length || S.assets.some((a) => a.id === job.result.asset_ids[0])) return;
    await S.loadAssets().catch(() => {});
    if (tool === "picture" || tool === "background") panel.rebuild();
  }, ctx.signal);

  undo.disabled = redo.disabled = true;
  if (small.matches) {
    paintTabs();
  } else openTool("text");
  paintLayers();
  paintPlay();
  stage.fit();
  preview.draw(book.recipe);
  if (playing && moves()) settle();

  S.stop = () => {
    giveBack();
    settle.cancel();
    preview.stop();
    thumbs.stop();
    stage.stop();
  };
  return S;
}

function saveSheet(S, moves) {
  const first = S.book.recipe.layers.find((l) => l.type === "text")?.text.replace(/\n/g, " ") || "";
  const name = h("input", { type: "text", maxlength: "120", autofocus: true, placeholder: "Name it, or don't", value: first.slice(0, 60) });
  const format = h("select", FORMATS.filter(([v]) => moves || (v !== "gif" && v !== "mp4")).map(([v, n]) => h("option", { value: v }, n)));
  const say = h("div.save-say", { role: "status" });
  const ok = button("Save", { icon: "check", kind: "primary", type: "submit" });
  const form = h("form.form", { onsubmit: (e) => {
    e.preventDefault();
    busy(ok, async () => {
      const bar = noodle(null);
      const note = h("span");
      fill(say, bar, note);
      try {
        const platform = S.book.recipe.size.platform;
        const job = await runJob(`/memes/${S.meme.id}/versions`, {
          recipe: S.book.recipe, format: format.value, ...(name.value.trim() ? { name: name.value.trim() } : {}),
          ...(platform && platform !== "original" ? { platform } : {}),
        }, { signal: S.signal, onchange: (j) => {
          bar.set(j.progress || null);
          note.textContent = j.note || "";
        } });
        const all = await get(`/memes/${S.meme.id}/versions`);
        const v = all.find((x) => job.result?.version_ids?.includes(x.id)) || all[0];
        store.meme(S.meme.id).then((m) => store.update(m), () => {});
        fill(d.el.querySelector(".dialog-body"), h("div.saved",
          h("img", { src: v.urls.card, alt: v.name || "The new version", vars: { "--ratio": `${v.width} / ${v.height}` } }),
          h("div", h("p", "Saved."), h("p.muted", describeVersion(v)),
            h("div.stack", h("a.btn.primary", { href: fileUrl(v), download: v.file_name || "" }, icon("download"), h("span", "Download")),
              button("Serve it", { icon: "serve", onclick: () => { d.close(); go(`/m/${S.meme.slug}/serve?v=${v.id}`); } }),
              button("Keep editing", { onclick: () => d.close() })))));
        d.el.querySelector(".dialog-foot")?.remove();
      } catch (err) {
        fill(say);
        throw err;
      }
    });
  } }, field("Name", name), field("Format", format), say, h("div.form-end", ok));
  const d = dialog("Save this version", form);
}

