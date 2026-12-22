<p align="center">
  <img src="brand/icon.svg" width="96" height="96" alt="Meme Server icon: a round pink face slurping yellow noodles">
</p>

<h1 align="center">Meme Server</h1>

<p align="center">
  <b>Every meme, served hot.</b><br>
  A self-hosted home for the memes your friends send you. Each one gets a page of its own, a studio to caption and animate it, and a copy in the right size for every app.<br>
  Runs in Docker on your own server. No cloud, no account anywhere else, no telemetry.
</p>

<p align="center">
  <a href="https://openvibes.github.io/meme-server/"><b>Website</b></a> ·
  <a href="https://github.com/OpenVibes/meme-server/releases/latest/download/MemeServer-android.apk">Android APK</a> ·
  <a href="https://github.com/OpenVibes/meme-server/releases/latest/download/MemeServer_demo.mp4">Film (14 s)</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#the-models">The models</a> ·
  <a href="#agents">Agents</a> ·
  <a href="#privacy">Privacy</a>
</p>

<p align="center">
  <img src="docs/screenshots/page.webp" width="100%" alt="A meme's own page in the web app: the picture large on a page coloured from it, with its title, who sent it and the versions made from it">
</p>

A friend sends you a meme. You laugh, you save it, and it sinks into a camera roll with nine hundred others. Meme Server gives it a page: who sent it, when, what it says, and everything you've made from it since. Open the Studio to put words on it, cut the subject out, drop it on another background, make it shake or let a local model make it move. Then pick the apps it's going to, and it comes out at each one's size and under each one's limit.

## Features

**One page per meme**

- **A page that looks like its meme.** The page takes its colours from the picture, and always keeps the text readable on them.
- **Filled in for you.** A local vision model reads the words in the picture, writes a line about it, suggests a title and tags it, so you can find it later by what it says.
- **Friends.** Every meme remembers who sent it, from which app and on which day.
- **Send the page.** Make a link for people on your network, or download the page as one HTML file that opens anywhere.

**The Studio**

- **Text.** Six styles from the classic white-on-black-outline to speech bubbles and neon, eight fonts, with Hindi and emoji.
- **Backgrounds.** A colour, a gradient, a pattern, a blurred copy, your own picture, a generated one, or none at all.
- **26 effects.** Deep fry, more JPEG, glitch, VHS, halftone, duotone, comic, thermal, bulge, swirl and the rest, on one layer or the whole picture.
- **22 ways to move.** Shake, zoom punch, boil, wobble, typewriter, confetti, 3D sway. Comes out as a GIF, an animated WebP or an MP4.
- **Words you can remove.** Find the text in a picture, erase it, and what was behind it is painted back in.

**Every size at once**

- **20 places.** WhatsApp chat, status and sticker, Instagram post, square and story, X, Reddit, Discord, Telegram stickers, Snapchat, TikTok, YouTube thumbnails and more, or the picture's own shape.
- **Inside the limits.** Each file is squeezed until it fits that app's size and length: quality first, then dimensions, then frame rate. If one still can't fit, it says so.
- **Nothing cropped off.** The composition is kept whole inside each app's safe area, and the background fills the rest.

**On your phone**

- **Share to Meme Server.** In any chat, share a picture or a video to the app and it gets its page.
- **Send it back.** Share a finished version to any app, or add your stickers to WhatsApp as a real sticker pack.

<table>
  <tr>
    <td><img src="docs/screenshots/shelf.webp" alt="The shelf: a wall of memes, each with its title and the friend who sent it"></td>
    <td><img src="docs/screenshots/studio.webp" alt="The Studio: a meme with caption text and handles on the canvas, tools on the side"></td>
  </tr>
  <tr>
    <td align="center"><sub>The shelf, by friend, tag or what it says</sub></td>
    <td align="center"><sub>The Studio: text, background, effects, motion</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/serve.webp" alt="The Serve screen: one meme shown at the size of each chosen app"></td>
    <td><img src="docs/screenshots/public.webp" alt="A shared meme page, as a friend sees it in a browser"></td>
  </tr>
  <tr>
    <td align="center"><sub>One meme, every size</sub></td>
    <td align="center"><sub>The page a friend opens</sub></td>
  </tr>
</table>

<sub>Screenshots come from <code>meme-server demo</code>: a made-up account, made-up friends and ten memes drawn for this project.</sub>

## Quick start

You need a Linux server with Docker and Compose v2. An NVIDIA GPU is optional: without one, everything works except the parts marked "GPU" [below](#the-models).

1. Get the code.

   ```sh
   git clone https://github.com/OpenVibes/meme-server.git
   ```

2. Start it.

   ```sh
   cd meme-server/server && docker compose up -d --build
   ```

3. Open `http://<server>:8740/app/` and make your account. The first account owns the server, and registration closes behind it.

**With a GPU.** Install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), then start the models too:

```sh
docker compose --profile gpu up -d --build
```

The first start downloads the models once and keeps them in a volume. Everything else works while that runs.

