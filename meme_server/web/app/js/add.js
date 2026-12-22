// Adding memes: dropped, pasted, picked or linked, one or many.

import { post, upload } from "./api.js";
import { friendPicker } from "./combo.js";
import { SOURCES, bytes } from "./fmt.js";
import { go, here } from "./router.js";
import { store } from "./store.js";
import { button, dialog, field, fill, h, iconButton, noodle, toast, typing } from "./ui.js";
import { icon } from "./icons.js";

const ACCEPT = "image/png,image/jpeg,image/webp,image/gif,image/avif,image/heic,image/heif,video/mp4,video/quicktime,video/webm,.heic,.mov";
const GOOD = /^(image\/(png|jpe?g|webp|gif|avif|hei[cf])|video\/(mp4|quicktime|webm))$/;
const GOOD_NAME = /\.(png|jpe?g|webp|gif|avif|hei[cf]|mp4|mov|webm)$/i;
const isMeme = (f) => GOOD.test(f.type) || GOOD_NAME.test(f.name);
const isLink = (t) => /^https?:\/\/\S+$/i.test(t.trim());

const LAST = "memeserver.last-add";
const lastAdd = () => {
  try {
    return JSON.parse(localStorage.getItem(LAST)) || {};
  } catch {
    return {};
  }
};

let sheet = null;

export function openAdd(files = [], links = []) {
  if (sheet) return sheet.take(files, links);
  sheet = addSheet();
  sheet.take(files, links);
  return undefined;
}

function addSheet() {
  const rows = [];
  let working = false;
  const last = lastAdd();
  const picker = h("input", { type: "file", multiple: true, accept: ACCEPT, hidden: true, onchange: () => { take([...picker.files]); picker.value = ""; } });
  const list = h("div.add-rows");
  const drop = h("button.add-drop", { type: "button", onclick: () => picker.click() });
  const link = h("input", { type: "url", inputmode: "url", placeholder: "https://", "aria-label": "Link to a picture, a video or a post" });
  const linkForm = h("form.add-link", { novalidate: true, onsubmit: (e) => {
    e.preventDefault();
    if (!isLink(link.value)) return toast("That doesn't look like a link.", { kind: "bad" });
    take([], [link.value.trim()]);
    link.value = "";
    return undefined;
  } }, icon("link", 20), link, button("Fetch", { type: "submit" }));

  const from = friendPicker(store.friends.find((f) => f.id === last.friend_id));
  const where = h("select", { "aria-label": "Where" }, h("option", { value: "" }, "Not said"),
    Object.entries(SOURCES).map(([v, n]) => h("option", { value: v }, n)));
  where.value = last.source || "";
  const when = h("input", { type: "date", max: new Date().toLocaleDateString("sv") });
  when.value = new Date().toLocaleDateString("sv");
  const note = h("textarea", { rows: 2, placeholder: "Optional", maxlength: "2000" });
  const send = button("Add", { kind: "primary big", onclick: () => run() });
  const details = h("div.add-details", field("From", from), field("Where", where), field("When", when), field("Note", note));
  const body = h("div.add", list, drop, linkForm, details, picker);

  const paint = () => {
    const open = rows.filter((r) => !r.done);
    drop.classList.toggle("small", rows.length > 0);
    fill(drop, icon("upload", rows.length ? 20 : 30), h("span", rows.length ? "Add more" : "Drop memes here, paste them, or pick files"));
    details.hidden = rows.length === 0;
    send.querySelector("span").textContent = open.length > 1 ? `Add ${open.length} memes` : "Add";
    send.disabled = open.length === 0;
  };

  const rowFor = (item) => {
    const url = item.file ? URL.createObjectURL(item.file) : null;
    const video = item.file?.type.startsWith("video/");
    const pic = !url ? h("span.add-pic", icon("link", 22)) : h("span.add-pic", video
      ? h("video", { src: url + "#t=0.1", muted: true, preload: "metadata", playsInline: true })
      : h("img", { src: url, alt: "", onerror: (e) => e.target.replaceWith(icon("picture", 22)) }));
    const title = h("input", { type: "text", maxlength: "120", placeholder: "Title, or leave it to the model", "aria-label": "Title" });
    const says = h("span.add-says", item.link || `${item.file.name}, ${bytes(item.file.size)}`);
    const bar = noodle(0);
    bar.hidden = true;
    const off = iconButton("close", "Leave this one out", () => {
      rows.splice(rows.indexOf(row), 1);
      row.el.remove();
      if (url) URL.revokeObjectURL(url);
      paint();
    });
    const el = h("div.add-row", pic, h("div.add-fields", title, says, bar), off);
    const row = { ...item, el, title, says, bar, off, url, done: false };
    return row;
  };

  function take(files, links = []) {
    const bad = files.filter((f) => !isMeme(f));
    if (bad.length) toast(bad.length === 1 ? `${bad[0].name} isn't a picture or a video.` : `${bad.length} files aren't pictures or videos.`, { kind: "bad" });
    for (const item of [...files.filter(isMeme).map((file) => ({ file })), ...links.map((l) => ({ link: l }))]) {
      const row = rowFor(item);
      rows.push(row);
      list.append(row.el);
    }
    paint();
    if (rows.length) (rows.length === 1 && !matchMedia("(pointer:coarse)").matches ? rows[0].title : send).focus({ preventScroll: true });
  }

  async function addOne(row, common) {
    row.el.classList.add("busy");
    row.bar.hidden = false;
    row.off.hidden = true;
    const title = row.title.value.trim();
    const fields = { ...common, ...(title ? { title } : {}) };
    try {
      let meme;
      if (row.link) {
        row.bar.set(null);
        meme = await post("/memes/from-url", { url: row.link, ...fields });
      } else {
        const form = new FormData();
        form.append("file", row.file);
        for (const [k, v] of Object.entries(fields)) form.append(k, v);
        meme = await upload("/memes", form, (p) => row.bar.set(p < 1 ? p : null));
      }
      row.done = true;
      store.keep(meme);
      store.tell("meme", { id: meme.id, change: "added", meme });
      row.el.classList.add("ok");
      row.says.textContent = "Added";
      row.title.replaceWith(h("b", meme.title || "Untitled"));
      return meme;
    } catch (e) {
      row.off.hidden = false;
      const again = e.status === 409 && e.data?.meme_id;
      fill(row.says, e.message, " ", again && h("button.text-btn", { type: "button", onclick: () => { close(); go(`/m/${e.data.meme_id}`); } }, "Open it"));
      row.says.classList.add("bad");
      row.done = Boolean(again);
      return null;
    } finally {
      row.el.classList.remove("busy");
      row.bar.hidden = true;
    }
  }

  async function run() {
    if (working) return;
    working = true;
    send.setAttribute("aria-busy", "true");
    const common = { ...from.value() };
    if (where.value) common.source = where.value;
    if (when.value) common.came_on = when.value;
    if (note.value.trim()) common.note = note.value.trim();
    const added = [];
    for (const row of rows.filter((r) => !r.done)) {
      const meme = await addOne(row, common);
      if (meme) {
        added.push(meme);
        if (common.friend_name && meme.friend) {
          delete common.friend_name;
          common.friend_id = meme.friend.id;
        }
      }
    }
    working = false;
    send.removeAttribute("aria-busy");
    if (added.length) {
      localStorage.setItem(LAST, JSON.stringify({ friend_id: added[0].friend?.id, source: common.source }));
      store.loadHome().catch(() => {});
    }
    paint();
    if (rows.some((r) => r.says.classList.contains("bad")) || !added.length) return;
    close();
    if (added.length === 1) go(`/m/${added[0].slug}`);
    else {
      toast(`${added.length} memes added.`);
      if (here()?.name !== "shelf") go("/");
    }
  }

  const { close, el } = dialog("Add a meme", body, {
    wide: true, class: "add-dialog", actions: send,
    onclose: () => {
      rows.forEach((r) => r.url && URL.revokeObjectURL(r.url));
      sheet = null;
    },
  });
  // Leaving the page (or signing out) removes dialogs without closing them.
  new MutationObserver((_, seen) => {
    if (el.isConnected) return;
    seen.disconnect();
    sheet = null;
  }).observe(document.body, { childList: true });
  return { take };
}

