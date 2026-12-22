"""The catalogue, recipes, previews and everything that starts a job."""

from __future__ import annotations

import asyncio
import json
import re
import threading
import zipfile
from typing import Any, AsyncIterator

from fastapi import APIRouter, Request
from starlette.background import BackgroundTask
from starlette.responses import FileResponse, Response, StreamingResponse

from . import catalogue as cat
from . import studio
from .db import Invalid, NotFound, Unavailable, Unprocessable, jload, new_id
from .deps import current
from .draw import encode, stage
from .draw.stickers import DRAWN
from .library import Library
from .ollama import LANGUAGES
from .scope import lib, number

router = APIRouter(prefix="/api/v1")
Body = dict[str, Any]
FORMATS = ("auto", "png", "jpg", "webp", "gif", "mp4", "webm")
BIG = 40_000_000
LATER = ("cutout", "plate")  # a job makes these first when they are missing
# Dragging a slider asks for many previews; more at once than this only makes each one slower.
previews = threading.Semaphore(3)


@router.get("/catalogue")
def catalogue(request: Request) -> dict[str, Any]:
    l = lib(request)
    drawn = [{"id": id, "name": name, "emoji": None, "url": l.url(f"sticker/{id}.webp")} for id, (name, _) in DRAWN.items()]
    return {
        "platforms": cat.PLATFORMS,
        "effects": cat.EFFECTS,
        "motions": cat.MOTIONS,
        "fonts": cat.FONTS,
        "text_styles": cat.TEXT_STYLES,
        "patterns": cat.PATTERNS,
        "backgrounds": cat.BACKGROUNDS,
        "stickers": drawn + [{"id": e, "name": e, "emoji": e, "url": None} for e in cat.EMOJI_STICKERS],
        "models": request.app.state.models.health()["models"],
    }


@router.get("/models")
def models(request: Request) -> dict[str, Any]:
    current(request)
    return request.app.state.models.health()


# ------------------------------------------------------------------ recipes


