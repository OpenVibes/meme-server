"""The server's own stickers, drawn in code so they are sharp at any size. Emoji come from the emoji font."""

from __future__ import annotations

from functools import lru_cache
from typing import Callable

import numpy as np

from . import letters
from .ink import Ink, ellipse, heart, rounded, smooth, star

INK = "#2A1710"
PINK, NOODLE, GREEN, RED, BLUE, WHITE = "#F2A59D", "#FFE08A", "#9CD67A", "#F0524F", "#7CC7F2", "#FFFFFF"


def _shades(p: Ink) -> None:
    lens = [(8, 40), (45, 40), (43, 58), (36, 65), (20, 65), (11, 57)]
    for flip in (False, True):
        pts = smooth([(100 - x if flip else x, y) for x, y in lens], steps=6)
        p.shape(pts, "#1C1512", INK, 4)
    p.line(np.array([[2, 41], [98, 41]]), INK, 8)
    p.line(np.array([[43, 45], [50, 43], [57, 45]]), INK, 6)
    for x in (18, 63):
        p.fill(np.array([[x, 47], [x + 9, 47], [x + 3, 60], [x - 3, 60]]), "#5B4A42")


def _crown(p: Ink) -> None:
    p.shape(np.array([[12, 80], [6, 32], [29, 52], [50, 16], [71, 52], [94, 32], [88, 80]]), NOODLE, INK, 5)
    p.fill(np.array([[13, 70], [87, 70], [87, 78], [13, 78]]), "#F5B93F")
    p.line(np.array([[12, 80], [88, 80]]), INK, 6)
    for x, y, c in ((6, 30, RED), (50, 14, BLUE), (94, 30, GREEN)):
        p.shape(ellipse(x if 8 < x < 92 else (9 if x < 50 else 91), y, 6, 6), c, INK, 4)


def _tears(p: Ink) -> None:
    for x in (27, 73):
        p.shape(smooth([(x - 9, 6), (x + 9, 6), (x + 11, 50), (x + 17, 88), (x, 95), (x - 17, 88), (x - 11, 50)]), BLUE, INK, 4)
        p.line(smooth([(x - 3, 16), (x - 4, 50), (x - 7, 80)], closed=False), "#D5F0FF", 5)


def _sweat(p: Ink) -> None:
    p.shape(smooth([(50, 6), (66, 36), (78, 64), (66, 90), (50, 95), (34, 90), (22, 64), (34, 36)]), BLUE, INK, 5)
    p.line(smooth([(36, 60), (38, 74), (47, 82)], closed=False), "#E9F8FF", 7)


def _anger(p: Ink) -> None:
    for a in (0, 90, 180, 270):
        c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        arc = smooth([(12, -42), (14, -14), (42, -12)], closed=False)
        q = np.column_stack([50 + arc[:, 0] * c - arc[:, 1] * s, 50 + arc[:, 0] * s + arc[:, 1] * c])
        p.line(q, INK, 19)
    for a in (0, 90, 180, 270):
        c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        arc = smooth([(12, -42), (14, -14), (42, -12)], closed=False)
        q = np.column_stack([50 + arc[:, 0] * c - arc[:, 1] * s, 50 + arc[:, 0] * s + arc[:, 1] * c])
        p.line(q, RED, 10)


def _nose(p: Ink) -> None:
    p.shape(ellipse(50, 50, 43, 43), RED, INK, 5)
    p.fill(ellipse(35, 33, 11, 7, turn=-35), "#FFD0CC")


def _blush(p: Ink) -> None:
    for x in (22, 78):
        p.fill(ellipse(x, 50, 20, 13), PINK)
        for d in (-9, 0, 9):
            p.line(np.array([[x + d + 3, 43], [x + d - 3, 57]]), "#D9645C", 3)


def _arrow(p: Ink) -> None:
    body = smooth([(8, 30), (34, 12), (60, 26), (68, 48)], closed=False)
    p.line(body, INK, 21)
    p.shape(np.array([[42, 50], [94, 46], [73, 92]]), RED, INK, 5)
    p.line(np.concatenate([body, [[69, 58]]]), RED, 12)


def _burst(p: Ink) -> None:
    p.shape(star(50, 50, 46, 30, 13, -83), NOODLE, INK, 4)
    p.fill(star(50, 50, 33, 20, 13, -83), "#FFF4CC")


def _heart(p: Ink) -> None:
    p.shape(heart(50, 50, 86), RED, INK, 5)
    p.fill(ellipse(30, 33, 10, 6, turn=-35), "#FFD0CC")


