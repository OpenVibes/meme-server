# Meme Server API contract (v1, frozen)

Every part (server, web app, Android app, models service, MCP) follows this file. Changes may only **add optional
fields**. Times are ISO-8601 UTC strings with `Z`. Ids are strings with a prefix (`mem_`, `ver_`, `ast_`, `frd_`, `job_`).

- Base `http://<server>:8740`. Health `GET /api/v1/health` → `{"app":"meme-server","version":"0.1.0","ok":true}` (no auth).
- Landing `/`, web app `/app/`, API docs `/api/docs`, MCP `/mcp`, shared pages `/p/<token>`, signed files `/m/…`.
- Env prefix `MEMESERVER_`: `DATA=/data` (SQLite, secret.key), `STORE=/store` (pictures, in readable folders), `PORT=8740`,
  `HOST=0.0.0.0`, `REGISTRATION=closed|open`, `PUBLIC_URL` (optional, used in links), `TZ` (default UTC),
  `MODELS_URL=http://127.0.0.1:8745`, `OLLAMA_URL=http://127.0.0.1:11434`, `VISION_MODEL=qwen3.5:9b`, `MAX_UPLOAD_MB=100`.
- Errors: JSON `{"detail":"plain message"}` with 400/401/403/404/409/413/415/422/429/503. Every message is one short plain
  sentence a person can act on.

## 1. Auth

- Email + password (scrypt), **minimum 10 characters** (the one number every client shows).
- `GET /api/v1/auth/state` → `{"has_owner":bool,"registration_open":bool,"signed_in":bool}`.
- `POST /api/v1/auth/register` `{email,password,name?}`: the first account is `owner`; then 403 unless
  `REGISTRATION=open` (role `member`). → `{"token":"mms_…","user":User}` and cookie `mms`.
- `POST /api/v1/auth/login` `{email,password}` → same. `POST /auth/logout`, `POST /auth/logout-all`. Login: 10 tries per
  5 minutes per IP+email, then 429.
- `GET /api/v1/me` → `{id,email,name,role,created_at}`; `PATCH /api/v1/me` `{name?,password?,current_password?}`.
- Sessions `mms_` (30 days, sliding), keys `mmk_`, stored only as hashes. Sent as `Authorization: Bearer …` or the
  cookie. **Cookie-authenticated writes need the header `X-Meme: 1`** (else 403).
- Keys: `GET /api/v1/keys` → `[{id,name,scope,created_at,last_used_at,prefix}]`; `POST /api/v1/keys`
  `{name,scope:"full"|"read"}` → `{key:{…},token}` (shown once); `DELETE /api/v1/keys/{id}`.
- Everything is per user. Clients send `X-Meme-Client: web|android|mcp|api` for the activity log.

## 2. Things

**Meme** (one page per meme)
```json
{"id":"mem_…","slug":"noodle-blob","title":"Noodle blob","note":"Sent at 2 am. No context.",
 "friend":{"id":"frd_…","name":"Maya","color":"#F2A59D","emoji":"🍜"}|null,
 "source":"whatsapp|instagram|telegram|x|reddit|discord|snapchat|other"|null,
 "came_on":"2026-12-22","added_at":"…Z","updated_at":"…Z",
 "kind":"image|animated|video","width":266,"height":288,"seconds":null,"bytes":70664,
 "tags":["ramen","cute"],"favourite":false,
 "words":"text found in the picture","about":"A round pink blob slurps ramen with chopsticks.","mood":"cozy",
 "theme":{"bg":"#3A1F1B","panel":"#4B2A25","ink":"#FFF1EC","accent":"#F2A59D","soft":"#C98A80","scheme":"dark"},
 "urls":{"original":"/m/…","card":"/m/…","large":"/m/…","poster":"/m/…"},
 "cutout":Asset|null, "plate":Asset|null,
 "versions_count":3,"latest_versions":[Version],
 "reading":"waiting|running|done|off|failed",
 "link":{"url":"http://…/p/…","token":"…"}|null}
```
- `card` = WebP, long side ≤ 640 (animated memes keep moving, ≤ 48 frames); `large` ≤ 1600; `poster` = a still.
- `theme` comes from the picture's own colours and always has readable contrast (ink on bg ≥ 7:1, accent on bg ≥ 3:1).
- `plate` (added 22 Dec) = the picture with its subject painted away, made by the same job as `cutout`. A pop-out always draws
  the cutout over the **plate**, never over the original (that shows the subject twice); without a plate, over `theme.panel`.
