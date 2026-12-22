"""Pictures and videos: what a file really is, decoding it safely, and the small copies the clients show.

Files are recognised by their content, never by name. Pillow and ffmpeg are each told which one format to
expect, so a playlist dressed up as a video or an odd container never reaches another decoder.
"""

from __future__ import annotations

import io
import json
import math
import re
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .db import Invalid, TooLarge, Unsupported

MAX_PIXELS = 50_000_000
MAX_SIDE = 12_000
MAX_ANIMATION_PIXELS = 1_000_000_000
MAX_VIDEO_SECONDS = 600
CARD_SIDE = 640
CARD_FRAMES = 48
LARGE_SIDE = 1600
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

PILLOW = {"png": "PNG", "jpg": "JPEG", "gif": "GIF", "webp": "WEBP", "avif": "AVIF"}
DEMUXER = {"mp4": "mov", "mov": "mov", "webm": "matroska"}
MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "avif": "image/avif",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
}
ACCEPTED = "png, jpg, webp, gif, avif, heic, mp4, mov or webm"
BROKEN = "That file looks broken. Try saving it again."


@dataclass(frozen=True)
class Media:
    path: Path
    format: str
    kind: str  # image | animated | video
    width: int
    height: int
    seconds: float | None = None
    transparent: bool = False

    @property
    def moving(self) -> bool:
        return self.kind != "image"


