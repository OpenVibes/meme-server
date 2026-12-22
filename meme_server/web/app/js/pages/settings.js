import { del, get, patch, post } from "../api.js";
import { emptyState } from "../cards.js";
import { ago, bytes, plural } from "../fmt.js";
import { go } from "../router.js";
import { slurp } from "../slurp.js";
import { store } from "../store.js";
import { busy, button, complain, copyWithToast, dialog, field, fill, h, iconButton, noodle, segmented, toast } from "../ui.js";
import { icon } from "../icons.js";

const TABS = [["account", "Account"], ["keys", "Agents and keys"], ["models", "Models"], ["trash", "Trash"], ["activity", "Activity"]];

export function settingsPage(ctx) {
  const tab = TABS.some(([id]) => id === ctx.params.tab) ? ctx.params.tab : "account";
  const body = h("div.settings-body", noodle(null));
  const nav = h("nav.tabs", { "aria-label": "Settings" }, TABS.map(([id, label]) => h("a", { href: `#/settings/${id}`, "aria-current": id === tab ? "page" : null }, label)));
  const show = { account, keys, models, trash, activity }[tab];
  const load = () => show(body, ctx, load).catch(complain);
  load();
  queueMicrotask(() => nav.querySelector('[aria-current="page"]')?.scrollIntoView({ inline: "center", block: "nearest" }));
  return { el: h("div.page.settings", h("h1", "Settings"), nav, body), title: TABS.find(([id]) => id === tab)[1] };
}

const card = (title, ...kids) => h("section.set", h("h2", title), kids);

async function account(el) {
  const me = store.me;
  const name = h("input", { type: "text", maxlength: "80", autocomplete: "given-name", value: me.name || "" });
  const saveName = button("Save", { type: "submit" });
  const now = h("input", { type: "password", autocomplete: "current-password", required: true });
  const next = h("input", { type: "password", autocomplete: "new-password", required: true });
  const savePassword = button("Change it", { type: "submit" });
  fill(el,
    card("You", h("form.form", { onsubmit: (e) => {
      e.preventDefault();
      busy(saveName, async () => {
        store.me = await patch("/me", { name: name.value.trim() });
        toast("Saved.");
      });
    } }, field("Name", name), h("p.muted", `Signed in as ${me.email}`), h("div.form-end", saveName))),
    card("Password", h("form.form", { onsubmit: (e) => {
      e.preventDefault();
      if (next.value.length < 10) return void toast("The new password needs at least 10 characters.", { kind: "bad" });
      return busy(savePassword, async () => {
        await patch("/me", { password: next.value, current_password: now.value });
        now.value = next.value = "";
        toast("Password changed.");
      });
    } }, h("input", { type: "text", autocomplete: "username", value: me.email, hidden: true }), field("The one you have", now), field("A new one", next, "At least 10 characters"), h("div.form-end", savePassword))),
    card("Signed in elsewhere", h("p", "Ends every session, this one too, and stops every shared picture link. Keys keep working."),
      button("Sign out everywhere", { icon: "logout", onclick: (e) => busy(e.currentTarget, async () => {
        await post("/auth/logout-all");
        location.reload();
      }) })));
  if (store.home) el.append(h("p.fine", `${plural(store.home.memes_count, "meme")} and ${plural(store.home.versions_count, "version")}, ${bytes(store.home.store_bytes)} on this server.`));
}

const mcpCommand = (token) => `claude mcp add --transport http --scope user meme-server ${location.origin}/mcp --header "Authorization: Bearer ${token}"`;

