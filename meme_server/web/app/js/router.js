// Hash routes. A page is a function that returns {el, title, theme?, leave?} right away and loads the rest itself.

import { reduced } from "./ui.js";
import { store } from "./store.js";
import { wear } from "./theme.js";

const routes = [];
let current = null;
let outlet = null;

export function route(pattern, load, name) {
  const keys = [];
  const re = new RegExp("^" + pattern.replace(/:(\w+)/g, (_, k) => (keys.push(k), "([^/]+)")) + "$");
  routes.push({ re, keys, load, name });
}

export const go = (path) => {
  if (location.hash === "#" + path) render();
  else location.hash = path;
};

export const here = () => current;

export function setQuery(params) {
  const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
  history.replaceState(null, "", "#" + current.path + (s ? "?" + s : ""));
  current.query = new URLSearchParams(s);
}

function parse() {
  const raw = decodeURI(location.hash.slice(1)) || "/";
  const [path, query = ""] = raw.split("?");
  for (const r of routes) {
    const m = path.match(r.re);
    if (m) {
      const params = Object.fromEntries(r.keys.map((k, i) => [k, decodeURIComponent(m[i + 1])]));
      return { path, params, query: new URLSearchParams(query), ...r };
    }
  }
  return null;
}

// The picture of one meme is the same thing on the shelf, its page and the Studio, so it travels between them.
const morphing = (ref) => {
  const id = ref && (store.peek(ref)?.id || ref);
  if (!id) return null;
  return [...outlet.querySelectorAll(`[data-morph="${CSS.escape(id)}"]`)].find((el) => {
    const r = el.getBoundingClientRect();
    return r.width && r.bottom > 0 && r.top < innerHeight;
  });
};

async function grow(ref, swap) {
  const from = ref && morphing(ref);
  if (reduced.matches || !from) return swap();
  if (document.startViewTransition) {
    from.style.viewTransitionName = "meme";
    const t = document.startViewTransition(() => {
      from.style.viewTransitionName = "";
      swap();
      const to = morphing(ref);
      if (to) to.style.viewTransitionName = "meme";
    });
    // A resize or a quick second click skips the animation; the page is still right.
    t.ready.catch(() => {});
    t.finished.catch(() => {}).finally(() => {
      const to = morphing(ref);
      if (to) to.style.viewTransitionName = "";
    });
    return t.updateCallbackDone;
  }
  const a = from.getBoundingClientRect();
  swap();
  const to = morphing(ref);
  if (!to) return undefined;
  const b = to.getBoundingClientRect();
  to.animate([
    { transform: `translate(${a.x - b.x}px, ${a.y - b.y}px) scale(${a.width / b.width}, ${a.height / b.height})`, transformOrigin: "0 0" },
    { transform: "none", transformOrigin: "0 0" },
  ], { duration: 500, easing: "cubic-bezier(.3,1.25,.4,1)" });
  return undefined;
}

export async function render() {
  const next = parse();
  if (!next) return go("/");
  const before = current;
  const stop = new AbortController();
  current = { ...next, signal: stop.signal, stop };
  const ctx = current;
  await grow(next.params.slug || before?.params.slug, () => {
    before?.page?.leave?.();
    before?.stop.abort();
    document.querySelectorAll("dialog[open]").forEach((d) => d.remove());
    const page = next.load(ctx);
    ctx.page = page;
    wear(page.theme);
    document.title = page.title ? `${page.title} · Meme Server` : "Meme Server";
    document.body.dataset.page = next.name;
    outlet.replaceChildren(page.el);
    scrollTo(0, page.scroll || 0);
    store.tell("route", ctx);
  });
  if (before && !document.activeElement?.closest(".topbar")) {
    focusTop(ctx.page.el);
  }
  return undefined;
}

function focusTop(el) {
  const target = el.querySelector("[data-focus], h1") || el;
  if (!target.hasAttribute("tabindex")) target.tabIndex = -1;
  target.focus({ preventScroll: true });
}

// A page that learned its real title or colours after loading.
export function repaint(ctx, { title, theme }) {
  if (ctx !== current) return;
  if (title) document.title = `${title} · Meme Server`;
  if (theme !== undefined) wear(theme);
  if (document.activeElement === ctx.page?.el) focusTop(ctx.page.el);
}

export function startRouter(el) {
  outlet = el;
  addEventListener("hashchange", render);
  return render();
}

export function stopRouter() {
  removeEventListener("hashchange", render);
  current?.page?.leave?.();
  current?.stop.abort();
  current = null;
  wear(null);
}
