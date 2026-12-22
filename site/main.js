const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const INK = "#3A2317", NOODLE = "#FFE08A";
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

const MEMES = [
  ["cat-loaf", "Fully loafed", "Maya", "22 December, WhatsApp", "He has been like this since lunch.", "An orange cat folded into a perfect loaf.", ["cat", "mood"], "#1F4644", "#2C5A57", "#FFF3E0", "#F5B877", "#8FC7C4"],
  ["duck-bread", "Duck with a plan", "Leo", "19 December, Instagram", "Do not ask where the bread came from.", "A duck hugging a baguette longer than itself.", ["duck", "bread"], "#FFD978", "#F7C95C", "#3A2317", "#A8480C", "#F7C95C"],
  ["burnt-toast", "Toast, medium well", "Sara", "16 December, WhatsApp", "Me after one meeting.", "Toast, black in the middle, still smoking.", ["toast", "monday"], "#33231A", "#4A3428", "#FFF4E4", "#F0A35E", "#C9DDE8"],
  ["potato-laptop", "Potato ships on Friday", "Tom", "13 December, Discord", "Works on my potato.", "A sweating potato behind a laptop, late.", ["work", "potato"], "#22355A", "#304874", "#FFF4E4", "#F0BE78", "#5B7FB8"],
  ["ghost-desk", "The cloud, located", "Ivy", "10 December, Telegram", "Found it. It was under the desk.", "A small ghost hiding under a desk.", ["server", "ghost"], "#3E3560", "#52477C", "#F6F2FF", "#FFE9A8", "#3E3560"],
  ["frog-umbrella", "It is Wednesday somewhere", "Maya", "7 December, Reddit", "Rain day energy.", "A frog, a red umbrella, no expression.", ["frog", "rain"], "#2C3D4C", "#3D5163", "#F1F7E6", "#A6DB82", "#7D93A8"],
  ["sad-sock", "Lost my other half", "Sara", "4 December, WhatsApp", "The dryer took him.", "One striped sock, one tear.", ["sock", "laundry"], "#F2D9E4", "#FBEBF2", "#3A2317", "#2C62A0", "#F2D9E4"],
  ["pigeon-coffee", "Pigeon before coffee", "Leo", "1 December, X", "Coo later. Coffee now.", "A frowning pigeon with a large takeaway cup.", ["pigeon", "coffee"], "#5A3F6B", "#70527F", "#FFF1E6", "#FFB98F", "#EFA27A"],
  ["cactus-hug", "Free hugs, terms apply", "Ivy", "28 November, Instagram", "He means well.", "A cactus with both arms up.", ["cactus", "hug"], "#F6E3A8", "#FFF2CB", "#3A2317", "#3B7A3A", "#F6E3A8"],
  ["server-nap", "Load balancer", "Tom", "25 November, Discord", "Uptime: 14 naps.", "A grey cat asleep on a warm server.", ["cat", "server"], "#182633", "#24384A", "#EAF4FB", "#A9E07F", "#24384A"],
].map(([id, title, friend, when, note, about, tags, bg, panel, ink, accent, back]) => ({ id, title, friend, when, note, about, tags, bg, panel, ink, accent, back, src: `assets/memes/${id}.webp`, cut: `assets/memes/${id}-cut.webp`, plate: `assets/memes/${id}-plate.webp`, small: `assets/memes/${id}-s.webp` }));
const wear = (el, m) => { for (const [k, v] of [["bg", m.bg], ["panel", m.panel], ["ink", m.ink], ["accent", m.accent]]) el.style.setProperty(`--p-${k}`, v); };

/* ---------- served by a real Meme Server: offer the app instead of the repo ---------- */
fetch("/api/v1/health").then(r => r.ok ? r.json() : null).then(h => { if (h?.app === "meme-server") $(".open-app").hidden = false; }).catch(() => {});

