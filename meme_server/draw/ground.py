"""Backgrounds: flat colour, gradient, eight patterns, a blurred copy or another picture."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .ink import heart
from .pixels import blur, rgb, scale_to, smoothstep


def _mix(a: str, b: str, t: np.ndarray) -> np.ndarray:
    """From colour a (t = 0) to b (t = 1), as RGB uint8."""
    t = t.astype(np.float32)[..., None]
    return (np.array(rgb(a), np.float32) * (1 - t) + np.array(rgb(b), np.float32) * t + 0.5).astype(np.uint8)


def _shade(color: str, k: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(c * k))):02X}" for c in rgb(color))


def cover(px: np.ndarray, w: int, h: int, zoom: float = 1.0) -> np.ndarray:
    """The middle of a picture, filling w x h."""
    sh, sw = px.shape[:2]
    k = max(w / sw, h / sh) * zoom
    cw, ch = min(sw, max(1, round(w / k))), min(sh, max(1, round(h / k)))
    x, y = (sw - cw) // 2, (sh - ch) // 2
    return scale_to(px[y : y + ch, x : x + cw], w, h)


def blurred(px: np.ndarray, w: int, h: int, amount: float = 0.6) -> np.ndarray:
    """A soft, slightly darker copy of the picture behind the real one."""
    small_w, small_h = max(8, w // 4), max(8, h // 4)
    small = cover(px[..., :3], small_w, small_h, 1.12)
    small = blur(small.astype(np.float32), (0.01 + 0.055 * amount) * min(small_w, small_h))
    grey = small.mean(2, keepdims=True)
    small = (grey + (small - grey) * 1.3) * (0.97 - 0.16 * amount)
    return np.clip(cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC), 0, 255).astype(np.uint8)


def gradient(w: int, h: int, color: str, color2: str, angle: float) -> np.ndarray:
    a = np.radians(angle)
    dx, dy = np.cos(a), np.sin(a)
    x = (np.arange(w, dtype=np.float32) + 0.5 - w / 2) * dx
    y = (np.arange(h, dtype=np.float32) + 0.5 - h / 2) * dy
    span = abs(w * dx) + abs(h * dy)
    t = (x[None, :] + y[:, None]) / span + 0.5
    # A breath of noise hides the steps an 8-bit gradient shows on a phone.
    t = t + np.random.default_rng(3).normal(0, 0.0016, (h, w)).astype(np.float32)
    return _mix(color, color2, np.clip(t, 0, 1))


def _grid(w: int, h: int, turn: float = 0) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = x + 0.5 - w / 2, y + 0.5 - h / 2
    if turn:
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        return x * c - y * s, x * s + y * c
    return x, y


def _edge(d: np.ndarray) -> np.ndarray:
    """Coverage from a signed distance in pixels (inside = positive)."""
    return np.clip(d + 0.5, 0, 1)


def pattern(kind: str, w: int, h: int, color: str, color2: str, amount: float) -> np.ndarray:
    u = min(w, h)
    size = 0.7 + 0.6 * amount
    if kind == "dots":
        cell = u * 0.085 * size
        x, y = _grid(w, h, 45)
        d = np.hypot((x % cell) - cell / 2, (y % cell) - cell / 2)
        return _mix(color, color2, _edge(cell * 0.29 - d))
    if kind == "checks":
        cell = u * 0.11 * size
        x, y = _grid(w, h)
        ax = np.abs((x / cell) % 2 - 1) - 0.5
        ay = np.abs((y / cell) % 2 - 1) - 0.5
        px, py = np.clip(ax * cell, -0.5, 0.5), np.clip(ay * cell, -0.5, 0.5)
        return _mix(color, color2, 0.5 + 2 * px * py)
    if kind == "rays":
        x, y = _grid(w, h)
        n = 14
        r = np.hypot(x, y) + 1e-3
        a = np.arctan2(y, x) / (2 * np.pi) * n + 0.25
        d = (np.abs((a % 1) - 0.5) - 0.25) * r * 2 * np.pi / n
        rays = _mix(color, color2, _edge(d))
        light = 1 + 0.1 * (1 - np.clip(r / (0.6 * np.hypot(w, h)), 0, 1))
        return np.clip(rays * light[..., None], 0, 255).astype(np.uint8)
    if kind == "stripes":
        cell = u * 0.1 * size
        x, _ = _grid(w, h, 45)
        return _mix(color, color2, _edge((np.abs((x / cell) % 1 - 0.5) - 0.25) * cell))
    if kind == "halftone":
        cell = u * 0.034 * size
        x, y = _grid(w, h, 45)
        fall = (np.arange(h, dtype=np.float32)[:, None] / h) ** 1.2
        radius = cell * 0.74 * fall
        d = np.hypot((x % cell) - cell / 2, (y % cell) - cell / 2)
        return _mix(color, color2, _edge(radius - d))
    if kind == "hearts":
        return _hearts(w, h, u * 0.15 * size, color, color2)
    if kind == "paper":
        return _paper(w, h, u, color, color2, amount)
    return _noodles(w, h, u * size, color, color2)


def _hearts(w: int, h: int, cell: float, color: str, color2: str) -> np.ndarray:
    fine = 2
    mask = np.zeros((h * fine, w * fine), np.uint8)
    rows = int(h / (cell * 0.86)) + 3
    for j in range(rows):
        for i in range(int(w / cell) + 3):
            x = (i - 0.5 + (j % 2) / 2) * cell
            y = (j - 0.5) * cell * 0.86
            big = 0.56 if (i + j) % 3 else 0.42
            pts = heart(0, 0, cell * big)
            a = np.radians(-10 if (i * 2 + j) % 2 else 10)
            turned = np.column_stack([pts[:, 0] * np.cos(a) - pts[:, 1] * np.sin(a) + x, pts[:, 0] * np.sin(a) + pts[:, 1] * np.cos(a) + y])
            cv2.fillPoly(mask, [np.round(turned * fine * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    return _mix(color, color2, cv2.resize(mask, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255)


def _paper(w: int, h: int, u: int, color: str, color2: str, amount: float) -> np.ndarray:
    rng = np.random.default_rng(11)
    field = np.zeros((h, w), np.float32)
    for cells, weight in ((5, 0.5), (17, 0.35), (60, 0.3)):
        gw, gh = max(2, round(cells * w / u)), max(2, round(cells * h / u))
        field += weight * cv2.resize(rng.normal(0, 1, (gh, gw)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    fibre = cv2.resize(rng.normal(0, 1, (max(2, round(700 * h / u)), max(2, round(150 * w / u)))).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    t = 0.2 + 0.1 * field + 0.07 * fibre
    x, y = _grid(w, h)
    t += 0.22 * smoothstep(np.maximum(np.abs(x) / w, np.abs(y) / h) * 2, 0.62, 1.05)
    return _mix(color, color2, np.clip(t * (0.35 + 1.0 * amount), 0, 1))


def _noodles(w: int, h: int, u: float, color: str, color2: str) -> np.ndarray:
    """Rows of wavy instant noodles with ink edges on a broth-coloured ground."""
    pitch = u * 0.05
    wave = u * 0.15
    x, y = _grid(w, h, -14)
    lift = u * 0.026
    # Bundles of strands lean against each other, each with its own phase.
    bundle = np.floor(y / (pitch * 5))
    phase = bundle * 2.1
    bend = np.sin(x / wave * 2 * np.pi + phase) * lift + np.sin(x / wave * np.pi + phase * 1.7) * lift * 0.5
    row = (y + bend) / pitch
    d = np.abs(row % 1 - 0.5) * pitch
    slope = np.sqrt(1 + (lift * 2 * np.pi / wave * np.cos(x / wave * 2 * np.pi + phase)) ** 2)
    d = d / slope
    body = _edge(pitch * 0.36 - d)
    line = _edge(pitch * 0.46 - d)
    shine = _edge(pitch * 0.09 - np.abs((row % 1 - 0.36) * pitch) / slope) * 0.55
    ink = _shade(color, 0.42)
    out = _mix(color, ink, line).astype(np.float32)
    noodle = np.array(rgb(color2), np.float32)
    out += (noodle - out) * body[..., None]
    out += (np.array([255, 250, 232], np.float32) - out) * (shine * body)[..., None]
    return out.astype(np.uint8)


def background(spec: dict[str, Any], w: int, h: int, picture: np.ndarray | None) -> np.ndarray | None:
    """RGB for kinds that fill the canvas themselves; None for `none` and `transparent`."""
    kind = spec["kind"]
    if kind == "color":
        return np.full((h, w, 3), rgb(spec["color"]), np.uint8)
    if kind == "gradient":
        return gradient(w, h, spec["color"], spec["color2"], spec["angle"])
    if kind == "pattern":
        return pattern(spec["pattern"], w, h, spec["color"], spec["color2"], spec["amount"])
    if kind == "blur" and picture is not None:
        return blurred(picture, w, h, spec["amount"])
    if kind == "picture" and picture is not None:
        return cover(picture[..., :3], w, h)
    return None
