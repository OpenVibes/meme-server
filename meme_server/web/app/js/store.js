// What the app knows, shared by every page.

import { get, live, post, qs } from "./api.js";

class Store extends EventTarget {
  me = null;
  home = null;
  friends = [];
  catalogue = null;
  jobs = new Map();
  watched = new Set();
  #memes = new Map();
  #slugs = new Map();
  #catalogueWait = null;

  tell(kind, detail) {
    this.dispatchEvent(new CustomEvent(kind, { detail }));
  }

  on(kind, fn, signal) {
    this.addEventListener(kind, (e) => fn(e.detail), { signal });
  }

  keep(meme) {
    this.#memes.set(meme.id, meme);
    this.#slugs.set(meme.slug, meme.id);
    return meme;
  }

  peek(ref) {
    return this.#memes.get(ref) || this.#memes.get(this.#slugs.get(ref)) || null;
  }

  async meme(ref, signal) {
    return this.keep(await get(`/memes/${encodeURIComponent(ref)}`, { signal }));
  }

  // A changed meme from any answer: keep it and let every page that shows it know.
  update(meme) {
    this.keep(meme);
    this.tell("meme", { id: meme.id, change: "updated", meme });
    return meme;
  }

  forget(id) {
    this.#memes.delete(id);
  }

  async list(params, signal) {
    const page = await get("/memes" + qs(params), { signal });
    page.memes.forEach((m) => this.keep(m));
    return page;
  }

  async loadHome() {
    this.home = await get("/home");
    this.friends = this.home.friends;
    if (this.home.today) this.keep(this.home.today);
    for (const job of this.home.running || []) this.job(job);
    this.tell("home", this.home);
    return this.home;
  }

  async loadFriends() {
    this.friends = await get("/friends");
    this.tell("friends", this.friends);
    return this.friends;
  }

  loadCatalogue(fresh = false) {
    if (!this.#catalogueWait || fresh) {
      this.#catalogueWait = get("/catalogue").then((c) => (this.catalogue = c), (e) => {
        this.#catalogueWait = null;
        throw e;
      });
    }
    return this.#catalogueWait;
  }

  model(id) {
    return this.catalogue?.models?.find((m) => m.id === id) || null;
  }

  job(job) {
    const before = this.jobs.get(job.id);
    if (before && isOver(before) && !isOver(job)) return before;
    this.jobs.set(job.id, job);
    this.tell("job", job);
    return job;
  }

  reset() {
    this.me = this.home = this.catalogue = null;
    this.friends = [];
    this.jobs.clear();
    this.#memes.clear();
    this.#slugs.clear();
    this.#catalogueWait = null;
  }
}

export const isOver = (job) => ["done", "failed", "cancelled"].includes(job.state);

export const store = new Store();

live.addEventListener("job", (e) => store.job(e.detail));
live.addEventListener("meme", async (e) => {
  const { id, change } = e.detail;
  if (change === "removed") store.forget(id);
  if (change === "updated" && store.peek(id)) {
    const meme = await store.meme(id).catch(() => null);
    if (meme) store.tell("meme", { id, change, meme });
    return;
  }
  store.tell("meme", { id, change });
});
live.addEventListener("open", async () => {
  // Anything that ended while the stream was down would otherwise look busy for ever.
  for (const job of store.jobs.values()) {
    if (!isOver(job)) get(`/jobs/${job.id}`).then((j) => store.job(j), () => store.jobs.delete(job.id));
  }
});

// Start a job and wait for its end: the live stream tells, long-polling covers for it.
export async function runJob(path, body, { signal, onchange } = {}) {
  return waitJob(await post(path, body), { signal, onchange });
}

function waitJob(first, { signal, onchange } = {}) {
  // Whoever waits shows the outcome; the tray only speaks up for jobs nobody is waiting for any more.
  store.watched.add(first.id);
  store.job(first);
  return new Promise((resolve, reject) => {
    const stop = new AbortController();
    stop.signal.addEventListener("abort", () => setTimeout(() => store.watched.delete(first.id)));
    const end = (fn, value) => {
      stop.abort();
      fn(value);
    };
    const see = (job) => {
      if (stop.signal.aborted || job.id !== first.id) return;
      if (!isOver(job)) return onchange?.(job);
      if (job.state === "done") end(resolve, job);
      else end(reject, Object.assign(new Error(job.error || (job.state === "cancelled" ? "Stopped." : "That didn't work.")), { job }));
    };
    signal?.addEventListener("abort", () => end(reject, new DOMException("Left the page", "AbortError")), { signal: stop.signal });
    store.on("job", see, stop.signal);
    see(first);
    (async () => {
      while (!stop.signal.aborted) {
        try {
          // Holding a second connection open is only worth it while the stream is down (browsers allow six).
          store.job(await get(`/jobs/${first.id}${live.connected ? "" : "?wait=25"}`, { signal: stop.signal }));
          await new Promise((r) => setTimeout(r, live.connected ? 5000 : 400));
        } catch (e) {
          if (stop.signal.aborted) return;
          if (e.status === 404) return end(reject, e);
          await new Promise((r) => setTimeout(r, 3000));
        }
      }
    })();
  });
}