/* ---------- the noodles on the face ---------- */
const face = $(".face"), strands = $("#strands"), heap = $("#heap");
const svgPath = (d, w, c) => { const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("stroke", c); p.setAttribute("stroke-width", w); if (d) p.setAttribute("d", d); return p; };
const STR = [-52, 52, 0].map((x, i) => ({ x, ph: i * 2.1, a: strands.appendChild(svgPath("", 48, INK)), b: strands.appendChild(svgPath("", 24, NOODLE)) }));
let slurping = 0;
function drawStrands(t) {
  for (const s of STR) {
    let d = "";
    for (let i = 0; i <= 16; i++) {
      const k = i / 16, y = 452 + k * 470, amp = (10 + 22 * k) * (1 + slurping * .8);
      const x = 450 + s.x * (1 + k * .5) + Math.sin(k * 8 + s.ph + t * (.0016 + slurping * .02)) * amp * Math.min(1, k * 4);
      d += (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
    }
    s.a.setAttribute("d", d); s.b.setAttribute("d", d);
  }
}
(function pile() {
  // a heap of loops along the bowl's rim, tallest under the mouth
  let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const loops = [];
  for (let i = 0; i < 46; i++) { const x = 40 + i * 30 + rnd() * 20, h = 30 + 104 * Math.exp(-(((x - 1010) / 300) ** 2)) + rnd() * 26, w = 44 + rnd() * 46; loops.push([x, h, w]); }
  loops.sort((a, b) => b[1] - a[1]);
  for (const [x, h, w] of loops) { const d = `M${x - w} 206C${x - w} ${190 - h * 1.25} ${x + w} ${190 - h * 1.25} ${x + w} 206`; heap.append(svgPath(d, 38, INK), svgPath(d, 18, NOODLE)); }
})();

/* ---------- eyes follow you ---------- */
const eyes = $$(".eyeball").map(g => ({ g, glint: $(".glint", g), x: +g.dataset.x, y: +g.dataset.y, dx: 0, dy: 0 }));
let look = null;
addEventListener("pointermove", e => { look = [e.clientX, e.clientY]; }, { passive: true });
function moveEyes(t) {
  const box = face.getBoundingClientRect(), k = box.width / 900;
  for (const e of eyes) {
    let tx = Math.sin(t / 1900) * 9, ty = 4;
    if (look) { const ax = look[0] - (box.left + e.x * k), ay = look[1] - (box.top + e.y * k), len = Math.hypot(ax, ay) || 1, m = Math.min(1, len / 260); tx = ax / len * 24 * m; ty = ay / len * 26 * m; }
    e.dx += (tx - e.dx) * .16; e.dy += (ty - e.dy) * .16;
    e.glint.setAttribute("transform", `translate(${e.dx.toFixed(1)} ${e.dy.toFixed(1)})`);
  }
}
if (!still) (function blink() { setTimeout(() => { face.classList.add("blink"); setTimeout(() => face.classList.remove("blink"), 130); blink(); }, 2400 + Math.random() * 3800); })();

/* ---------- feeding ---------- */
const tray = $("#tray"), plate = $("#plate"), menu = ["duck-bread", "potato-laptop", "ghost-desk", "cat-loaf"].map(id => MEMES.find(m => m.id === id));
const mouthAt = () => { const b = $("#mouth ellipse").getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; };
let eating = false;
for (const m of menu) {
  const b = document.createElement("button"); b.type = "button"; b.className = "treat"; b.setAttribute("aria-label", `Feed it: ${m.title}`);
  const i = new Image(200, 200); i.src = m.small; i.alt = ""; b.append(i); tray.append(b); m.treat = b;
  let from = null, ghost = null;
  b.addEventListener("pointerdown", e => { if (e.button || eating) return; from = [e.clientX, e.clientY]; b.setPointerCapture(e.pointerId); });
  b.addEventListener("pointermove", e => {
    if (!from) return;
    if (!ghost && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 8) { ghost = fly(m); b.classList.add("gone"); }
    if (ghost) { place(ghost, e.clientX, e.clientY, 1.1, -4); const [x, y] = mouthAt(); face.classList.toggle("open", Math.hypot(e.clientX - x, e.clientY - y) < face.clientWidth * .3); }
  });
  const drop = e => {
    if (!from) return; from = null;
    if (!ghost) return;
    const g = ghost, [x, y] = mouthAt(); ghost = null; b.dataset.dragged = "1"; setTimeout(() => delete b.dataset.dragged, 60);
    if (e.type === "pointerup" && Math.hypot(e.clientX - x, e.clientY - y) < face.clientWidth * .34) eat(m, g, [e.clientX, e.clientY]);
    else { face.classList.remove("open"); g.remove(); b.classList.remove("gone"); }
  };
  b.addEventListener("pointerup", drop); b.addEventListener("pointercancel", drop);
  b.addEventListener("click", () => { if (!b.dataset.dragged) feed(m); });
}
function fly(m) { const g = document.createElement("div"); g.className = "flying"; const s = m.treat.clientWidth || 90; g.style.width = g.style.height = s + "px"; g.size = s; const i = new Image(); i.src = m.small; i.alt = ""; g.append(i); document.body.append(g); return g; }
const place = (g, x, y, s = 1, r = 0) => { g.style.transform = `translate(${x - g.size / 2}px,${y - g.size / 2}px) scale(${s}) rotate(${r}deg)`; };
function feed(m) { if (eating) return; const b = m.treat.getBoundingClientRect(), g = fly(m); m.treat.classList.add("gone"); eat(m, g, [b.left + b.width / 2, b.top + b.height / 2]); }
async function eat(m, g, [x0, y0]) {
  eating = true; plate.hidden = true; face.classList.add("open");
  const t0 = performance.now(), ms = still ? 1 : 620;
  await new Promise(done => (function step(now) {
    const k = clamp((now - t0) / ms, 0, 1), e = k * k * (3 - 2 * k), [x1, y1] = mouthAt(), x = x0 + (x1 - x0) * e, y = y0 + (y1 - y0) * e - Math.sin(k * Math.PI) * 130;
    place(g, x, y, 1.1 - .95 * e ** 3, 300 * e); look = [x, y]; k < 1 ? requestAnimationFrame(step) : done();
  })(t0));
  g.remove(); face.classList.remove("open"); face.classList.add("chew"); slurping = 1;
  setTimeout(() => {
    slurping = 0; face.classList.remove("chew"); wear(plate, m);
    $("img", plate).src = m.src; $("img", plate).alt = m.about; $("h2", plate).textContent = m.title; $(".who", plate).textContent = `${m.friend} sent this on ${m.when}.`;
    plate.hidden = false; $("#pages").classList.add("lit"); setTimeout(() => $("#pages").classList.remove("lit"), 3200); showPage(m); eating = false;
    setTimeout(() => m.treat.classList.remove("gone"), 900);
  }, still ? 0 : 1150);
}
let next = 0;
$("#feed").addEventListener("click", () => feed(menu[next++ % menu.length]));
$("#again").addEventListener("click", () => setTimeout(() => feed(menu[next++ % menu.length]), 900));
$(".close", plate).addEventListener("click", () => { plate.hidden = true; $("#feed").focus({ preventScroll: true }); });

/* ---------- one meme, one page ---------- */
const page = $("#page"), tiles = $("#tiles");
for (const m of MEMES) { const b = document.createElement("button"); b.type = "button"; b.className = "tile"; b.setAttribute("role", "tab"); b.setAttribute("aria-label", m.title); const i = new Image(200, 200); i.src = m.small; i.alt = ""; i.loading = "lazy"; b.append(i); b.onclick = () => showPage(m); tiles.append(b); m.tile = b; }
tiles.addEventListener("keydown", e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!d) return; const n = MEMES[(MEMES.findIndex(m => m.tile === document.activeElement) + d + MEMES.length) % MEMES.length]; showPage(n); n.tile.focus(); });
let shown;
function showPage(m) {
  if (m === shown) return; shown = m;
  for (const o of MEMES) { o.tile.setAttribute("aria-selected", o === m); o.tile.tabIndex = o === m ? 0 : -1; }
  wear(page, m); $(".page-bg", page).src = m.plate; $(".page-cut", page).src = m.cut; $(".page-cut", page).alt = m.about;
  $("h3", page).textContent = m.title; $(".who", page).textContent = `${m.friend} sent this on ${m.when}.`; $("blockquote", page).textContent = m.note; $(".about", page).textContent = m.about;
  $(".tags", page).replaceChildren(...m.tags.map(t => Object.assign(document.createElement("li"), { textContent: t })));
  page.classList.remove("swap"); void page.offsetWidth; page.classList.add("swap");
}
showPage(MEMES[0]);
page.addEventListener("pointermove", e => { const b = page.getBoundingClientRect(); page.style.setProperty("--mx", ((e.clientX - b.left) / b.width - .5) * 34 + "px"); page.style.setProperty("--my", ((e.clientY - b.top) / b.height - .5) * 26 + "px"); });
page.addEventListener("pointerleave", () => { page.style.setProperty("--mx", "0px"); page.style.setProperty("--my", "0px"); });

