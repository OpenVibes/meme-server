// The recipe being edited, with undo, redo and a draft that saves itself.

import { saveDraft } from "./draft.js";

const MOST = 120;
const PICTURE = { type: "picture", asset: "original", x: 0.5, y: 0.5, w: 1, rotate: 0, flip: false, opacity: 1, radius: 0, shadow: false, effects: [] };

export function tidy(recipe) {
  const r = structuredClone(recipe || {});
  r.v = 1;
  r.size ||= { platform: "original" };
  r.background ||= { kind: "none" };
  r.layers ||= [];
  r.effects ||= [];
  r.motion ??= null;
  const seen = new Set();
  r.layers.forEach((l, i) => {
    if (!l.id || seen.has(l.id)) l.id = `l${i}-${Math.random().toString(36).slice(2, 6)}`;
    seen.add(l.id);
    if (l.type === "picture") Object.assign(l, { ...PICTURE, ...l });
  });
  return r;
}

export class Book extends EventTarget {
  #pages;
  #at = 0;
  #key = null;
  #when = 0;

  constructor(memeId, recipe) {
    super();
    this.memeId = memeId;
    this.#pages = [tidy(recipe)];
  }

  get recipe() {
    return this.#pages[this.#at];
  }

  get canUndo() {
    return this.#at > 0;
  }

  get canRedo() {
    return this.#at < this.#pages.length - 1;
  }

  layer(id) {
    return this.recipe.layers.find((l) => l.id === id) || null;
  }

  // Edits with the same key close together are one step back, so a slider or a drag undoes in one go.
  edit(change, key = null, from = "hand") {
    const next = structuredClone(this.recipe);
    if (change(next) === false) return;
    if (JSON.stringify(next) === JSON.stringify(this.recipe)) return;
    const now = performance.now();
    const same = key && key === this.#key && now - this.#when < 1500 && this.#at > 0;
    this.#key = key;
    this.#when = now;
    this.#pages.length = this.#at + 1;
    if (same) this.#pages[this.#at] = next;
    else {
      this.#pages.push(next);
      if (this.#pages.length > MOST) this.#pages.shift();
      this.#at = this.#pages.length - 1;
    }
    this.#tell(from);
  }

  undo() {
    if (!this.canUndo) return;
    this.#at -= 1;
    this.#key = null;
    this.#tell("history");
  }

  redo() {
    if (!this.canRedo) return;
    this.#at += 1;
    this.#key = null;
    this.#tell("history");
  }

  #tell(from) {
    saveDraft(this.memeId, this.recipe);
    this.dispatchEvent(new CustomEvent("change", { detail: from }));
  }
}
