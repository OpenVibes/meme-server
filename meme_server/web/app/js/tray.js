// What is being worked on, small, bottom right. It never blocks the page.

import { post } from "./api.js";
import { isOver, store } from "./store.js";
import { complain, h, iconButton, noodle, toast } from "./ui.js";
import { icon } from "./icons.js";
import { go } from "./router.js";

const NAMES = {
  read: "Reading the picture", render: "Making a version", serve: "Serving", cutout: "Cutting it out", upscale: "Making it bigger",
  erase: "Erasing the words", clip: "Animating", background: "Painting a background", captions: "Thinking of captions", words: "Finding the words",
};
const jobName = (job) => NAMES[job.kind] || job.kind;

// Jobs a person asked for but isn't watching any more deserve a word when they end; the automatic ones don't.
const QUIET = new Set(["read", "words", "captions", "cutout"]);

export function tray() {
  const rows = new Map();
  let open = false;
  const list = h("div.tray-list", { id: "tray-list" });
  const label = h("span");
  const head = h("button.tray-head", { type: "button", "aria-expanded": "false", "aria-controls": "tray-list", onclick: () => setOpen(!open) },
    noodle(null), label, icon("up", 18));
  const el = h("aside.tray", { "aria-label": "Being worked on", hidden: true }, list, head);
  const setOpen = (v) => {
    open = v;
    el.classList.toggle("open", v);
    head.setAttribute("aria-expanded", String(v));
  };

  const row = (job) => {
    const bar = noodle(0);
    const name = h("b");
    const note = h("span.tray-note");
    const node = h("div.tray-row", h("div.tray-text", name, note, bar),
      iconButton("close", "Stop this", () => post(`/jobs/${job.id}/cancel`).then((j) => j && store.job(j), complain)));
    node.show = (j) => {
      name.textContent = jobName(j);
      note.textContent = j.note || { queued: "In line", waiting: "Waiting for the graphics card", running: "" }[j.state] || "";
      bar.set(j.state === "running" && j.progress > 0 ? j.progress : null);
      bar.classList.toggle("still", j.state !== "running");
    };
    return node;
  };

  const count = () => {
    const n = rows.size;
    el.hidden = n === 0;
    if (!n) setOpen(false);
    else label.textContent = n === 1 ? jobName([...rows.keys()].map((id) => store.jobs.get(id))[0]) : `${n} things in the works`;
  };

  store.on("job", (job) => {
    if (isOver(job)) {
      const had = rows.get(job.id);
      had?.remove();
      rows.delete(job.id);
      if (had && !store.watched.has(job.id) && !QUIET.has(job.kind)) announce(job);
    } else {
      if (!rows.has(job.id)) {
        rows.set(job.id, row(job));
        list.append(rows.get(job.id));
      }
      rows.get(job.id).show(job);
    }
    count();
  });
  return el;
}

function announce(job) {
  if (job.state === "failed") return toast(`${jobName(job)}: ${job.error || "it didn't work."}`, { kind: "bad" });
  if (job.state !== "done") return undefined;
  const meme = store.peek(job.meme_id);
  const where = job.kind === "render" || job.kind === "serve" ? "" : "/studio";
  return toast(`${jobName(job)} is done.`, meme ? { action: "Open", onaction: () => go(`/m/${meme.slug}${where}`) } : {});
}
