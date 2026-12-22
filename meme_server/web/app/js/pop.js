// The big picture on a meme's page. With a cutout, the subject stands out of its frame and leans toward the pointer.

import { h, iconButton, reduced } from "./ui.js";
import { icon } from "./icons.js";

const boxes = new Map();

// Where the subject is, from the cutout's own transparency, as fractions of the picture.
export function subject(url) {
  if (!boxes.has(url)) boxes.set(url, find(url).catch(() => null));
  return boxes.get(url);
}

async function find(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
  const w = 72;
  const hgt = Math.max(1, Math.round((w * img.naturalHeight) / img.naturalWidth));
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = hgt;
  const g = canvas.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0, w, hgt);
  const px = g.getImageData(0, 0, w, hgt).data;
  let [x0, y0, x1, y1] = [w, hgt, 0, 0];
  for (let y = 0; y < hgt; y++) {
    for (let x = 0; x < w; x++) {
      if (px[(y * w + x) * 4 + 3] < 90) continue;
      x0 = Math.min(x0, x);
      x1 = Math.max(x1, x + 1);
      y0 = Math.min(y0, y);
      y1 = Math.max(y1, y + 1);
    }
  }
  return x1 > x0 ? { x0: x0 / w, x1: x1 / w, y0: y0 / hgt, y1: y1 / hgt } : null;
}

function media(meme) {
  const alt = meme.about || meme.title || "Meme";
  if (meme.kind !== "video") {
    const small = meme.kind === "animated" && meme.bytes < 12e6;
    return h("img.pop-media", { src: small ? meme.urls.original : meme.urls.large, alt });
  }
  const video = h("video.pop-media", {
    src: meme.urls.original, poster: meme.urls.poster, loop: true, muted: true, playsInline: true, "aria-label": alt,
    autoplay: !reduced.matches, controls: reduced.matches,
  });
  return video;
}

export function popFrame(meme) {
  const shown = media(meme);
  const frame = h("div.pop-frame", h("img.pop-under", { src: meme.urls.card, alt: "", "aria-hidden": "true" }), shown);
  const tilt = h("div.pop-tilt", frame);
  const el = h("div.pop", { "data-morph": meme.id, vars: { "--ratio": `${meme.width} / ${meme.height}`, "--r": String(meme.width / meme.height) } }, tilt);

  if (shown instanceof HTMLVideoElement) {
    const sound = iconButton("mute", "Sound on", () => {
      shown.muted = !shown.muted;
      sound.replaceChildren(icon(shown.muted ? "mute" : "sound"));
      sound.setAttribute("aria-label", shown.muted ? "Sound on" : "Sound off");
    }, { kind: "pop-sound" });
    frame.append(sound);
  }

  // The cutout goes over the plate (the picture without its subject), so nobody is there twice. At its own size the two
  // are the picture again, which is why the swap can't be seen; then it grows. The server makes the plate a moment after
  // the cutout, so on a new meme it may come later.
  let out = null;
  let standing = false;
  let behind = null;
  const layPlate = async (plate) => {
    if (!plate || behind) return;
    const img = h("img.pop-plate", { src: plate.url, alt: "" });
    try {
      await img.decode();
    } catch {
      return;
    }
    behind ||= img;
    if (standing) frame.append(behind);
  };
  el.stand = async ({ cutout, plate, kind }) => {
    if (!cutout || kind !== "image") return;
    if (out) return void layPlate(plate);
    out = h("div.pop-out");
    const cut = h("img.pop-cut", { src: cutout.url, alt: shown.alt, draggable: false });
    try {
      const [box] = await Promise.all([subject(cutout.card_url || cutout.url), cut.decode(), layPlate(plate)]);
      if (!box) return;
      cut.style.transformOrigin = `${((box.x0 + box.x1) / 2) * 100}% ${box.y1 * 100}%`;
      // Where the picture's own edge cuts the subject off, it stays inside the frame: a sliced side shouldn't stick out.
      const side = (cutOff) => (cutOff ? "0px" : "-60%");
      out.style.clipPath = `inset(${side(box.y0 < 0.01)} ${side(box.x1 > 0.985)} ${side(box.y1 > 0.985)} ${side(box.x0 < 0.015)} round var(--inner))`;
      out.append(cut);
      standing = true;
      frame.replaceChildren(...(behind ? [behind] : []));
      tilt.append(out);
      requestAnimationFrame(() => requestAnimationFrame(() => cut.classList.add("up")));
    } catch {
      out = null;
    }
  };
  el.stand(meme);

  const page = document.documentElement;
  const follow = (e) => {
    if (e.pointerType !== "mouse" || reduced.matches) return;
    const r = el.getBoundingClientRect();
    const x = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / (page.clientWidth / 2)));
    const y = Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / (page.clientHeight / 2)));
    el.style.setProperty("--px", x.toFixed(3));
    el.style.setProperty("--py", y.toFixed(3));
  };
  el.follow = (signal) => addEventListener("pointermove", follow, { passive: true, signal });
  return el;
}
