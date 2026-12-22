// One search box: filters the shelf while you are on it, jumps anywhere from everywhere.

import { store } from "./store.js";
import { avatar, debounce, fill, h, isMac, modKey } from "./ui.js";
import { icon } from "./icons.js";
import { go, here } from "./router.js";

const PLACES = [
  ["Shelf", "/", "shelf"], ["Friends", "/friends", "friends"], ["Settings", "/settings", "settings"],
  ["Agents and keys", "/settings/keys", "key"], ["Models", "/settings/models", "settings"],
  ["Activity", "/settings/activity", "clock"], ["Trash", "/settings/trash", "trash"],
];

export function searchBox() {
  let asked = null;
  let at = -1;
  const input = h("input", {
    type: "search", role: "combobox", "aria-label": "Search memes, words and friends", "aria-expanded": "false",
    "aria-controls": "jumps", autocomplete: "off", spellcheck: "false", placeholder: "Search memes",
  });
  const list = h("div.jumps", { id: "jumps", role: "listbox", hidden: true });
  const el = h("div.search", { role: "search" }, icon("search", 20), input, h("kbd", `${modKey}K`), list);
  const onShelf = () => here()?.name === "shelf";

  const show = (on) => {
    list.hidden = !on;
    input.setAttribute("aria-expanded", String(on));
  };
  const mark = (i) => {
    const all = [...list.children];
    at = all.length ? (i + all.length) % all.length : -1;
    all.forEach((a, k) => a.setAttribute("aria-selected", String(k === at)));
    if (at >= 0) input.setAttribute("aria-activedescendant", all[at].id);
  };
  // On the shelf the results are the page itself, so nothing is picked until an arrow key asks for it.
  const unmark = () => {
    at = -1;
    [...list.children].forEach((a) => a.setAttribute("aria-selected", "false"));
    input.removeAttribute("aria-activedescendant");
  };
  const option = (n, path, ...kids) => {
    const a = h("a.jump", { href: "#" + path, role: "option", id: `jump-${n}`, tabIndex: -1, onclick: () => done() }, kids);
    a.path = path;
    return a;
  };
  const done = () => {
    show(false);
    asked?.abort();
    if (!onShelf()) input.value = "";
    input.blur();
  };

  const jump = debounce(async (q) => {
    asked?.abort();
    asked = new AbortController();
    const low = q.toLowerCase();
    const places = PLACES.filter(([name]) => name.toLowerCase().includes(low)).slice(0, 3);
    const friends = store.friends.filter((f) => f.name.toLowerCase().includes(low)).slice(0, 3);
    let memes = [];
    if (!onShelf()) {
      try {
        memes = (await store.list({ q, limit: 6 }, asked.signal)).memes;
      } catch {
        return;
      }
    }
    if (input.value.trim() !== q || document.activeElement !== input) return;
    let n = 0;
    fill(list,
      memes.map((m) => option(n++, `/m/${m.slug}`, h("img", { src: m.urls.poster, alt: "" }), h("span", m.title || "Untitled"), h("small", m.friend?.name))),
      friends.map((f) => option(n++, `/friends/${f.id}`, avatar(f, 32), h("span", f.name), h("small", "Their shelf"))),
      places.map(([name, path, ic]) => option(n++, path, icon(ic, 20), h("span", name))));
    show(n > 0);
    if (n && !onShelf()) mark(0);
    else unmark();
  }, 160);

  input.addEventListener("input", () => {
    const q = input.value.trim();
    if (onShelf()) store.tell("search", q);
    if (!q) {
      jump.cancel();
      show(false);
    } else jump(q);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (list.hidden) return;
      e.preventDefault();
      mark(at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1));
    } else if (e.key === "Enter") {
      const pick = list.hidden ? null : list.children[at];
      const q = input.value.trim();
      if (pick) go(pick.path);
      else if (!onShelf() && q) go("/?q=" + encodeURIComponent(q));
      else store.tell("search-enter", q);
      done();
    } else if (e.key === "Escape") {
      if (!list.hidden) show(false);
      else if (input.value) {
        input.value = "";
        if (onShelf()) store.tell("search", "");
      } else input.blur();
    }
  });
  input.addEventListener("focus", () => el.classList.add("on"));
  input.addEventListener("blur", () => {
    el.classList.remove("on");
    setTimeout(() => document.activeElement !== input && show(false), 150);
  });
  list.addEventListener("pointerdown", (e) => e.preventDefault());

  store.on("route", (ctx) => {
    show(false);
    input.value = ctx.name === "shelf" ? ctx.query.get("q") || "" : "";
  });
  document.addEventListener("keydown", (e) => {
    if (e.key.toLowerCase() !== "k" || !(isMac ? e.metaKey : e.ctrlKey) || document.querySelector("dialog[open]")) return;
    if (!el.isConnected) return;
    e.preventDefault();
    input.focus();
    input.select();
  });
  return el;
}