/* ---------- the small studio ---------- */
const toy = $("#toy"), ctx = toy.getContext("2d", { willReadFrequently: true }), N = 720, small = document.createElement("canvas"), sx = small.getContext("2d", { willReadFrequently: true });
const load = src => new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; });
const st = { meme: MEMES[2], bg: "own", fx: "none", mv: "none" };
const BG = { own: "Its own", rays: "Rays", dots: "Dots", noodles: "Noodles", ink: "Ink" }, FX = { none: "None", fry: "Deep fried", tone: "Halftone", pixel: "Pixels", glitch: "Glitch", thermal: "Thermal" }, MV = { none: "Still", shake: "Shake", pulse: "Pulse", wobble: "Wobble", swing: "Swing" };
let pic, cut, dirty = true, toyOn = false;
function knobs(id, map, key) { const box = document.createElement("div"); $(id).append(box); for (const [k, label] of Object.entries(map)) { const b = document.createElement("button"); b.type = "button"; b.className = "knob"; b.textContent = label; b.setAttribute("aria-pressed", st[key] === k); b.onclick = () => { st[key] = k; for (const o of box.children) o.setAttribute("aria-pressed", o === b); dirty = true; }; box.append(b); } }
{ const box = document.createElement("div"), fs = document.createElement("fieldset"); fs.innerHTML = "<legend>Meme</legend>"; fs.append(box); $("#t-top").closest("label").before(fs); fs.style.marginBottom = "14px";
  for (const m of [MEMES[2], MEMES[1], MEMES[4], MEMES[5], MEMES[7], MEMES[8]]) { const b = document.createElement("button"); b.type = "button"; b.className = "knob swatch"; b.style.backgroundImage = `url(${m.small})`; b.setAttribute("aria-label", m.title); b.setAttribute("aria-pressed", m === st.meme); b.onclick = () => { st.meme = m; for (const o of box.children) o.setAttribute("aria-pressed", o === b); pick(); }; box.append(b); } }
