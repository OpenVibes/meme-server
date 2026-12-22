// REST client (cookie session, X-Meme on every request) and the one live event stream.

class ApiError extends Error {
  constructor(status, message, data = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

const BASE = "/api/v1";
const HEADERS = { "X-Meme": "1", "X-Meme-Client": "web" };
const signedOut = new EventTarget();
export const onSignedOut = (fn) => signedOut.addEventListener("out", fn);

function detailOf(data, status) {
  const d = data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg;
  return `Something went wrong (${status}).`;
}

async function request(path, { method = "GET", body, form, signal } = {}) {
  const headers = { ...HEADERS };
  let payload = form;
  if (!form && body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let r;
  try {
    r = await fetch(BASE + path, { method, headers, body: payload, credentials: "same-origin", signal });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ApiError(0, "Can't reach the server.");
  }
  if (!r.ok) {
    const data = await r.json().catch(() => null);
    if (r.status === 401 && !path.startsWith("/auth/")) signedOut.dispatchEvent(new Event("out"));
    throw new ApiError(r.status, detailOf(data, r.status), data);
  }
  return r;
}

export async function api(path, options) {
  const r = await request(path, options);
  if (r.status === 204) return null;
  const text = await r.text();
  return text ? JSON.parse(text) : null;
}

export const get = (path, options) => api(path, options);
export const post = (path, body = {}, options) => api(path, { method: "POST", body, ...options });
export const patch = (path, body) => api(path, { method: "PATCH", body });
export const del = (path) => api(path, { method: "DELETE" });

export function qs(params) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") sp.set(k, v);
  const s = sp.toString();
  return s ? "?" + s : "";
}

// The server draws; this returns its picture plus where every layer ended up.
export async function drawPreview(memeId, body, signal) {
  const r = await request(`/memes/${memeId}/preview`, { method: "POST", body, signal });
  const [cw, ch] = (r.headers.get("X-Canvas") || "").split("x").map(Number);
  let layers = [];
  try {
    layers = JSON.parse(r.headers.get("X-Layers") || "[]");
  } catch {
    layers = [];
  }
  return { blob: await r.blob(), layers, canvas: cw && ch ? { width: cw, height: ch } : null };
}

// fetch can't report upload progress, XMLHttpRequest can.
export function upload(path, form, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", BASE + path);
    for (const [k, v] of Object.entries(HEADERS)) x.setRequestHeader(k, v);
    x.responseType = "json";
    x.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    x.onerror = () => reject(new ApiError(0, "The upload stopped. Check your connection."));
    x.onload = () => {
      if (x.status >= 200 && x.status < 300) resolve(x.response);
      else {
        if (x.status === 401) signedOut.dispatchEvent(new Event("out"));
        reject(new ApiError(x.status, detailOf(x.response, x.status), x.response));
      }
    };
    x.send(form);
  });
}

class Live extends EventTarget {
  #source = null;
  #timer = 0;
  #wait = 1000;

  get connected() {
    return this.#source?.readyState === EventSource.OPEN;
  }

  start() {
    this.stop();
    const source = new EventSource(BASE + "/events");
    this.#source = source;
    source.onopen = () => {
      this.#wait = 1000;
      this.dispatchEvent(new Event("open"));
    };
    for (const kind of ["job", "meme"]) {
      source.addEventListener(kind, (e) => {
        let detail;
        try {
          detail = JSON.parse(e.data);
        } catch {
          return;
        }
        this.dispatchEvent(new CustomEvent(kind, { detail }));
      });
    }
    // The browser gives up after an HTTP error, so reconnecting is on us.
    source.onerror = () => {
      if (source.readyState !== EventSource.CLOSED) return;
      this.#timer = setTimeout(() => this.start(), this.#wait);
      this.#wait = Math.min(this.#wait * 2, 30000);
    };
  }

  stop() {
    clearTimeout(this.#timer);
    this.#source?.close();
    this.#source = null;
  }
}

export const live = new Live();
