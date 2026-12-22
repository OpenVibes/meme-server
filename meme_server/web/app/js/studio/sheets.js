// The two jobs that need a closer look at one picture: cropping it, and picking which words to erase.

import { runJob } from "../store.js";
import { busy, button, dialog, fill, h, noodle, segmented, toast } from "../ui.js";
import { icon } from "../icons.js";

const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));

export function cropSheet(S, layer, done) {
  const asset = S.asset(layer.asset);
  if (!asset) return;
  let c = { x: 0, y: 0, w: 1, h: 1, ...layer.crop };
  let ratio = 0;
  const shape = asset.width / asset.height;
  const box = h("div.crop-box", { tabIndex: 0, role: "group", "aria-label": "Crop, arrow keys move it" }, ["nw", "ne", "sw", "se"].map((k) => h("i", { class: k, "data-c": k })));
  const area = h("div.crop-area", { vars: { "--ratio": `${asset.width} / ${asset.height}`, "--r": String(shape) } }, h("img", { src: asset.url, alt: asset.label, draggable: false }), box);
  const place = () => {
    box.style.inset = `${c.y * 100}% ${(1 - c.x - c.w) * 100}% ${(1 - c.y - c.h) * 100}% ${c.x * 100}%`;
  };
  const shapeTo = (r) => {
    ratio = r;
    if (!r) return;
    const k = r / shape;
    const [w, hgt] = k > 1 ? [1, 1 / k] : [k, 1];
    c = { x: (1 - w) / 2, y: (1 - hgt) / 2, w, h: hgt };
    place();
  };
  box.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const corner = e.target.dataset.c;
    const r = area.getBoundingClientRect();
    const [sx, sy, s] = [e.clientX, e.clientY, { ...c }];
    box.setPointerCapture(e.pointerId);
    box.onpointermove = (ev) => {
      const [dx, dy] = [(ev.clientX - sx) / r.width, (ev.clientY - sy) / r.height];
      if (!corner) c = { ...s, x: clamp(s.x + dx, 0, 1 - s.w), y: clamp(s.y + dy, 0, 1 - s.h) };
      else {
        const [west, north] = [corner.includes("w"), corner.includes("n")];
        let w = clamp(west ? s.w - dx : s.w + dx, 0.08, west ? s.x + s.w : 1 - s.x);
        let hgt = clamp(north ? s.h - dy : s.h + dy, 0.08, north ? s.y + s.h : 1 - s.y);
        if (ratio) {
          hgt = (w * shape) / ratio;
          const most = north ? s.y + s.h : 1 - s.y;
          if (hgt > most) [hgt, w] = [most, (most * ratio) / shape];
        }
        c = { x: west ? s.x + s.w - w : s.x, y: north ? s.y + s.h - hgt : s.y, w, h: hgt };
      }
      place();
    };
    box.onpointerup = box.onpointercancel = () => (box.onpointermove = null);
  });
  box.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: [-0.01, 0], ArrowRight: [0.01, 0], ArrowUp: [0, -0.01], ArrowDown: [0, 0.01] }[e.key];
    if (!step) return;
    e.preventDefault();
    if (e.shiftKey) Object.assign(c, { w: clamp(c.w + step[0], 0.08, 1 - c.x), h: clamp(c.h + step[1], 0.08, 1 - c.y) });
    else Object.assign(c, { x: clamp(c.x + step[0], 0, 1 - c.w), y: clamp(c.y + step[1], 0, 1 - c.h) });
    place();
  });
  place();
  const d = dialog("Crop", h("div.crop",
    area, segmented("Shape", [["Free", 0], ["1:1", 1], ["4:5", 0.8], ["9:16", 0.5625], ["16:9", 16 / 9]].map(([label, value]) => ({ label, value })), 0, shapeTo)), {
    wide: true, actions: [
      button("All of it", { onclick: () => { d.close(); done(undefined); } }),
      button("Crop", { icon: "crop", kind: "primary", onclick: () => {
        d.close();
        const n = (v) => Number(v.toFixed(4));
        done(c.w > 0.995 && c.h > 0.995 ? undefined : { x: n(c.x), y: n(c.y), w: n(c.w), h: n(c.h) });
      } })],
  });
}

