import { del, get, patch, post } from "../api.js";
import { like, memeCard } from "../cards.js";
import { friendPicker } from "../combo.js";
import { editable } from "../edit.js";
import { SOURCES, bytes, plural, story } from "../fmt.js";
import { popFrame } from "../pop.js";
import { go, repaint } from "../router.js";
import { slurp } from "../slurp.js";
import { store } from "../store.js";
import { loadDraft } from "../studio/draft.js";
import { avatar, busy, button, complain, copyWithToast, dialog, download, field, fill, h, iconButton, menu, noodle, toast, toggle } from "../ui.js";
import { icon } from "../icons.js";
import { versionTile } from "../versions.js";
import { emptyState } from "../cards.js";

export function lost(title, text) {
  return emptyState(slurp("empty", 220), title, text, button("Back to the shelf", { kind: "primary", onclick: () => go("/") }));
}

// Shows a page for a meme we may already hold, and fetches the fresh one behind it.
export function withMeme(ctx, build) {
  const el = h("div.page");
  const known = store.peek(ctx.params.slug);
  let page = known && build(known, el);
  if (!known) fill(el, h("div.waiting", noodle(null)));
  store.meme(ctx.params.slug, ctx.signal).then((m) => {
    if (page) page.show(m);
    else {
      page = build(m, el);
      page.start?.();
      repaint(ctx, { title: m.title, theme: page.theme });
    }
  }, (e) => {
    if (e.name === "AbortError") return;
    if (e.status === 404) fill(el, lost("No meme here", "It may be in the trash, or the link is old."));
    else complain(e);
  });
  if (page) queueMicrotask(() => page.start?.());
  return { el, title: known?.title, theme: page?.theme, leave: () => page?.leave?.() };
}