@router.get("/memes/{ref}/recipe")
def recipe(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    return studio.starting(l, m, jload(m["recipe"]))


def _platform(value: Any, field: str = "platform") -> str | None:
    if value in (None, ""):
        return None
    if value not in cat.PLATFORM:
        raise Unprocessable(f"{field}: there is no platform called {value!r}.")
    return value


@router.post("/memes/{ref}/preview")
def preview(ref: str, request: Request, body: Body) -> Response:
    l = lib(request)
    m = l.meme(ref)
    r = studio.checked(l, m, body.get("recipe") or studio.PLAIN)
    platform = _platform(body.get("platform"))
    animated = body.get("animated") is True
    side = int(number(body, "max", 480 if animated else 720, 32, 2160))
    at = number(body, "at", 0.0, 0, 1)

    def draw(box: studio.AssetBox) -> tuple[bytes, stage.Scene]:
        return encode.preview(r, box, l.core.tmp, platform, min(side, 480) if animated else side, at, animated)

    with previews:
        data, scene = studio.with_files(l, m["id"], draw)
    full = stage.layout(r, studio.AssetBox(l, m), platform)
    headers = {
        "X-Layers": json.dumps(scene.handles(), separators=(",", ":")),
        "X-Canvas": f"{full.w}x{full.h}",
        "Cache-Control": "no-store",
    }
    return Response(data, media_type="image/webp", headers=headers)


# ------------------------------------------------------------------ jobs that draw


def _lane(l: Library, m: dict[str, Any], recipe: dict[str, Any], format: str) -> str:
    box = studio.AssetBox(l, m)
    try:
        slow = stage.moving(recipe, box) or format in ("gif", "mp4", "webm")
    except NotFound:  # its cutout has to be made first
        slow = True
    return "heavy" if slow else "quick"


@router.post("/memes/{ref}/versions", status_code=202)
def make_version(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    r = studio.checked(l, m, body.get("recipe") or studio.PLAIN, LATER)
    format = body.get("format") or "auto"
    if format not in FORMATS:
        raise Unprocessable("format: pick one of " + ", ".join(FORMATS) + ".")
    d = {
        "recipe": r,
        "name": str(body.get("name") or "").strip()[:120],
        "platform": _platform(body.get("platform")),
        "format": format,
    }
    return request.app.state.jobs.submit(l, "render", _lane(l, m, r, format), m["id"], d)


@router.post("/memes/{ref}/serve", status_code=202)
def serve(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    platforms = body.get("platforms")
    if not isinstance(platforms, list) or not platforms:
        raise Unprocessable("platforms: send a list of platform ids.")
    platforms = [_platform(p, "platforms") for p in dict.fromkeys(str(p) for p in platforms)]
    if body.get("version_id"):
        v = l.version(str(body["version_id"]))
        if v["meme_id"] != m["id"]:
            raise NotFound("No such version of this meme.")
        r = studio.checked(l, m, jload(v["recipe"]) or studio.PLAIN, LATER)
    elif body.get("recipe"):
        r = studio.checked(l, m, body["recipe"], LATER)
    else:
        r = studio.starting(l, m, jload(m["recipe"]))
    return request.app.state.jobs.submit(l, "serve", _lane(l, m, r, "auto"), m["id"], {"recipe": r, "platforms": platforms})


@router.get("/memes/{ref}/serve.zip")
def serve_zip(ref: str, request: Request, versions: str = "") -> FileResponse:
    l = lib(request)
    m = l.meme(ref)
    ids = list(dict.fromkeys(x for x in versions.split(",") if x))
    if not ids or len(ids) > 60:
        raise Invalid("Name the versions to pack, 60 at most.")
    rows = [l.version(id) for id in ids]
    if any(v["meme_id"] != m["id"] for v in rows):
        raise NotFound("No such version of this meme.")
    out = l.core.tmp / f"{new_id('zip')}.zip"
    with l.core.files, zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for v in rows:
            z.write(l.version_path(v), v["file"])
    return FileResponse(out, media_type="application/zip", filename=f"{m['slug']}.zip", background=BackgroundTask(out.unlink))


# ------------------------------------------------------------------ jobs for the models


def _asset(l: Library, m: dict[str, Any], value: Any) -> str:
    ref = str(value or "original")
    if ref != "original":
        row = studio.AssetBox(l, m).row(ref)
        ref = row["id"]
    return ref


def _prompt(d: Body, needed: bool = True) -> str:
    text = re.sub(r"\s+", " ", str(d.get("prompt") or "")).strip()
    if len(text) > 400:
        raise Invalid("Keep the prompt under 400 characters.")
    if needed and not text:
        raise Invalid("Say what you want in a few words.")
    return text


@router.post("/memes/{ref}/read", status_code=202)
def read(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    if not request.app.state.ollama.on:
        raise Unavailable("Reading memes is switched off on this server.")
    return request.app.state.jobs.submit(l, "read", "ollama", m["id"], {})


@router.post("/memes/{ref}/cutout", status_code=202)
def cutout(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    return request.app.state.jobs.submit(l, "cutout", "models", l.meme(ref)["id"], {})


@router.post("/memes/{ref}/upscale", status_code=202)
def upscale(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    asset = _asset(l, m, body.get("asset"))
    scale, style = body.get("scale", 2), body.get("style") or "art"
    if scale not in (2, 4) or isinstance(scale, bool):
        raise Invalid("Scale is 2 or 4.")
    if style not in ("art", "photo"):
        raise Invalid("Style is art or photo.")
    a = studio.AssetBox(l, m).get(asset).media
    if a.width * a.height * scale * scale > BIG:
        raise Invalid("That's big enough already.")
    d = {"asset": asset, "scale": scale, "style": style}
    return request.app.state.jobs.submit(l, "upscale", "models", m["id"], d)


@router.post("/memes/{ref}/words", status_code=202)
def words(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    return request.app.state.jobs.submit(l, "words", "models", l.meme(ref)["id"], {})


@router.post("/memes/{ref}/erase", status_code=202)
def erase(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    boxes = body.get("boxes")
    if not isinstance(boxes, list) or not boxes or len(boxes) > 200:
        raise Invalid("Send the boxes to erase, 200 at most.")
    clean = []
    for b in boxes:
        if not isinstance(b, dict):
            raise Invalid("A box has x, y, w and h.")
        x, y, w, h = (min(max(float(number(b, k, -1, 0, 1)), 0), 1) for k in ("x", "y", "w", "h"))
        clean.append({"x": x, "y": y, "w": min(w, 1 - x), "h": min(h, 1 - y)})
    d = {"asset": _asset(l, m, body.get("asset")), "boxes": clean}
    return request.app.state.jobs.submit(l, "erase", "models", m["id"], d)


@router.post("/memes/{ref}/clip", status_code=202)
def clip(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    seed = body.get("seed")
    d = {
        "asset": _asset(l, m, body.get("asset")),
        "prompt": _prompt(body),
        "seconds": number(body, "seconds", 3, 1, 5),
        "motion": number(body, "motion", 0.5, 0, 1),
        "seed": int(number(body, "seed", 0, 0, 2**31 - 1)) if seed is not None else None,
        "loop": body.get("loop") is not False,
        "then": None,
    }
    if isinstance(body.get("then"), dict):  # also make a version of the clip, with these captions on it
        d["then"] = {k: str(body["then"].get(k) or "")[:500] for k in ("top", "bottom")}
    return request.app.state.jobs.submit(l, "clip", "models", m["id"], d)


@router.post("/memes/{ref}/background", status_code=202)
def background(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    d: dict[str, Any] = {"prompt": _prompt(body)}
    p = cat.PLATFORM[_platform(body.get("platform")) or "original"]
    w, h = (p["width"], p["height"]) if p["width"] else (m["width"], m["height"])
    k = 1080 / min(w, h)
    # Long shapes are kept within what the model can paint.
    d["width"], d["height"] = (max(256, min(1920, round(n * k / 16) * 16)) for n in (w, h))
    return request.app.state.jobs.submit(l, "background", "models", m["id"], d)


@router.post("/memes/{ref}/captions", status_code=202)
def captions(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    if not request.app.state.ollama.on:
        raise Unavailable("The language model is switched off on this server.")
    language = body.get("language") or "en"
    if language not in LANGUAGES:
        raise Invalid("The language is en, hi or hinglish.")
    d = {"hint": str(body.get("hint") or "").strip()[:300], "language": language, "count": int(number(body, "count", 6, 1, 12))}
    return request.app.state.jobs.submit(l, "captions", "ollama", m["id"], d)


# ------------------------------------------------------------------ jobs and events


@router.get("/jobs")
def jobs(request: Request, state: str = "", meme: str = "", limit: int = 100) -> list[dict[str, Any]]:
    l = lib(request)
    id = l.meme(meme, deleted=True)["id"] if meme else ""
    return request.app.state.jobs.list(l.uid, state, id, max(1, min(limit, 500)))


@router.get("/jobs/{id}")
async def job(id: str, request: Request, wait: float = 0) -> dict[str, Any]:
    """One job. With `wait`, the answer comes when it changes or finishes, or after that many seconds."""
    uid, all_jobs, bus = current(request).uid, request.app.state.jobs, request.app.state.core.bus
    seen = bus.version
    first = now = await asyncio.to_thread(all_jobs.get, uid, id)
    until = asyncio.get_running_loop().time() + min(max(wait, 0), 25)
    while now["state"] in ("queued", "running", "waiting") and now == first:
        left = until - asyncio.get_running_loop().time()
        if left <= 0 or await request.is_disconnected():
            break
        await bus.wait(seen, min(left, 5))
        seen = bus.version
        now = await asyncio.to_thread(all_jobs.get, uid, id)
    return now


@router.post("/jobs/{id}/cancel")
def cancel(id: str, request: Request) -> dict[str, Any]:
    return request.app.state.jobs.cancel(lib(request).uid, id)


@router.get("/events")
async def events(request: Request) -> StreamingResponse:
    uid, bus = current(request).uid, request.app.state.core.bus

    async def stream() -> AsyncIterator[str]:
        q = bus.subscribe()
        try:
            yield ": hello\n\n"
            while True:
                try:
                    e = await asyncio.wait_for(q.get(), 20)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                if e.get("uid") == uid:
                    yield f"event: {e['event']}\ndata: {json.dumps(e['data'], ensure_ascii=False)}\n\n"
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

