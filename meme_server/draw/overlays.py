"""Things in the air: steam, confetti, sparkles, speed lines, snow. Every part returns to where it began when the phase does."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .pixels import blur, over, rgb

TAU = 2 * math.pi
PARTY = [rgb(c) for c in ("#FF5D73", "#FFC93C", "#4CC9F0", "#7AE582", "#B388FF", "#FF9F45", "#FFFFFF")]


@dataclass
class Air:
    w: int
    h: int
    unit: float
    a: float
    seconds: float
    box: tuple[float, float, float, float]  # the subject: left, top, width, height
    once: Callable[[Any, Callable[[], Any]], Any]
    light: float  # how bright the picture is, 0..255


def _points(points: np.ndarray) -> np.ndarray:
    return np.round(points * 16).astype(np.int32)


def _shape(canvas: np.ndarray, points: np.ndarray, color: tuple[int, int, int]) -> None:
    cv2.fillPoly(canvas, [_points(points)], (*color, 255), cv2.LINE_AA, 4)


def steam(canvas: np.ndarray, p: float, air: Air) -> None:
    """Soft curls that rise from the subject, bend, widen and fade."""
    k = min(1.0, 340 / air.unit)  # steam has no detail, so a smaller sheet will do
    w, h, u = max(2, round(air.w * k)), max(2, round(air.h * k)), air.unit * k
    left, top, bw, bh = (v * k for v in air.box)
    y1 = top + bh * 0.3
    y0 = max(-0.05 * u, y1 - max(0.75 * u, bh * 0.3 + 0.42 * u))
    rows = np.arange(h, dtype=np.float32)
    up = (y1 - rows) / (y1 - y0)  # 0 where it starts, 1 where it is gone
    x = np.arange(w, dtype=np.float32)[None]
    fade = np.clip(up / 0.22, 0, 1) * np.clip((1 - up) / 0.6, 0, 1) ** 1.1
    sheet = np.zeros((h, w), np.float32)
    n = 3 + round(3 * air.a)
    for i in range(n):
        at = left + bw * (0.5 + (i - (n - 1) / 2) / n * 0.72)
        turn = i * 0.85  # neighbours sway nearly together, so the curls don't cross
        bend = u * (0.018 + 0.07 * np.clip(up, 0, 1)) * np.sin(TAU * (up * 1.25 - p) + turn)
        bend += u * 0.03 * np.clip(up, 0, 1) * np.sin(TAU * (up * 0.6 - p) + turn * 1.7)
        thick = u * (0.017 + 0.045 * np.clip(up, 0, 1))
        puff = 0.62 + 0.38 * np.sin(TAU * (up * 1.8 - 2 * p) + turn * 0.9)
        d = (x - (at + bend)[:, None]) / thick[:, None]
        sheet += np.exp(-d * d) * (fade * puff)[:, None]
    a = np.clip(1 - np.exp(-1.7 * sheet), 0, 1) * (0.68 + 0.3 * air.a)
    a = cv2.resize(a, (air.w, air.h), interpolation=cv2.INTER_CUBIC)
    white = np.clip(a * 255, 0, 255).astype(np.uint8)
    # A little shade round it, or white steam disappears on a white wall.
    shade = cv2.convertScaleAbs(blur(white, air.unit * 0.012), alpha=0.3)
    dark = np.zeros_like(canvas)
    dark[..., 3] = shade
    over(canvas, dark)
    over(canvas, cv2.merge([white, white, white, white]))


def confetti(canvas: np.ndarray, p: float, air: Air) -> None:
    rng = np.random.default_rng(21)
    n = round((26 + 95 * air.a) * max(1, air.w * air.h / air.unit**2 * 0.8))
    for _ in range(n):
        x, start, near, turn, kind = rng.uniform(0, 1), rng.uniform(0, 1), rng.uniform(0.6, 1.35), rng.uniform(0, TAU), rng.random()
        falls, flips, sway = 1 + int(near > 1.05), rng.integers(1, 4), rng.uniform(0.01, 0.05)
        color = PARTY[rng.integers(len(PARTY))]
        size = air.unit * 0.013 * near
        cy = ((start + p * falls) % 1) * (air.h + 8 * size) - 4 * size
        cx = x * air.w + air.unit * sway * math.sin(TAU * p * flips + turn)
        flat = math.cos(TAU * p * flips + turn * 1.3)  # seen edge-on as it turns over
        angle = turn + 0.7 * math.sin(TAU * p + turn)
        if flat < 0:
            color = tuple(round(c * 0.72) for c in color)
        if kind < 0.6:
            pts = np.array([(-1, -1.7), (1, -1.7), (1, 1.7), (-1, 1.7)])
        elif kind < 0.82:
            t = np.linspace(0, TAU, 14, endpoint=False)
            pts = np.stack([np.cos(t), np.sin(t)], 1) * 1.25
        else:  # a curl of paper ribbon
            t = np.linspace(-1, 1, 9)
            mid = np.stack([np.sin(t * 5 + TAU * p * flips) * 0.8, t * 3.6], 1)
            pts = np.concatenate([mid - (0.42, 0), mid[::-1] + (0.42, 0)])
        pts = pts * size * np.array([max(0.12, abs(flat)) if kind < 0.82 else 1, 1])
        c, s = math.cos(angle), math.sin(angle)
        _shape(canvas, pts @ np.array([[c, s], [-s, c]]) + (cx, cy), color)


def _twinkle(size: int) -> np.ndarray:
    """A four-pointed star with a soft halo, white in the middle."""
    r = size // 2
    y, x = np.mgrid[-r : r + 1, -r : r + 1].astype(np.float32) / r
    d = np.abs(x) ** 0.55 + np.abs(y) ** 0.55
    body = np.clip((1 - d) * r * 0.35, 0, 1)
    halo = np.clip(1 - np.hypot(x, y), 0, 1) ** 2.4 * 0.55
    a = np.maximum(body, halo)
    warm = 1 - body
    return np.dstack([a * 255, a * (255 - 18 * warm), a * (255 - 120 * warm), a * 255]).astype(np.uint8)


def sparkle(canvas: np.ndarray, p: float, air: Air) -> None:
    rng = np.random.default_rng(8)
    left, top, bw, bh = air.box
    for i in range(round(9 + 26 * air.a)):
        t = rng.uniform(0, TAU)
        out = rng.uniform(0.78, 1.25)
        x = left + bw / 2 + math.cos(t) * bw / 2 * out
        y = top + bh / 2 + math.sin(t) * bh / 2 * out
        big = rng.uniform(0.35, 1) ** 1.6 * (0.6 + 0.6 * air.a)
        at = (p + rng.uniform(0, 1)) % 1
        grown = math.sin(math.pi * min(1, at / 0.55)) ** 1.5 if at < 0.55 else 0
        size = air.unit * 0.17 * big * grown
        if size < 3:
            continue
        r = max(2, round(size / 2 / 4)) * 4  # few sizes, so each is drawn once
        px = air.once(("star", r), lambda r=r: _twinkle(2 * r))
        over(canvas, px, round(min(max(x, r * 0.4), air.w - r * 0.4)) - r, round(min(max(y, r * 0.4), air.h - r * 0.4)) - r)


def speedlines(canvas: np.ndarray, p: float, air: Air) -> None:
    """Lines racing in towards the subject, redrawn eight times a second."""
    steps = max(3, round(air.seconds * 8))
    seed = int(p * steps + 1e-6) % steps
    over(canvas, air.once(("lines", seed), lambda: _lines(seed, air)))


def _lines(seed: int, air: Air) -> np.ndarray:
    rng = np.random.default_rng(300 + seed)
    out = np.zeros((air.h, air.w, 4), np.uint8)
    left, top, bw, bh = air.box
    cx, cy = left + bw / 2, top + bh / 2
    cx, cy = min(max(cx, air.w * 0.3), air.w * 0.7), min(max(cy, air.h * 0.3), air.h * 0.7)
    far = math.hypot(air.w, air.h)
    color = (24, 16, 14) if air.light > 118 else (255, 255, 255)
    n = round(70 + 130 * air.a)
    turns = (np.arange(n) + rng.uniform(-0.45, 0.45, n)) * TAU / n
    for t in turns:
        c, s = math.cos(t), math.sin(t)
        edge = min((air.w - cx if c > 0 else cx) / max(abs(c), 1e-6), (air.h - cy if s > 0 else cy) / max(abs(s), 1e-6))
        inner = edge * (1 - rng.uniform(0.12, 0.3 + 0.34 * air.a) * rng.uniform(0.6, 1))
        half = rng.uniform(0.15, 1) ** 2 * (0.006 + 0.013 * air.a)
        tip = (cx + c * inner, cy + s * inner)
        a, b = (cx + math.cos(t - half) * far, cy + math.sin(t - half) * far), (cx + math.cos(t + half) * far, cy + math.sin(t + half) * far)
        _shape(out, np.array([tip, a, b]), color)
    return cv2.convertScaleAbs(out, alpha=0.92)


def _flake(r: int) -> np.ndarray:
    y, x = np.mgrid[-r : r + 1, -r : r + 1].astype(np.float32) / max(r, 1)
    a = (np.clip(1.15 - np.hypot(x, y), 0, 1) ** 0.8 * 255).clip(0, 255).astype(np.uint8)
    return cv2.merge([a, a, a, a])


def snow(canvas: np.ndarray, p: float, air: Air) -> None:
    rng = np.random.default_rng(77)
    area = max(1, air.w * air.h / air.unit**2 * 0.8)
    for _ in range(round((60 + 190 * air.a) * area)):
        x, start, near, turn = rng.uniform(-0.05, 1.05), rng.uniform(0, 1), rng.random() ** 1.7, rng.uniform(0, TAU)
        falls = 1 + int(near > 0.35)
        r = max(1, round(air.unit * (0.003 + 0.0155 * near)))
        y = ((start + p * falls) % 1) * (air.h + 4 * r) - 2 * r
        sway = air.unit * (0.012 + 0.03 * near) * math.sin(TAU * (p + start) + turn)
        px = air.once(("flake", r), lambda r=r: _flake(r))
        over(canvas, px, round(x * air.w + sway) - r, round(y) - r, 0.62 + 0.38 * near)
