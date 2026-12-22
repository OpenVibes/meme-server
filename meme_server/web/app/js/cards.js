// Meme cards and the masonry that holds them.

import { patch } from "./api.js";
import { ago, story } from "./fmt.js";
import { store } from "./store.js";
import { avatar, complain, h, iconButton, reduced } from "./ui.js";

// Moving memes only move while they can be seen: a still is always there, the moving one comes and goes on top.
const moving = new IntersectionObserver((entries) => {
  for (const e of entries) {
    const img = e.target;
    if (e.isIntersecting && !reduced.matches) img.src = img.dataset.src;
    else img.removeAttribute("src");
  }
}, { rootMargin: "80px" });

export function picture(still, live, alt) {
  const el = h("span.pic", h("img.pic-still", { src: still, alt, decoding: "async", draggable: false }));
  if (live) {
    const img = h("img.pic-live", { "data-src": live, alt: "", decoding: "async", draggable: false });
    img.addEventListener("load", () => img.classList.add("on"));
    moving.observe(img);
    el.append(img);
    if (reduced.matches) {
      el.addEventListener("pointerenter", () => (img.src = live));
      el.addEventListener("pointerleave", () => { img.removeAttribute("src"); img.classList.remove("on"); });
    }
  }
  return el;
}

export const memePicture = (m) => picture(m.kind === "image" ? m.urls.card : m.urls.poster, m.kind === "image" ? null : m.urls.card, m.about || m.title || "Meme");

export async function like(meme) {
  const next = !meme.favourite;
  store.update({ ...meme, favourite: next });
  try {
    store.update(await patch(`/memes/${meme.id}`, { favourite: next }));
  } catch (e) {
    store.update(meme);
    complain(e);
  }
}

export function memeCard(meme, { friend = true } = {}) {
  let m = meme;
  const title = h("b.card-title");
  const line = h("span.card-line");
  const heart = iconButton("heart", "Favourite", (e) => { e.preventDefault(); e.stopPropagation(); like(m); }, { kind: "card-heart" });
  const pic = h("span.card-pic", { "data-morph": m.id }, memePicture(m));
  const a = h("a.card-link", { href: `#/m/${m.slug}`, draggable: false }, pic, h("span.card-words", title, line));
  const el = h("article.card", { "data-id": m.id }, a, heart);
  el.show = (next) => {
    m = next;
    title.textContent = m.title || (m.reading === "waiting" || m.reading === "running" ? "Reading it…" : "Untitled");
    line.replaceChildren(...[friend && m.friend && avatar(m.friend, 18), document.createTextNode([friend && m.friend?.name, ago(m.came_on || m.added_at)].filter(Boolean).join(", "))].filter(Boolean));
    a.setAttribute("aria-label", `${m.title || "Untitled"}. ${story(m)}`);
    a.href = `#/m/${m.slug}`;
    heart.classList.toggle("on", m.favourite);
    heart.setAttribute("aria-pressed", String(m.favourite));
    for (const [k, v] of Object.entries({ "--m-bg": m.theme?.bg, "--m-ink": m.theme?.ink, "--m-accent": m.theme?.accent })) if (v) el.style.setProperty(k, v);
  };
  el.show(m);
  lean(el, pic);
  return el;
}

// The picture leans a few degrees toward the pointer.
export function lean(el, target, most = 5) {
  el.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || reduced.matches) return;
    const r = el.getBoundingClientRect();
    target.style.setProperty("--rx", `${(0.5 - (e.clientY - r.top) / r.height) * most}deg`);
    target.style.setProperty("--ry", `${((e.clientX - r.left) / r.width - 0.5) * most}deg`);
  });
  el.addEventListener("pointerleave", () => {
    target.style.removeProperty("--rx");
    target.style.removeProperty("--ry");
  });
}

const WORDS = 58;
const shape = (m) => Math.min(2.1, Math.max(0.42, (m.height || 1) / (m.width || 1)));

// Every height is known before its picture loads, so nothing ever jumps. The DOM keeps the list's own order.
export class Masonry {
  constructor({ min = 210, gap = 20, friend = true } = {}) {
    this.friend = friend;
    this.el = h("div.masonry");
    this.min = min;
    this.gap = gap;
    this.cards = new Map();
    this.memes = [];
    this.watch = new ResizeObserver(() => this.layout());
    this.watch.observe(this.el);
  }

  set(memes) {
    this.memes = memes;
    const keep = new Set(memes.map((m) => m.id));
    for (const [id, card] of this.cards) {
      if (!keep.has(id)) {
        card.remove();
        this.cards.delete(id);
      }
    }
    memes.forEach((m, i) => {
      let card = this.cards.get(m.id);
      if (!card) {
        card = memeCard(m, { friend: this.friend });
        this.cards.set(m.id, card);
      } else card.show(m);
      if (this.el.children[i] !== card) this.el.insertBefore(card, this.el.children[i] || null);
    });
    this.layout(true);
  }

  show(meme) {
    const i = this.memes.findIndex((m) => m.id === meme.id);
    if (i < 0) return;
    this.memes[i] = meme;
    this.cards.get(meme.id).show(meme);
  }

  layout(force = false) {
    const width = this.el.clientWidth;
    if (!width || (!force && width === this.width)) return;
    this.width = width;
    const gap = width < 520 ? 12 : this.gap;
    const min = width < 520 ? 150 : this.min;
    const n = Math.max(2, Math.floor((width + gap) / (min + gap)));
    const w = (width - gap * (n - 1)) / n;
    const tops = Array(n).fill(0);
    for (const m of this.memes) {
      const c = tops.indexOf(Math.min(...tops));
      const pic = Math.round(w * shape(m));
      const s = this.cards.get(m.id).style;
      s.width = `${w}px`;
      s.setProperty("--pic", `${pic}px`);
      s.transform = `translate(${c * (w + gap)}px, ${tops[c]}px)`;
      tops[c] += pic + WORDS + gap;
    }
    this.el.style.height = `${Math.max(0, Math.max(...tops) - gap)}px`;
  }

  stop() {
    this.watch.disconnect();
  }
}

export function emptyState(art, title, text, action) {
  return h("div.empty", art, h("h2", title), text && h("p", text), action);
}
