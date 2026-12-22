// The canvas: the server's picture with handles on top. The handles follow the finger at once, the picture follows them.

import { h } from "../ui.js";
import { icon } from "../icons.js";

const SNAP = 7;
const rad = (deg) => (deg * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;
const spin = (x, y, a) => [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a)];
const round = (v, n = 4) => Number(v.toFixed(n));
let gestures = 0;

export class Stage {
  constructor(S) {
    this.S = S;
    this.shape = { width: S.meme.width, height: S.meme.height };
    this.known = new Map();
    this.picture = h("img.stage-img", { alt: "Preview", draggable: false });
    this.boxes = h("div.stage-boxes");
    this.grip = h("div.grip", { hidden: true },
      ["nw", "ne", "sw", "se"].map((c) => h("i.corner", { class: c, "data-act": "scale", "data-c": c })),
      ["w", "e"].map((c) => h("i.side", { class: c, "data-act": "side", "data-c": c })),
      h("i.turn", { "data-act": "turn" }, icon("rotate", 16)));
    this.guides = h("div.guides", { "aria-hidden": "true" }, h("i.gx"), h("i.gy"), h("i.safe"));
    this.canvas = h("div.canvas", { "data-morph": S.meme.id }, this.picture, this.guides, this.boxes, this.grip);
    this.status = h("div.stage-status", { role: "status" });
    this.el = h("div.stage", { "aria-label": "Canvas" }, this.canvas, this.status);
    this.picture.src = S.meme.urls.card;
    new ResizeObserver(() => this.fit()).observe(this.el);
    this.pointers = new Map();
    for (const type of ["pointerup", "pointercancel"]) addEventListener(type, (e) => this.pointers.delete(e.pointerId), { signal: S.signal });
    this.canvas.addEventListener("pointerdown", (e) => this.down(e));
    this.el.addEventListener("pointerdown", (e) => {
      if (!this.canvas.contains(e.target)) S.select(null);
    });
  }

  fit() {
    const pad = innerWidth < 700 ? 14 : 34;
    const [w, hgt] = [this.el.clientWidth - pad * 2, this.el.clientHeight - pad * 2];
    if (w <= 0 || hgt <= 0) return;
    const k = Math.min(w / this.shape.width, hgt / this.shape.height);
    this.w = Math.round(this.shape.width * k);
    this.h = Math.round(this.shape.height * k);
    this.canvas.style.width = `${this.w}px`;
    this.canvas.style.height = `${this.h}px`;
    this.place();
  }

  pixels() {
    return Math.max(this.w || 0, this.h || 0) * Math.min(2, devicePixelRatio || 1);
  }

  frame({ blob, layers, canvas, recipe }) {
    const url = URL.createObjectURL(blob);
    const old = this.url;
    this.url = url;
    this.picture.src = url;
    if (old) setTimeout(() => URL.revokeObjectURL(old), 1500);
    if (canvas && canvas.width / canvas.height !== this.shape.width / this.shape.height) {
      this.shape = canvas;
      this.fit();
    }
    for (const l of layers) {
      const from = recipe.layers.find((x) => x.id === l.id);
      if (from) this.known.set(l.id, { ...l, from });
    }
    this.place();
  }

  // Where a layer is now: the server's last layout, moved along by whatever changed since.
  box(layer) {
    const k = this.known.get(layer.id);
    if (!k) {
      const guess = layer.type === "text" ? (layer.size || 0.09) * 1.3 : ((layer.w || 0.2) * this.w) / this.h;
      return { x: layer.x, y: layer.y, w: layer.w || 0.2, h: guess, rotate: layer.rotate || 0 };
    }
    const f = k.from;
    const grow = layer.type === "text" ? (layer.size || 1) / (f.size || 1) : (layer.w || 1) / (f.w || 1);
    return {
      x: k.x + layer.x - f.x, y: k.y + layer.y - f.y,
      w: layer.type === "text" ? k.w * ((layer.w || 1) / (f.w || 1)) : k.w * grow, h: k.h * grow,
      rotate: (k.rotate || 0) + (layer.rotate || 0) - (f.rotate || 0),
    };
  }

  setBox(el, b) {
    el.style.width = `${b.w * this.w}px`;
    el.style.height = `${b.h * this.h}px`;
    el.style.transform = `translate(${b.x * this.w}px, ${b.y * this.h}px) translate(-50%, -50%) rotate(${b.rotate}deg)`;
  }

