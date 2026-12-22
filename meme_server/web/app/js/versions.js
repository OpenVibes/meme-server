// Files made from a meme: a tile for the strip and the sheet that opens from it.

import { del, patch, post } from "./api.js";
import { picture } from "./cards.js";
import { ago, bytes, describeVersion, limitFor } from "./fmt.js";
import { go } from "./router.js";
import { saveDraft } from "./studio/draft.js";
import { store } from "./store.js";
import { button, complain, dialog, h, iconButton, reduced, toast } from "./ui.js";
import { icon } from "./icons.js";
import { editable } from "./edit.js";

export const fileUrl = (v) => `/api/v1/versions/${v.id}/file`;
const moves = (v) => v.kind === "animated" || v.kind === "video" || Boolean(v.seconds);

export function versionTile(meme, v, changed) {
  const ratio = Math.min(2.2, Math.max(0.45, v.width / v.height));
  return h("button.version", { type: "button", vars: { "--ratio": String(ratio) }, onclick: () => openVersion(meme, v, changed), "aria-label": `${v.name || "Version"}, ${describeVersion(v)}` },
    h("span.version-pic", picture(v.urls.poster, moves(v) ? v.urls.card : null, "")),
    h("b", v.name || "Version"),
    h("span.version-line", { class: v.over_limit ? "bad" : "" }, v.over_limit && icon("alert", 14), `${v.format.toUpperCase()}, ${bytes(v.bytes)}`));
}

function openVersion(meme, v, changed) {
  const platform = store.catalogue?.platforms.find((p) => p.id === v.platform);
  const media = v.format === "mp4" || v.format === "webm"
    ? h("video", { src: v.urls.file, poster: v.urls.poster, loop: true, muted: true, playsInline: true, controls: true, autoplay: !reduced.matches })
    : h("img", { src: v.urls.file, alt: v.name || "Version" });
  const name = editable("h3", {
    label: "Name", placeholder: "Name it", max: 120, get: () => v.name,
    save: async (text) => {
      Object.assign(v, await patch(`/versions/${v.id}`, { name: text }));
      changed?.();
    },
  });
  const limit = limitFor(platform, v.seconds);
  const say = [
    platform && platform.id !== "original" && `Made for ${platform.name}.`,
    v.over_limit && limit && `Over its limit of ${bytes(limit)}, even at the smallest setting that still looks right.`,
    `${v.made_by === "you" ? "You" : v.made_by} made this ${ago(v.created_at)}.`,
  ].filter(Boolean).join(" ");
  const remove = async () => {
    try {
      await del(`/versions/${v.id}`);
      close();
      changed?.();
      toast("Version moved to the trash.", { action: "Undo", onaction: () => post(`/versions/${v.id}/restore`).then(() => changed?.(), complain) });
    } catch (e) {
      complain(e);
    }
  };
  const { close } = dialog("Version", h("div.version-view",
    h("div.version-big", { class: v.format === "png" || v.format === "webp" ? "see-through" : "" }, media),
    h("div.version-side", name, h("p.muted", describeVersion(v)), h("p", { class: v.over_limit ? "over" : "" }, say),
      h("div.stack",
        h("a.btn.primary", { href: fileUrl(v), download: v.file_name || "" }, icon("download"), h("span", "Download")),
        button("Serve it", { icon: "serve", onclick: () => { close(); go(`/m/${meme.slug}/serve?v=${v.id}`); } }),
        v.recipe && button("Open in the Studio", { icon: "remix", onclick: () => {
          saveDraft(meme.id, v.recipe);
          close();
          go(`/m/${meme.slug}/studio`);
        } }),
        iconButton("trash", "Delete this version", remove, { kind: "quiet" })))), { wide: true, class: "version-dialog" });
}
