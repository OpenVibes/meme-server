"""A tiny pen for shapes drawn in code: smooth outlines, flat fills, clean edges at any size."""

from __future__ import annotations

import cv2
import numpy as np

from .pixels import rgb

FINE = 4  # sub-pixels per pixel
SHIFT = 4


class Ink:
    """Draws in a 0..100 square, with `margin` units of room around it, onto a clear picture of `size` pixels."""

    def __init__(self, size: int, margin: float = 0):
        self.w = self.h = size
        self.margin = margin
        self.k = size * FINE / (100 + 2 * margin)
        self.px = np.zeros((self.h * FINE, self.w * FINE, 4), np.uint8)

    def _ints(self, points: np.ndarray) -> np.ndarray:
        return np.round((np.asarray(points, dtype=float) + self.margin) * self.k * (1 << SHIFT)).astype(np.int32)

    def fill(self, points: np.ndarray, color: str) -> Ink:
        cv2.fillPoly(self.px, [self._ints(points)], (*rgb(color), 255), cv2.LINE_AA, SHIFT)
        return self

    def line(self, points: np.ndarray, color: str, width: float, closed: bool = False) -> Ink:
        t = max(1, round(width * self.k))
        cv2.polylines(self.px, [self._ints(points)], closed, (*rgb(color), 255), t, cv2.LINE_AA, SHIFT)
        return self

    def shape(self, points: np.ndarray, fill: str, ink: str = "#2A1710", width: float = 5) -> Ink:
        return self.fill(points, fill).line(points, ink, width, closed=True)

    def done(self) -> np.ndarray:
        """Premultiplied RGBA."""
        a = self.px[..., 3:].astype(np.float32) / 255
        flat = np.dstack([self.px[..., :3] * a, self.px[..., 3]])
        return np.round(cv2.resize(flat, (self.w, self.h), interpolation=cv2.INTER_AREA)).astype(np.uint8)


def smooth(points: list[tuple[float, float]], closed: bool = True, steps: int = 14) -> np.ndarray:
    """A curve through the points (centripetal enough for drawing)."""
    p = np.array(points, dtype=float)
    n = len(p)
    get = (lambda i: p[i % n]) if closed else (lambda i: p[min(max(i, 0), n - 1)])
    t = np.linspace(0, 1, steps, endpoint=False)[:, None]
    out = []
    for i in range(n if closed else n - 1):
        a, b, c, d = get(i - 1), get(i), get(i + 1), get(i + 2)
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    if not closed:
        out.append(p[-1:])
    return np.concatenate(out)


def ellipse(cx: float, cy: float, rx: float, ry: float, start: float = 0, end: float = 360, turn: float = 0) -> np.ndarray:
    a = np.radians(np.linspace(start, end, 72, endpoint=abs(end - start) < 360))
    x, y = np.cos(a) * rx, np.sin(a) * ry
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    return np.column_stack([cx + x * c - y * s, cy + x * s + y * c])


def rounded(x: float, y: float, w: float, h: float, r: float) -> np.ndarray:
    r = min(r, w / 2, h / 2)
    corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)]
    out = []
    for cx, cy, a in corners:
        t = np.radians(np.linspace(a, a + 90, 12))
        out.append(np.column_stack([cx + np.cos(t) * r, cy + np.sin(t) * r]))
    return np.concatenate(out)


def star(cx: float, cy: float, outer: float, inner: float, points: int, turn: float = -90) -> np.ndarray:
    a = np.radians(turn + np.arange(points * 2) * 180 / points)
    r = np.where(np.arange(points * 2) % 2 == 0, outer, inner)
    return np.column_stack([cx + np.cos(a) * r, cy + np.sin(a) * r])


def heart(cx: float, cy: float, size: float) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, 80, endpoint=False)
    x = 16 * np.sin(t) ** 3
    y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    return np.column_stack([cx + x * size / 32, cy + (y - 2.5) * size / 32])
