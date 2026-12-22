// Building blocks. Every string from the server goes in as a text node, never as markup.

import { icon } from "./icons.js";

export const reduced = matchMedia("(prefers-reduced-motion: reduce)");

export function h(tag, props, ...kids) {
  const [name, ...classes] = tag.split(".");
  const el = document.createElement(name || "div");
  if (classes.length) el.className = classes.join(" ");
  if (props && (props instanceof Node || typeof props !== "object" || Array.isArray(props))) {
    kids.unshift(props);
    props = null;
  }
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className += " " + v;
    else if (k === "value") continue;
    else if (k === "vars") for (const [n, x] of Object.entries(v)) el.style.setProperty(n, x);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && !k.startsWith("aria") && k !== "list" && k !== "form" && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, kids);
  if (props?.value !== undefined && props.value !== null) el.value = props.value;
  return el;
}

export function add(el, ...kids) {
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export function fill(el, ...kids) {
  el.replaceChildren();
  return add(el, ...kids);
}

export function button(label, { icon: name, kind = "", onclick, title, type = "button", ...rest } = {}) {
  return h("button.btn", { class: kind, type, onclick, title, ...rest }, name && icon(name), label && h("span", label));
}

export function iconButton(name, label, onclick, { kind = "", ...rest } = {}) {
  return h("button.icon-btn", { class: kind, type: "button", "aria-label": label, title: label, onclick, ...rest }, icon(name));
}

// Run something slow from a button: it stays pressed until the work is over, errors become a toast.
export async function busy(btn, work) {
  if (btn.getAttribute("aria-busy") === "true") return undefined;
  btn.setAttribute("aria-busy", "true");
  try {
    return await work();
  } catch (e) {
    if (e.name !== "AbortError") toast(e.message, { kind: "bad" });
    return undefined;
  } finally {
    btn.removeAttribute("aria-busy");
  }
}

export function toast(message, { action, onaction, kind = "", stay = 0 } = {}) {
  const box = document.getElementById("toasts");
  const close = () => {
    clearTimeout(timer);
    el.classList.add("going");
    setTimeout(() => el.remove(), 200);
  };
  const el = h("div.toast", { class: kind },
    kind === "bad" && icon("alert", 18),
    h("span.toast-text", message),
    action && h("button.toast-action", { type: "button", onclick: () => { close(); onaction(); } }, action),
    h("button.toast-close", { type: "button", "aria-label": "Dismiss", onclick: close }, icon("close", 16)));
  box.append(el);
  while (box.children.length > 3) box.firstElementChild.remove();
  const timer = setTimeout(close, stay || (action ? 8000 : kind === "bad" ? 7000 : 4000));
  return close;
}

export const complain = (e) => {
  if (e?.name !== "AbortError") toast(e.message, { kind: "bad" });
};

// The browser's own dialog: it traps focus, closes on Esc and makes the page behind it inert.
export function dialog(title, content, { wide = false, class: cls = "", onclose, actions } = {}) {
  const from = document.activeElement;
  const close = (value) => {
    if (!el.open) return;
    el.close();
    el.remove();
    onclose?.(value);
    from?.focus?.({ preventScroll: true });
  };
  const id = "dlg-" + Math.random().toString(36).slice(2, 8);
  const el = h("dialog.dialog", { class: `${wide ? "wide" : ""} ${cls}`, "aria-labelledby": id },
    h("header.dialog-head", h("h2", { id }, title), iconButton("close", "Close", () => close())),
    h("div.dialog-body", content),
    actions && h("footer.dialog-foot", actions));
  el.addEventListener("cancel", (e) => {
    e.preventDefault();
    close();
  });
  let downOnBackdrop = false;
  el.addEventListener("pointerdown", (e) => (downOnBackdrop = e.target === el));
  el.addEventListener("click", (e) => e.target === el && downOnBackdrop && close());
  document.body.append(el);
  el.showModal();
  (el.querySelector("[autofocus]") || el).focus({ preventScroll: true });
  return { el, close };
}

export function menu(anchor, items, { align = "end" } = {}) {
  document.querySelector(".menu")?.remove();
  const close = (refocus = true) => {
    el.remove();
    anchor.setAttribute("aria-expanded", "false");
    removeEventListener("pointerdown", outside, true);
    removeEventListener("resize", closeQuiet);
    removeEventListener("hashchange", closeQuiet);
    if (refocus) anchor.focus({ preventScroll: true });
  };
  const closeQuiet = () => close(false);
  const outside = (e) => !el.contains(e.target) && !anchor.contains(e.target) && close(false);
  const el = h("div.menu", { role: "menu" }, items.filter(Boolean).map((it) =>
    it === "-" ? h("hr") : it instanceof Node ? it : h("button.menu-item", {
      type: "button", role: it.checked === undefined ? "menuitem" : "menuitemradio", class: it.kind || "",
      "aria-checked": it.checked === undefined ? null : String(it.checked),
      onclick: () => { close(); it.run(); },
    }, it.icon && icon(it.icon, 18), h("span", it.label), it.checked && icon("check", 18))));
  el.addEventListener("keydown", (e) => {
    const all = [...el.querySelectorAll(".menu-item")];
    const at = all.indexOf(document.activeElement);
    if (e.key === "ArrowDown") all[(at + 1) % all.length]?.focus();
    else if (e.key === "ArrowUp") all[(at - 1 + all.length) % all.length]?.focus();
    else if (e.key === "Escape" || e.key === "Tab") close();
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  document.body.append(el);
  const r = anchor.getBoundingClientRect();
  const w = el.offsetWidth;
  const left = align === "end" ? r.right - w : r.left;
  el.style.left = `${Math.max(8, Math.min(left, innerWidth - w - 8))}px`;
  const below = r.bottom + 8;
  el.style.top = `${below + el.offsetHeight > innerHeight - 8 ? Math.max(8, r.top - el.offsetHeight - 8) : below}px`;
  anchor.setAttribute("aria-expanded", "true");
  setTimeout(() => {
    addEventListener("pointerdown", outside, true);
    addEventListener("resize", closeQuiet);
    addEventListener("hashchange", closeQuiet);
  });
  el.querySelector(".menu-item")?.focus();
  return close;
}

export function slider(label, value, { min = 0, max = 1, step = 0.01, show, oninput } = {}) {
  const text = show || ((v) => `${Math.round(v * 100)}`);
  const out = h("output", text(value));
  const input = h("input", { type: "range", min: String(min), max: String(max), step: String(step), "aria-label": label });
  input.value = value;
  const paint = () => input.style.setProperty("--at", `${((input.value - min) / (max - min)) * 100}%`);
  paint();
  input.addEventListener("input", () => {
    out.textContent = text(Number(input.value));
    paint();
    oninput?.(Number(input.value));
  });
  return h("label.slider", h("span.slider-label", label), input, out);
}

// A row where exactly one option is on.
export function segmented(label, options, value, onpick) {
  const el = h("div.segmented", { role: "radiogroup", "aria-label": label });
  const buttons = options.map((o) => h("button", {
    type: "button", role: "radio", title: o.title || o.label, "aria-label": o.icon ? o.title || o.label : null,
    onclick: () => { set(o.value); onpick(o.value); },
  }, o.icon ? icon(o.icon, 18) : o.label));
  const set = (v) => buttons.forEach((b, i) => {
    const on = options[i].value === v;
    b.setAttribute("aria-checked", String(on));
    b.tabIndex = on ? 0 : -1;
  });
  el.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    e.stopPropagation();
    const next = buttons[(buttons.indexOf(document.activeElement) + step + buttons.length) % buttons.length];
    next.focus();
    next.click();
  });
  set(value);
  if (!options.some((o) => o.value === value)) buttons[0].tabIndex = 0;
  el.append(...buttons);
  el.set = set;
  return el;
}

export function toggle(label, on, onchange) {
  const input = h("input", { type: "checkbox", role: "switch" });
  input.checked = on;
  input.addEventListener("change", () => onchange(input.checked));
  return h("label.toggle", h("span", label), input, h("i.toggle-track"));
}

export function field(label, input, hint) {
  return h("label.field", h("span.field-label", label), input, hint && h("span.field-hint", hint));
}

export function avatar(friend, size = 24) {
  return h("span.avatar", { vars: { "--c": friend.color || "#F2A59D", "--s": `${size}px` }, "aria-hidden": "true" },
    friend.emoji || friend.name.slice(0, 1).toUpperCase());
}

// The working bar is a noodle: it fills with the progress and keeps wriggling while there is none to show.
export function noodle(progress = null) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 200 12");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "noodle");
  svg.setAttribute("aria-hidden", "true");
  let d = "M3 6";
  for (let x = 3; x < 196; x += 14) d += ` q3.5 ${((x - 3) / 14) % 2 ? 7 : -7} 7 0 t7 0`;
  for (const cls of ["noodle-bowl", "noodle-strand"]) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    p.setAttribute("class", cls);
    p.setAttribute("pathLength", "100");
    svg.append(p);
  }
  // SVG elements have no `hidden` of their own.
  Object.defineProperty(svg, "hidden", { get: () => svg.hasAttribute("hidden"), set: (v) => svg.toggleAttribute("hidden", v) });
  const strand = svg.lastElementChild;
  svg.set = (v) => {
    svg.classList.toggle("unsure", v === null);
    strand.style.strokeDashoffset = v === null ? "" : String(100 - Math.max(3, v * 100));
  };
  svg.set(progress);
  return svg;
}

async function copyText(text) {
  if (navigator.clipboard && isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      /* fall through to the old way */
    }
  }
  const host = document.querySelector("dialog[open]") || document.body;
  const box = h("textarea.offscreen", { readonly: true });
  box.value = text;
  host.append(box);
  const from = document.activeElement;
  box.select();
  const ok = document.execCommand("copy");
  box.remove();
  from?.focus?.({ preventScroll: true });
  return ok;
}

export async function copyWithToast(text, done = "Copied.") {
  if (await copyText(text)) toast(done);
  else toast("Copying is blocked here. Select the text and copy it.", { kind: "bad" });
}

export function download(url, name = "") {
  const a = h("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
}

export const debounce = (fn, ms) => {
  let t = 0;
  const run = (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
  run.cancel = () => clearTimeout(t);
  return run;
};

export const typing = (e) => e.target.closest?.("input:not([type=range]):not([type=checkbox]), textarea, select, [contenteditable=true]");
export const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
export const modKey = isMac ? "⌘" : "Ctrl+";
