"""Client for the models service (CONTRACT §9), and a stand-in without a GPU for the demo and the tests."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import cv2
import httpx
import numpy as np
from PIL import Image

from .db import Invalid
from .jobs import Busy

Progress = Callable[[float, str], None]
AWAY = "The models service isn't answering. Trying again soon."

# What the pickers show while the service is away.
KNOWN = [
    {"id": id, "name": name, "license": license, "ready": False, "loaded": False, "note": note}
    for id, name, license, note in [
        ("cutout", "BiRefNet", "MIT", "Cuts the subject out."),
        ("depth", "Depth Anything V2 Small", "Apache-2.0", "Knows what is near, for the 3D sway."),
        ("upscale", "Real-ESRGAN", "BSD-3-Clause", "Makes small memes big."),
        ("erase", "LaMa", "Apache-2.0", "Paints back what was behind the words."),
        ("words", "RapidOCR", "Apache-2.0", "Finds the words in the picture."),
        ("clip", "Video model", "Apache-2.0", "Moves the picture from a sentence."),
        ("background", "Picture model", "Apache-2.0", "Paints a background from a sentence."),
    ]
]


class ModelsClient:
    def __init__(self, url: str, token: str, transport: httpx.BaseTransport | None = None):
        self.http = httpx.Client(
            base_url=url,
            headers={"X-Models-Token": token},
            timeout=httpx.Timeout(300, connect=4),
            transport=transport,
            trust_env=False,
        )
        self._health: tuple[float, dict[str, Any]] = (0.0, {})
        self._lock = threading.Lock()

    def close(self) -> None:
        self.http.close()

    def health(self) -> dict[str, Any]:
        """What the service says about itself, asked at most every five seconds."""
        with self._lock:
            at, last = self._health
            if last and time.monotonic() - at < 5:
                return last
            try:
                r = self.http.get("/health", timeout=2.5)
                r.raise_for_status()
                d = r.json()
                out = {"gpu": bool(d.get("gpu")), "free_mb": int(d.get("free_mb") or 0), "models": d.get("models") or KNOWN}
            except (httpx.HTTPError, ValueError, TypeError):
                out = {"gpu": False, "free_mb": 0, "models": [{**m, "note": "The models service is off."} for m in KNOWN]}
            self._health = (time.monotonic(), out)
            return out

    def name(self, id: str) -> str:
        return next((m["name"] for m in self.health()["models"] if m["id"] == id), id)

    def has(self, id: str) -> bool:
        return any(m["id"] == id and m["ready"] for m in self.health()["models"])

    def rest(self) -> None:
        """Ask it to give the GPU's memory back. Nothing depends on the answer."""
        try:
            self.http.post("/rest", timeout=httpx.Timeout(60, connect=1))
        except httpx.HTTPError:
            pass

    def _check(self, r: httpx.Response) -> None:
        if r.is_success:
            return
        r.read()
        try:
            d = r.json()
        except ValueError:
            d = {}
        detail = str(d.get("detail") or f"The models service answered {r.status_code}.")
        if r.status_code in (502, 503, 504):
            try:
                pause = float(d.get("retry_after") or 0) or None
            except (TypeError, ValueError):
                pause = None
            raise Busy(detail, pause)
        raise Invalid(detail)

    def _post(self, path: str, body: bytes, **params: Any) -> httpx.Response:
        try:
            r = self.http.post(path, content=body, params=params, headers={"Content-Type": "application/octet-stream"})
        except httpx.ReadTimeout as e:
            raise Invalid("The model took too long.") from e
        except httpx.HTTPError as e:
            raise Busy(AWAY) from e
        self._check(r)
        return r

    def cutout(self, picture: bytes) -> bytes:
        return self._post("/cutout", picture).content

    def plate(self, picture: bytes) -> bytes:
        return self._post("/plate", picture).content

    def depth(self, picture: bytes) -> bytes:
        return self._post("/depth", picture).content

    def upscale(self, picture: bytes, scale: int, style: str) -> bytes:
        return self._post("/upscale", picture, scale=scale, style=style).content

    def words(self, picture: bytes) -> list[dict[str, Any]]:
        return self._post("/words", picture).json().get("boxes", [])

    def erase(self, picture: bytes, boxes: list[dict[str, float]]) -> bytes:
        return self._post("/erase", picture, boxes=json.dumps(boxes)).content

    def clip(self, picture: bytes, progress: Progress, **options: Any) -> bytes:
        return self._stream("/clip", picture, progress, options)

    def background(self, progress: Progress, **options: Any) -> bytes:
        return self._stream("/background", b"", progress, options)

    def _stream(self, path: str, body: bytes, progress: Progress, options: dict[str, Any]) -> bytes:
        """Follow the progress lines, then fetch the finished file. Raising in `progress` hangs up and stops the work."""
        params = {k: v for k, v in options.items() if v is not None}
        name = None
        try:
            with self.http.stream("POST", path, content=body, params=params, timeout=httpx.Timeout(900, connect=4)) as r:
                self._check(r)
                for line in r.iter_lines():
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    if d.get("error") and d.get("retry_after"):
                        raise Busy(str(d["error"]), float(d["retry_after"]))
                    if d.get("error"):
                        raise Invalid(str(d["error"]))
                    if d.get("done"):
                        name = str(d["file"])
                        break
                    progress(float(d.get("progress") or 0) * 0.95, str(d.get("note") or "Working"))
            if not name or "/" in name or name.startswith("."):
                raise Invalid("The model stopped without a result.")
            got = self.http.get(f"/files/{name}")
            self._check(got)
            return got.content
        except httpx.ConnectError as e:
            raise Busy(AWAY) from e
        except httpx.HTTPError as e:
            raise Busy("The models service stopped in the middle. Trying again soon.") from e


