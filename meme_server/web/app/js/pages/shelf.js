import { Masonry, emptyState, lean, picture } from "../cards.js";
import { openAdd } from "../add.js";
import { ago, plural } from "../fmt.js";
import { subject } from "../pop.js";
import { go, here, setQuery } from "../router.js";
import { slurp } from "../slurp.js";
import { store } from "../store.js";
import { themeVars } from "../theme.js";
import { avatar, button, complain, debounce, fill, h, menu, noodle, segmented } from "../ui.js";
import { icon } from "../icons.js";

const KINDS = [["", "All"], ["image", "Still"], ["animated", "Moving"], ["video", "Video"]];
const SORTS = [["new", "Newest"], ["old", "Oldest"], ["came", "By day"], ["random", "Shuffled"]];

// Coming back to a shelf finds it as it was: same memes, same place.
const kept = new Map();

export function memeShelf(ctx, { fixed = {}, filters, empty }) {
  const key = ctx.path;
  const back = kept.get(key);
  const same = back && back.query === ctx.query.toString();
  let memes = same ? back.memes : [];
  let cursor = same ? back.cursor : null;
  let total = same ? back.total : null;
  let asked = null;
  let loading = false;

  const grid = new Masonry({ friend: !fixed.friend });
  const end = h("div.shelf-end");
  const el = h("section.shelf-list", { "aria-label": "Memes" }, grid.el, end);
  // A refresh asks for as many as are showing, so a long scroll never shrinks under the reader.
  const params = (more) => ({ ...Object.fromEntries(ctx.query), ...fixed, limit: more ? 40 : Math.min(200, Math.max(40, keepLong ? memes.length : 0)) });
  let keepLong = false;

  const show = () => {
    grid.set(memes);
    grid.el.hidden = memes.length === 0;
    if (loading && !memes.length) fill(end, noodle(null));
    else if (!memes.length && total !== null) fill(end, empty(Boolean(ctx.query.size)));
    else fill(end, cursor && noodle(null));
  };

  const load = async (more = false, refresh = false) => {
    if (more && (loading || !cursor)) return;
    keepLong = refresh;
    asked?.abort();
    asked = new AbortController();
    const mine = asked;
    loading = true;
    try {
      const page = await store.list({ ...params(more), cursor: more ? cursor : null }, mine.signal);
      const seen = new Set(more ? memes.map((m) => m.id) : []);
      memes = more ? [...memes, ...page.memes.filter((m) => !seen.has(m.id))] : page.memes;
      cursor = page.cursor;
      total = page.total;
      loading = false;
      show();
      filters?.count(total);
    } catch (e) {
      if (mine === asked) loading = false;
      complain(e);
    }
  };

  const more = new IntersectionObserver((es) => es.some((e) => e.isIntersecting) && load(true), { rootMargin: "900px" });
  more.observe(end);
  const fresh = debounce(() => ctx.signal.aborted || load(false, true), 300);
  store.on("meme", ({ id, change, meme }) => {
    if (change === "removed") {
      memes = memes.filter((m) => m.id !== id);
      show();
    } else if (change === "updated" && meme) {
      const i = memes.findIndex((m) => m.id === id);
      if (i >= 0) memes[i] = meme;
      grid.show(meme);
    } else if (change === "added") fresh();
  }, ctx.signal);
  ctx.signal.addEventListener("abort", () => {
    more.disconnect();
    grid.stop();
    asked?.abort();
  });

  show();
  if (same) setTimeout(fresh, 600);
  else load();
  if (filters && total !== null) filters.count(total);
  return {
    el,
    reload: () => load(),
    scroll: same ? back.scroll : 0,
    leave: () => kept.set(key, { query: ctx.query.toString(), memes, cursor, total, scroll: scrollY }),
  };
}

export const forgetShelves = () => kept.clear();

