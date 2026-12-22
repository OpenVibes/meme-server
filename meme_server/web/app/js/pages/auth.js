import { post } from "../api.js";
import { slurp } from "../slurp.js";
import { busy, button, field, fill, h } from "../ui.js";

const MIN = 10;

export function authPage(state, done) {
  const first = !state.has_owner;
  let making = first;
  const box = h("form.auth-form", { novalidate: true });
  const error = h("p.form-error", { role: "alert" });

  const draw = () => {
    const email = h("input", { type: "email", autocomplete: "username", required: true, name: "email" });
    const name = h("input", { type: "text", autocomplete: "given-name", name: "name" });
    const password = h("input", { type: "password", autocomplete: making ? "new-password" : "current-password", required: true, name: "password" });
    const send = button(making ? "Make the account" : "Sign in", { kind: "primary big", type: "submit" });
    error.textContent = "";
    fill(box,
      h("h1", first ? "Make the first account" : making ? "Make an account" : "Sign in"),
      first && h("p.auth-lead", "It owns this server. Nobody can add another one unless you allow it."),
      making && field("Your name", name),
      field("Email", email),
      field("Password", password, making && "At least 10 characters"),
      error, send,
      !first && state.registration_open && h("button.text-btn", {
        type: "button", onclick: () => { making = !making; draw(); box.querySelector("input").focus(); },
      }, making ? "I have an account" : "Make an account"));
    box.onsubmit = (e) => {
      e.preventDefault();
      error.textContent = "";
      if (!email.value.includes("@")) return void (error.textContent = "Type your email.");
      if (making && password.value.length < MIN) return void (error.textContent = "The password needs at least 10 characters.");
      busy(send, async () => {
        try {
          const who = { email: email.value.trim(), password: password.value };
          if (making && name.value.trim()) who.name = name.value.trim();
          await post(making ? "/auth/register" : "/auth/login", who);
          await done();
        } catch (e2) {
          error.textContent = e2.message;
        }
      });
      return undefined;
    };
  };
  draw();
  return h("main.auth", h("div.auth-art", slurp("full", 330)),
    h("div.auth-side", h("p.auth-brand", "Meme Server"), box));
}
