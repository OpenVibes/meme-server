import { runJob } from "../store.js";
import { busy, button, fill, h, segmented, slider, toast } from "../ui.js";
import { newText } from "./panel-text.js";
import { modelLine, onEnter, section, tiles } from "./parts.js";

const TARGETS = { picture: "The picture", text: "The words", all: "Everything" };

export function movePanel(S) {
  const el = h("div.panel-body");
  let wish = { prompt: "", seconds: 3, motion: 0.5 };
  let grid = null;
  const now = () => S.book.recipe.motion;
  const info = (id) => S.catalogue.motions.find((m) => m.id === id);
  const set = (values, step) => S.edit((r) => { r.motion = { ...r.motion, ...values }; }, step && `move-${step}`);

  const sample = (m) => {
    if (!m.id) return { recipe: S.plainRecipe(), max: 160 };
    const base = S.plainRecipe();
    const target = m.targets?.includes("picture") ? "picture" : m.targets?.[0] || "all";
    // A motion that only moves words needs words to show itself.
    if (target === "text") base.layers = [...base.layers, { ...newText(S, "WORDS THAT MOVE", "middle"), id: "w", y: 0.5, size: 0.2 }];
    return { recipe: { ...base, motion: { id: m.id, amount: m.amount ?? 0.5, target, seconds: Math.min(1.6, m.seconds || 1.6), fps: 10 } }, max: 144, animated: true };
  };
  const pick = (m) => {
    S.edit((r) => {
      if (!m.id) r.motion = null;
      else {
        const hasText = r.layers.some((l) => l.type === "text");
        const target = m.targets.includes(r.motion?.target) ? r.motion.target : m.targets.includes("all") && !hasText ? "all" : m.targets[0];
        r.motion = { id: m.id, amount: r.motion?.amount ?? m.amount ?? 0.5, target, seconds: m.seconds || 1.6, fps: 15, loop: "loop" };
      }
    });
    if (m.id && info(m.id)?.targets.every((t) => t === "text") && !S.book.recipe.layers.some((l) => l.type === "text")) toast("This one moves words. Add some text.");
    S.play(true);
    build();
  };

  const wishPart = () => {
    const text = h("input", { type: "text", maxlength: "300", placeholder: "slurps the noodles and blinks", "aria-label": "What should move", value: wish.prompt, onkeydown: onEnter(() => go.click()), oninput: () => (wish.prompt = text.value) });
    const go = button("Animate", { icon: "move", kind: "primary", disabled: !S.model("clip")?.ready, onclick: () => {
      if (!wish.prompt.trim()) return void text.focus();
      return busy(go, async () => {
        const l = S.mainPicture();
        toast("Working on it. You can keep editing.");
        const job = await runJob(`/memes/${S.meme.id}/clip`, {
          ...(l && !S.asset(l.asset)?.seconds ? { asset: l.asset } : {}), prompt: wish.prompt.trim(), seconds: wish.seconds, motion: wish.motion,
        }, { signal: S.signal });
        await S.loadAssets();
        const made = job.result?.asset_ids?.at(-1);
        if (!made) return;
        S.edit((r) => {
          const p = r.layers.find((x) => x.id === l?.id);
          if (p) Object.assign(p, { asset: made }, { crop: undefined });
          else r.layers.unshift({ id: S.newId("p"), type: "picture", asset: made, x: 0.5, y: 0.5, w: 1 });
        }, null, "job");
        S.play(true);
      });
    } });
    return section("Animate with words", text,
      h("div.row", segmented("Seconds", [2, 3, 4].map((v) => ({ value: v, label: `${v} s` })), wish.seconds, (v) => (wish.seconds = v)), go),
      slider("How much moves", wish.motion, { oninput: (v) => (wish.motion = v) }),
      modelLine(S, "clip"));
  };

  const build = () => {
    const m = now();
    const known = m && info(m.id);
    grid = tiles(S, [{ id: "", name: "Still" }, ...S.catalogue.motions.filter((x) => !x.needs_model || S.model(x.id)?.ready)], {
      pressed: (x) => (now()?.id || "") === x.id, onpick: pick, body: sample,
    });
    fill(el,
      m && section(null,
        slider("How much", m.amount ?? 0.5, { oninput: (v) => set({ amount: v }, "amount") }),
        slider("Length", m.seconds ?? 1.6, { min: 0.4, max: 8, step: 0.1, show: (v) => `${v.toFixed(1)} s`, oninput: (v) => set({ seconds: v, fps: Math.max(4, Math.min(m.fps || 15, Math.floor(144 / v))) }, "seconds") }),
        known?.targets.length > 1 && segmented("What moves", known.targets.map((t) => ({ value: t, label: TARGETS[t] || t })), m.target, (v) => set({ target: v })),
        segmented("At the end", [{ value: "loop", label: "Start again" }, { value: "pingpong", label: "There and back" }], m.loop || "loop", (v) => set({ loop: v }))),
      wishPart(),
      section(null, grid));
  };
  build();
  return { el, rebuild: build };
}