- The list form leaves out nothing except `latest_versions` (max 4, newest first, present in both).

**Version** (a file made from the meme)
```json
{"id":"ver_…","meme_id":"mem_…","name":"Story, shaking","kind":"image|animated|video|sticker","platform":"ig-story"|null,
 "format":"png|jpg|webp|gif|mp4|webm","width":1080,"height":1920,"seconds":2.0,"bytes":812345,
 "over_limit":false,"recipe":Recipe|null,"made_by":"you|<key name>","via":"web|android|mcp|api","created_at":"…Z",
 "urls":{"file":"/m/…","card":"/m/…","poster":"/m/…"},"file_name":"noodle-blob-story.mp4"}
```
**Asset** (raw material the Studio uses): `{"id":"ast_…","meme_id","kind":"original|cutout|plate|upscaled|erased|clip|background|upload|depth",
"label":"Cutout","width","height","seconds":null,"transparent":true,"url":"/m/…","card_url":"/m/…","made_with":"BiRefNet"|null,"created_at"}`.

**Friend**: `{"id","name","color","emoji","memes_count","last_meme_at"}`.

**Job**: `{"id","kind":"read|render|serve|cutout|upscale|erase|clip|background|captions|words","meme_id","state":"queued|running|waiting|done|failed|cancelled",
"progress":0.0–1.0,"note":"Moving the noodles, step 2 of 3","error":null,"result":{"version_ids":[],"asset_ids":[],"captions":[],"boxes":[]},"created_at","finished_at"}`.
`waiting` = the models service or the GPU is busy or away; it is tried again by itself.

## 3. Memes

- `GET /api/v1/memes?q=&friend=&tag=&kind=&favourite=&sort=new|old|came|random&limit=40&cursor=` →
  `{"memes":[Meme],"cursor":…|null,"total":n}`. `q` searches title, note, words, about, tags and friend.
- `POST /api/v1/memes` multipart `file` (png, jpg, webp, gif, avif, heic, mp4, mov, webm) + optional `title,note,friend_id,
  friend_name` (found or made), `source,came_on,tags` (comma list) → 201 Meme. The same bytes again → 409
  `{"detail":"You already have this one.","meme_id":"…"}`. Adding queues a `read` job (AI title if none given, about,
  words, mood, tags) and a `cutout` job.
- `POST /api/v1/memes/from-url` `{url, …same fields}` → 201 Meme. Direct pictures/videos or a page's `og:image`/`og:video`.
  Private, loopback, link-local and CGNAT addresses are refused on every redirect hop.
- `GET /api/v1/memes/{id|slug}`; `PATCH` `{title?,note?,friend_id?,friend_name?,source?,came_on?,tags?,favourite?,words?,about?,mood?}`;
  `DELETE` → trash for 30 days; `POST /memes/{id}/restore`; `GET /api/v1/trash`; `DELETE /api/v1/trash/{id}` (for good).
- `GET /memes/{id}/versions` → `[Version]`; `GET /memes/{id}/assets` → `[Asset]`; `POST /memes/{id}/assets` multipart `file` → Asset
  (a picture to use in the Studio); `DELETE /api/v1/versions/{id}` (trash, restorable: `POST /versions/{id}/restore`);
  `PATCH /versions/{id}` `{name}`; `DELETE /api/v1/assets/{id}` (409 for the original).