export function eraseSheet(S, layer, done) {
  const asset = S.asset(layer.asset);
  if (!asset) return;
  const stop = new AbortController();
  const boxes = [];
  const area = h("div.erase-area", { vars: { "--ratio": `${asset.width} / ${asset.height}`, "--r": String(asset.width / asset.height) } }, h("img", { src: asset.url, alt: asset.label, draggable: false }));
  const list = h("div.erase-list");
  const say = h("p.muted", { role: "status" });
  const send = button("Erase", { icon: "erase", kind: "primary", onclick: () => busy(send, async () => {
    const chosen = boxes.filter((b) => b.on).map(({ x, y, w, h: hgt }) => ({ x, y, w, h: hgt }));
    fill(say, noodle(null));
    try {
      const job = await runJob(`/memes/${S.meme.id}/erase`, { asset: layer.asset, boxes: chosen }, { signal: stop.signal });
      await S.loadAssets();
      const made = job.result?.asset_ids?.at(-1);
      if (made) S.edit((r) => {
        const l = r.layers.find((x) => x.id === layer.id);
        if (l) l.asset = made;
      }, null, "job");
      d.close();
      done?.();
      toast("Gone.");
    } finally {
      paint();
    }
  }) });

  const paint = () => {
    const n = boxes.filter((b) => b.on).length;
    send.disabled = n === 0;
    send.querySelector("span").textContent = n > 1 ? `Erase ${n} places` : "Erase";
    say.textContent = boxes.length ? "Untick what should stay. Draw on the picture to add a place." : "No words found. Draw a box over what should go.";
  };
  const put = (b) => {
    const mark = h("button.erase-box", { type: "button", "aria-pressed": "true", "aria-label": b.text || "Drawn by hand", vars: {
      left: `${b.x * 100}%`, top: `${b.y * 100}%`, width: `${b.w * 100}%`, height: `${b.h * 100}%`,
    }, onclick: () => flip(!b.on) });
    const tick = h("input", { type: "checkbox", onchange: () => flip(tick.checked) });
    tick.checked = true;
    const flip = (on) => {
      b.on = on;
      tick.checked = on;
      mark.setAttribute("aria-pressed", String(on));
      paint();
    };
    b.on = true;
    boxes.push(b);
    area.append(mark);
    list.append(h("label.erase-row", tick, h("span", b.text || "Drawn by hand")));
    paint();
  };
  area.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".erase-box")) return;
    e.preventDefault();
    const r = area.getBoundingClientRect();
    const at = (ev) => [clamp((ev.clientX - r.left) / r.width), clamp((ev.clientY - r.top) / r.height)];
    const from = at(e);
    const ghost = h("i.erase-ghost");
    area.append(ghost);
    area.setPointerCapture(e.pointerId);
    let b = null;
    area.onpointermove = (ev) => {
      const p = at(ev);
      b = { x: Math.min(p[0], from[0]), y: Math.min(p[1], from[1]), w: Math.abs(p[0] - from[0]), h: Math.abs(p[1] - from[1]) };
      ghost.style.cssText = `left:${b.x * 100}%;top:${b.y * 100}%;width:${b.w * 100}%;height:${b.h * 100}%`;
    };
    area.onpointerup = area.onpointercancel = () => {
      area.onpointermove = area.onpointerup = area.onpointercancel = null;
      ghost.remove();
      if (b && b.w > 0.02 && b.h > 0.02) put(b);
    };
  });
  send.disabled = true;
  const d = dialog("Erase words", h("div.erase", area, h("div.erase-side", say, list)), { wide: true, actions: send, onclose: () => stop.abort() });
  fill(say, noodle(null), "Looking for words");
  runJob(`/memes/${S.meme.id}/words`, {}, { signal: stop.signal }).then((job) => {
    for (const b of job.result?.boxes || []) put({ ...b });
    paint();
  }, (e) => {
    if (e.name === "AbortError") return;
    paint();
    fill(say, icon("alert", 16), ` ${e.message} You can still draw a box over what should go.`);
  });
}