function filterBar(ctx, changed) {
  const friends = h("div.chips", { role: "group", "aria-label": "Friends" });
  const count = h("span.count", { "aria-live": "polite" });
  const set = (k, v) => {
    const q = Object.fromEntries(ctx.query);
    if (v) q[k] = v;
    else delete q[k];
    setQuery(q);
    changed();
  };
  const paint = () => {
    const at = ctx.query.get("friend");
    fill(friends, store.friends.filter((f) => f.memes_count).map((f) => h("button.chip", {
      type: "button", "aria-pressed": String(f.id === at), onclick: () => { set("friend", f.id === at ? "" : f.id); paint(); },
    }, avatar(f, 26), f.name)));
  };
  const kind = segmented("Kind", KINDS.map(([value, label]) => ({ value, label })), ctx.query.get("kind") || "", (v) => set("kind", v));
  const fav = h("button.chip.square", {
    type: "button", "aria-pressed": String(ctx.query.get("favourite") === "true"), "aria-label": "Favourites only", title: "Favourites only",
    onclick: () => {
      const on = fav.getAttribute("aria-pressed") !== "true";
      fav.setAttribute("aria-pressed", String(on));
      set("favourite", on ? "true" : "");
    },
  }, icon("heart", 20));
  const sort = h("button.text-btn.sort", { type: "button", "aria-haspopup": "menu", "aria-expanded": "false" });
  const sortNow = () => ctx.query.get("sort") || "new";
  const paintSort = () => fill(sort, SORTS.find(([v]) => v === sortNow())?.[1] || SORTS[0][1], icon("down", 16));
  sort.addEventListener("click", () => menu(sort, SORTS.map(([v, label]) => ({
    label, checked: v === sortNow(), run: () => { set("sort", v === "new" ? "" : v); paintSort(); },
  }))));
  const tag = h("span.tag-on");
  const paintTag = () => {
    const t = ctx.query.get("tag");
    fill(tag, t && h("button.chip", { type: "button", "aria-pressed": "true", "aria-label": `Stop showing only ${t}`, onclick: () => { set("tag", ""); paintTag(); } }, t, icon("close", 16)));
  };
  paint();
  paintSort();
  paintTag();
  store.on("home", paint, ctx.signal);
  store.on("friends", paint, ctx.signal);
  return {
    el: h("div.filters", friends, tag, h("div.filters-right", count, kind, fav, sort)),
    count: (n) => (count.textContent = plural(n, "meme")),
  };
}

function throwback() {
  const m = store.home?.today;
  if (!m) return null;
  const vars = themeVars(m.theme) || {};
  const pic = h("span.throw-pic", { "data-morph": m.id, vars: { "--ratio": `${m.width} / ${m.height}` } },
    picture(m.urls.poster, m.kind === "image" ? null : m.urls.card, ""));
  const who = [m.friend?.name, ago(m.came_on || m.added_at)].filter(Boolean).join(", ");
  const el = h("a.throwback", { href: `#/m/${m.slug}`, vars }, pic,
    h("span.throw-words", h("span.throw-line", "Today's throwback"), h("b", m.title || "Untitled")), h("span.throw-who", who));
  lean(el, pic, 10);
  const cut = m.cutout?.card_url || m.cutout?.url;
  if (cut) subject(cut).then((box) => box && standUp(pic, m, cut, box));
  return el;
}

// Only the subject, standing on the strip's edge: the picture is laid out so that the subject's own box fills the space.
function standUp(pic, m, src, { x0, y0, x1, y1 }) {
  const [w, hgt] = [x1 - x0, y1 - y0];
  pic.classList.add("cut");
  pic.style.setProperty("--ratio", `${w * m.width} / ${hgt * m.height}`);
  const at = { left: -x0 / w, top: -y0 / hgt, width: 1 / w, height: 1 / hgt };
  fill(pic, h("img.throw-cut", { src, alt: "", draggable: false, vars: Object.fromEntries(Object.entries(at).map(([k, v]) => [k, `${v * 100}%`])) }));
}

export function shelfPage(ctx) {
  const filters = filterBar(ctx, () => list.reload());
  const top = h("div.shelf-top");
  const list = memeShelf(ctx, {
    filters,
    empty: (filtered) => filtered
      ? emptyState(slurp("empty", 180), "Nothing here", "No meme matches that.", button("Show all of them", { onclick: () => go("/") }))
      : emptyState(slurp("empty", 260), "Send yourself a meme", "Drop one anywhere, paste it, or pick a file. It gets a page of its own.",
        button("Add a meme", { icon: "plus", kind: "primary big", onclick: () => openAdd() })),
  });
  const paint = () => {
    const quiet = ctx.query.size > 0;
    fill(top, !quiet && throwback());
    filters.el.hidden = !quiet && store.home?.memes_count === 0;
  };
  paint();
  store.on("home", paint, ctx.signal);
  const search = debounce((q) => {
    const now = Object.fromEntries(ctx.query);
    if ((now.q || "") === q) return;
    if (q) now.q = q;
    else delete now.q;
    setQuery(now);
    ctx.query = here().query;
    paint();
    list.reload();
  }, 180);
  store.on("search", search, ctx.signal);
  return {
    el: h("div.page.shelf", h("h1.offscreen", "Shelf"), top, filters.el, list.el),
    title: "Shelf", scroll: list.scroll, leave: list.leave,
  };
}
