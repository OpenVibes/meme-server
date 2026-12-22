"""Scenes to files. Frames are drawn once into a scratch file, then encoded as often as a byte limit needs."""

from __future__ import annotations

import io
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np
from PIL import Image

from .. import catalogue as cat
from ..media import run_ffmpeg, save_webp_animation
from .pixels import straight
from .stage import STILL, Assets, Scene, Timeline, layout, moving, timeline

STILLS = ("png", "jpg", "webp")
SHORTEST_VIDEO = 3.0  # apps that don't loop a video would otherwise show a blink
GIF_SIDE = 720  # the long side of a GIF in the picture's own shape
THREADS = max(2, min(6, (os.cpu_count() or 4) // 2))
Progress = Callable[[float, str], None]


@dataclass
class Output:
    path: Path
    format: str
    width: int
    height: int
    seconds: float | None
    bytes: int
    over_limit: bool


def pick_format(platform: dict[str, Any] | None, wanted: str, is_moving: bool) -> str:
    """The file type to make. `auto` follows the platform; a moving picture without one becomes a GIF."""
    if wanted != "auto":
        return wanted
    if is_moving:
        if platform is None:
            return "gif"
        if platform["animated"]:
            return platform["animated"]
    return platform["formats"][0] if platform else "png"


def flat(px: np.ndarray, ground: int = 255) -> np.ndarray:
    """Premultiplied RGBA to RGB on white."""
    a = px[..., 3:]
    if a.min() == 255:
        return px[..., :3]
    return np.minimum(px[..., :3].astype(np.uint16) + ground * (255 - a.astype(np.uint16)) // 255, 255).astype(np.uint8)


def loose(px: np.ndarray) -> np.ndarray:
    """Premultiplied RGBA to ordinary RGBA, or RGB when nothing is see-through."""
    color, alpha = straight(px)
    return color if alpha.min() == 255 else np.dstack([color, alpha])


def _nothing(_: float, __: str) -> None:
    pass


def render(
    recipe: dict[str, Any],
    assets: Assets,
    tmp: Path,
    platform: str | None = None,
    format: str = "auto",
    progress: Progress = _nothing,
) -> Output:
    """Draw a recipe for a platform (or as itself) and write the best file that fits its limits."""
    own = recipe["size"].get("platform")
    p = cat.PLATFORM.get(platform or own or "")
    is_moving = moving(recipe, assets)
    fmt = pick_format(None if p and p["id"] == "original" and is_moving else p, format, is_moving)
    if fmt in ("mp4", "webm") or (is_moving and fmt not in ("png", "jpg") and not (p and fmt == "webp" and p["animated"] is None)):
        return _render_moving(recipe, assets, tmp, p, platform, fmt, progress)
    return _render_still(recipe, assets, tmp, p, platform, fmt, progress)


# ------------------------------------------------------------------ stills


def _render_still(
    recipe: dict[str, Any], assets: Assets, tmp: Path, p: dict[str, Any] | None, platform: str | None, fmt: str, progress: Progress
) -> Output:
    recipe = {**recipe, "motion": None}
    lay = layout(recipe, assets, platform)
    px = Scene(recipe, assets, lay, tmp).frame()
    progress(0.6, "Saving")
    keep_alpha = fmt != "jpg" and lay.see_through
    im = Image.fromarray(loose(px) if keep_alpha else flat(px))
    limit = p["max_bytes"] if p else None
    data = b""
    for quality in (92, 86, 78, 68, 56, 44, 32, 20, 10):
        data = _still_bytes(im, fmt, quality)
        if not limit or len(data) <= limit:
            break
    # Quality is spent; a picture that may be any size gets smaller.
    while limit and len(data) > limit and not (p and p["width"]) and max(im.size) > 320:
        im = im.resize((round(im.width * 0.85), round(im.height * 0.85)), Image.Resampling.LANCZOS)
        data = _still_bytes(im, fmt, 80)
    path = _scratch(tmp, fmt)
    path.write_bytes(data)
    return Output(path, fmt, im.width, im.height, None, len(data), bool(limit and len(data) > limit))


def _still_bytes(im: Image.Image, fmt: str, quality: int) -> bytes:
    out = io.BytesIO()
    if fmt == "png":
        if quality < 90:  # the next step down for a PNG is fewer colours
            colors = max(16, round(256 * quality / 90))
            method = Image.Quantize.FASTOCTREE if im.mode == "RGBA" else Image.Quantize.MEDIANCUT
            im = im.quantize(colors, method=method)
        im.save(out, "PNG", optimize=im.width * im.height < 300_000, compress_level=6)
    elif fmt == "gif":
        flat = im.convert("RGB").quantize(max(16, round(255 * quality / 92)))
        if im.mode == "RGBA":  # a GIF's pixels are either there or not, and the last colour stands for "not"
            flat.paste(255, mask=im.getchannel("A").point(lambda a: 255 if a < 110 else 0))
            flat.info["transparency"] = 255
        flat.save(out, "GIF")
    elif fmt == "jpg":
        # OpenCV, because Pillow's buffer is too small for a progressive JPEG of a very noisy picture.
        chroma = cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444 if quality > 80 else cv2.IMWRITE_JPEG_SAMPLING_FACTOR_420
        how = [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, chroma]
        how += [cv2.IMWRITE_JPEG_PROGRESSIVE, 1, cv2.IMWRITE_JPEG_OPTIMIZE, 1]
        return cv2.imencode(".jpg", np.asarray(im)[..., ::-1], how)[1].tobytes()
    else:
        im.save(out, "WEBP", quality=quality, method=5, exact=False)
    return out.getvalue()


# ------------------------------------------------------------------ moving


@dataclass
class Reel:
    """Drawn frames waiting in a scratch file."""

    path: Path
    frames: np.ndarray  # memmap (n, h, w, 3|4), straight alpha
    fps: float

    @property
    def size(self) -> tuple[int, int]:
        return self.frames.shape[2], self.frames.shape[1]

    @property
    def alpha(self) -> bool:
        return self.frames.shape[3] == 4

    def source(self) -> list[str]:
        w, h = self.size
        pix = "rgba" if self.alpha else "rgb24"
        return ["-f", "rawvideo", "-pix_fmt", pix, "-s", f"{w}x{h}", "-r", f"{self.fps:.5f}", "-i", f"file:{self.path}"]


def _timing(recipe: dict[str, Any], assets: Assets, p: dict[str, Any] | None) -> Timeline:
    time = timeline(recipe, assets, (p or {}).get("max_fps") or 24)
    if time is STILL:  # a still that has to be a video
        return Timeline(10, 5.0, 1)
    most = (p or {}).get("max_frames")
    if most and time.frames > most:
        time = Timeline(most, most / time.seconds, time.cycles)
    longest = (p or {}).get("max_seconds")
    if longest and time.seconds > longest:
        # A little too long is played faster; far too long is cut.
        if time.seconds <= longest * 1.7:
            keep = min(time.frames, int(longest * 0.98 * p["max_fps"]))
            time = Timeline(keep, keep / (longest * 0.98), time.cycles)
        else:
            time = Timeline(int(longest * 0.98 * time.fps), time.fps, max(1, round(time.cycles * longest / time.seconds)))
    return time


def _render_moving(
    recipe: dict[str, Any], assets: Assets, tmp: Path, p: dict[str, Any] | None, platform: str | None, fmt: str, progress: Progress
) -> Output:
    lay = layout(recipe, assets, platform)
    time = _timing(recipe, assets, p)
    scene = Scene(recipe, assets, lay, tmp, time)
    alpha = fmt != "mp4" and lay.see_through and scene.transparent
    raw = _scratch(tmp, "raw")
    try:
        frames = np.memmap(raw, np.uint8, "w+", shape=(time.frames, lay.h, lay.w, 4 if alpha else 3))
        for i, px in enumerate(scene.frames(THREADS)):
            if alpha:
                color, a = straight(px)
                frames[i, ..., :3], frames[i, ..., 3] = color, a
            else:
                frames[i] = flat(px)
            progress(0.75 * (i + 1) / time.frames, f"Drawing frame {i + 1} of {time.frames}")
        frames.flush()
        reel = Reel(raw, frames, time.fps)
        limit = p["max_bytes_animated"] if p else None
        path = _scratch(tmp, fmt)
        try:
            size, seconds, over = _fit(reel, path, fmt, p, limit, lambda: progress(0.85, "Making the file fit"))
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return Output(path, fmt, *size, round(seconds, 2), path.stat().st_size, over)
    finally:
        raw.unlink(missing_ok=True)


def _fit(
    reel: Reel, path: Path, fmt: str, p: dict[str, Any] | None, limit: int | None, tick: Callable[[], None]
) -> tuple[tuple[int, int], float, bool]:
    """Encode, and while the file is over the limit give up quality, then size, then frame rate."""
    exact = bool(p and p["id"] in ("wa-sticker", "tg-video-sticker"))
    seconds = len(reel.frames) / reel.fps
    loops = 1
    if fmt == "mp4":
        loops = max(1, math.ceil(max((p or {}).get("min_seconds") or 0, SHORTEST_VIDEO) / seconds - 0.02))
    steps = [(q, 1.0, 1) for q in (1.0, 0.75, 0.5, 0.3)]
    steps += [(q, k, 1) for k in (0.8, 0.62, 0.48) for q in (0.5, 0.25)]
    steps += [(0.4, 0.62, 2), (0.2, 0.48, 2), (0.1, 0.36, 2), (0.05, 0.3, 3)]
    if fmt == "gif" and p and not limit:  # nothing asks for more, and a GIF with more pixels is too heavy to send
        k = min(1.0, GIF_SIDE / max(reel.size))
        skip = 2 if reel.fps > 18 else 1  # clips come at 24 frames a second, twice what a GIF needs
        return _encode(reel, path, fmt, 1.0, k, skip, exact, loops, limit, seconds), seconds, False
    size = reel.size
    i = 0
    while True:
        quality, k, skip = steps[i]
        tick()
        size = _encode(reel, path, fmt, quality, k, skip, exact, loops, limit, seconds)
        got = path.stat().st_size
        if not limit or got <= limit:
            return size, seconds * loops, False
        if i == len(steps) - 1:
            return size, seconds * loops, True
        # Skip the steps that can't be enough.
        need = _cost(fmt, *steps[i]) * limit * 1.1 / got
        i = next((n for n in range(i + 1, len(steps)) if _cost(fmt, *steps[n]) <= need), len(steps) - 1)


def _cost(fmt: str, quality: float, k: float, skip: int) -> float:
    """Roughly how the size of a file follows from its step."""
    if fmt == "gif":
        return (0.5 + 0.5 * quality) * k * k / skip
    return (0.12 + 0.88 * quality) * k / skip


def _encode(
    reel: Reel, path: Path, fmt: str, quality: float, k: float, skip: int, exact: bool, loops: int, limit: int | None, seconds: float
) -> tuple[int, int]:
    w, h = reel.size
    nw, nh = max(16, 2 * round(w * k / 2)), max(16, 2 * round(h * k / 2))
    out = (w, h) if exact else (nw, nh)
    vf = [f"scale={nw}:{nh}:flags=lanczos"] if k < 1 else []
    if exact and k < 1:  # the size is fixed, so a softer picture is what saves bytes
        vf.append(f"scale={w}:{h}:flags=bicubic")
    if skip > 1:
        vf.insert(0, f"fps={reel.fps / skip:.5f}")

    if fmt == "gif":
        colors = max(24, round(256 * quality))
        chain = ",".join([*vf, "split[a][b]"])
        dither = "bayer:bayer_scale=4" if quality > 0.6 else "bayer:bayer_scale=5" if quality > 0.2 else "none"
        graph = f"{chain};[a]palettegen=max_colors={colors}:reserve_transparent={int(reel.alpha)}:stats_mode=full[p];"
        graph += f"[b][p]paletteuse=dither={dither}:diff_mode=rectangle:alpha_threshold=110"
        # The palette filter holds every frame it has seen, so long reels take their palette from fewer frames.
        if reel.frames.nbytes > 600 << 20:
            return _gif_two_pass(reel, path, vf, colors, dither, out)
        run_ffmpeg([*reel.source(), "-filter_complex", graph, "-loop", "0", "-f", "gif", f"file:{path}"])
    elif fmt == "webp":
        _webp(reel, path, quality, k, skip, out)
    elif fmt == "webm":
        rate = min(2_400_000.0, (limit or 1_500_000) * 8 / seconds * 0.93)
        args = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p" if reel.alpha else "yuv420p", "-crf", str(round(48 - 26 * quality))]
        args += ["-b:v", str(int(rate * max(0.25, quality))), "-deadline", "good", "-cpu-used", "3", "-row-mt", "1"]
        args += ["-auto-alt-ref", "0", "-g", "240", "-an", "-f", "webm"]
        run_ffmpeg([*reel.source(), *(["-vf", ",".join(vf)] if vf else []), *args, f"file:{path}"])
    else:
        args = ["-c:v", "libx264", "-preset", "fast", "-crf", str(round(38 - 20 * quality)), "-pix_fmt", "yuv420p"]
        args += ["-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
        args += ["-movflags", "+faststart", "-an", "-f", "mp4"]
        vf.append("scale=out_color_matrix=bt709:out_range=tv")
        repeat = ["-stream_loop", str(loops - 1)] if loops > 1 else []
        run_ffmpeg([*repeat, *reel.source(), "-vf", ",".join(vf), *args, f"file:{path}"])
    return out


def _gif_two_pass(
    reel: Reel, path: Path, vf: list[str], colors: int, dither: str, out: tuple[int, int]
) -> tuple[int, int]:
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".png") as f:
        n = max(1, len(reel.frames) // 24)
        sample = ",".join([*vf, f"select=not(mod(n\\,{n}))"])
        pal = f"palettegen=max_colors={colors}:reserve_transparent={int(reel.alpha)}"
        run_ffmpeg([*reel.source(), "-vf", f"{sample},{pal}", "-frames:v", "1", "-update", "1", "-f", "image2", f"file:{f.name}"])
        use = f"paletteuse=dither={dither}:diff_mode=rectangle:alpha_threshold=110"
        graph = f"[0:v]{','.join(vf) or 'null'}[a];[a][1:v]{use}"
        run_ffmpeg([*reel.source(), "-i", f"file:{f.name}", "-filter_complex", graph, "-loop", "0", "-f", "gif", f"file:{path}"])
    return out


def _webp(reel: Reel, path: Path, quality: float, k: float, skip: int, out: tuple[int, int]) -> None:
    w, h = reel.size
    small = max(16, round(w * k)), max(16, round(h * k))

    class Frames:
        def __len__(self) -> int:
            return -(-len(reel.frames) // skip)

        def __iter__(self):  # type: ignore[no-untyped-def]
            for f in reel.frames[::skip]:
                if k == 1:
                    yield f
                    continue
                im = Image.fromarray(np.asarray(f)).resize(small, Image.Resampling.LANCZOS)
                yield np.asarray(im if im.size == out else im.resize(out, Image.Resampling.BICUBIC))

    save_webp_animation(Frames(), path, reel.fps / skip, quality=max(4, round(88 * quality)), method=3)


def preview(
    recipe: dict[str, Any], assets: Assets, tmp: Path, platform: str | None, side: int, at: float, animated: bool
) -> tuple[bytes, Scene]:
    """A quick picture for the Studio: the same drawing, smaller."""
    out = io.BytesIO()
    is_moving = moving(recipe, assets)
    lay = layout(recipe, assets, platform, side)
    if animated and is_moving:
        time = timeline(recipe, assets, 12)
        if time.frames > 48:
            time = Timeline(48, 48 / time.seconds, time.cycles)
        scene = Scene(recipe, assets, lay, tmp, time)
        frames = [loose(px) if lay.see_through else flat(px) for px in scene.frames(THREADS)]
        if any(f.shape[2] == 4 for f in frames):
            frames = [f if f.shape[2] == 4 else np.dstack([f, np.full(f.shape[:2], 255, np.uint8)]) for f in frames]
        save_webp_animation(frames, out, time.fps, quality=68, method=0)
        return out.getvalue(), scene
    scene = Scene(recipe, assets, lay, tmp, still_at=at)
    px = scene.frame(phase=at)
    Image.fromarray(loose(px) if lay.see_through else flat(px)).save(out, "WEBP", quality=84, method=0)
    return out.getvalue(), scene


def _scratch(tmp: Path, ext: str) -> Path:
    fd, name = tempfile.mkstemp(dir=tmp, suffix="." + ext)
    os.close(fd)
    return Path(name)