knobs("#k-bg", BG, "bg"); knobs("#k-fx", FX, "fx"); knobs("#k-mv", MV, "mv");
for (const i of ["#t-top", "#t-bottom"]) $(i).addEventListener("input", () => dirty = true);
async function pick() { const m = st.meme, [a, b] = await Promise.all([load(m.src), load(m.cut)]); if (m === st.meme) { pic = a; cut = b; dirty = true; } }
function ground(c, t) {
  const m = st.meme;
  if (st.bg === "ink") { c.fillStyle = "#1D130E"; c.fillRect(0, 0, N, N); return; }
  c.fillStyle = st.bg === "noodles" ? "#F2A59D" : m.back; c.fillRect(0, 0, N, N);
  if (st.bg === "rays") { c.fillStyle = "rgb(255 255 255/.26)"; const o = st.mv === "none" ? 0 : t / 4000; for (let i = 0; i < 12; i++) { const a = i / 12 * 6.2832 + o; c.beginPath(); c.moveTo(360, 380); c.lineTo(360 + 900 * Math.cos(a), 380 + 900 * Math.sin(a)); c.lineTo(360 + 900 * Math.cos(a + .26), 380 + 900 * Math.sin(a + .26)); c.fill(); } }
  if (st.bg === "dots") { c.fillStyle = "rgb(255 255 255/.34)"; for (let y = 0; y < 10; y++) for (let x = 0; x < 10; x++) { c.beginPath(); c.arc(x * 80 + (y % 2) * 40, y * 80, 15, 0, 7); c.fill(); } }
  if (st.bg === "noodles") { for (const [w, col] of [[30, INK], [15, NOODLE]]) { c.strokeStyle = col; c.lineWidth = w; for (let y = -10; y < 760; y += 74) { c.beginPath(); for (let x = -20; x <= 740; x += 20) c.lineTo(x, y + Math.sin(x / 46 + y) * 16); c.stroke(); } } }
}
function words(c, text, y, base) {
  text = text.trim().toUpperCase(); if (!text) return;
  let size = 92; c.textAlign = "center"; c.textBaseline = base; c.lineJoin = "round";
  do { size -= 2; c.font = `${size}px Anton,Impact,sans-serif`; } while (c.measureText(text).width > 660 && size > 30);
  c.lineWidth = size * .17; c.strokeStyle = "#000"; c.fillStyle = "#fff"; c.strokeText(text, 360, y); c.fillText(text, 360, y);
}
function effect(t) {
  if (st.fx === "none") return;
  if (st.fx === "pixel" || st.fx === "tone") {
    const g = st.fx === "pixel" ? 48 : 72; small.width = small.height = g; sx.drawImage(toy, 0, 0, g, g);
    if (st.fx === "pixel") { ctx.imageSmoothingEnabled = false; ctx.drawImage(small, 0, 0, N, N); ctx.imageSmoothingEnabled = true; return; }
    const d = sx.getImageData(0, 0, g, g).data, s = N / g; ctx.fillStyle = "#FFF4E4"; ctx.fillRect(0, 0, N, N);
    for (let i = 0; i < g * g; i++) { const r = d[i * 4], gg = d[i * 4 + 1], b = d[i * 4 + 2], l = (r * .3 + gg * .59 + b * .11) / 255; ctx.fillStyle = `rgb(${r * .8} ${gg * .74} ${b * .74})`; ctx.beginPath(); ctx.arc((i % g + .5) * s, ((i / g | 0) + .5) * s, s * .74 * Math.sqrt(1.04 - l), 0, 7); ctx.fill(); }
    return;
  }
  const im = ctx.getImageData(0, 0, N, N), d = im.data;
  if (st.fx === "fry") { let r = (t / 90 | 0) * 7919 + 1; for (let i = 0; i < d.length; i += 4) { r = r * 16807 % 2147483647; const n = (r / 2147483647 - .5) * 46, l = (d[i] + d[i + 1] + d[i + 2]) / 3; for (let k = 0; k < 3; k++) { let v = l + (d[i + k] - l) * 2.6; v = (v - 118) * 1.75 + 128 + n + [34, 6, -30][k]; d[i + k] = v; } } }
  if (st.fx === "thermal") { const stops = [[20, 8, 70], [120, 10, 140], [230, 50, 80], [255, 160, 30], [255, 250, 190]]; for (let i = 0; i < d.length; i += 4) { const l = (d[i] * .3 + d[i + 1] * .59 + d[i + 2] * .11) / 255 * 3.999, a = stops[l | 0], b = stops[(l | 0) + 1], f = l % 1; for (let k = 0; k < 3; k++) d[i + k] = a[k] + (b[k] - a[k]) * f; } }
  if (st.fx === "glitch") { const o = d.slice(), step = t / 140 | 0; for (let y = 0; y < N; y++) { const band = Math.sin((y / 34 | 0) * 12.9 + step * 4.1), sh = band > .72 ? 46 * band | 0 : 0; for (let x = 0; x < N; x++) { const i = (y * N + x) * 4; d[i] = o[(y * N + clamp(x + 11 + sh, 0, N - 1)) * 4]; d[i + 1] = o[(y * N + clamp(x + sh, 0, N - 1)) * 4 + 1]; d[i + 2] = o[(y * N + clamp(x - 11 + sh, 0, N - 1)) * 4 + 2]; } } }
  ctx.putImageData(im, 0, 0);
}
function drawToy(t) {
  if (!pic) return;
  const own = st.bg === "own", img = own ? pic : cut || pic, k = t / 1000;
  if (!own) ground(ctx, t); else { ctx.fillStyle = st.meme.back; ctx.fillRect(0, 0, N, N); }
  ctx.save(); ctx.translate(360, 360);
  if (st.mv === "shake") ctx.translate(Math.sin(k * 41) * 13, Math.cos(k * 37) * 11);
  if (st.mv === "pulse") { const s = 1 + .07 * Math.sin(k * 7); ctx.scale(s, s); }
  if (st.mv === "swing") { ctx.translate(0, 300); ctx.rotate(Math.sin(k * 4) * .13); ctx.translate(0, -300); }
  const s = own ? (st.mv === "none" ? 720 : 800) : 680;
  if (st.mv === "wobble") for (let y = 0; y < s; y += 8) ctx.drawImage(img, 0, y / s * 640, 640, 640 * 8 / s + .6, -s / 2 + Math.sin(y / 70 + k * 7) * 17, y - s / 2, s, 8.8);
  else ctx.drawImage(img, -s / 2, -s / 2, s, s);
  ctx.restore();
  words(ctx, $("#t-top").value, 26, "top"); words(ctx, $("#t-bottom").value, 700, "alphabetic");
  effect(t);
}
$("#keep").addEventListener("click", () => toy.toBlob(b => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "meme.png"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); }));
new IntersectionObserver(([e]) => { toyOn = e.isIntersecting; if (toyOn && !pic) pick(); }, { rootMargin: "200px" }).observe(toy);
document.fonts?.load("40px Anton").then(() => dirty = true);

