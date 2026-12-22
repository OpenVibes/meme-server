// "From whom": type a name, pick a friend, or make a new one by typing.

import { store } from "./store.js";
import { avatar, fill, h } from "./ui.js";
import { icon } from "./icons.js";

export function friendPicker(value, onchange) {
  let friend = value || null;
  let fresh = "";
  let at = -1;
  const id = "fp-" + Math.random().toString(36).slice(2, 8);
  const face = h("span.combo-face");
  const input = h("input", {
    type: "text", role: "combobox", autocomplete: "off", "aria-expanded": "false", "aria-controls": id,
    "aria-autocomplete": "list", placeholder: "Who sent it?", maxlength: "60",
  });
  const list = h("div.combo-list", { id, role: "listbox", hidden: true });
  const clear = h("button.combo-clear", { type: "button", "aria-label": "Nobody", title: "Nobody", onclick: () => { choose(null); input.focus(); } }, icon("close", 16));
  const el = h("div.combo", face, input, clear, list);

  const paint = () => {
    fill(face, friend ? avatar(friend, 26) : fresh ? avatar({ name: fresh }, 26) : icon("friends", 20));
    input.value = friend ? friend.name : fresh;
    clear.hidden = !friend && !fresh;
  };
  const choose = (f, name = "") => {
    friend = f;
    fresh = f ? "" : name.trim();
    paint();
    show(false);
    onchange?.(result());
  };
  const result = () => (friend ? { friend_id: friend.id } : fresh ? { friend_name: fresh } : {});

  const show = (on) => {
    list.hidden = !on;
    input.setAttribute("aria-expanded", String(on));
    if (!on) input.removeAttribute("aria-activedescendant");
  };
  const mark = (i) => {
    const all = [...list.children];
    if (!all.length) return;
    at = (i + all.length) % all.length;
    all.forEach((o, k) => o.setAttribute("aria-selected", String(k === at)));
    all[at].scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", all[at].id);
  };
  const suggest = () => {
    const text = input.value.trim();
    const q = text.toLowerCase();
    const same = friend && friend.name === text;
    const hits = store.friends.filter((f) => same || f.name.toLowerCase().includes(q)).slice(0, 8);
    const exact = store.friends.some((f) => f.name.toLowerCase() === q);
    const option = (kids, run) => h("div.combo-option", {
      role: "option", id: `${id}-${Math.random().toString(36).slice(2, 7)}`,
      onpointerdown: (e) => { e.preventDefault(); run(); },
    }, kids);
    fill(list, hits.map((f) => option([avatar(f, 26), f.name], () => choose(f))),
      text && !exact && option([icon("plus", 20), `Add ${text}`], () => choose(null, text)));
    [...list.children].forEach((o, i) => (o.run = i < hits.length ? () => choose(hits[i]) : () => choose(null, text)));
    show(list.children.length > 0);
    at = -1;
    if (text && !same) mark(0);
  };
  input.addEventListener("focus", () => { input.select(); suggest(); });
  input.addEventListener("input", () => {
    friend = null;
    fresh = input.value.trim();
    fill(face, fresh ? avatar({ name: fresh }, 26) : icon("friends", 20));
    clear.hidden = !fresh;
    suggest();
  });
  input.addEventListener("blur", () => {
    const match = store.friends.find((f) => f.name.toLowerCase() === input.value.trim().toLowerCase());
    choose(match || null, match ? "" : input.value);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (list.hidden) suggest();
      mark(at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1));
    } else if (e.key === "Enter" && !list.hidden && at >= 0) {
      e.preventDefault();
      list.children[at].run();
    } else if (e.key === "Escape" && !list.hidden) {
      e.stopPropagation();
      e.preventDefault();
      show(false);
    }
  });
  paint();
  el.value = result;
  el.input = input;
  return el;
}
