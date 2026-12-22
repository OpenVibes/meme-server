import { del, get, patch, post } from "../api.js";
import { emptyState, memePicture } from "../cards.js";
import { ago, plural } from "../fmt.js";
import { go, repaint } from "../router.js";
import { slurp } from "../slurp.js";
import { store } from "../store.js";
import { avatar, busy, button, complain, dialog, field, fill, h, iconButton, menu, noodle, toast } from "../ui.js";
import { memeShelf } from "./shelf.js";
import { lost } from "./meme.js";
import { openAdd } from "../add.js";

const COLOURS = ["#F2A59D", "#FFB86B", "#FFE08A", "#9CD67A", "#7FD1C4", "#8DBBFF", "#C6A2F2", "#F093C4"];
const FACES = ["🍜", "🐸", "🐱", "🦊", "🐙", "🐼", "🦆", "🐝", "🌵", "🍕", "🍩", "🥑", "👻", "🤖", "🎧", "⚡"];

// The day is what counts here: memes come on a day, not at an hour.
const tally = (f) => (f.memes_count ? `${plural(f.memes_count, "meme")}, last one ${ago(f.last_meme_at?.slice(0, 10))}` : "Nothing yet");

function friendSheet(friend, done) {
  const name = h("input", { type: "text", maxlength: "60", autofocus: true, value: friend?.name || "", required: true });
  const emoji = h("input", { type: "text", maxlength: "8", value: friend?.emoji || "", "aria-label": "Any emoji", placeholder: "Any emoji", oninput: () => paint() });
  let color = friend?.color || COLOURS[store.friends.length % COLOURS.length];
  const face = h("div.friend-face");
  const colours = h("div.swatches", { role: "group", "aria-label": "Colour" }, COLOURS.map((c) => h("button.swatch", { type: "button", "aria-label": c, vars: { "--c": c }, "data-c": c, onclick: () => { color = c; paint(); } })));
  const paint = () => {
    fill(face, avatar({ name: name.value || "?", emoji: emoji.value.trim(), color }, 84));
    [...colours.children].forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.c.toLowerCase() === color.toLowerCase())));
  };
  name.addEventListener("input", paint);
  paint();
  const ok = button(friend ? "Save" : "Add", { kind: "primary", type: "submit" });
  const form = h("form.form", { onsubmit: (e) => {
    e.preventDefault();
    if (!name.value.trim()) return void name.focus();
    return busy(ok, async () => {
      const body = { name: name.value.trim(), emoji: emoji.value.trim() || null, color };
      const f = friend ? await patch(`/friends/${friend.id}`, body) : await post("/friends", body);
      await store.loadFriends();
      d.close();
      done?.(f);
    });
  } }, face, field("Name", name),
  h("div.field", h("span.field-label", "Face"), h("div.emoji", FACES.map((f) => h("button", { type: "button", "aria-label": f, onclick: () => { emoji.value = f; paint(); } }, f))), emoji),
  h("div.field", h("span.field-label", "Colour"), colours), h("div.form-end", ok));
  const d = dialog(friend ? "Edit friend" : "Add a friend", form);
}

export function friendsPage(ctx) {
  const list = h("div.friends");
  const paint = async () => {
    const friends = store.friends;
    if (!friends.length) return void fill(list, emptyState(slurp("empty", 220), "Nobody yet", "Friends appear here when you say who sent a meme.", button("Add a meme", { icon: "plus", kind: "primary", onclick: () => openAdd() })));
    fill(list, friends.map((f) => {
      const fan = h("span.fan", { "aria-hidden": "true" });
      if (f.memes_count) {
        store.list({ friend: f.id, limit: 3 }, ctx.signal).then(({ memes }) => fill(fan, memes.reverse().map((m) =>
          h("span.fan-card", { vars: { "--ratio": String(Math.min(1.25, Math.max(0.75, m.width / m.height))) } }, memePicture(m)))), () => {});
      }
      return h("a.friend", { href: `#/friends/${f.id}`, vars: { "--c": f.color } }, fan,
        h("span.friend-words", avatar(f, 44), h("span", h("b", f.name), h("small", tally(f)))));
    }));
    return undefined;
  };
  store.on("friends", paint, ctx.signal);
  if (store.friends.length) paint();
  else fill(list, noodle(null));
  store.loadFriends().catch(complain);
  return {
    el: h("div.page.friends-page", h("header.page-head", h("h1", "Friends"), button("Add a friend", { icon: "plus", onclick: () => friendSheet(null) })), list),
    title: "Friends",
  };
}

export function friendPage(ctx) {
  const id = ctx.params.id;
  const el = h("div.page.shelf");
  const head = h("header.page-head.friend-head");
  let shelf = null;
  const paint = () => {
    const f = store.friends.find((x) => x.id === id);
    if (!f) return false;
    repaint(ctx, { title: f.name });
    const more = iconButton("dots", "More", (e) => menu(e.currentTarget, [
      { label: "Edit", icon: "edit", run: () => friendSheet(f) },
      { label: "Delete", icon: "trash", kind: "danger", run: () => remove(f) },
    ]), { "aria-haspopup": "menu", "aria-expanded": "false" });
    fill(head, avatar(f, 72), h("div", h("h1", f.name), h("p.muted", tally(f))), more);
    return true;
  };
  const remove = async (f) => {
    try {
      await del(`/friends/${f.id}`);
      const [last] = (await get("/activity?limit=5")).filter((a) => a.undoable);
      await store.loadFriends();
      go("/friends");
      toast(`${f.name} is gone. The memes stay.`, last ? { action: "Undo", onaction: () => post(`/activity/${last.id}/undo`).then(() => store.loadFriends(), complain) } : {});
    } catch (e) {
      complain(e);
    }
  };
  const open = () => {
    shelf = memeShelf(ctx, { fixed: { friend: id }, empty: () => emptyState(slurp("empty", 200), "Nothing from them yet", null, button("Add a meme", { icon: "plus", kind: "primary", onclick: () => openAdd() })) });
    fill(el, head, shelf.el);
  };
  if (paint()) open();
  store.on("friends", paint, ctx.signal);
  store.loadFriends().then(() => {
    if (shelf) return;
    if (paint()) open();
    else fill(el, lost("Nobody by that name", "They may have been deleted."));
  }, complain);
  return { el, title: "Friend", scroll: shelf?.scroll, leave: () => shelf?.leave() };
}