// Files can land anywhere in the app. The Studio borrows them while it is open (see borrowFiles).
let borrower = null;
export function borrowFiles(fn, words) {
  borrower = { fn, words };
  return () => (borrower = null);
}

export function watchDropsAndPastes() {
  const stop = new AbortController();
  const on = (type, fn) => addEventListener(type, fn, { signal: stop.signal });
  let own = false;
  let depth = 0;
  const words = h("h2");
  const curtain = h("div.curtain", { hidden: true, "aria-hidden": "true" }, h("div.curtain-card", icon("upload", 40), words));
  document.body.append(curtain);
  stop.signal.addEventListener("abort", () => curtain.remove());
  const hide = () => {
    depth = 0;
    curtain.hidden = true;
  };
  const carries = (e) => !own && [...(e.dataTransfer?.types || [])].some((t) => t === "Files" || t === "text/uri-list");
  on("dragstart", () => (own = true));
  on("dragend", () => (own = false));
  on("dragenter", (e) => {
    if (!carries(e)) return;
    depth += 1;
    words.textContent = borrower && !sheet ? borrower.words : "Drop to add";
    curtain.hidden = false;
  });
  on("dragleave", (e) => carries(e) && (depth -= 1) <= 0 && hide());
  on("dragover", (e) => carries(e) && e.preventDefault());
  on("drop", (e) => {
    if (!carries(e)) return;
    e.preventDefault();
    hide();
    const files = [...e.dataTransfer.files];
    const link = e.dataTransfer.getData("text/uri-list").split("\n").find((l) => isLink(l));
    receive(files, files.length || !link ? [] : [link.trim()]);
  });
  on("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])];
    if (files.length) {
      e.preventDefault();
      receive(files, []);
    } else if (!typing(e)) {
      const text = e.clipboardData?.getData("text/plain") || "";
      if (isLink(text)) receive([], [text.trim()]);
    }
  });
  const receive = (files, links) => {
    if (borrower && !sheet && files.length) borrower.fn(files);
    else if (files.length || links.length) openAdd(files, links);
  };
  return () => stop.abort();
}