def sniff(head: bytes) -> str:
    """The format from a file's first bytes, or 415."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[4:8] == b"ftyp":
        brands = {head[8:12], *(head[i : i + 4] for i in range(16, min(len(head), 64), 4))}
        if brands & {b"avif", b"avis"}:
            return "avif"
        if brands & {b"heic", b"heix", b"heim", b"heis", b"hevc", b"mif1", b"msf1"}:
            return "heic"
        return "mov" if head[8:12] == b"qt  " else "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    raise Unsupported(f"That isn't a picture or video this server knows. Send {ACCEPTED}.")


def run_ffmpeg(args: list[str], timeout: float = 300, tool: str = "ffmpeg") -> bytes:
    base = [tool, "-hide_banner", "-v", "error"]
    if tool == "ffmpeg":
        base += ["-nostdin", "-y"]
    try:
        p = subprocess.run([*base, *args], capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as e:
        raise Invalid("That video took too long to read.") from e
    if p.returncode:
        for flag, name in zip(args, args[1:]):
            if flag == "-i" and name.startswith("file:") and not Path(name[5:]).exists():
                raise FileNotFoundError(name[5:])
        raise Invalid(BROKEN) from RuntimeError(p.stderr.decode("utf-8", "replace")[-800:])
    return p.stdout


def source_args(path: Path, fmt: str) -> list[str]:
    """Input options that keep ffmpeg on this one local file with this one demuxer."""
    return ["-protocol_whitelist", "file,pipe", "-f", DEMUXER[fmt], "-i", f"file:{path}"]


def check_size(width: int, height: int) -> None:
    if width < 1 or height < 1:
        raise Unsupported(BROKEN)
    if width * height > MAX_PIXELS or max(width, height) > MAX_SIDE:
        raise TooLarge("That picture has too many pixels. Send a smaller copy.")


def _open(path: Path, fmt: str) -> Image.Image:
    try:
        im = Image.open(path, formats=(PILLOW[fmt],))
    except Image.DecompressionBombError as e:
        raise TooLarge("That picture has too many pixels. Send a smaller copy.") from e
    except FileNotFoundError:  # its folder was renamed just now; whoever asked looks again
        raise
    except Exception as e:
        raise Unsupported(BROKEN) from e
    check_size(*im.size)
    return im


def load_still(path: Path, fmt: str) -> np.ndarray:
    """The picture (or the first frame) as RGB or RGBA uint8."""
    if fmt in DEMUXER:
        return video_frame(path, fmt, 0)
    im = _open(path, fmt)
    try:
        im = ImageOps.exif_transpose(im)
        alpha = "A" in im.getbands() or "transparency" in im.info
        return np.asarray(im.convert("RGBA" if alpha else "RGB"))
    except (OSError, ValueError, SyntaxError, MemoryError) as e:
        raise Unsupported(BROKEN) from e


def video_frame(path: Path, fmt: str, at: float) -> np.ndarray:
    seek = ["-ss", f"{at:.3f}"] if at > 0 else []
    args = [*seek, *source_args(path, fmt), "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "pipe:1"]
    out = run_ffmpeg(args, 60)
    if not out:
        raise Unsupported(BROKEN)
    return np.asarray(Image.open(io.BytesIO(out), formats=("PNG",)).convert("RGB"))


def _probe_video(path: Path, fmt: str) -> tuple[float, str]:
    out = run_ffmpeg(
        ["-protocol_whitelist", "file", "-f", DEMUXER[fmt], "-show_entries"]
        + ["format=duration:stream=codec_type,codec_name,width,height,duration", "-of", "json", f"file:{path}"],
        30,
        "ffprobe",
    )
    d = json.loads(out)
    video = [s for s in d.get("streams", []) if s.get("codec_type") == "video"]
    if not video:
        raise Unsupported("That file has no picture in it.")
    check_size(int(video[0].get("width") or 0), int(video[0].get("height") or 0))
    raw = d.get("format", {}).get("duration") or video[0].get("duration") or 0
    try:
        seconds = float(raw)
    except ValueError:
        seconds = 0.0
    if seconds > MAX_VIDEO_SECONDS:
        raise TooLarge("Videos can be ten minutes long at most.")
    return seconds, video[0].get("codec_name") or ""


def identify(path: Path) -> Media:
    """Check an uploaded file by decoding it. HEIC becomes JPEG and phone video becomes plain MP4, beside the upload."""
    with path.open("rb") as f:
        fmt = sniff(f.read(64))
    if fmt == "heic":
        path, fmt = heic_to_jpg(path), "jpg"
    if fmt in DEMUXER:
        seconds, codec = _probe_video(path, fmt)
        if fmt == "mov" or (fmt == "mp4" and codec not in ("h264", "av1", "vp9")):
            path, fmt = _to_mp4(path, fmt, codec), "mp4"
            seconds, codec = _probe_video(path, fmt)
        first = video_frame(path, fmt, 0)
        return Media(path, fmt, "video", first.shape[1], first.shape[0], round(seconds, 2) or None)

    im = _open(path, fmt)
    try:
        frames = getattr(im, "n_frames", 1)
        if im.width * im.height * frames > max(MAX_ANIMATION_PIXELS, MAX_PIXELS):
            raise TooLarge("That animation is too long for its size. Send a smaller copy.")
        seconds = sum(durations(im)) if frames > 1 else 0.0
    except (OSError, ValueError, SyntaxError, EOFError) as e:
        raise Unsupported(BROKEN) from e
    px = load_still(path, fmt)
    transparent = px.shape[2] == 4 and bool((px[..., 3] < 250).any())
    kind = "animated" if frames > 1 else "image"
    return Media(path, fmt, kind, px.shape[1], px.shape[0], round(seconds, 2) or None, transparent)


def heic_to_jpg(path: Path) -> Path:
    """Phones cut a HEIC into tiles. Newer versions of ffmpeg put them together; for older ones it is asked to here."""
    with path.open("rb") as f:
        head = f.read(1 << 20)
    # The sizes written in the file: of a tile, of a thumbnail and, the largest, of the picture itself.
    sizes = [struct.unpack(">II", m.group(1)) for m in re.finditer(rb"ispe\0{4}(.{8})", head, re.S)]
    width, height = max(sizes, key=lambda s: s[0] * s[1], default=(0, 0))
    check_size(width, height)
    source = ["-protocol_whitelist", "file,pipe", "-f", "mov", "-i", f"file:{path}"]
    jpg = path.with_name(path.name + ".jpg")
    save = ["-frames:v", "1", "-c:v", "mjpeg", "-q:v", "2", "-update", "1", "-f", "image2", f"file:{jpg}"]
    try:
        for how in ([], _tiles(sizes, width, height, head)):
            run_ffmpeg([*source, *how, *save], 60)
            if sorted(_open(jpg, "jpg").size) == sorted((width, height)):
                return jpg
    except Invalid:
        pass
    jpg.unlink(missing_ok=True)
    raise Unsupported("This server can't open that HEIC picture. Send it as JPG.")


def _tiles(sizes: list[tuple[int, int]], width: int, height: int, head: bytes) -> list[str]:
    """Options that lay the tiles out in rows, cut off what is over and turn the result the right way up."""
    w, h = next((s for s in sizes if s != (width, height) and s[0] == s[1]), (width, height))
    columns, rows = math.ceil(width / w), math.ceil(height / h)
    n = columns * rows
    chain = "".join(f"[0:{i}]" for i in range(n))
    if n > 1:
        chain += f"xstack=inputs={n}:layout=" + "|".join(f"{i % columns * w}_{i // columns * h}" for i in range(n)) + ","
    turn = head.find(b"irot")
    turns = head[turn + 4] & 3 if turn > 0 else 0
    chain += ",".join([f"crop={width}:{height}:0:0", *["transpose=cclock"] * turns])
    return ["-filter_complex", chain + "[out]", "-map", "[out]"]


def _to_mp4(path: Path, fmt: str, codec: str) -> Path:
    out = path.with_name(path.name + ".mp4")
    video = ["-c:v", "copy"]
    if codec != "h264":
        size = "scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
        video = ["-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-vf", size]
    run_ffmpeg(
        [*source_args(path, fmt), "-map", "0:v:0", "-map", "0:a:0?", *video, "-c:a", "aac", "-b:a", "160k"]
        + ["-map_metadata", "-1", "-movflags", "+faststart", "-f", "mp4", f"file:{out}"],
        600,
    )
    return out


# What a moving picture needs to play. Everything else in the file (place, camera, comments, edits) is a note about it.
PNG_KEEP = {b"IHDR", b"PLTE", b"tRNS", b"acTL", b"fcTL", b"IDAT", b"fdAT", b"IEND", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"cICP", b"pHYs"}
WEBP_KEEP = {b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}
GIF_LOOPS = (b"NETSCAPE2.0", b"ANIMEXTS1.0")


def _bare_png(d: bytes) -> bytes:
    out, at = [d[:8]], 8
    while at + 12 <= len(d):
        end = at + 12 + int.from_bytes(d[at : at + 4], "big")
        if d[at + 4 : at + 8] in PNG_KEEP:
            out.append(d[at:end])
        if d[at + 4 : at + 8] == b"IEND":
            return b"".join(out)
        at = end
    raise ValueError("no end")


def _bare_webp(d: bytes) -> bytes:
    out, at = [], 12
    while at + 8 <= len(d):
        size = int.from_bytes(d[at + 4 : at + 8], "little")
        end = at + 8 + size + (size & 1)
        chunk = bytearray(d[at:end])
        if chunk[:4] == b"VP8X":
            chunk[8] &= 0xF3  # it no longer has EXIF or XMP
        if d[at : at + 4] in WEBP_KEEP:
            out.append(bytes(chunk))
        at = end
    body = b"WEBP" + b"".join(out)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def _bare_gif(d: bytes) -> bytes:
    def table(flags: int) -> int:
        return 3 << ((flags & 7) + 1) if flags & 0x80 else 0

    def after_blocks(at: int) -> int:
        while d[at]:
            at += d[at] + 1
        return at + 1

    at = 13 + table(d[10])
    out = [d[:at]]
    while d[at] != 0x3B:
        if d[at] == 0x2C:
            end, keep = after_blocks(at + 10 + table(d[at + 9]) + 1), True
        elif d[at] == 0x21:
            end = after_blocks(at + 2)
            keep = d[at + 1] == 0xF9 or (d[at + 1] == 0xFF and d[at + 3 : at + 14] in GIF_LOOPS)
        else:
            raise ValueError("not a block")
        if keep:
            out.append(d[at:end])
        at = end
    return b"".join([*out, b";"])


BARE = {"png": _bare_png, "webp": _bare_webp, "gif": _bare_gif}


def bare_copy(path: Path, fmt: str, out: Path) -> bool:
    """The same picture or video without the notes phones and apps write into files. False when it can't be done."""
    if fmt in ("mp4", "webm"):
        try:
            run_ffmpeg(
                [*source_args(path, fmt), "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1"]
                + (["-movflags", "+faststart"] if fmt == "mp4" else [])
                + ["-f", fmt, f"file:{out}"]
            )
        except Invalid:
            return False
        return True
    if fmt not in BARE:
        return False
    try:
        out.write_bytes(BARE[fmt](path.read_bytes()))
    except (IndexError, ValueError):
        return False
    return True