export function memePage(ctx) {
  return withMeme(ctx, (first, el) => {
    let m = first;
    const save = async (body) => store.update(await patch(`/memes/${m.id}`, body));
    const art = popFrame(m);
    art.follow(ctx.signal);

    const title = editable("h1", { label: "Title", placeholder: "Untitled", max: 120, get: () => m.title, save: (v) => save({ title: v }) });
    title.classList.add("meme-title");
    const who = h("button.story", { type: "button", title: "Change who, where and when", onclick: () => editStory() });
    const note = editable("p", { label: "Note", placeholder: "Add a note", multiline: true, get: () => m.note, save: (v) => save({ note: v }) });
    note.classList.add("meme-note");
    const heart = iconButton("heart", "Favourite", () => like(m), { kind: "heart" });
    const more = iconButton("dots", "More", (e) => menu(e.currentTarget, [
      { label: "Take the page with you", icon: "file", run: () => download(`/api/v1/memes/${m.id}/page.html`, `${m.slug}.html`) },
      { label: "Download the original", icon: "download", run: () => download(`/api/v1/memes/${m.id}/file`) },
      { label: "Read the picture again", icon: "refresh", run: () => again("read") },
      !m.cutout && m.kind === "image" && { label: "Cut the subject out", icon: "cutout", run: () => again("cutout") },
      "-",
      { label: "Delete", icon: "trash", kind: "danger", run: remove },
    ]), { "aria-haspopup": "menu", "aria-expanded": "false" });
    const actions = h("div.meme-actions",
      button("Remix", { icon: "remix", kind: "primary big", onclick: () => go(`/m/${m.slug}/studio`) }),
      button("Serve", { icon: "serve", kind: "big", onclick: () => go(`/m/${m.slug}/serve`) }),
      h("div.meme-small", iconButton("link", "Share this page", () => sharePage(m)), heart, more));

    const about = editable("p", { label: "What's in it", placeholder: "Say what's in it", multiline: true, get: () => m.about, save: (v) => save({ about: v }) });
    const words = editable("p", { label: "The words in it", placeholder: "No words found", multiline: true, get: () => m.words, save: (v) => save({ words: v }) });
    const tags = h("div.tags");
    const reading = h("p.reading", { hidden: true, role: "status" }, noodle(null), h("span", "Reading the picture"));
    const facts = h("div.facts",
      h("section", h("h2", "In it"), about),
      h("section", h("h2", "Words"), words),
      h("section", h("h2", "Tags"), tags));

    const versions = h("section.strip", { hidden: true });
    const others = h("section.strip", { hidden: true });

    let shownTags = null;
    const paintTags = () => {
      if (shownTags === m.tags.join()) return;
      shownTags = m.tags.join();
      const here = tags.contains(document.activeElement);
      const typed = tags.querySelector("input")?.value || "";
      fill(tags, m.tags.map((t) => h("span.tag", h("a", { href: `#/?tag=${encodeURIComponent(t)}` }, t),
        h("button", { type: "button", "aria-label": `Remove ${t}`, title: `Remove ${t}`, onclick: () => save({ tags: m.tags.filter((x) => x !== t) }).catch(complain) }, icon("close", 14)))),
        tagAdder());
      const input = tags.querySelector("input");
      input.value = typed;
      if (here) input.focus({ preventScroll: true });
    };
    const tagAdder = () => {
      const input = h("input", { type: "text", maxlength: "40", placeholder: "Add a tag", "aria-label": "Add a tag" });
      return h("form.tag-add", { onsubmit: (e) => {
        e.preventDefault();
        const t = input.value.trim().toLowerCase();
        if (t && !m.tags.includes(t)) save({ tags: [...m.tags, t] }).catch(complain);
        input.value = "";
      } }, input);
    };

    const paint = () => {
      const busyReading = m.reading === "waiting" || m.reading === "running";
      title.paint();
      note.paint();
      about.paint();
      words.paint();
      fill(who, m.friend && avatar(m.friend, 32), h("span", story(m)));
      heart.classList.toggle("on", m.favourite);
      heart.setAttribute("aria-pressed", String(m.favourite));
      reading.hidden = !busyReading;
      paintTags();
      art.stand(m);
    };

    const loadVersions = async () => {
      const all = m.versions_count ? await get(`/memes/${m.id}/versions`, { signal: ctx.signal }) : [];
      versions.hidden = !all.length;
      fill(versions, h("header", h("h2", plural(all.length, "version"))),
        h("div.strip-row", all.map((v) => versionTile(m, v, () => store.meme(m.id).then((x) => store.update(x), complain)))));
    };
    const loadOthers = async () => {
      if (!m.friend) return void (others.hidden = true);
      const page = await store.list({ friend: m.friend.id, limit: 9 }, ctx.signal);
      const rest = page.memes.filter((x) => x.id !== m.id).slice(0, 8);
      others.hidden = !rest.length;
      fill(others, h("header", h("h2", `More from ${m.friend.name}`), h("a.text-btn", { href: `#/friends/${m.friend.id}` }, "All of them")),
        h("div.strip-row.cards", rest.map((x) => {
          const card = memeCard(x);
          card.style.setProperty("--ratio", String(Math.min(1.5, Math.max(0.6, x.width / x.height))));
          return card;
        })));
      return undefined;
    };

    const again = (what) => post(`/memes/${m.id}/${what}`).then((j) => store.job(j), complain);
    const remove = async () => {
      try {
        await del(`/memes/${m.id}`);
      } catch (e) {
        return complain(e);
      }
      store.tell("meme", { id: m.id, change: "removed" });
      go("/");
      return toast(`${m.title || "The meme"} is in the trash.`, { action: "Undo", onaction: () =>
        post(`/memes/${m.id}/restore`).then(() => store.tell("meme", { id: m.id, change: "added" }), complain) });
    };
    const editStory = () => {
      const from = friendPicker(m.friend && (store.friends.find((f) => f.id === m.friend.id) || m.friend));
      const where = h("select", h("option", { value: "" }, "Not said"), Object.entries(SOURCES).map(([v, n]) => h("option", { value: v }, n)));
      where.value = m.source || "";
      const when = h("input", { type: "date", value: m.came_on || "" });
      const ok = button("Save", { kind: "primary", onclick: () => busy(ok, async () => {
        const f = from.value();
        await save({ friend_id: null, ...f, source: where.value || null, ...(when.value ? { came_on: when.value } : {}) });
        if (f.friend_name) store.loadFriends();
        d.close();
      }) });
      const d = dialog("Who, where and when", h("div.form", field("From", from), field("Where", where), field("When", when)), { actions: ok });
    };

    const show = (next) => {
      const friendChanged = next.friend?.id !== m.friend?.id;
      const newVersions = next.versions_count !== m.versions_count || next.latest_versions?.[0]?.id !== m.latest_versions?.[0]?.id;
      m = next;
      paint();
      repaint(ctx, { title: m.title, theme: m.theme });
      if (newVersions) loadVersions().catch(complain);
      if (friendChanged) loadOthers().catch(complain);
    };
    store.on("meme", (e) => {
      if (e.id !== m.id) return;
      if (e.change === "removed") go("/");
      else if (e.meme) show(e.meme);
    }, ctx.signal);

    paint();
    const draft = loadDraft(m.id);
    fill(el, h("article.meme",
      h("div.meme-art", art),
      h("div.meme-words", title, who, note, actions,
        draft && h("a.text-btn.draft-line", { href: `#/m/${m.slug}/studio` }, icon("edit", 16), "Your draft is still in the Studio"),
        reading, facts, h("p.fine", `${m.width}×${m.height}, ${bytes(m.bytes)}`))),
      versions, others);
    el.classList.add("meme-page");
    return {
      theme: m.theme, show,
      start: () => {
        loadVersions().catch(complain);
        loadOthers().catch(complain);
      },
    };
  });
}

function sharePage(meme) {
  const box = h("div.share");
  const draw = (m) => {
    const url = h("input", { type: "text", readonly: true, "aria-label": "Link", value: m.link?.url || "", onfocus: (e) => e.target.select() });
    fill(box,
      toggle("A link anyone on your network can open", Boolean(m.link), async (on) => {
        try {
          const link = on ? await post(`/memes/${m.id}/link`) : await del(`/memes/${m.id}/link`);
          draw(store.update({ ...m, link: on ? link : null }));
        } catch (e) {
          complain(e);
          draw(m);
        }
      }),
      m.link && h("div.copy-row", url, button("Copy", { icon: "copy", kind: "primary", onclick: () => copyWithToast(m.link.url, "Link copied.") }),
        h("a.icon-btn", { href: m.link.url, target: "_blank", rel: "noopener", "aria-label": "Open the page", title: "Open the page" }, icon("right"))),
      h("hr"),
      h("p", "Or take the page with you. One file with the pictures inside, for friends who can't reach this server."),
      h("a.btn", { href: `/api/v1/memes/${m.id}/page.html`, download: `${m.slug}.html` }, icon("file"), h("span", "Take the page with you")));
  };
  draw(meme);
  dialog("Share this page", box);
}