  place() {
    if (!this.w) return;
    const { S } = this;
    const layers = S.book.recipe.layers;
    const have = new Map([...this.boxes.children].map((b) => [b.dataset.id, b]));
    layers.forEach((l, i) => {
      let el = have.get(l.id);
      have.delete(l.id);
      if (!el) {
        el = h("div.box", { "data-id": l.id, tabIndex: 0, role: "button", onfocus: () => el.matches(":focus-visible") && S.select(l.id), onkeydown: (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            S.select(l.id, { edit: true });
          }
        } });
      }
      el.setAttribute("aria-label", S.nameOf(l));
      el.setAttribute("aria-pressed", String(l.id === S.selected));
      el.dataset.type = l.type;
      if (this.boxes.children[i] !== el) this.boxes.insertBefore(el, this.boxes.children[i] || null);
      this.setBox(el, this.box(l));
    });
    have.forEach((el) => el.remove());
    const on = S.book.layer(S.selected);
    this.grip.hidden = !on;
    if (on) {
      this.setBox(this.grip, this.box(on));
      this.grip.dataset.type = on.type;
    }
  }

  safe() {
    const s = this.S.platform()?.safe;
    return s && (s.top || s.bottom || s.left || s.right) ? { top: 0, bottom: 0, left: 0, right: 0, ...s } : null;
  }

  showGuides(x, y) {
    const [gx, gy, area] = this.guides.children;
    gx.style.cssText = x == null ? "display:none" : `left:${x * 100}%`;
    gy.style.cssText = y == null ? "display:none" : `top:${y * 100}%`;
    const s = this.safe();
    area.style.cssText = s ? `inset:${s.top * 100}% ${s.right * 100}% ${s.bottom * 100}% ${s.left * 100}%` : "display:none";
  }

  // Centre and edges stick to the middle, the canvas and the platform's safe area.
  snap(b, free) {
    let [gx, gy] = [null, null];
    if (free) return { x: b.x, y: b.y, gx, gy };
    const s = this.safe() || { top: 0, bottom: 0, left: 0, right: 0 };
    const flat = Math.abs(b.rotate % 180) < 0.5;
    const stick = (c, half, size, lines) => {
      let best = null;
      const tries = [[c, 0.5, 0.5]];
      if (flat) for (const g of lines) tries.push([c - half, g, g + half], [c + half, g, g - half]);
      for (const [edge, line, centre] of tries) {
        const off = Math.abs(edge - line) * size;
        if (off < SNAP && (!best || off < best.off)) best = { off, line, centre };
      }
      return best;
    };
    const sx = stick(b.x, b.w / 2, this.w, [0, 1, s.left, 1 - s.right]);
    const sy = stick(b.y, b.h / 2, this.h, [0, 1, s.top, 1 - s.bottom]);
    if (sx) [b.x, gx] = [sx.centre, sx.line];
    if (sy) [b.y, gy] = [sy.centre, sy.line];
    return { x: b.x, y: b.y, gx, gy };
  }

  down(e) {
    if (e.button > 0) return;
    const { S } = this;
    this.pointers.set(e.pointerId, [e.clientX, e.clientY]);
    if (this.pointers.size === 2 && S.selected) {
      this.gesture?.stop();
      this.pinch();
      return;
    }
    const act = e.target.closest("[data-act]")?.dataset;
    const hit = e.target.closest(".box");
    const id = act ? S.selected : hit?.dataset.id;
    if (!id) return void S.select(null);
    const was = S.selected === id;
    if (!was) S.select(id);
    const layer = S.book.layer(id);
    if (!layer) return;
    // The picture usually fills the canvas: it moves only once it is picked, so a stray drag can't shift it.
    const stuck = !act && layer.type === "picture" && !was;
    const r = this.canvas.getBoundingClientRect();
    const start = structuredClone(layer);
    const box = this.box(layer);
    const [cx, cy] = [r.left + box.x * this.w, r.top + box.y * this.h];
    const from = [e.clientX, e.clientY];
    const kind = act?.act || "move";
    const step = `g${(gestures += 1)}`;
    let moved = false;

    const drag = {
      move: (p, ev) => {
        const b = { ...box, x: box.x + (p[0] - from[0]) / this.w, y: box.y + (p[1] - from[1]) / this.h };
        const s = this.snap(b, ev.altKey);
        this.showGuides(s.gx, s.gy);
        return { x: round(start.x + s.x - box.x), y: round(start.y + s.y - box.y) };
      },
      scale: (p, ev) => {
        // The opposite corner stays where it is; Alt grows from the middle.
        const a = rad(box.rotate);
        const [sx, sy] = [act.c.includes("w") ? -1 : 1, act.c.includes("n") ? -1 : 1];
        const [hw, hh] = [(box.w * this.w) / 2, (box.h * this.h) / 2];
        const [dx, dy] = spin(sx * hw, sy * hh, a);
        const mid = ev.altKey;
        const [ax, ay] = mid ? [cx, cy] : [cx - dx, cy - dy];
        const [vx, vy] = mid ? [dx, dy] : [dx * 2, dy * 2];
        const len = vx * vx + vy * vy || 1;
        const least = 14 / Math.max(hw, hh);
        const k = Math.max(least, Math.min(8, ((p[0] - ax) * vx + (p[1] - ay) * vy) / len));
        const w = Math.max(0.02, Math.min(4, start.w * k));
        const real = w / start.w;
        const to = { w: round(w) };
        if (start.type === "text") Object.assign(to, { w: round(Math.min(1.5, w)), size: round(Math.max(0.01, Math.min(0.6, start.size * real))) });
        if (!mid) {
          to.x = round(start.x + (dx * real - dx) / this.w);
          to.y = round(start.y + (dy * real - dy) / this.h);
        }
        return to;
      },
      side: (p) => {
        const a = rad(box.rotate);
        const dir = act.c === "w" ? -1 : 1;
        const hw = (start.w * this.w) / 2;
        const [ux, uy] = spin(dir, 0, a);
        const [ax, ay] = [cx - ux * hw, cy - uy * hw];
        const width = Math.max(24, (p[0] - ax) * ux + (p[1] - ay) * uy);
        const w = Math.min(1.5, width / this.w);
        const shift = (w * this.w) / 2 - hw;
        return { w: round(w), x: round(start.x + (ux * shift) / this.w), y: round(start.y + (uy * shift) / this.h) };
      },
      turn: (p, ev) => {
        const a0 = Math.atan2(from[1] - cy, from[0] - cx);
        const a1 = Math.atan2(p[1] - cy, p[0] - cx);
        let v = (start.rotate || 0) + deg(a1 - a0);
        v = ((((v + 180) % 360) + 360) % 360) - 180;
        const near = Math.round(v / 45) * 45;
        if (ev.shiftKey) v = Math.round(v / 15) * 15;
        else if (Math.abs(v - near) < 4 && !ev.altKey) v = near;
        return { rotate: round(v === -180 ? 180 : v, 1) };
      },
    }[kind];

    const onmove = (ev) => {
      if (ev.pointerId !== e.pointerId) return void (this.pointers.has(ev.pointerId) && this.pointers.set(ev.pointerId, [ev.clientX, ev.clientY]));
      const p = [ev.clientX, ev.clientY];
      this.pointers.set(ev.pointerId, p);
      if (!moved && Math.hypot(p[0] - from[0], p[1] - from[1]) < 4) return;
      moved = true;
      if (stuck) return;
      this.canvas.classList.add("moving");
      const to = drag(p, ev);
      S.edit((rec) => Object.assign(rec.layers.find((l) => l.id === id), to), step);
    };
    const end = (ev) => {
      if (ev && ev.pointerId !== e.pointerId) return;
      stop();
      if (ev?.type === "pointerup" && !moved && !act && was && layer.type === "text") S.select(id, { edit: true });
    };
    const stop = () => {
      removeEventListener("pointermove", onmove);
      removeEventListener("pointerup", end);
      removeEventListener("pointercancel", end);
      this.canvas.classList.remove("moving");
      this.gesture = null;
    };
    this.gesture = { stop };
    addEventListener("pointermove", onmove);
    addEventListener("pointerup", end);
    addEventListener("pointercancel", end);
    if (e.pointerType === "mouse") e.preventDefault();
    if (hit) hit.focus({ preventScroll: true });
  }

  // Two fingers: move, scale and turn the picked layer together.
  pinch() {
    const { S } = this;
    const id = S.selected;
    const start = structuredClone(S.book.layer(id));
    const ids = [...this.pointers.keys()];
    const read = () => {
      const [a, b] = ids.map((i) => this.pointers.get(i));
      return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, a: Math.atan2(b[1] - a[1], b[0] - a[0]) };
    };
    const first = read();
    const step = `g${(gestures += 1)}`;
    const onmove = (e) => {
      if (!this.pointers.has(e.pointerId)) return;
      this.pointers.set(e.pointerId, [e.clientX, e.clientY]);
      const now = read();
      const k = Math.max(0.1, now.d / first.d);
      S.edit((rec) => {
        const l = rec.layers.find((x) => x.id === id);
        l.w = round(Math.max(0.03, Math.min(4, start.w * k)));
        if (l.type === "text") l.size = round(Math.max(0.01, Math.min(0.6, start.size * k)));
        l.x = round(start.x + (now.x - first.x) / this.w);
        l.y = round(start.y + (now.y - first.y) / this.h);
        const turn = deg(now.a - first.a);
        l.rotate = round((start.rotate || 0) + (Math.abs(turn) < 5 ? 0 : turn), 1);
      }, step);
    };
    const end = () => {
      removeEventListener("pointermove", onmove);
      removeEventListener("pointerup", end);
      removeEventListener("pointercancel", end);
    };
    addEventListener("pointermove", onmove);
    addEventListener("pointerup", end);
    addEventListener("pointercancel", end);
  }

  say(text, bad = false) {
    this.status.textContent = text || "";
    this.status.classList.toggle("bad", bad);
  }

  stop() {
    this.gesture?.stop();
    if (this.url) URL.revokeObjectURL(this.url);
  }
}

