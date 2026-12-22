import { get, live, onSignedOut, post } from "./api.js";
import { openAdd, watchDropsAndPastes } from "./add.js";
import { authPage } from "./pages/auth.js";
import { friendPage, friendsPage } from "./pages/friends.js";
import { memePage } from "./pages/meme.js";
import { servePage } from "./pages/serve.js";
import { settingsPage } from "./pages/settings.js";
import { forgetShelves, shelfPage } from "./pages/shelf.js";
import { studioPage } from "./studio/page.js";
import { go, route, startRouter, stopRouter } from "./router.js";
import { searchBox } from "./search.js";
import { store } from "./store.js";
import { tray } from "./tray.js";
import { avatar, button, complain, fill, h, menu, toast } from "./ui.js";
import { icon } from "./icons.js";

const app = document.getElementById("app");

route("/", shelfPage, "shelf");
route("/m/:slug", memePage, "meme");
route("/m/:slug/studio", studioPage, "studio");
route("/m/:slug/serve", servePage, "serve");
route("/friends", friendsPage, "friends");
route("/friends/:id", friendPage, "friend");
route("/settings", settingsPage, "settings");
route("/settings/:tab", settingsPage, "settings");

function topbar() {
  const link = (href, label, name, pages) => {
    const a = h("a.nav-link", { href, "data-pages": pages }, icon(name, 20), h("span", label));
    return a;
  };
  const nav = h("nav.nav", { "aria-label": "Main" },
    link("#/", "Shelf", "shelf", "shelf meme studio serve"),
    link("#/friends", "Friends", "friends", "friends friend"));
  store.on("route", (ctx) => {
    for (const a of nav.children) {
      const on = a.dataset.pages.split(" ").includes(ctx.name);
      if (on) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    }
  });
  const me = store.me;
  const account = h("button.account", {
    type: "button", "aria-label": "Account", "aria-haspopup": "menu", "aria-expanded": "false",
    onclick: (e) => menu(e.currentTarget, [
      h("div.menu-head", h("b", me.name || "You"), h("span", me.email)),
      { label: "Settings", icon: "settings", run: () => go("/settings") },
      { label: "Agents and keys", icon: "key", run: () => go("/settings/keys") },
      { label: "Activity", icon: "clock", run: () => go("/settings/activity") },
      { label: "Trash", icon: "trash", run: () => go("/settings/trash") },
      "-",
      { label: "Sign out", icon: "logout", run: signOut },
    ]),
  }, avatar({ name: me.name || me.email, color: "var(--raised)" }, 38));
  return h("header.topbar",
    h("a.brand", { href: "#/", "aria-label": "Meme Server, shelf" }, h("img", { src: "icon.svg", alt: "", width: 34, height: 34 }), h("span", "Meme Server")),
    nav, searchBox(),
    button("Add", { icon: "plus", kind: "primary add-btn", onclick: () => openAdd() }),
    account);
}

async function signOut() {
  await post("/auth/logout").catch(complain);
  signedOut();
}

function signedOut() {
  live.stop();
  stopRouter();
  store.reset();
  forgetShelves();
  document.querySelectorAll("dialog[open], .menu").forEach((d) => d.remove());
  boot();
}

let stopDrops = null;

async function boot() {
  stopDrops?.();
  let state;
  try {
    state = await get("/auth/state");
  } catch (e) {
    fill(app, h("main.lost", h("img", { src: "img/slurp-empty.svg", alt: "", width: 180 }), h("h1", "The server isn't answering"),
      h("p", e.message), button("Try again", { icon: "refresh", kind: "primary", onclick: boot })));
    return;
  }
  if (!state.signed_in) {
    fill(app, authPage(state, boot));
    app.querySelector("input")?.focus();
    return;
  }
  store.me = await get("/me");
  const view = h("main.view", { id: "view" });
  fill(app, topbar(), view, tray());
  live.start();
  store.loadHome().catch(complain);
  store.loadCatalogue().catch(complain);
  stopDrops = watchDropsAndPastes();
  await startRouter(view);
}

onSignedOut(() => {
  if (!store.me) return;
  toast("You were signed out. Sign in again.");
  signedOut();
});

boot().catch(complain);