- `POST /memes/{id}/read` → Job (asks the vision model again; overwrites only about/words/mood, and the title only if it
  was never edited by a person).
- `POST /memes/{id}/link` → `{"url","token"}`; `DELETE /memes/{id}/link`. `/p/<token>` is the meme's page, server-made HTML
  that works without JavaScript or an account, in the meme's own theme.
- `GET /memes/{id}/page.html` → the same page as **one self-contained file** (pictures inside), to send to a friend who
  can't reach the server.
- `GET /api/v1/versions/{id}/file` and `/memes/{id}/file` → the bytes with a friendly download name.
- `GET /api/v1/friends`, `POST` `{name,emoji?,color?}`, `PATCH /friends/{id}`, `DELETE /friends/{id}` (memes stay, without a friend).
- `GET /api/v1/tags` → `[{"tag","count"}]`. `GET /api/v1/home` → `{"memes_count","versions_count","friends":[Friend],"today":Meme|null
  (one older meme a day),"running":[Job],"store_bytes"}`.
- `/m/…` links are signed, last 12 hours, support Range, and stop working after "sign out everywhere".

## 4. Catalogue (`GET /api/v1/catalogue`)

`{"platforms":[Platform],"effects":[Effect],"motions":[Motion],"fonts":[Font],"text_styles":[…],"patterns":[…],"stickers":[…],
"models":[ModelState]}`. Clients draw their pickers from this and hard-code none of it.

- **Platform** `{"id","name","group":"WhatsApp|Instagram|X|…","width","height","formats":["jpg","png"],"animated":"mp4|gif|webp|webm|null",
  "max_bytes","max_seconds","min_seconds","transparent":bool,"safe":{"top":0.13,"bottom":0.18,"left":0,"right":0},"hint":"…"}`.
  Ids: `original, wa-chat, wa-sticker, wa-status, ig-post, ig-square, ig-story, x-post, fb-post, reddit, discord,
  discord-emoji, slack-emoji, tg-sticker, tg-video-sticker, snap, tiktok, yt-thumb, linkedin, pinterest`.
  `width`/`height` null = the picture's own shape (long side ≤ 1600).
- **Effect** `{"id","name","group":"Loud|Retro|Print|Warp|Colour|Focus","amount":0.6}`: `deepfry, morejpeg, saturate, glitch, vhs,
  crt, grain, sepia, noir, invert, thermal, halftone, posterize, duotone, comic, pixel, bulge, pinch, swirl, wave, mirror,
  vignette, blur, sharpen, glow, scanlines`. `duotone` also takes `color`, `color2`.
- **Motion** `{"id","name","needs_model":false,"targets":["picture","text","all"],"seconds":1.6}`: `shake, bounce, pulse, zoompunch, spin,
  swing, wobble, float, slide, pop, boil, glitch, vhs, rainbow, steam, confetti, sparkle, speedlines, snow, typewriter,
  wordpop, depth` (`depth` = 3D sway from a depth map; `needs_model:true`).
- **Font** `{"id","name","scripts":["latin","devanagari"],"file":"/fonts/….woff2|ttf"}`: `anton` (the classic look), `bangers, comic,
  fredoka, marker, baloo` (Hindi too), `pixel, inter`. Any font falls back to Baloo for Devanagari and to Noto Color
  Emoji for emoji. All OFL/Apache.
- **ModelState** `{"id":"cutout|depth|upscale|erase|words|clip|background","name":"BiRefNet","license":"MIT","ready":bool,"loaded":bool,"note"}`.

## 5. Recipe (what the Studio edits, and the only way anything is drawn)

The **server draws every picture**. Clients send the recipe, show what comes back and put handles on top; they never
re-implement effects or text drawing. That keeps the phone, the web and agents identical.