async function keys(el, ctx, again) {
  const all = await get("/keys", { signal: ctx.signal });
  const name = h("input", { type: "text", maxlength: "60", placeholder: "claude-code", "aria-label": "Name" });
  let scope = "full";
  const make = button("Make a key", { icon: "key", kind: "primary", type: "submit" });
  const code = (text) => h("div.code", h("code", text), button("Copy", { icon: "copy", onclick: () => copyWithToast(text) }));
  fill(el,
    card("Let an agent serve memes", h("p", "Make a key, then run one command. The agent can add memes, make versions and serve them. It can't post anything anywhere."),
      h("form.row.key-form", { onsubmit: (e) => {
        e.preventDefault();
        busy(make, async () => {
          const { token } = await post("/keys", { name: name.value.trim() || "claude-code", scope });
          dialog("Your new key", h("div.form", h("p", "This is the only time it's shown."), code(token), h("p", "For Claude Code, run this in a terminal:"), code(mcpCommand(token))), { wide: true, onclose: again });
        });
      } }, name, segmented("What it may do", [{ value: "full", label: "Everything" }, { value: "read", label: "Only look" }], scope, (v) => (scope = v)), make),
      h("p.muted", "The command looks like this:"), code(mcpCommand("mmk_…"))),
    all.length > 0 && card("Keys", h("div.rows", all.map((k) => h("div.line", h("span.line-words", h("b", k.name), h("small", `${k.prefix}…, ${k.scope === "read" ? "only looks" : "everything"}, ${k.last_used_at ? `used ${ago(k.last_used_at)}` : "never used"}`)),
      iconButton("trash", `Delete ${k.name}`, (e) => busy(e.currentTarget, async () => {
        await del(`/keys/${k.id}`);
        toast(`${k.name} is deleted. Anything using it stops working.`);
        again();
      })))))));
}

const DOES = {
  cutout: "Cuts the subject out", depth: "Feels the depth, for the 3D sway", upscale: "Makes small pictures bigger", erase: "Erases words and paints behind them",
  words: "Finds the words in a picture", clip: "Animates a picture from a sentence", background: "Paints backgrounds",
};

async function models(el, ctx) {
  const got = await get("/models", { signal: ctx.signal });
  const ready = got.models.filter((m) => m.ready).length;
  fill(el, card(ready ? `${ready} of ${got.models.length} ready` : "The models are away",
    h("p", ready ? "They run on your own machine. Each one loads when it's needed and leaves when it isn't." : "Adding, captions, effects, motions and serving all work without them."),
    got.gpu && got.free_mb != null && h("p.muted", `${(got.free_mb / 1000).toFixed(1)} GB of graphics memory free`),
    h("div.rows", got.models.map((m) => h("div.line", { class: m.ready ? "" : "off" },
      h("span.line-words", h("b", DOES[m.id] || m.id), h("small", [m.name, m.license, DOES[m.id] ? null : m.note].filter(Boolean).join(", "))),
      h("span.state", { class: m.ready ? "ok" : "" }, m.ready && icon("check", 16), m.loaded ? "In memory" : m.ready ? "Ready" : "Not ready"))))));
}

async function trash(el, ctx, again) {
  const got = await get("/trash", { signal: ctx.signal });
  const memes = Array.isArray(got) ? got : got.memes || [];
  if (!memes.length) return void fill(el, emptyState(slurp("empty", 180), "The trash is empty", "Deleted memes wait here for 30 days."));
  fill(el, h("p.muted", "Deleted memes wait here for 30 days."), h("div.rows.trash", memes.map((m) => h("div.line",
    h("img", { src: m.urls.poster, alt: "" }), h("span.line-words", h("b", m.title || "Untitled"), h("small", m.friend?.name || "")),
    button("Put back", { icon: "undo", onclick: (e) => busy(e.currentTarget, async () => {
      await post(`/memes/${m.id}/restore`);
      toast(`${m.title || "The meme"} is back on the shelf.`, { action: "Open", onaction: () => go(`/m/${m.slug}`) });
      again();
    }) }),
    iconButton("trash", "Delete for good", () => {
      const yes = button("Delete for good", { icon: "trash", kind: "danger", onclick: () => busy(yes, async () => {
        await del(`/trash/${m.id}`);
        d.close();
        again();
      }) });
      const d = dialog("Delete for good?", h("p", `${m.title || "This meme"} and everything made from it will be gone. This can't be undone.`), { actions: [button("Keep it", { onclick: () => d.close() }), yes] });
    })))));
  return undefined;
}

async function activity(el, ctx, again) {
  const all = await get("/activity?limit=80", { signal: ctx.signal });
  if (!all.length) return void fill(el, emptyState(slurp("empty", 180), "Nothing has happened", null));
  fill(el, h("div.rows", all.map((a) => h("div.line",
    h("span.line-words", h("b", a.summary), h("small", [a.who === "you" ? "You" : a.who, a.via && a.via !== "web" ? `via ${a.via}` : null, ago(a.at)].filter(Boolean).join(", "))),
    a.undoable && button("Undo", { icon: "undo", onclick: (e) => busy(e.currentTarget, async () => {
      await post(`/activity/${a.id}/undo`);
      toast("Undone.");
      store.loadHome().catch(() => {});
      again();
    }) })))));
  return undefined;
}