/* ---------- sizes ---------- */
const PLACES = [["Instagram post", 1080, 1350, "4 by 5, the tallest the feed shows"], ["WhatsApp sticker", 512, 512, "see-through, under 100 KB"], ["Story", 1080, 1920, "clear of the buttons at top and bottom"], ["X post", 1600, 900, "wide, nothing cropped in the timeline"], ["Discord emoji", 128, 128, "tiny, under 256 KB"], ["Thumbnail", 1280, 720, "under 2 MB"], ["Pinterest", 1000, 1500, "2 by 3"], ["Telegram sticker", 512, 512, "see-through, under 512 KB"]];
const shape = $("#shape"), places = $("#places"); let at = 0, touched = false;
PLACES.forEach((p, i) => { const b = document.createElement("button"); b.type = "button"; b.className = "place"; b.setAttribute("role", "tab"); b.textContent = p[0]; b.onclick = () => { touched = true; toShape(i); }; places.append(b); });
function toShape(i) {
  at = i; const [name, w, h, note] = PLACES[i], box = $(".shape-box"), H = box.clientHeight - 80, Wd = box.clientWidth - 14, tiny = w === 128, k = Math.min(H / h, Wd / w, tiny ? 1.25 : w === 512 ? .78 : 9);
  const W = w * k, HH = h * k, sticker = /sticker|emoji/i.test(name);
  shape.style.width = W + "px"; shape.style.height = HH + "px"; shape.style.borderRadius = tiny ? "18px" : "26px";
  shape.classList.toggle("sticker", sticker); const im = $("img", shape); im.src = `assets/memes/potato-laptop${sticker ? "-cut" : ""}.webp`;
  shape.style.setProperty("--fit", (sticker ? Math.min(W, HH) * .94 : Math.min(W, HH) * (Math.abs(w / h - 1) > .5 ? 1 : 1.02)) + "px"); shape.style.setProperty("--cap", Math.min(W, HH) * .1 + "px"); $(".cap", shape).hidden = tiny;
  $("#shape-note").textContent = `${w} × ${h}, ${note}`; [...places.children].forEach((b, j) => b.setAttribute("aria-selected", j === i));
}
toShape(0);
let sizesOn = false; new IntersectionObserver(([e]) => sizesOn = e.isIntersecting, { threshold: .4 }).observe(shape);
if (!still) setInterval(() => { if (sizesOn && !touched && !document.hidden) toShape((at + 1) % PLACES.length); }, 2200);