```json
{"v":1,
 "size":{"platform":"ig-post"},
 "background":{"kind":"none|color|gradient|blur|pattern|picture|transparent","color":"#F2A59D","color2":"#FFE08A","angle":90,
               "pattern":"dots|checks|rays|stripes|noodles|paper|halftone|hearts","asset":"ast_…","amount":0.6},
 "layers":[
  {"id":"pic","type":"picture","asset":"original|cutout|ast_…","x":0.5,"y":0.5,"w":1.0,"rotate":0,"flip":false,"opacity":1,
   "crop":{"x":0,"y":0,"w":1,"h":1},"radius":0,"outline":{"color":"#FFFFFF","width":0.012},"shadow":false,
   "effects":[{"id":"comic","amount":0.5}]},
  {"id":"t1","type":"text","text":"WHEN THE RAMEN\nIS SELF-HOSTED","style":"classic|bar|bubble|label|plain|neon","font":"anton","x":0.5,"y":0.09,"w":0.92,
   "size":0.09,"color":"#FFFFFF","stroke":"#000000","stroke_width":0.08,"box":"#FFFFFF","align":"center|left|right",
   "upper":true,"rotate":0,"tail":"left|right|none","opacity":1},
  {"id":"s1","type":"sticker","sticker":"😂|<catalogue sticker id>","x":0.8,"y":0.8,"w":0.18,"rotate":-12,"opacity":1}],
 "effects":[{"id":"deepfry","amount":0.6}],
 "motion":{"id":"shake","amount":0.5,"target":"picture|text|all","seconds":1.6,"fps":15,"loop":"loop|pingpong"}}
```
- `x`,`y` = the layer's centre and `w` = its width, as fractions of the canvas; heights follow. Text `size` is a fraction
  of the canvas **height**, shrunk until the text fits its `w` (words wrap; `\n` forces a line).
