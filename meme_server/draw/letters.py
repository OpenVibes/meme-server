"""Fonts, shaping and glyph drawing with HarfBuzz: any script the fonts know, and emoji as sharp vectors."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import uharfbuzz as hb

from .pixels import over

FONTS = Path(__file__).parent.parent / "fonts"
FILES: dict[str, tuple[str, dict[str, float]]] = {
    "anton": ("Anton-Regular.ttf", {}),
    "bangers": ("Bangers-Regular.ttf", {}),
    "comic": ("ComicNeue-Bold.ttf", {}),
    "fredoka": ("Fredoka.ttf", {"wght": 640}),
    "marker": ("PermanentMarker-Regular.ttf", {}),
    "baloo": ("Baloo2.ttf", {"wght": 700}),
    "pixel": ("PixelifySans.ttf", {"wght": 700}),
    "inter": ("Inter.ttf", {"wght": 700, "opsz": 32}),
    "emoji": ("NotoColorEmoji.ttf", {}),
}
EMOJI_HEIGHT, EMOJI_MIDDLE = 1.13, 0.37
JOINERS = {0x200C, 0x200D, 0xFE0E, 0xFE0F, 0x20E3}


@dataclass(frozen=True)
class Glyph:
    font: str
    gid: int
    x: float  # ems from the start of the run, y up
    y: float
    scale: float = 1.0


class Face:
    def __init__(self, id: str):
        file, axes = FILES[id]
        self.id = id
        self.face = hb.Face(hb.Blob.from_file_path(str(FONTS / file)))
        self.font = hb.Font(self.face)
        if axes:
            self.font.set_variations(axes)
        self.upem = self.face.upem
        cap = self.font.get_glyph_extents(self.font.get_nominal_glyph(ord("H")) or 0)
        self.cap = (cap.y_bearing if cap else 0) / self.upem or 0.7

    def has(self, cp: int) -> bool:
        return bool(self.font.get_nominal_glyph(cp))


_lock = threading.Lock()
_faces: dict[str, Face] = {}


def face(id: str) -> Face:
    with _lock:
        if id not in _faces:
            _faces[id] = Face(id)
        return _faces[id]


def _pick(cp: int, following: int, font: str, current: str | None) -> str:
    if cp in JOINERS or 0xE0020 <= cp <= 0xE007F:
        return current or font
    if chr(cp).isspace():
        return current if current and current != "emoji" else font
    if following in (0xFE0F, 0x20E3) or cp >= 0x1F000:
        if face("emoji").has(cp):
            return "emoji"
    for id in (font, "baloo", "inter", "emoji"):
        if face(id).has(cp):
            return id
    return font


def level(id: str, main: Face) -> tuple[float, float]:
    """Size and lift that make a borrowed letter or an emoji sit level with the chosen font's capitals."""
    if id == main.id:
        return 1.0, 0.0
    if id == "emoji":
        k = main.cap * 1.3 / EMOJI_HEIGHT
        return k, main.cap / 2 - EMOJI_MIDDLE * k
    # Devanagari hangs from its headline with vowel signs above, so it needs less than full height.
    return min(1.25, max(0.8, 0.9 * main.cap / face(id).cap)), 0.0


def runs(text: str, font: str) -> list[tuple[str, str]]:
    """The text cut where the font has to change."""
    out: list[tuple[str, str]] = []
    cps = [ord(c) for c in text]
    current = None
    for i, cp in enumerate(cps):
        f = _pick(cp, cps[i + 1] if i + 1 < len(cps) else 0, font, current)
        if out and out[-1][0] == f:
            out[-1] = (f, out[-1][1] + text[i])
        else:
            out.append((f, text[i]))
        current = f
    return out