/* ---------- the clip: words are typed, then it moves ---------- */
const clip = $("#clip"), PROMPT = "it blinks, and its ears twitch";
$("#prompt").textContent = still ? PROMPT : "";
let clipOn = false, clipRun = 0;
new IntersectionObserver(([e]) => { clipOn = e.isIntersecting; if (clipOn) playClip(); else { clip.pause(); clipRun++; } }, { threshold: .45 }).observe(clip.parentElement);
async function playClip() {
  if (still) return; const run = ++clipRun, wait = ms => new Promise(r => setTimeout(r, ms)); clip.preload = "auto";
  while (run === clipRun) { clip.parentElement.classList.remove("moving"); $("#prompt").textContent = ""; await wait(500);
    for (let i = 1; i <= PROMPT.length && run === clipRun; i++) { $("#prompt").textContent = PROMPT.slice(0, i); await wait(38); }
    await wait(350); if (run !== clipRun) return; clip.currentTime = 0; await clip.play().catch(() => {}); clip.parentElement.classList.add("moving"); await wait(7800); }
}

/* ---------- copy buttons ---------- */
for (const pre of $$("pre")) { const b = document.createElement("button"); b.type = "button"; b.className = "copy"; b.textContent = "Copy"; b.onclick = async () => { const text = pre.textContent; try { await navigator.clipboard.writeText(text); } catch { const a = document.createElement("textarea"); a.value = text; document.body.append(a); a.select(); document.execCommand("copy"); a.remove(); } b.textContent = "Copied"; setTimeout(() => b.textContent = "Copy", 1500); }; pre.after(b); }

