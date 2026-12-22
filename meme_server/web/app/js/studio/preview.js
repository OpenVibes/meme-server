// Pictures from the server: the big one that follows every edit, and the small ones in the pickers.

import { drawPreview } from "../api.js";

const PACE = 120;

export class Preview {
  #want = null;
  #flying = false;
  #last = 0;
  #timer = 0;
  #sharpen = 0;
  #anim = null;
  #stop = new AbortController();

  constructor(memeId, { onframe, onerror, onbusy, sharp }) {
    Object.assign(this, { memeId, onframe, onerror, onbusy, sharp });
  }

  // Always the latest state, one request at a time, so an old answer can never land on a newer picture.
  draw(recipe) {
    this.still();
    clearTimeout(this.#sharpen);
    this.#want = recipe;
    this.#pump();
  }

  #pump() {
    if (this.#flying || !this.#want || this.#stop.signal.aborted) return;
    const wait = PACE - (performance.now() - this.#last);
    if (wait > 0) {
      clearTimeout(this.#timer);
      this.#timer = setTimeout(() => this.#pump(), wait);
      return;
    }
    const recipe = this.#want;
    this.#want = null;
    this.#send(recipe, 720).then(() => {
      if (this.#want) return this.#pump();
      const px = this.sharp();
      if (px > 760) this.#sharpen = setTimeout(() => !this.#want && !this.#anim && this.#send(recipe, Math.min(1440, px)), 450);
      return undefined;
    });
  }

  async #send(recipe, max) {
    this.#flying = true;
    this.#last = performance.now();
    this.onbusy(true);
    try {
      const frame = await drawPreview(this.memeId, { recipe, max }, this.#stop.signal);
      if (!this.#anim?.shown) this.onframe({ ...frame, recipe });
      this.onerror(null);
    } catch (e) {
      if (e.name !== "AbortError") this.onerror(e);
    }
    this.#flying = false;
    this.onbusy(Boolean(this.#want || this.#anim));
    if (this.#want) this.#pump();
  }

  async play(recipe) {
    this.still();
    const stop = new AbortController();
    const mine = { stop, shown: false };
    this.#anim = mine;
    this.onbusy(true);
    try {
      const frame = await drawPreview(this.memeId, { recipe, max: 480, animated: true }, stop.signal);
      if (this.#anim !== mine) return;
      mine.shown = true;
      this.onframe({ ...frame, recipe, moving: true });
    } catch (e) {
      if (e.name !== "AbortError") this.onerror(e);
      if (this.#anim === mine) this.#anim = null;
    }
    this.onbusy(this.#flying);
  }

  still() {
    this.#anim?.stop.abort();
    this.#anim = null;
  }

  stop() {
    clearTimeout(this.#timer);
    clearTimeout(this.#sharpen);
    this.still();
    this.#stop.abort();
  }
}

export class Thumbs {
  #cache = new Map();
  #queue = [];
  #busy = 0;
  #stop = new AbortController();
  #seen = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) this.#ask(e.target);
  }, { rootMargin: "60px" });

  constructor(memeId, parallel = 2) {
    this.memeId = memeId;
    this.parallel = parallel;
  }

  // Asked for only when the tile is on screen; the same recipe is never drawn twice.
  put(img, body) {
    img.bodyWanted = body;
    img.keyWanted = JSON.stringify(body);
    this.#seen.unobserve(img);
    this.#seen.observe(img);
    return img;
  }

  #ask(img) {
    this.#seen.unobserve(img);
    const url = this.#cache.get(img.keyWanted);
    if (url) return this.#show(img, url);
    this.#queue.push(img);
    this.#pump();
    return undefined;
  }

  #show(img, url) {
    img.src = url;
    img.classList.add("on");
  }

  async #pump() {
    if (this.#busy >= this.parallel || !this.#queue.length || this.#stop.signal.aborted) return;
    const img = this.#queue.shift();
    if (!img.isConnected) return void this.#pump();
    this.#busy += 1;
    const key = img.keyWanted;
    try {
      if (!this.#cache.has(key)) {
        const { blob } = await drawPreview(this.memeId, img.bodyWanted, this.#stop.signal);
        this.#cache.set(key, URL.createObjectURL(blob));
      }
      if (img.keyWanted === key) this.#show(img, this.#cache.get(key));
    } catch (e) {
      if (e.name !== "AbortError") img.classList.add("failed");
    }
    this.#busy -= 1;
    this.#pump();
    return undefined;
  }

  stop() {
    this.#stop.abort();
    this.#seen.disconnect();
    for (const url of this.#cache.values()) URL.revokeObjectURL(url);
  }
}