**Titles, tags and caption ideas** come from [Ollama](https://ollama.com) on the same machine:

```sh
ollama pull qwen3.5:9b
```

Without it you type those yourself.

**Just looking?** With Python 3.13 and ffmpeg installed, this starts a throwaway copy with made-up memes on `http://127.0.0.1:8741` (`demo@example.com` / `demo-password-1`):

```sh
pip install -e . && meme-server demo --port 8741
```

## Settings

Put these in `server/.env`.

| Variable | Default | What it does |
|---|---|---|
| `MEMESERVER_STORE_HOST` | `./store` | Folder on the server where the pictures are kept, in readable folders |
| `MEMESERVER_PORT` | `8740` | Port of the web app, API and MCP |
| `MEMESERVER_PUBLIC_URL` | empty | Address used in shared links, for example `http://my-server:8740` |
| `MEMESERVER_REGISTRATION` | `closed` | `open` lets more people make accounts; each has their own memes |
| `MEMESERVER_TZ` | `UTC` | Your time zone |
| `MEMESERVER_VISION_MODEL` | `qwen3.5:9b` | Ollama model that reads pictures and suggests captions |
| `MEMESERVER_OLLAMA_URL` | `http://127.0.0.1:11434` | Where Ollama is |
| `MEMESERVER_MODELS_URL` | `http://127.0.0.1:8745` | Where the models service is |
| `MEMESERVER_MAX_UPLOAD_MB` | `100` | Largest file it takes |

Forgot the password? `docker compose exec api meme-server reset-password --email you@example.com`

## The models

All of them are open, run on your own machine and are loaded only while they're used.

| What it does | Model | License | Needs |
|---|---|---|---|
| Cut the subject out | [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) | MIT | GPU |
| 3D sway | [Depth Anything V2 Small](https://github.com/DepthAnything/Depth-Anything-V2) | Apache-2.0 | GPU |
| Sharpen and enlarge | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) | BSD-3-Clause | GPU |
| Erase words, fill the hole | [LaMa](https://github.com/advimman/lama) | Apache-2.0 | GPU |
| Find words | [PP-OCR](https://github.com/PaddlePaddle/PaddleOCR) through [RapidOCR](https://github.com/RapidAI/RapidOCR) | Apache-2.0 | GPU service |
| Make it move, make a background | [FastWan 2.2 TI2V 5B](https://huggingface.co/FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers) | Apache-2.0 | GPU, about 5 GB free |
| Draw its frames fast | [TAEHV](https://github.com/madebyollin/taehv) | MIT | GPU |
| Titles, tags, caption ideas | `qwen3.5:9b` in Ollama | Apache-2.0 | Ollama |

Text, backgrounds, all 26 effects, all 22 motions, GIFs and every export run on the CPU. Without the depth model, 3D sway works from the subject's outline instead.

## Agents

Meme Server speaks MCP, so an agent can file a meme, caption it and hand you the sizes. Make a key in **Settings → Keys**, then:

```sh
claude mcp add --transport http meme-server http://<server>:8740/mcp --header "Authorization: Bearer mmk_…"
```

Tools: `overview`, `list_memes`, `get_meme`, `add_meme_from_url`, `start_upload`, `finish_upload`, `update_meme`, `delete_meme`, `list_catalogue`, `make_version`, `serve_meme`, `animate_meme`, `suggest_captions`, `get_link`, `wait_job`, `recent_activity`, `undo`. Read-only keys only get the tools that look. The REST API behind them is documented at `/api/docs` and in [CONTRACT.md](CONTRACT.md).

## How it works

```
 phone ─┐                        ┌─ SQLite + a folder of pictures
 web  ──┼─ HTTP ─► meme-server ──┼─ Ollama         words, titles, captions
 agent ─┘          (draws all    └─ models service  cutout, erase, upscale,
                    pictures)       (GPU, optional)  depth, clips
```

1. A picture is never edited. The Studio writes a small JSON **recipe**: the size, the background, the layers, the effects and the motion.
2. The server draws every picture from its recipe, so the phone, the web app and an agent get exactly the same result.
3. Big jobs wait in a queue. If the GPU is busy with something else, they wait for it and carry on by themselves.

## Privacy

- Your memes stay on your server. Nothing is uploaded anywhere, and there is no telemetry.
- It connects out only to download the models once, and to open a link you ask it to add. Links to private addresses are refused.
- Passwords are stored as scrypt hashes, sessions and keys as SHA-256 hashes. Picture links are signed and expire after 12 hours.
- It speaks plain HTTP. Keep it on your home network, or reach it over Tailscale or WireGuard; don't open the port to the internet.
- A meme's page link works for anyone who can reach your server and has the link. Turn it off on the meme's page. Shared pages never link to the original file, and what they show has the place and camera notes taken out.

## Android

Android 10 or later. Download [`MemeServer-android.apk`](https://github.com/OpenVibes/meme-server/releases/latest/download/MemeServer-android.apk), open it, and type your server's address. New memes and finished jobs show up as notifications without any push service.

## Development

```sh
python3.13 -m venv .venv && .venv/bin/pip install -e ".[test]"
```

```sh
.venv/bin/python -m pytest -q
```

The web app is plain ES modules with no build step. `android/build.sh test` runs the app's tests and `android/build.sh debug` builds it. `server/deploy.sh <ssh-host>` copies the project to a server, runs the tests in the image and restarts only if they pass.

```
meme_server/      server: API, MCP, the renderer (draw/), web app (web/)
models/           the models service (GPU container)
android/          Kotlin + Jetpack Compose app
site/             the landing page
brand/            icon, mascot and the demo memes, with the scripts that draw them
```

## License

[MIT](LICENSE). The fonts are under the SIL Open Font License or Apache-2.0, and each model keeps its own license, listed above.

The memes you add belong to whoever made them. The ones in this repository were drawn for it.

Meme Server isn't affiliated with WhatsApp, Instagram, X, Telegram, Discord or any other app it makes sizes for.