/* ---------- one noodle, from the bowl to the last section ---------- */
const nc = $("#noodle"), n2 = nc.getContext("2d"); let pts = [], vw, vh, dpr, tail = 0, speed = 0, lastY = scrollY, lastDraw = "";
function layNoodle() {
  vw = innerWidth; vh = nc.clientHeight; dpr = Math.min(2, devicePixelRatio || 1); nc.width = vw * dpr; nc.height = vh * dpr;
  const a = $$(".n").map(e => { const b = e.getBoundingClientRect(); return [b.left, b.top + scrollY]; }); if (a.length < 2) return;
  const g = [a[0], ...a, a.at(-1)]; pts = [];
  for (let i = 1; i < g.length - 2; i++) { const [p0, p1, p2, p3] = [g[i - 1], g[i], g[i + 1], g[i + 2]], n = Math.ceil(Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / 16); for (let j = 0; j < n; j++) { const t = j / n, q = k => .5 * (2 * p1[k] + (p2[k] - p0[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t * t * t); pts.push([q(0), q(1)]); } }
  lastDraw = "";
}
function drawNoodle(t) {
  if (!pts.length) return; const y = scrollY; speed += (Math.min(60, Math.abs(y - lastY)) - speed) * .09; lastY = y;
  let goal = pts.length; const limit = y + vh * .82; for (let i = 0; i < pts.length; i++) if (pts[i][1] > limit) { goal = i; break; }
  tail = still ? goal : tail + (goal - tail) * .12; const end = Math.round(tail), key = `${y}|${end}|${speed > .2 ? t : 0}|${vw}`; if (key === lastDraw) return; lastDraw = key;
  n2.setTransform(dpr, 0, 0, dpr, 0, 0); n2.clearRect(0, 0, vw, vh); n2.lineCap = n2.lineJoin = "round"; const p = new Path2D(); let pen = false; const amp = still ? 0 : speed * .34;
  for (let i = 0; i < end; i++) { const [x, py] = pts[i], sy = py - y; if (sy < -160 || sy > vh + 160) { pen = false; continue; } const o = Math.sin(i * .33 - t * .012) * amp, X = x + o; pen ? p.lineTo(X, sy) : p.moveTo(X, sy); pen = true; }
  const w = vw < 900 ? 11 : 19; n2.strokeStyle = INK; n2.lineWidth = w * 2.1; n2.stroke(p); n2.strokeStyle = NOODLE; n2.lineWidth = w; n2.stroke(p);
}
new ResizeObserver(layNoodle).observe(document.body); addEventListener("resize", () => { layNoodle(); toShape(at); });

/* ---------- nav hides on the way down, one clock drives everything ---------- */
const nav = $(".nav"); let navY = 0;
addEventListener("scroll", () => { const y = scrollY; if (Math.abs(y - navY) > 12) { nav.classList.toggle("away", y > navY && y > 400); navY = y; } }, { passive: true });
nav.addEventListener("focusin", () => nav.classList.remove("away"));
let heroOn = true; new IntersectionObserver(([e]) => heroOn = e.isIntersecting).observe($(".hero"));
let lastToy = 0;
function tick(t) {
  if (heroOn) { drawStrands(still ? 0 : t); if (!still) moveEyes(t); }
  drawNoodle(t);
  if (toyOn && (dirty || (!still && (st.mv !== "none" || st.fx === "glitch" || st.fx === "fry") && t - lastToy > 40))) { drawToy(t); dirty = false; lastToy = t; }
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);
