"""Text layers: wrapping, fitting and the six styles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import cv2
import numpy as np

from .. import colors
from . import letters
from .ink import rounded
from .letters import Glyph, face
from .pixels import Sprite, blur, grow, over, rgb, tint

Clusters = tuple[tuple[Glyph, ...], ...]

TRACKING = {"classic": 0.014, "neon": 0.03}
PAD_X = {"bar": 0.55, "bubble": 0.75, "label": 0.42}
PAD_Y = {"bar": 0.42, "bubble": 0.55, "label": 0.24}
GAP = {"classic": 0.2, "label": 0.0, "neon": 0.34}
KEEP_LINES = 0.62  # shrink this far before breaking lines the person chose
KEEP_ONE = 0.85  # and this far before breaking a line they didn't
MAX_BLOCK = 0.5  # of the canvas height, for text that wraps


@dataclass
class Word:
    clusters: Clusters
    width: float


@dataclass
class Line:
    words: list[tuple[float, Word]]  # x in ems
    width: float


def _wrap(words: list[Word], space: float, limit: float) -> list[Line]:
    lines: list[Line] = []
    row: list[tuple[float, Word]] = []
    x = 0.0
    for w in words:
        if row and x + space + w.width > limit + 1e-6:
            lines.append(Line(row, x))
            row, x = [], 0.0
        start = x + space if row else 0.0
        row.append((start, w))
        x = start + w.width
    lines.append(Line(row, x))
    return lines


def _balance(words: list[Word], space: float, limit: float) -> list[Line]:
    """The same number of lines, as even in length as they can be."""
    best = _wrap(words, space, limit)
    if len(best) < 2:
        return best
    low, high = max(w.width for w in words), limit
    for _ in range(12):
        mid = (low + high) / 2
        trial = _wrap(words, space, mid)
        if len(trial) == len(best):
            best, high = trial, mid
        else:
            low = mid
    return best


class TextBlock:
    """One text layer laid out for a canvas of `w` x `h` pixels whose top left corner is at (`ox`, `oy`)."""

    def __init__(self, layer: dict[str, Any], w: float, h: float, ox: float = 0, oy: float = 0):
        self.layer = layer
        self.style = layer["style"]
        text = layer["text"].strip("\n")
        if layer["upper"]:
            text = text.upper()
        self.text = text
        font = layer["font"]
        self.tracking = TRACKING.get(self.style, 0.0)
        paragraphs = [
            [Word(*letters.shape(word, font, self.tracking)) for word in line.split()] for line in text.split("\n")
        ]
        self.space = letters.shape(" ", font)[1] or 0.25
        self.box_w = layer["w"] * w
        pad = 2 * PAD_X.get(self.style, 0.0) or 2 * layer["stroke_width"]
        self._metrics(font)
        self.em, self.lines = self._fit(paragraphs, layer["size"] * h, pad, h)
        self.words = sum(len(line.words) for line in self.lines)
        self.clusters = sum(len(word.clusters) for line in self.lines for _, word in line.words)

        em = self.em
        self.pad_x, self.pad_y = PAD_X.get(self.style, 0.0) * em, PAD_Y.get(self.style, 0.0) * em
        self.text_w = max((line.width for line in self.lines), default=0.0) * em
        self.text_h = (len(self.lines) * self.pitch - self.gap) * em
        self.h = self.text_h + 2 * self.pad_y
        self.cx = ox + layer["x"] * w
        self.cy = oy + layer["y"] * h
        if layer["rotate"] % 360 == 0 and self.h < h * 0.97:
            # Growing text stays on the canvas instead of sliding off its edge.
            edge = 0 if self.style == "bar" else h * 0.018
            self.cy = min(max(self.cy, oy + edge + self.h / 2), oy + h - edge - self.h / 2)
        self.cy = float(self.cy)
        self.ink = layer["color"]
        if self.style in ("bar", "bubble", "label") and colors.contrast(layer["color"], layer["box"]) < 1.35:
            self.ink = "#111111" if colors.contrast("#111111", layer["box"]) > 4.5 else "#FFFFFF"

    def _metrics(self, font: str) -> None:
        deva = any("\u0900" <= c <= "\u097f" for c in self.text)
        low = any(c.islower() or c in "gjpqyQ,;()" for c in self.text)
        self.ascent = face(font).cap
        self.descent = 0.22 if low else 0.04
        if deva:
            k = letters.level("baloo", face(font))[0]
            self.ascent, self.descent = max(self.ascent, 0.86 * k), max(self.descent, 0.27 * k)
        self.gap = GAP.get(self.style, 0.16)
        self.pitch = self.ascent + self.descent + self.gap
        if self.style == "label":
            self.pitch += 2 * PAD_Y["label"] * 0.82

    def _fit(self, paragraphs: list[list[Word]], em: float, pad: float, canvas_h: float) -> tuple[float, list[Line]]:
        width = max(self.box_w, 1.0)
        natural = [_wrap(p, self.space, 1e9)[0] for p in paragraphs]
        widest = max(line.width for line in natural)
        if widest == 0:
            return em, natural
        whole = min(em, width / (widest + pad))
        if whole >= em * (KEEP_LINES if len(paragraphs) > 1 else KEEP_ONE):
            return whole, natural
        limit_h = max(MAX_BLOCK * canvas_h, 2.2 * self.pitch * em * 0.5)
        size = em
        longest = max(w.width for p in paragraphs for w in p)
        while True:
            limit = width / size - pad
            if longest <= limit:
                lines = [line for p in paragraphs for line in _balance(p, self.space, limit)]
                if (len(lines) * self.pitch - self.gap) * size <= limit_h or size < 5:
                    return size, lines
            elif size < em * 0.4:
                paragraphs = [[piece for w in p for piece in _split(w, limit)] for p in paragraphs]
                longest = max(w.width for p in paragraphs for w in p)
                if longest > limit:
                    return width / (longest + pad), [line for p in paragraphs for line in _wrap(p, self.space, longest)]
                continue
            size *= 0.95

    # ------------------------------------------------------------ drawing

    def _left(self, line: Line, inner: float) -> float:
        """Where a line starts, from the centre of the block."""
        width = line.width * self.em
        align = self.layer["align"]
        if align == "left":
            return -inner / 2
        return inner / 2 - width if align == "right" else -width / 2

    def _inner(self) -> float:
        return self.text_w if self.style == "bubble" else self.box_w - 2 * self.pad_x

    def _glyphs(
        self, k: float, x0: float, y0: float, shown: int | None, word_scale: Callable[[int], float] | None
    ) -> list[tuple[Glyph, float, float, float]]:
        out = []
        seen = index = 0
        em = self.em * k
        for i, line in enumerate(self.lines):
            base = -self.text_h / 2 + (i * self.pitch + self.ascent) * self.em
            left = self._left(line, self._inner())
            for x, word in line.words:
                scale = 1.0 if word_scale is None else word_scale(index)
                index += 1
                mid_x = (left + (x + word.width / 2) * self.em) * k - x0
                mid_y = (base - self.ascent * self.em / 2) * k - y0
                for cluster in word.clusters:
                    seen += 1
                    if (shown is not None and seen > shown) or scale <= 0.01:
                        continue
                    for g in cluster:
                        gx = (left + (x + g.x) * self.em) * k - x0
                        gy = (base - g.y * self.em) * k - y0
                        out.append((g, mid_x + (gx - mid_x) * scale, mid_y + (gy - mid_y) * scale, em * scale))
        return out

    def caret(self, shown: int) -> tuple[float, float]:
        """Where the next letter goes, from the centre of the block: x and the baseline."""
        seen = 0
        x, y = self._left(self.lines[0], self._inner()), -self.text_h / 2 + self.ascent * self.em
        for i, line in enumerate(self.lines):
            base = -self.text_h / 2 + (i * self.pitch + self.ascent) * self.em
            left = self._left(line, self._inner())
            for start, word in line.words:
                for j, _ in enumerate(word.clusters):
                    if seen == shown:
                        return x, y
                    seen += 1
                    x = left + (start + word.width * (j + 1) / len(word.clusters)) * self.em
                    y = base
        return x, y

    def sprite(
        self,
        density: float = 1.0,
        shown: int | None = None,
        word_scale: Callable[[int], float] | None = None,
        rainbow: float | None = None,
        caret: bool = False,
    ) -> Sprite:
        em = self.em
        margin = em * (0.95 if self.style == "neon" else 0.55 if self.style == "bubble" else 0.3) + 3
        margin += self.layer["stroke_width"] * em
        if word_scale is not None:
            margin += em * 0.3
        half_w = max(self.box_w if self.style == "bar" else 0, self.text_w + 2 * self.pad_x) / 2 + margin
        if self.layer["align"] != "center":
            half_w = max(half_w, self.box_w / 2 + margin)
        half_h = self.h / 2 + margin + (em * 0.8 if self.style == "bubble" else 0)
        # An even size keeps the centre on a pixel edge, so still text is never resampled.
        w, h = 2 * int(np.ceil(half_w * density)), 2 * int(np.ceil(half_h * density))
        x0, y0 = -w / 2, -h / 2
        out = np.zeros((h, w, 4), np.uint8)
        self._behind(out, density, x0, y0)

        glyphs = self._glyphs(density, x0, y0, shown, word_scale)
        mask = letters.draw_mask([g for g in glyphs if g[0].font != "emoji"], w, h)
        if caret:
            cx, cy = self.caret(shown or 0)
            left = round((cx + 0.05 * em) * density - x0)
            top, bottom = round((cy - self.ascent * em) * density - y0), round(cy * density - y0)
            cv2.rectangle(mask, (left, top), (left + max(2, round(0.07 * em * density)), bottom), 255, -1)
        self._letters(out, mask, em * density, rainbow)
        for g, x, y, size in glyphs:
            if g.font == "emoji":
                letters.draw_emoji(out, g, x, y, size)
        return Sprite(out, self.cx, self.cy, density, self.layer["opacity"], self.layer["rotate"])

    def _letters(self, out: np.ndarray, mask: np.ndarray, em: float, rainbow: float | None) -> None:
        layer = self.layer
        if self.style == "neon":
            glow = np.zeros_like(out)
            for sigma, strength in ((0.3, 1.0), (0.11, 0.9)):
                over(glow, tint(cv2.convertScaleAbs(blur(mask, sigma * em), alpha=1.35 * strength), self.ink))
            over(out, glow)
            over(out, _fill(grow(mask, 0.022 * em), self.ink, rainbow))
            r, g, b = (round(c + (255 - c) * 0.82) for c in rgb(self.ink))
            thin = cv2.erode(mask, np.ones((3, 3), np.uint8), iterations=max(1, round(0.018 * em)) if em > 34 else 0)
            over(out, tint(thin, f"#{r:02X}{g:02X}{b:02X}"))
            return
        if self.style in ("classic", "plain") and layer["stroke_width"] > 0:
            over(out, tint(grow(mask, layer["stroke_width"] * em), layer["stroke"]))
        elif self.style == "plain":  # a soft halo, or white words vanish on a white wall
            halo = blur(grow(mask, 0.03 * em), 0.075 * em)
            shade = "#000000" if colors.contrast(self.ink, "#000000") > colors.contrast(self.ink, "#FFFFFF") else "#FFFFFF"
            over(out, tint(cv2.convertScaleAbs(halo, alpha=0.62), shade))
        over(out, _fill(mask, self.ink, rainbow))

    def _behind(self, out: np.ndarray, k: float, x0: float, y0: float) -> None:
        if self.style not in ("bar", "bubble", "label") or not self.words:
            return
        fine = 2
        em = self.em
        mask = np.zeros((out.shape[0] * fine, out.shape[1] * fine), np.uint8)

        def poly(points: np.ndarray) -> None:
            p = (points * k - np.array([x0, y0])) * fine
            cv2.fillPoly(mask, [np.round(p * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)

        if self.style == "bar":
            x, y = round(self.box_w * k) / k, round(self.h * k) / k
            poly(np.array([[-x / 2, -y / 2], [x / 2, -y / 2], [x / 2, y / 2], [-x / 2, y / 2]]))
        elif self.style == "bubble":
            bw, bh = self.text_w + 2 * self.pad_x, self.h
            poly(rounded(-bw / 2, -bh / 2, bw, bh, min(1.1 * em, bh / 2)))
            if self.layer["tail"] != "none":
                side = -1 if self.layer["tail"] == "left" else 1
                root, reach = side * bw * 0.22, side * (bw * 0.22 + 0.55 * em)
                t = np.linspace(0, 1, 16)[:, None]
                tip = np.array([reach, bh / 2 + 0.72 * em])
                a, b = np.array([root - side * 0.42 * em, bh / 2 - 2]), np.array([root + side * 0.32 * em, bh / 2 - 2])
                ca, cb = np.array([root - side * 0.05 * em, bh / 2 + 0.5 * em]), np.array([root + side * 0.3 * em, bh / 2 + 0.3 * em])
                one = (1 - t) ** 2 * a + 2 * t * (1 - t) * ca + t**2 * tip
                two = (1 - t) ** 2 * tip + 2 * t * (1 - t) * cb + t**2 * b
                poly(np.concatenate([one, two]))
        else:
            widths = [line.width * em + 2 * self.pad_x for line in self.lines]
            for i in range(1, len(widths)):  # nearly equal lines share one width, so no slivers show
                if abs(widths[i] - widths[i - 1]) < 0.9 * em:
                    widths[i] = widths[i - 1] = max(widths[i], widths[i - 1])
            for i, (line, bw) in enumerate(zip(self.lines, widths)):
                middle = self._left(line, self._inner()) + line.width * em / 2
                if self.layer["align"] == "left":
                    middle = self._left(line, self._inner()) - self.pad_x + bw / 2
                elif self.layer["align"] == "right":
                    middle = self._left(line, self._inner()) + line.width * em + self.pad_x - bw / 2
                top = -self.text_h / 2 + i * self.pitch * em - self.pad_y
                height = (self.ascent + self.descent) * em + 2 * self.pad_y
                if i < len(self.lines) - 1:
                    height = self.pitch * em + self.pad_y
                x1, x2, bottom = middle - bw / 2, middle + bw / 2, top + height
                poly(np.array([[x1, top], [x2, top], [x2, bottom], [x1, bottom]]))
            soft = cv2.GaussianBlur(mask, (0, 0), 0.13 * em * k * fine)
            mask = np.clip((soft.astype(np.float32) - 127.5) * max(1.0, 0.1 * em * k) + 127.5, 0, 255).astype(np.uint8)
        mask = cv2.resize(mask, (out.shape[1], out.shape[0]), interpolation=cv2.INTER_AREA)
        if self.style == "bubble" and self.layer["stroke_width"] > 0:
            over(out, tint(grow(mask, self.layer["stroke_width"] * em * k), self.layer["stroke"]))
        over(out, tint(mask, self.layer["box"]))


def _split(word: Word, limit: float) -> list[Word]:
    """A word too long for its line, cut between letters."""
    if word.width <= limit or len(word.clusters) < 2:
        return [word]
    out: list[Word] = []
    row: list[tuple[Glyph, ...]] = []
    start = 0.0
    edges = [c[0].x for c in word.clusters[1:]] + [word.width]
    for cluster, end in zip(word.clusters, edges):
        if row and end - start > limit:
            out.append(Word(tuple(row), cluster[0].x - start))
            row, start = [], cluster[0].x
        row.append(tuple(Glyph(g.font, g.gid, g.x - start, g.y, g.scale) for g in cluster))
    out.append(Word(tuple(row), word.width - start))
    return out


def _fill(mask: np.ndarray, color: str, rainbow: float | None) -> np.ndarray:
    if rainbow is None:
        return tint(mask, color)
    h, w = mask.shape
    x = (np.arange(w, dtype=np.float32) / max(h, w) * 0.9 - rainbow) % 1
    hsv = np.dstack([x * 360, np.full_like(x, 0.62), np.ones_like(x)]).astype(np.float32)
    row = (cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB) * 255).astype(np.uint8)
    out = cv2.merge([np.broadcast_to(row[0, :, c], (h, w)).copy() for c in range(3)] + [mask])
    out[..., :3] = cv2.multiply(out[..., :3], cv2.merge([mask] * 3), scale=1 / 255)
    return out