@lru_cache(maxsize=4096)
def shape(text: str, font: str, tracking: float = 0.0) -> tuple[tuple[tuple[Glyph, ...], ...], float]:
    """The word as clusters of glyphs, and its width; everything in ems."""
    clusters: list[tuple[Glyph, ...]] = []
    x = 0.0
    main = face(font)
    for id, part in runs(text, font):
        f = face(id)
        k, lift = level(id, main)
        buf = hb.Buffer()
        buf.add_str(part)
        buf.guess_segment_properties()
        hb.shape(f.font, buf, {"kern": True, "liga": tracking == 0})
        last = None
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            g = Glyph(id, info.codepoint, x + k * pos.x_offset / f.upem, lift + k * pos.y_offset / f.upem, k)
            if info.cluster == last and clusters:
                clusters[-1] = (*clusters[-1], g)
            else:
                clusters.append((g,))
                last = info.cluster
            x += k * pos.x_advance / f.upem
            if pos.x_advance:
                x += tracking
    return tuple(clusters), max(0.0, x - tracking)


def draw_mask(glyphs: list[tuple[Glyph, float, float, float]], w: int, h: int) -> np.ndarray:
    """Alpha of the letters. Each item: glyph, x and baseline y in pixels, em size in pixels."""
    pen = hb.RasterDraw()
    for g, x, y, em in glyphs:
        f = face(g.font)
        k = em * g.scale / f.upem
        pen.transform = (k, 0, 0, k, x, h - y)
        pen.draw_glyph(f.font, g.gid)
    pen.extents = hb.RasterExtents(0, 0, w, h, 0)
    image = pen.render()
    if image is None:
        return np.zeros((h, w), np.uint8)
    e = image.extents
    px = np.frombuffer(image.buffer, np.uint8).reshape(e.height, e.stride)[::-1, : e.width]
    return np.ascontiguousarray(px)


@lru_cache(maxsize=256)
def _color_glyph(gid: int, size: int) -> tuple[np.ndarray, int, int]:
    """One emoji as premultiplied RGBA, with its offset from the pen position (x right, y down)."""
    f = face("emoji")
    k = size / f.upem
    e = f.font.get_glyph_extents(gid)
    x0 = int(np.floor(e.x_bearing * k)) - 1
    y1 = int(np.ceil(e.y_bearing * k)) + 1
    w = int(np.ceil(e.width * k)) + 3
    h = int(np.ceil(-e.height * k)) + 3
    pen = hb.RasterPaint()
    pen.transform = (k, 0, 0, k, -x0, h - y1)
    pen.extents = hb.RasterExtents(0, 0, max(w, 1), max(h, 1), 0)
    ok = pen.paint_glyph_or_fail(f.font, gid)
    image = pen.render() if ok else None
    if image is None:
        return np.zeros((1, 1, 4), np.uint8), 0, 0
    ex = image.extents
    px = np.frombuffer(image.buffer, np.uint8).reshape(ex.height, ex.stride // 4, 4)[::-1, : ex.width]
    return cv2.cvtColor(px, cv2.COLOR_BGRA2RGBA), x0, -y1


def draw_emoji(canvas: np.ndarray, g: Glyph, x: float, y: float, em: float) -> None:
    px, dx, dy = _color_glyph(g.gid, max(4, round(em * g.scale)))
    over(canvas, px, round(x) + dx, round(y) + dy)


def emoji_sprite(text: str, width: int) -> np.ndarray | None:
    """An emoji cut to its own edges and `width` pixels wide, or None when the font hasn't got it."""
    clusters, _ = shape(text, "emoji")
    glyphs = [g for c in clusters for g in c if g.gid and g.font == "emoji"]
    if not glyphs:
        return None
    f = face("emoji")
    boxes = [(g, f.font.get_glyph_extents(g.gid)) for g in glyphs]
    boxes = [(g, e) for g, e in boxes if e and e.width]
    if not boxes:
        return None
    left = min(g.x * f.upem + e.x_bearing for g, e in boxes)
    right = max(g.x * f.upem + e.x_bearing + e.width for g, e in boxes)
    top = max(e.y_bearing for _, e in boxes)
    bottom = min(e.y_bearing + e.height for _, e in boxes)
    k = width / (right - left)
    out = np.zeros((max(1, round((top - bottom) * k)) + 2, width + 2, 4), np.uint8)
    for g, _ in boxes:
        draw_emoji(out, g, 1 + (g.x * f.upem - left) * k, 1 + top * k, k * f.upem)
    return out