def _sparkles(p: Ink) -> None:
    def twinkle(x: float, y: float, r: float) -> np.ndarray:
        a = np.radians(np.linspace(0, 360, 160, endpoint=False))
        k = r / (np.abs(np.cos(a)) ** 0.55 + np.abs(np.sin(a)) ** 0.55) ** (1 / 0.55)
        return np.column_stack([x + np.cos(a) * k, y + np.sin(a) * k])

    for x, y, r in ((38, 58, 46), (80, 24, 26), (84, 82, 18)):
        p.shape(twinkle(x, y, r), NOODLE, INK, 4)


def _laser(p: Ink) -> None:
    for y, w in ((50, 40), (50, 26), (50, 10)):
        c = {40: "#FF3B30", 26: "#FF8A80", 10: "#FFFFFF"}[w]
        p.fill(np.array([[16, y - w / 4], [100, y - w / 2], [100, y + w / 2], [16, y + w / 4]]), c)
        p.fill(ellipse(18, y, w / 2.2, w / 2.2), c)


def _chopsticks(p: Ink) -> None:
    for a, b in (((8, 20), (92, 66)), ((8, 46), (92, 80))):
        p.line(np.array([a, b]), INK, 13)
    for a, b in (((8, 20), (92, 66)), ((8, 46), (92, 80))):
        p.line(np.array([a, b]), "#D98C5F", 6)


def _bowl(p: Ink) -> None:
    for x in (26, 38, 50, 62, 74):
        p.line(smooth([(x - 5, 46), (x - 6, 36), (x, 30), (x + 6, 36), (x + 5, 46)], closed=False), INK, 11)
        p.line(smooth([(x - 5, 46), (x - 6, 36), (x, 30), (x + 6, 36), (x + 5, 46)], closed=False), NOODLE, 5)
    p.shape(smooth([(6, 46), (94, 46), (86, 70), (68, 88), (32, 88), (14, 70)], steps=10), RED, INK, 5)
    p.fill(np.array([[12, 56], [88, 56], [85, 63], [15, 63]]), WHITE)
    p.line(np.array([[6, 46], [94, 46]]), INK, 6)


def _speech(p: Ink) -> None:
    body = rounded(6, 10, 88, 58, 22)
    low = int(np.flatnonzero((body[:, 1] > 67.9) & (body[:, 0] < 40))[0])
    outline = np.concatenate([body[:low], [[48, 68], [24, 92], [28, 68]], body[low:]])
    p.shape(outline, WHITE, INK, 5)
    for x in (30, 50, 70):
        p.fill(ellipse(x, 40, 6, 6), INK)


DRAWN: dict[str, tuple[str, Callable[[Ink], None]]] = {
    "shades": ("Shades", _shades),
    "crown": ("Crown", _crown),
    "tears": ("Floods of tears", _tears),
    "sweat": ("Sweat drop", _sweat),
    "anger": ("Vein", _anger),
    "nose": ("Clown nose", _nose),
    "blush": ("Blush", _blush),
    "laser": ("Laser", _laser),
    "arrow": ("Arrow", _arrow),
    "burst": ("Bang", _burst),
    "heart": ("Heart", _heart),
    "sparkles": ("Sparkles", _sparkles),
    "chopsticks": ("Chopsticks", _chopsticks),
    "bowl": ("Noodle bowl", _bowl),
    "speech": ("Lost for words", _speech),
}


@lru_cache(maxsize=96)
def draw_sticker(id: str, width: int) -> np.ndarray:
    """A sticker cut to its own edges, `width` pixels wide, premultiplied RGBA."""
    width = max(4, width)
    if id in DRAWN:
        probe = _render(id, 200)
        columns = np.flatnonzero(probe[..., 3].any(0))
        size = round(width * 200 / (columns[-1] - columns[0] + 1))
        px = _render(id, max(8, size))
        rows, columns = np.flatnonzero(px[..., 3].any(1)), np.flatnonzero(px[..., 3].any(0))
        return np.ascontiguousarray(px[rows[0] : rows[-1] + 1, columns[0] : columns[-1] + 1])
    px = letters.emoji_sprite(id, width)
    return px if px is not None else np.zeros((width, width, 4), np.uint8)


def _render(id: str, size: int) -> np.ndarray:
    pen = Ink(size, margin=11)
    DRAWN[id][1](pen)
    return pen.done()


def known(sticker: str) -> bool:
    return sticker in DRAWN or letters.emoji_sprite(sticker, 16) is not None