class Turns:
    """The language model and the picture models share one GPU, and it rarely has room for both. Whoever works has it alone."""

    WORK = ("cutout", "plate", "depth", "upscale", "words", "erase", "clip", "background")

    def __init__(self, models: Any, ollama: Any):
        self.models, self.ollama, self.lock = models, ollama, threading.Lock()

    def __getattr__(self, name: str) -> Any:
        real = getattr(self.models, name)
        if name not in self.WORK:
            return real

        def work(*a: Any, **k: Any) -> Any:
            with self.lock:
                try:
                    return real(*a, **k)
                except Busy:
                    if not self.ollama.let_go():
                        raise
                    return real(*a, **k)

        return work

    def ask(self, question: Callable[..., Any], *a: Any) -> Any:
        """Ask the language model something."""
        with self.lock:
            self.models.rest()
            return question(*a)


# ------------------------------------------------------------------ a stand-in without models


def _png(px: np.ndarray) -> bytes:
    out = io.BytesIO()
    Image.fromarray(px).save(out, "PNG", compress_level=3)
    return out.getvalue()


def _read(picture: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(picture)).convert("RGB"))


class FakeModels:
    """Plain image processing in place of the models, good enough to show what the Studio does with the results."""

    def __init__(self, pause: float = 0.0):
        self.pause = pause

    def close(self) -> None:
        pass

    def health(self) -> dict[str, Any]:
        return {"gpu": True, "free_mb": 7900, "models": [{**m, "ready": True} for m in KNOWN]}

    def name(self, id: str) -> str:
        return next(m["name"] for m in KNOWN if m["id"] == id)

    def has(self, id: str) -> bool:
        return True

    def rest(self) -> None:
        pass

    def cutout(self, picture: bytes) -> bytes:
        """Everything not reached from the edge through colours like the edge's own."""
        time.sleep(self.pause)
        px = _read(picture)
        h, w = px.shape[:2]
        k = min(1.0, 700 / max(h, w))
        small = cv2.resize(px, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        sh, sw = small.shape[:2]
        smooth = cv2.cvtColor(cv2.bilateralFilter(small, 7, 30, 5), cv2.COLOR_RGB2LAB)
        mask = np.zeros((sh + 2, sw + 2), np.uint8)
        flags = 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
        for x in range(0, sw, max(1, sw // 40)):
            for y in (0, sh - 1):
                if not mask[y + 1, x + 1]:
                    cv2.floodFill(smooth, mask, (x, y), 0, (9, 7, 7), (9, 7, 7), flags)
        for y in range(0, sh, max(1, sh // 40)):
            for x in (0, sw - 1):
                if not mask[y + 1, x + 1]:
                    cv2.floodFill(smooth, mask, (x, y), 0, (9, 7, 7), (9, 7, 7), flags)
        inside = (255 - mask[1:-1, 1:-1]).astype(np.uint8)
        inside = cv2.morphologyEx(inside, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(inside)
        if n > 1:  # the biggest piece is the subject
            inside = np.where(labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax(), 255, 0).astype(np.uint8)
        if inside.mean() < 5:
            inside[:] = 255
        contours, _ = cv2.findContours(inside, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(inside, contours, -1, 255, -1)
        alpha = cv2.GaussianBlur(cv2.resize(inside, (w, h), interpolation=cv2.INTER_CUBIC), (0, 0), 1.6)
        alpha = np.clip((alpha.astype(np.float32) - 128) * 3 + 128, 0, 255).astype(np.uint8)
        return _png(np.dstack([px, alpha]))

    def plate(self, picture: bytes) -> bytes:
        """The ground carries on where the subject was."""
        px = _read(picture)
        h, w = px.shape[:2]
        k = min(1.0, 320 / max(h, w))
        size = (max(1, round(w * k)), max(1, round(h * k)))
        alpha = np.asarray(Image.open(io.BytesIO(self.cutout(picture))))[..., 3]
        mask = cv2.dilate(cv2.resize(alpha, size, interpolation=cv2.INTER_AREA), np.ones((9, 9), np.uint8))
        small = cv2.resize(px, size, interpolation=cv2.INTER_AREA)
        filled = cv2.GaussianBlur(cv2.inpaint(small, (mask > 8).astype(np.uint8), 3, cv2.INPAINT_TELEA), (0, 0), 2)
        hide = cv2.GaussianBlur(cv2.resize(mask, (w, h)), (0, 0), 3).astype(np.float32)[..., None] / 255
        return _png((px * (1 - hide) + cv2.resize(filled, (w, h), interpolation=cv2.INTER_CUBIC) * hide).astype(np.uint8))

    def depth(self, picture: bytes) -> bytes:
        """The subject bulges towards the viewer, the floor is nearer than the sky."""
        alpha = np.asarray(Image.open(io.BytesIO(self.cutout(picture))))[..., 3].astype(np.float32) / 255
        h, w = alpha.shape
        near = cv2.GaussianBlur(alpha, (0, 0), max(h, w) * 0.03)
        floor = np.linspace(0.05, 0.35, h, dtype=np.float32)[:, None]
        return _png((np.clip(floor + near * 0.62, 0, 1) * 255).astype(np.uint8))

    def upscale(self, picture: bytes, scale: int, style: str) -> bytes:
        time.sleep(self.pause)
        im = Image.open(io.BytesIO(picture))
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        px = np.asarray(im.resize((im.width * scale, im.height * scale), Image.Resampling.LANCZOS))
        soft = cv2.GaussianBlur(px, (0, 0), scale * 0.7)
        return _png(cv2.addWeighted(px, 1.7, soft, -0.7, 0))

    def words(self, picture: bytes) -> list[dict[str, Any]]:
        return [{"x": 0.1, "y": 0.04, "w": 0.8, "h": 0.14, "text": "WORDS ON A MEME", "score": 0.97}]

    def erase(self, picture: bytes, boxes: list[dict[str, float]]) -> bytes:
        time.sleep(self.pause)
        px = _read(picture)
        h, w = px.shape[:2]
        mask = np.zeros((h, w), np.uint8)
        for b in boxes:
            mask[round(b["y"] * h) : round((b["y"] + b["h"]) * h), round(b["x"] * w) : round((b["x"] + b["w"]) * w)] = 255
        return _png(cv2.inpaint(px, mask, 5, cv2.INPAINT_TELEA))

    def clip(self, picture: bytes, progress: Progress, **options: Any) -> bytes:
        """The picture breathing: a slow squash and a lean, there and back."""
        from .media import run_ffmpeg

        px = _read(picture)
        k = min(1.0, 640 / max(px.shape[:2]))
        w, h = (2 * round(n * k / 2) for n in (px.shape[1], px.shape[0]))
        px = cv2.resize(px, (w, h), interpolation=cv2.INTER_AREA)
        n = int(options.get("frames") or 49)
        if options.get("loop") != "false":
            n = 2 * n - 2
        reach = 0.4 + 0.8 * float(options.get("motion") or 0.5)
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        up = 1 - y / h
        frames = []
        for i in range(n):
            a = 2 * np.pi * i / n
            lean = np.sin(a) * 0.028 * reach * w * up**1.4
            rise = (1 - np.cos(a)) / 2 * 0.03 * reach * h * up
            frames.append(cv2.remap(px, (x + lean).astype(np.float32), (y + rise).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT))
            time.sleep(self.pause / 12)
            progress(0.9 * (i + 1) / n, f"Moving the picture, frame {i + 1} of {n}")
        with tempfile.TemporaryDirectory() as d:
            raw, out = Path(d) / "a.raw", Path(d) / "a.mp4"
            raw.write_bytes(b"".join(f.tobytes() for f in frames))
            run_ffmpeg(
                ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", f"file:{raw}"]
                + ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", f"file:{out}"]
            )
            return out.read_bytes()

    def background(self, progress: Progress, **options: Any) -> bytes:
        """Soft lights in colours picked from the words of the prompt."""
        import zlib

        w, h = int(options.get("width") or 1024), int(options.get("height") or 1024)
        rng = np.random.default_rng(zlib.crc32(str(options.get("prompt")).encode()))
        hue = rng.uniform(0, 360)
        out = np.zeros((h, w, 3), np.float32)
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        for c, k in enumerate((0.26, 0.15, 0.2)):
            out[..., c] = k * (0.6 + 0.7 * y / h)
        for i in range(16):
            time.sleep(self.pause / 12)
            progress((i + 1) / 16, f"Painting, step {i + 1} of 16")
            r = rng.uniform(0.06, 0.26) * w
            d = np.hypot(x - rng.uniform(0, w), y - rng.uniform(0, h * 0.8)) / r
            hsv = np.array([[[(hue + rng.uniform(-40, 60)) % 360, 0.55, 1.0]]], np.float32)
            out += np.clip(1 - d, 0, 1)[..., None] ** 0.6 * cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)[0, 0] * 0.32
        return _png((np.clip(cv2.GaussianBlur(out, (0, 0), w * 0.004), 0, 1) * 255).astype(np.uint8))
