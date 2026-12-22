"""The HTTP side: raw bytes in, raw bytes out, one model at a time."""
from __future__ import annotations

import io
import json
import queue
import re
import secrets
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from . import __version__, config, pictures, video, weights
from .shelf import DEVICE, Busy, Shelf, free_mb

Image.MAX_IMAGE_PIXELS = config.MAX_PIXELS
shelf = Shelf(weights.models())
OUT = Path(tempfile.mkdtemp(prefix="meme-models-"))
KEEP_SECONDS = 600


def _sweep() -> None:
    while True:
        time.sleep(60)
        for f in OUT.iterdir():
            if time.time() - f.stat().st_mtime > KEEP_SECONDS:
                f.unlink(missing_ok=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    for job in (shelf.tidy_forever, _sweep, weights.fetch_missing):
        threading.Thread(target=job, daemon=True).start()
    yield


app = FastAPI(title="Meme Server models", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def only_the_server(request: Request, call_next):
    if request.url.path != "/health":
        try:
            want = config.TOKEN_FILE.read_text().strip()
        except OSError:
            return JSONResponse({"detail": "The token file is missing. Start the server first."}, 503)
        if not want or not secrets.compare_digest(want, request.headers.get("x-models-token", "")):
            return JSONResponse({"detail": "Wrong or missing X-Models-Token."}, 401)
    return await call_next(request)


@app.exception_handler(Busy)
async def busy(_: Request, e: Busy):
    return JSONResponse({"detail": str(e), "retry_after": 30}, 503)


async def _picture(request: Request) -> Image.Image:
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > config.MAX_BODY:
            raise HTTPException(413, "That picture is too big.")
    try:
        im = Image.open(io.BytesIO(bytes(body)))
        im.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise HTTPException(415, "That is not a picture this service can read.") from e
    return im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")


def _png(im: Image.Image) -> Response:
    out = io.BytesIO()
    im.save(out, "PNG", compress_level=3)
    return Response(out.getvalue(), media_type="image/png")


async def _run(model_id: str, work):
    return await run_in_threadpool(shelf.turn, lambda: work(shelf.get(model_id)))


@app.get("/health")
def health() -> dict:
    return {"ok": True, "version": __version__, "gpu": DEVICE == "cuda", "free_mb": free_mb(), "models": shelf.state()}


@app.post("/rest")
def rest() -> dict:
    """Give the GPU's memory back now, for a caller that needs it for something else. A running job finishes first."""
    with shelf.lock:
        shelf.put_away(keep=None)
    return {"ok": True, "free_mb": free_mb()}


@app.post("/cutout")
async def cutout(request: Request):
    im = await _picture(request)
    return _png(await _run("cutout", lambda m: pictures.cutout(m, im)))


@app.post("/plate")
async def plate(request: Request):
    im = await _picture(request)

    def work():
        cut = pictures.cutout(shelf.get("cutout"), im)
        return pictures.paint_away(shelf.get("erase"), im, cut)
    return _png(await run_in_threadpool(shelf.turn, work))


@app.post("/depth")
async def depth(request: Request):
    im = await _picture(request)
    return _png(await _run("depth", lambda m: pictures.depth(m, im)))


@app.post("/upscale")
async def upscale(request: Request, scale: int = Query(2), style: str = Query("art", pattern="^(art|photo)$")):
    if scale not in (2, 4):
        raise HTTPException(422, "Scale is 2 or 4.")
    im = await _picture(request)
    return _png(await _run("upscale", lambda m: pictures.upscale(m, im, scale, style)))


@app.post("/words")
async def words(request: Request) -> dict:
    im = await _picture(request)
    return {"boxes": await _run("words", lambda m: pictures.words(m, im))}


@app.post("/erase")
async def erase(request: Request, boxes: str = Query(max_length=20_000)):
    try:
        parsed = [{k: min(1.0, max(0.0, float(b[k]))) for k in "xywh"} for b in json.loads(boxes)][:200]
    except (ValueError, TypeError, KeyError) as e:
        raise HTTPException(422, "Boxes must be a list of x, y, w and h.") from e
    im = await _picture(request)
    return _png(await _run("erase", lambda m: pictures.erase(m, im, parsed)))


def _told(model_id: str, work, suffix: str) -> StreamingResponse:
    """Runs ``work(model, say)`` in a thread and streams what it says as JSON lines."""
    lines: queue.Queue[dict | None] = queue.Queue()

    def call() -> None:
        def say(progress: float, note: str) -> None:
            lines.put({"progress": round(progress, 3), "note": note})
        name = secrets.token_hex(12) + suffix

        def draw() -> None:
            say(0.02, "Loading the video model")
            work(shelf.get(model_id), say, OUT / name)
        try:
            say(0.0, "Waiting for its turn")
            shelf.turn(draw)
            lines.put({"done": True, "file": name})
        except Busy as e:
            lines.put({"error": str(e), "retry_after": 30})
        except Exception as e:  # noqa: BLE001 - the caller needs an answer whatever broke
            shelf.put_away(keep=None)
            lines.put({"error": f"{type(e).__name__}: {str(e)[:200]}"})
        lines.put(None)

    threading.Thread(target=call, daemon=True).start()

    def out():
        while (line := lines.get()) is not None:
            yield json.dumps(line) + "\n"
    return StreamingResponse(out(), media_type="application/x-ndjson")


def _have_room(model_id: str) -> None:
    """Answers 503 before the stream starts when the GPU clearly has no room."""
    m = shelf.models[model_id]
    if DEVICE != "cuda" or not m.is_ready():
        raise Busy("The video model needs an NVIDIA GPU." if DEVICE != "cuda" else m.note or "The video model is still downloading.")
    if m.loaded is None and not any(o.loaded for o in shelf.models.values()) and (free_mb() or 0) < m.needs_mb:
        raise Busy("Another program is using the GPU.")


@app.post("/clip")
async def clip(request: Request, prompt: str = Query(max_length=400), frames: int = Query(49, ge=17, le=97), motion: float = Query(0.5, ge=0, le=1),
               seed: int | None = None, loop: bool = True):
    _have_room("clip")
    im = await _picture(request)
    return _told("clip", lambda m, say, path: video.clip(m, im, prompt, frames, motion, seed, loop, say, path), ".mp4")


@app.post("/background")
def background(prompt: str = Query(max_length=400), width: int = Query(1080, ge=256, le=1920), height: int = Query(1080, ge=256, le=1920), seed: int | None = None):
    _have_room("clip")
    return _told("clip", lambda m, say, path: video.background(m, prompt, width, height, seed, say, path), ".png")


@app.get("/files/{name}")
def files(name: str):
    if not re.fullmatch(r"[0-9a-f]{24}\.(mp4|png)", name) or not (OUT / name).is_file():
        raise HTTPException(404, "That file is gone.")
    return FileResponse(OUT / name)