- Layers draw in list order. Layer `effects` touch that layer only; the top-level ones the finished picture.
- `size`: `{"platform":id}` or `{"width","height"}` (64–2160). `{"platform":"original"}` = the picture's shape; add
  `"bars":{"top":0.2,"bottom":0,"color":"#FFFFFF"}` to grow it with caption bars (fractions of the picture's height).
- Missing fields take the defaults above; unknown effects/motions/fonts → 422 naming the field. Limits: 40 layers, 500
  characters per text, 8 s, 24 fps, `seconds × fps ≤ 144` frames.
- A `clip`/animated/video asset in a picture layer plays; without `motion`, the result is as long as the longest clip.
- **Other sizes:** drawing a recipe at another platform keeps the composition whole: it is scaled to fit inside the
  platform's safe area and the background (or, for `none`, a blurred copy) fills the rest.
  A recipe made for a small platform (a 128 px emoji) going to one without a size of its own is drawn with 1080 px on the long side;
  a typed `width`/`height` is kept.
- `recipe.motion` null and no moving layer = a still.

- `GET /memes/{id}/recipe` → a good starting recipe for this meme (its last saved one, else the plain picture).
- `POST /memes/{id}/preview` `{"recipe":…,"platform":null|id,"max":720,"at":0.0–1.0,"animated":false}` → `image/webp` bytes. Header
  `X-Layers`: JSON `[{"id","x","y","w","h","rotate"}]` (fractions of the canvas, after layout) for handles, and `X-Canvas: 1080x1350`.
  `animated:true` → a small looping WebP (`max` ≤ 480). A still preview at `max` 720 answers in under ~150 ms.
- `POST /memes/{id}/versions` `{"recipe":…,"name"?:"…","format"?:"auto|png|jpg|webp|gif|mp4","platform"?:id}` → 202 Job (`render`). `auto` =
  the platform's own format (moving: its `animated`; otherwise GIF).
- `POST /memes/{id}/serve` `{"recipe"?:…,"version_id"?:…,"platforms":[ids]}` → 202 Job (`serve`): one Version per platform, each inside that
  platform's byte and length limits (quality first, then size, then frame rate; still too big → `over_limit:true`).
- `GET /memes/{id}/serve.zip?versions=ver_a,ver_b` → a zip.

## 6. Models at home

- `POST /memes/{id}/cutout` → Job, asset `cutout`. `POST /memes/{id}/upscale` `{"asset"?:…,"scale":2|4,"style":"art|photo"}` → asset `upscaled`.
- `POST /memes/{id}/words` → Job, `result.boxes` = `[{"x","y","w","h","text"}]` (top-left fractions).
- `POST /memes/{id}/erase` `{"asset"?:…,"boxes":[{"x","y","w","h"}]}` → asset `erased` (what was behind is painted back in).
- `POST /memes/{id}/clip` `{"asset"?:…,"prompt":"slurps the noodles and blinks","seconds":2|3|4,"motion":0.0–1.0,"seed"?:n}` → asset `clip`
  (an mp4 the Studio plays under crisp text; loops there and back unless `"loop":false`).
- `POST /memes/{id}/background` `{"prompt":"a steamy ramen shop at night"}` → asset `background`.
- `POST /memes/{id}/captions` `{"hint"?:"…","language":"en|hi|hinglish","count":6}` → Job, `result.captions` = `[{"top","bottom"}]`.
- `GET /api/v1/jobs?state=&meme=` , `GET /api/v1/jobs/{id}?wait=25` (long-poll ≤ 25 s until it is finished or changed),
  `POST /api/v1/jobs/{id}/cancel`. `GET /api/v1/events` (SSE): `event: job` (Job), `event: meme` (`{"id","change":"added|updated|removed"}`),
  comment ping every 20 s.
- `GET /api/v1/models` → `[ModelState]` plus `{"gpu":bool,"free_mb":n}` as `{"models":[…],"gpu":…}`.

## 7. Activity

`GET /api/v1/activity?limit=50&meme=` → `[{"id","at","who","via","action","summary","meme_id","undoable"}]`; `POST /api/v1/activity/{id}/undo` (edits,
deletes, friends; 409 with a reason when the thing changed since).

## 8. MCP (`/mcp`, streamable HTTP, `Authorization: Bearer mmk_…`)

`overview, list_memes, get_meme, add_meme_from_url, start_upload, finish_upload, update_meme, delete_meme, list_catalogue,
make_version (top?, bottom?, platform?, effects?, motion?, background?, cutout?, format?, recipe?), serve_meme (platforms), animate_meme
(prompt, seconds, top?, bottom?), suggest_captions, get_link, wait_job, recent_activity, undo`. `start_upload` returns a ready
curl command (single-use upload link, 15 min); `finish_upload` returns the Meme. Refusals start with `NOT DONE:`, failures with
`FAILED:`. Read keys get only the reading tools.

## 9. Models service (internal, `127.0.0.1:8745`, `models/`)

Plain HTTP, header `X-Models-Token` = the text of `<DATA>/models.token` (the server makes the file, mode 600; the service
mounts the same volume read-only). Bodies are the file's raw bytes; options are query parameters.

- `GET /health` → `{"ok":true,"gpu":true,"free_mb":7900,"models":[{"id","name","license","ready","loaded","note"}]}`.
- `POST /cutout` → PNG with alpha. `POST /plate` → PNG, the picture without its subject (send the original). `POST /depth` → 8-bit grey PNG, same size (near = white). `POST /upscale?scale=2|4&style=art|photo` → PNG.
- `POST /words` → `{"boxes":[{"x","y","w","h","text","score"}]}`. `POST /erase?boxes=<json>` → PNG.
- `POST /rest` → gives the GPU's memory back once the running job is done; the server asks for it before it uses Ollama.
- `POST /clip?prompt=&frames=&motion=&seed=&loop=` and `POST /background?prompt=&width=&height=` → `application/x-ndjson` lines
  `{"progress":0.4,"note":"…"}`, last line `{"done":true,"file":"<name>"}` or `{"error":"…"}`; then `GET /files/<name>` (mp4 / png; deleted after
  10 minutes).
- 503 `{"detail","retry_after"}` when the GPU has too little free memory: the server parks the job as `waiting` and retries.
