"""Shared pixel work. Pictures travel as premultiplied RGBA uint8; effects see straight RGB plus alpha."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


def rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def premultiply(px: np.ndarray) -> np.ndarray:
    """RGB or straight RGBA to premultiplied RGBA."""
    if px.shape[2] == 3:
        return cv2.cvtColor(px, cv2.COLOR_RGB2RGBA)
    a = px[..., 3]
    out = cv2.multiply(px, cv2.merge([a, a, a, a]), scale=1 / 255)
    out[..., 3] = a
    return out


def straight(px: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Premultiplied RGBA to (straight RGB, alpha)."""
    a = px[..., 3]
    if a.min() == 255:
        return cv2.cvtColor(px, cv2.COLOR_RGBA2RGB), a
    d = cv2.max(a, 1)
    return cv2.divide(cv2.cvtColor(px, cv2.COLOR_RGBA2RGB), cv2.merge([d, d, d]), scale=255), a


def join(color: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    return premultiply(np.dstack([color, alpha]))


def tint(mask: np.ndarray, color: str) -> np.ndarray:
    """A single colour through an alpha mask, premultiplied."""
    r, g, b = rgb(color)
    return cv2.merge([cv2.convertScaleAbs(mask, alpha=c / 255) if c < 255 else mask for c in (r, g, b)] + [mask])


def over(dst: np.ndarray, src: np.ndarray, x: int = 0, y: int = 0, opacity: float = 1.0) -> None:
    """Put a premultiplied picture on another one, in place, clipped to its edges."""
    h, w = src.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x0 >= x1 or y0 >= y1 or opacity <= 0:
        return
    s = src[y0 - y : y1 - y, x0 - x : x1 - x]
    if opacity < 1:
        s = cv2.convertScaleAbs(s, alpha=opacity)
    a = s[..., 3]
    d = dst[y0:y1, x0:x1]
    if a.min() == 255:
        d[:] = s
        return
    rest = cv2.bitwise_not(a)
    d[:] = cv2.add(s, cv2.multiply(d, cv2.merge([rest] * 4), scale=1 / 255))


def outside_distance(mask: np.ndarray) -> np.ndarray:
    """How far each pixel is from the shape, in pixels."""
    return cv2.distanceTransform(np.where(mask > 127, 0, 255).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)


def grow(mask: np.ndarray, radius: float) -> np.ndarray:
    """The shape made fatter by `radius` pixels, with a clean edge."""
    if radius <= 0:
        return mask
    big = cv2.resize(mask, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
    d = outside_distance(big)
    fat = np.clip((radius * 2 + 0.5 - d) * 255, 0, 255).astype(np.uint8)
    return cv2.max(cv2.resize(fat, (mask.shape[1], mask.shape[0]), interpolation=cv2.INTER_AREA), mask)


def blur(px: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur that stays quick for large radii by working on a smaller copy."""
    if sigma < 0.3:
        return px
    k = max(1, int(sigma / 4))
    if k > 1:
        h, w = px.shape[:2]
        small = cv2.resize(px, (max(1, w // k), max(1, h // k)), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), sigma / k, borderType=cv2.BORDER_REFLECT)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC if px.dtype != np.uint8 else cv2.INTER_LINEAR)
    return cv2.GaussianBlur(px, (0, 0), sigma, borderType=cv2.BORDER_REFLECT)


def scale_to(px: np.ndarray, w: int, h: int) -> np.ndarray:
    sh, sw = px.shape[:2]
    if (sw, sh) == (w, h):
        return px
    smaller = w * h < sw * sh
    return cv2.resize(px, (w, h), interpolation=cv2.INTER_AREA if smaller else cv2.INTER_CUBIC)


def smoothstep(x: np.ndarray, low: float, high: float) -> np.ndarray:
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


@dataclass
class Sprite:
    """A drawn layer: its pixels, how many of them make one canvas pixel, and where it belongs."""

    px: np.ndarray  # premultiplied RGBA
    cx: float
    cy: float
    density: float = 1.0
    opacity: float = 1.0
    rotate: float = 0.0

    @property
    def size(self) -> tuple[float, float]:
        return self.px.shape[1] / self.density, self.px.shape[0] / self.density


def draw(
    canvas: np.ndarray,
    s: Sprite,
    dx: float = 0,
    dy: float = 0,
    sx: float = 1,
    sy: float = 1,
    rot: float = 0,
    pivot: tuple[float, float] = (0, 0),
    opacity: float = 1,
) -> None:
    """Draw a sprite moved, stretched and turned about `pivot` (canvas pixels from its centre)."""
    rot_all = s.rotate + rot
    opacity *= s.opacity
    if min(abs(sx), abs(sy)) < 0.004 or opacity <= 0:
        return
    h, w = s.px.shape[:2]
    if s.density == 1 and sx == 1 and sy == 1 and rot_all % 360 == 0:
        over(canvas, s.px, round(s.cx + dx - w / 2), round(s.cy + dy - h / 2), opacity)
        return
    px, density = s.px, s.density
    while min(abs(sx), abs(sy)) / density < 0.5 and min(px.shape[:2]) > 8:
        px = cv2.resize(px, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        density = s.density * px.shape[1] / w
    h, w = px.shape[:2]

    def turn(deg: float) -> np.ndarray:
        c, n = np.cos(np.radians(deg)), np.sin(np.radians(deg))
        return np.array([[c, -n], [n, c]])

    # Own rotation first (about the centre), then the motion's stretch and turn about the pivot.
    p = np.array(pivot, dtype=float)
    m = turn(rot) @ np.diag([sx, sy]) @ turn(s.rotate) / density
    centre = np.array([s.cx + dx, s.cy + dy]) + p - turn(rot) @ np.diag([sx, sy]) @ p
    t = centre - m @ np.array([w / 2, h / 2])
    corners = (m @ np.array([[0, w, w, 0], [0, 0, h, h]], dtype=float)).T + t
    x0, y0 = np.floor(corners.min(0)).astype(int) - 1
    x1, y1 = np.ceil(corners.max(0)).astype(int) + 1
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, canvas.shape[1]), min(y1, canvas.shape[0])
    if x0 >= x1 or y0 >= y1:
        return
    # A clear border makes the turned edge soft instead of jagged.
    framed = cv2.copyMakeBorder(px, 2, 2, 2, 2, cv2.BORDER_CONSTANT)
    shift = t - m @ np.array([2.0, 2.0]) - np.array([x0, y0]) + (m @ np.array([0.5, 0.5]) - 0.5)
    piece = cv2.warpAffine(
        framed, np.column_stack([m, shift]), (int(x1 - x0), int(y1 - y0)), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0)
    )
    over(canvas, piece, int(x0), int(y0), opacity)