def durations(im: Image.Image) -> list[float]:
    """Seconds each frame shows. Browsers treat delays under 20 ms as 100 ms, so this does too."""
    out = []
    for i in range(im.n_frames):
        im.seek(i)
        ms = float(im.info.get("duration") or 0)
        out.append((ms if ms >= 20 else 100.0) / 1000)
    im.seek(0)
    return out


def fit(width: int, height: int, side: int) -> tuple[int, int]:
    """The size that fits in side x side, never larger than it was."""
    k = min(1.0, side / max(width, height))
    return max(1, round(width * k)), max(1, round(height * k))


def resize(px: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    if (px.shape[1], px.shape[0]) == size:
        return px
    return np.asarray(Image.fromarray(px).resize(size, Image.Resampling.LANCZOS, reducing_gap=2.0))


def decode_frames(
    media: Media,
    size: tuple[int, int],
    fps: float,
    max_frames: int,
    tmp: Path,
    crop: tuple[int, int, int, int] | None = None,
) -> np.ndarray:
    """Frames of a moving file at an even frame rate, as a disk-backed array (n, h, w, 3|4) that deletes itself."""
    w, h = size
    if media.kind == "video":
        with tempfile.NamedTemporaryFile(dir=tmp, suffix=".raw") as f:
            cut = f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else ""
            run_ffmpeg(
                [*source_args(media.path, media.format), "-an", "-sn", "-vf"]
                + [f"fps={fps},{cut}scale={w}:{h}:flags=lanczos,format=rgb24", "-frames:v", str(max_frames)]
                + ["-f", "rawvideo", f"file:{f.name}"]
            )
            n = Path(f.name).stat().st_size // (w * h * 3)
            if not n:
                raise Unsupported(BROKEN)
            return np.memmap(f.name, np.uint8, "r", shape=(n, h, w, 3))

    channels = 4 if media.transparent else 3
    im = _open(media.path, media.format)
    starts = np.concatenate([[0], np.cumsum(durations(im))])
    count = max(1, min(max_frames, round(starts[-1] * fps)))
    wanted = np.clip(np.searchsorted(starts, (np.arange(count) + 0.25) / fps, side="right") - 1, 0, im.n_frames - 1)
    with tempfile.NamedTemporaryFile(dir=tmp, suffix=".raw") as f:
        out = np.memmap(f.name, np.uint8, "w+", shape=(count, h, w, channels))
        k = 0
        for i in range(int(wanted[-1]) + 1):
            im.seek(i)
            im.load()
            if wanted[k] != i:
                continue
            frame = im.convert("RGBA" if channels == 4 else "RGB")
            if crop:
                frame = frame.crop((crop[0], crop[1], crop[0] + crop[2], crop[1] + crop[3]))
            px = resize(np.asarray(frame), size)
            while k < count and wanted[k] == i:
                out[k] = px
                k += 1
        return out


def save_webp(px: np.ndarray, path: Path, quality: int = 86) -> None:
    Image.fromarray(px).save(path, "WEBP", quality=quality, method=3)


def frame_delays(count: int, fps: float) -> list[int]:
    """Whole milliseconds per frame that still add up to the right length."""
    return [round((i + 1) * 1000 / fps) - round(i * 1000 / fps) for i in range(count)]


def save_webp_animation(frames, path, fps: float, quality: int = 72, method: int = 1) -> None:  # type: ignore[no-untyped-def]
    ims = (Image.fromarray(np.asarray(f)) for f in frames)
    first = next(ims)
    first.save(
        path,
        "WEBP",
        save_all=True,
        append_images=ims,
        duration=frame_delays(len(frames), fps),
        loop=0,
        quality=quality,
        method=method,
    )


def make_card(media: Media, out: Path, tmp: Path, side: int = CARD_SIDE) -> None:
    """The small copy shown in lists. Moving files keep moving, at most CARD_FRAMES frames."""
    size = fit(media.width, media.height, side)
    if not media.moving:
        save_webp(resize(load_still(media.path, media.format), size), out, 82)
        return
    seconds = min(media.seconds or 1.0, 6.0)
    fps = min(12.0, CARD_FRAMES / max(seconds, 0.1))
    save_webp_animation(decode_frames(media, size, fps, CARD_FRAMES, tmp), out, fps)


def make_still(media: Media, out: Path, side: int = LARGE_SIDE) -> None:
    px = load_still(media.path, media.format)
    save_webp(resize(px, fit(px.shape[1], px.shape[0], side)), out, 90)
