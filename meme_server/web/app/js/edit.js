// Text that turns into a field where it stands, and back.

import { busy, h } from "./ui.js";

export function editable(tag, { label, placeholder, multiline = false, max = 2000, get, save, prefix = "", suffix = "" }) {
  const text = h("span");
  const show = h("button.editable", { type: "button", onclick: () => start() }, text);
  const host = h(tag, { class: "edit-host" }, show);
  let editing = false;

  const paint = () => {
    if (editing) return;
    const v = get();
    text.textContent = v ? prefix + v + suffix : placeholder;
    show.classList.toggle("blank", !v);
    show.setAttribute("aria-label", `${label}: ${v || "empty"}. Edit`);
    show.title = `Edit ${label.toLowerCase()}`;
  };

  const start = () => {
    editing = true;
    const box = h("textarea.edit-box", { rows: 1, maxlength: String(max), "aria-label": label, value: get() || "", placeholder });
    let over = false;
    const grow = () => {
      box.style.height = "0";
      box.style.height = `${box.scrollHeight}px`;
    };
    const end = (keep) => {
      if (over) return;
      over = true;
      const v = box.value.trim();
      const changed = keep && v !== (get() || "");
      const back = () => {
        editing = false;
        host.replaceChildren(show);
        paint();
      };
      if (!changed) return back();
      text.textContent = v ? prefix + v + suffix : placeholder;
      show.classList.toggle("blank", !v);
      host.replaceChildren(show);
      busy(show, () => save(v)).finally(back);
    };
    box.addEventListener("input", grow);
    box.addEventListener("blur", () => end(true));
    box.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        end(false);
        show.focus({ preventScroll: true });
      } else if (e.key === "Enter" && (!multiline || e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        end(true);
        show.focus({ preventScroll: true });
      }
    });
    host.replaceChildren(box);
    grow();
    box.focus({ preventScroll: true });
    box.setSelectionRange(box.value.length, box.value.length);
  };

  paint();
  host.paint = paint;
  return host;
}
