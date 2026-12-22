"""The 26 looks. Each one takes straight RGB and gives straight RGB back; warps move the alpha along.

`unit` is the short side of the composition in pixels. Every size below is a share of it, so a small
preview looks like the finished file. `beat` counts slowly while a picture moves; noise follows it."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Callable

import cv2
import numpy as np

from .. import colors
from .pixels import blur, rgb, scale_to

LUMA = np.array([0.299, 0.587, 0.114], np.float32)
Look = Callable[[np.ndarray, float, float, dict[str, Any], int], np.ndarray]


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def luma(c: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(c, cv2.COLOR_RGB2GRAY)


def _float(c: np.ndarray) -> np.ndarray:
    return c.astype(np.float32) / 255


def _byte(f: np.ndarray) -> np.ndarray:
    return cv2.convertScaleAbs(np.clip(f, 0, 1), alpha=255)


def _matrix(c: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Colours through a 3×4 matrix (offsets in 0..255), clipped."""
    return np.clip(cv2.transform(c.astype(np.float32), m.astype(np.float32)), 0, 255).astype(np.uint8)


def _saturation(s: float, contrast: float = 1, gain: tuple[float, float, float] = (1, 1, 1), lift: float = 0) -> np.ndarray:
    m = np.eye(3) * s + (1 - s) * np.tile(LUMA, (3, 1))
    m = np.diag(gain) @ m * contrast
    return np.column_stack([m, np.full(3, 127.5 * (1 - contrast) + lift * 255)])


def _blend(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    return b if t >= 1 else cv2.addWeighted(a, 1 - t, b, t, 0)


def _unsharp(c: np.ndarray, sigma: float, strength: float) -> np.ndarray:
    return cv2.addWeighted(c, 1 + strength, blur(c, max(sigma, 0.6)), -strength, 0)


def _smooth(c: np.ndarray, unit: float, strength: float) -> np.ndarray:
    """Flat areas flatter, edges kept: the base of every printed look. Worked out small, so it stays quick."""
    h, w = c.shape[:2]
    k = min(1.0, 460 / min(h, w))
    small = cv2.resize(c, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else c
    for _ in range(2):
        small = cv2.bilateralFilter(small, 7, 18 + 40 * strength, 4)
    if k == 1:
        return small
    # The smooth colours are put back along the edges of the full picture.
    return _guided(c, scale_to(small, w, h), max(2, round(unit * 0.006)))


def _guided(guide: np.ndarray, p: np.ndarray, r: int) -> np.ndarray:
    g = luma(guide).astype(np.float32) / 255
    f = p.astype(np.float32) / 255
    k = (2 * r + 1, 2 * r + 1)
    mg = cv2.blur(g, k)
    var = cv2.blur(g * g, k) - mg * mg + 0.002
    mp = cv2.blur(f, k)
    cov = cv2.blur(f * g[..., None], k) - mp * mg[..., None]
    a = cov / var[..., None]
    b = mp - a * mg[..., None]
    return _byte(cv2.blur(a, k) * g[..., None] + cv2.blur(b, k))


@lru_cache(maxsize=16)
def _noise(h: int, w: int, seed: int, channels: int = 1) -> np.ndarray:
    n = np.random.default_rng(seed).standard_normal((h, w, channels), np.float32)
    return n[..., 0] if channels == 1 else n


@lru_cache(maxsize=12)
def grid(h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return x, y


def _corners(h: int, w: int, start: float, end: float) -> np.ndarray:
    """0 in the middle, 1 in the corners."""
    x, y = grid(h, w)
    d = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2)
    t = np.clip((d - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def _shade(c: np.ndarray, factor: np.ndarray) -> np.ndarray:
    return np.clip(c * factor[..., None], 0, 255).astype(np.uint8)


def _rows(c: np.ndarray, shift: np.ndarray) -> np.ndarray:
    """Every row moved sideways by its own number of pixels, wrapping round."""
    h, w = c.shape[:2]
    x, y = grid(h, w)
    return cv2.remap(c, x - shift[:, None].astype(np.float32), y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)


# ------------------------------------------------------------------ loud


def _jpeg(c: np.ndarray, side: float, quality: int, times: int = 1) -> np.ndarray:
    """Saved badly at a smaller size, so the 8×8 blocks are as visible in a preview as in the file."""
    h, w = c.shape[:2]
    k = min(1.0, side / min(h, w))
    small = scale_to(c, max(8, round(w * k)), max(8, round(h * k)))
    for i in range(times):
        shift = 3 * (i % 2)
        rolled = np.roll(small, (shift, shift), (0, 1)) if shift else small
        ok, data = cv2.imencode(".jpg", rolled[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, max(1, quality)])
        back = cv2.imdecode(data, cv2.IMREAD_COLOR)[..., ::-1]
        small = np.roll(back, (-shift, -shift), (0, 1)) if shift else back
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def deepfry(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    h, w = c.shape[:2]
    out = _unsharp(c, unit * 0.012, 1.5 * a)
    out = _matrix(out, _saturation(1 + 2.0 * a, 1 + 1.1 * a, (1 + 0.32 * a, 1 - 0.1 * a, 1 - 0.5 * a), 0.02 * a))
    speck = _noise(max(2, round(h / unit * 420)), max(2, round(w / unit * 420)), 5)
    out = cv2.add(out, cv2.resize(speck, (w, h), interpolation=cv2.INTER_LINEAR)[..., None].repeat(3, 2) * 26 * a, dtype=cv2.CV_8U)
    out = _jpeg(out, mix(1100, 430, a), round(mix(70, 9, min(1, a * 1.25))))
    return _unsharp(out, unit * 0.003, 1.3 * a)


def morejpeg(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    return _jpeg(c, mix(900, 220, a**0.6), round(mix(50, 4, min(1, a * 1.4))), 1 + round(a * 3))


def saturate(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    return _matrix(c, _saturation(1 + 3.4 * a, 1 + 0.25 * a))


def _slices(h: int, a: float, unit: float) -> np.ndarray:
    rng = np.random.default_rng(11)
    shift = np.zeros(h, np.float32)
    for _ in range(round(mix(4, 16, a))):
        y, tall = rng.uniform(0, 1), rng.uniform(0.008, 0.09)
        shift[int(y * h) : int((y + tall) * h) + 1] += rng.uniform(-1, 1) * unit * 0.17 * a
    return shift


def glitch(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    """Slices knocked sideways, the colours pulled apart, a few dead blocks."""
    h, w = c.shape[:2]
    rng = np.random.default_rng(12)
    shift = _slices(h, a, unit)
    split = max(1.0, unit * 0.022 * a)
    r = _rows(c[..., 0], shift + split)
    g = _rows(c[..., 1], shift)
    b = _rows(c[..., 2], shift - split)
    out = cv2.merge([r, g, b])
    for i in range(round(mix(1, 8, a))):
        x, y = int(rng.uniform(0, 0.85) * w), int(rng.uniform(0, 0.95) * h)
        bw, bh = int(rng.uniform(0.05, 0.3) * w) + 1, max(2, int(rng.uniform(0.006, 0.03) * h))
        block = out[y : y + bh, x : x + bw]
        out[y : y + bh, x : x + bw] = (255 - block) if i % 3 == 0 else block[..., (1, 2, 0)] if i % 3 == 1 else block[:1]
    return out


# ------------------------------------------------------------------ retro


def _tear(h: int, beat: int, at: float | None) -> np.ndarray:
    """1 in the middle of the torn strip, 0 away from it. It stays near the bottom unless a motion moves it."""
    at = 0.9 + 0.02 * math.sin(beat * 1.7) if at is None else at
    return np.clip(1 - np.abs(np.arange(h) / h - at) / 0.035, 0, 1).astype(np.float32)


def _tape(h: int, a: float, unit: float, beat: int, at: float | None) -> np.ndarray:
    """How far each line of the tape has slipped."""
    lines = np.random.default_rng(100 + beat).standard_normal((max(2, round(h / unit * 240)), 1))
    jitter = cv2.resize(lines.astype(np.float32), (1, h), interpolation=cv2.INTER_NEAREST)[:, 0]
    slip = jitter * 0.0016 + np.sin(np.arange(h) / h * 9 + beat * 0.8) * 0.003
    return (slip + _tear(h, beat, at) * (0.063 + 0.028 * jitter)) * unit * a


def vhs(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    """Colours smeared sideways, lines that don't quite line up, a torn strip near the bottom."""
    h, w = c.shape[:2]
    rng = np.random.default_rng(200 + beat)
    ycc = cv2.cvtColor(c, cv2.COLOR_RGB2YCrCb)
    smear = max(1, round(unit * 0.045 * a)) | 1
    chroma = cv2.blur(ycc[..., 1:], (smear, max(1, round(unit * 0.008 * a)) | 1))
    chroma = np.roll(chroma, round(unit * 0.016 * a), 1)
    y = cv2.GaussianBlur(ycc[..., 0], (0, 0), sigmaX=max(0.3, unit * 0.0028 * a), sigmaY=0.01)
    y = cv2.addWeighted(y, 1 + 0.9 * a, cv2.blur(y, (max(3, round(unit * 0.012)) | 1, 1)), -0.9 * a, 0)
    out = cv2.cvtColor(np.dstack([y, chroma]), cv2.COLOR_YCrCb2RGB)

    out = _rows(out, _tape(h, a, unit, beat, e.get("tear")))
    lines, near = max(2, round(h / unit * 240)), _tear(h, beat, e.get("tear"))

    out = _matrix(out, _saturation(1 - 0.12 * a, 1 - 0.16 * a, (1 + 0.05 * a, 1 - 0.03 * a, 1 + 0.07 * a), 0.035 * a))
    hiss = cv2.resize(rng.standard_normal((lines, max(2, round(w / unit * 200)))).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    dashes = cv2.resize((rng.random((lines, 70)) > 0.86).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    extra = hiss * 11 * a + dashes * near[:, None] * 190 * min(1, a * 1.3)
    line = 1 - 0.13 * a * (0.5 + 0.5 * np.cos(2 * np.pi * np.arange(h) / max(3.0, unit / 220)))
    return np.clip(out * line[:, None, None] + extra[..., None], 0, 255).astype(np.uint8)


@lru_cache(maxsize=8)
def _tube(h: int, w: int, bend: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where a curved screen looks, and the soft black of its rounded corners."""
    x, y = grid(h, w)
    nx, ny = x / w * 2 - 1, y / h * 2 - 1
    fx, fy = nx * (1 + bend * ny * ny), ny * (1 + bend * nx * nx)
    grow = 1 + bend * 0.25
    sx, sy = fx * grow, fy * grow
    r, soft = 0.12, 3.0 / min(h, w)
    short = min(h, w)
    qx, qy = (np.abs(sx) - 1) * w / short + r, (np.abs(sy) - 1) * h / short + r
    d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    return (sx + 1) / 2 * w, (sy + 1) / 2 * h, np.clip(-d / soft, 0, 1).astype(np.float32)


def crt(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    h, w = c.shape[:2]
    mx, my, screen = _tube(h, w, round(0.13 * a, 4))
    out = cv2.remap(c, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out = cv2.addWeighted(out, 1.0, blur(out, unit * 0.016), 0.38 * a, 0)
    pitch = max(3.0, unit / 190)
    lines = 1 - 0.55 * a * (0.5 + 0.5 * np.cos(2 * np.pi * np.arange(h, dtype=np.float32) / pitch))
    stripe = np.arange(w, dtype=np.float32)[:, None] / pitch - np.array([0, 1, 2], np.float32) / 3
    mask = 1 - 0.42 * a * (0.5 - 0.5 * np.cos(2 * np.pi * stripe))
    f = out.astype(np.float32) * mask[None] * lines[:, None, None] * (1 + 0.52 * a)
    f *= (screen * (1 - 0.45 * a * _corners(h, w, 0.5, 1.5)))[..., None]
    return np.clip(f, 0, 255).astype(np.uint8)


def scanlines(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    pitch = max(4.0, unit / 95)
    wave = 0.5 + 0.5 * np.cos(2 * np.pi * np.arange(c.shape[0], dtype=np.float32) / pitch)
    dark = 1 - 0.85 * a * np.clip(wave * 1.7 - 0.45, 0, 1)
    return np.clip(c.astype(np.float32) * (dark * (1 + 0.28 * a))[:, None, None], 0, 255).astype(np.uint8)


def grain(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    h, w = c.shape[:2]
    fine = (max(2, round(h / unit * 620)), max(2, round(w / unit * 620)))
    n = cv2.resize(_noise(*fine, 40 + beat % 6), (w, h), interpolation=cv2.INTER_CUBIC)
    n += 0.6 * cv2.resize(_noise(fine[0] // 2 + 1, fine[1] // 2 + 1, 50 + beat % 6), (w, h), interpolation=cv2.INTER_CUBIC)
    y = luma(c).astype(np.float32) / 255
    # Film shows its grain in the middle tones, less in black and white.
    strength = (0.35 + 0.65 * 4 * y * (1 - y)) * 46 * a
    soft = _matrix(c, _saturation(1 - 0.18 * a, 1 - 0.08 * a, (1 + 0.02 * a, 1, 1 - 0.04 * a), 0.012 * a))
    return np.clip(soft + (n * strength)[..., None], 0, 255).astype(np.uint8)


def _block(a: float, unit: float) -> float:
    return max(1.0, unit * mix(0.004, 0.075, a**1.2))


def pixel(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    h, w = c.shape[:2]
    size = _block(a, unit)
    nw, nh = max(1, round(w / size)), max(1, round(h / size))
    small = _matrix(cv2.resize(c, (nw, nh), interpolation=cv2.INTER_AREA), _saturation(1 + 0.25 * a, 1 + 0.12 * a))
    small = np.clip(np.round(small / 17.0) * 17, 0, 255).astype(np.uint8)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)


# ------------------------------------------------------------------ print


def _dots(h: int, w: int, pitch: float, degrees: float) -> np.ndarray:
    """A halftone screen, 0..1: how much ink a spot needs before it is printed."""
    x, y = grid(h, w)
    turn, k = math.radians(degrees), 2 * math.pi / pitch
    c, s = math.cos(turn) * k, math.sin(turn) * k
    return 0.5 + 0.25 * (np.cos(x * c + y * s) + np.cos(y * c - x * s))


_screen = lru_cache(maxsize=16)(_dots)


def _printed(ink: np.ndarray, screen: np.ndarray, pitch: float) -> np.ndarray:
    # Almost no ink prints as none, so white paper stays clean.
    return np.clip((ink * 1.07 - 0.06 - screen) * pitch * 0.75 + 0.5, 0, 1)


def comic(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    """Flat colours, dots in the middle tones and a brush line round everything."""
    h, w = c.shape[:2]
    flat = _smooth(c, unit, a)
    f = _float(flat)
    y = f @ LUMA
    # Brightness in a few steps with short ramps between them, like flat plates of colour.
    steps = mix(9, 4, a)
    t = y * steps
    part = t - np.floor(t)
    stepped = (np.floor(t) + np.clip((part - 0.5) * 9 + 0.5, 0, 1)) / steps
    f *= ((stepped + 0.04) / (y + 0.04))[..., None]
    grey = (f @ LUMA)[..., None]
    f = np.clip(grey + (f - grey) * (1 + 0.95 * a), 0, 1)

    pitch = max(3.2, unit * 0.0145)
    tone = np.clip(1 - np.abs(y - 0.42) / 0.34, 0, 1) * 0.62
    dots = _printed(tone, _screen(h, w, round(pitch, 2), 45.0), pitch)
    f *= 1 - 0.3 * a * dots[..., None]

    g = blur(luma(c).astype(np.float32), unit * 0.0016)
    d = blur(g, unit * 0.0045) - g
    line = np.clip((d - mix(9, 3.2, a)) / 7, 0, 1)
    line = np.clip(blur(line, unit * 0.0011) * 1.7, 0, 1)
    f *= 1 - (min(1, a * 1.5) * 0.95 * line)[..., None]
    return _blend(c, _byte(f), min(1, a * 2.2))


def halftone(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    """Four inks on newsprint, each on its own angle."""
    h, w = c.shape[:2]
    pitch = max(3.0, unit * mix(0.006, 0.028, a))
    f = _float(blur(_matrix(c, _saturation(1.25, 1.12)), pitch * 0.22))
    cmy = 1 - f
    k = cmy.min(2) ** 1.6 * 0.9
    cmy = (cmy - k[..., None]) / (1.02 - k[..., None])
    paper = np.array([0.965, 0.935, 0.865], np.float32)
    inks = (((0.05, 0.62, 0.88), 15.0), ((0.9, 0.12, 0.5), 75.0), ((0.99, 0.86, 0.08), 0.0))
    out = np.broadcast_to(paper, (h, w, 3)).copy()
    for i, (ink, angle) in enumerate(inks):
        on = _printed(np.clip(cmy[..., i] * 1.02, 0, 1), _screen(h, w, round(pitch, 2), angle), pitch)
        out *= 1 - on[..., None] * (1 - np.array(ink, np.float32))
    on = _printed(k, _screen(h, w, round(pitch, 2), 45.0), pitch)
    out *= 1 - on[..., None] * (1 - np.array((0.1, 0.09, 0.1), np.float32))
    return _blend(c, _byte(out), min(1, a * 3))


def posterize(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    f = _float(_matrix(_smooth(c, unit, a), _saturation(1 + 0.7 * a, 1 + 0.2 * a)))
    n = mix(9, 2, a)
    t = f * n
    part = t - np.floor(t)
    return _byte((np.floor(t) + np.clip((part - 0.5) * 14 + 0.5, 0, 1)) / n)


# ------------------------------------------------------------------ colour


def sepia(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    old = _mapped(c, OLD, luma(c))
    old = _shade(old, 1 - 0.34 * a * _corners(*c.shape[:2], 0.55, 1.5))
    return _blend(c, old, min(1, a * 1.15))


def noir(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    g = (c.astype(np.float32) @ np.array([0.46, 0.44, 0.10], np.float32)) / 255
    g = _unsharp(g, unit * 0.03, 0.45 * a)
    k = 3 + 6.5 * a  # steeper = harder light
    low, high = 1 / (1 + np.exp(k * 0.47)), 1 / (1 + np.exp(-k * 0.53))
    g = (1 / (1 + np.exp(-k * (g - 0.47))) - low) / (high - low)
    g *= 1 - 0.55 * a * _corners(*c.shape[:2], 0.6, 1.45)
    grey = _byte(g)
    return _blend(c, cv2.merge([grey, grey, grey]), min(1, a * 2))


def invert(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    """Whole at 1. In between, only what is brighter than a moving line turns over, as film does in stray light."""
    edge = 1 - a
    x = np.arange(256) / 255
    soft = np.clip((x - edge) / 0.06 + 0.5, 0, 1) if a < 1 else np.ones(256)
    return cv2.LUT(c, ((x * (1 - soft) + (1 - x) * soft) * 255).round().astype(np.uint8))


def _ramp(stops: list[tuple[float, str]]) -> np.ndarray:
    at = [s[0] for s in stops]
    found = np.array([rgb(s[1]) for s in stops], float)
    x = np.arange(256) / 255
    return np.stack([np.interp(x, at, found[:, i]) for i in range(3)], 1).round().astype(np.uint8)


HEAT = _ramp([(0, "#05031F"), (0.14, "#1B1070"), (0.3, "#6A11A8"), (0.45, "#C9197A"), (0.6, "#F2552C"), (0.76, "#FFA51E"), (0.9, "#FFEB5C"), (1, "#FFFFF0")])


OLD = _ramp([(0, "#1E130B"), (0.25, "#5A3E27"), (0.55, "#A98559"), (0.8, "#DDC294"), (1, "#FFF3D6")])


def _mapped(c: np.ndarray, ramp: np.ndarray, g: np.ndarray) -> np.ndarray:
    return cv2.LUT(cv2.merge([g, g, g]), ramp[None].astype(np.uint8))


def _stretched(c: np.ndarray, soft: float) -> np.ndarray:
    """Brightness using the whole range, whatever the picture's own is."""
    g = blur(luma(c), soft)
    low, high = np.percentile(g[:: max(1, g.shape[0] // 200), :: max(1, g.shape[1] // 200)], (2, 98))
    high = max(high, low + 30)
    return np.clip((g.astype(np.float32) - low) * 255 / (high - low), 0, 255).astype(np.uint8)


def thermal(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    return _blend(c, _mapped(c, HEAT, _stretched(c, unit * 0.006)), a)


@lru_cache(maxsize=32)
def _inks(dark: str, light: str) -> np.ndarray:
    """From one colour to the other, partly round the colour wheel, so the middle isn't mud."""
    labs = [colors.srgb_to_oklab(np.array(rgb(x), float) / 255) for x in (dark, light)]
    (l0, c0, h0), (l1, c1, h1) = ((v[0], np.hypot(v[1], v[2]), np.degrees(np.arctan2(v[2], v[1]))) for v in labs)
    turn = (h1 - h0 + 180) % 360 - 180
    t = np.linspace(0, 1, 32)
    wheel = [colors.oklch_to_srgb(mix(l0, l1, x), mix(c0, c1, x), h0 + turn * x) for x in t]
    around = np.stack([np.interp(np.arange(256) / 255, t, np.array(wheel)[:, i]) for i in range(3)], 1) * 255
    ramp = _ramp([(0, dark), (1, light)]) * 0.3 + around * 0.7
    x = np.arange(256) / 255
    harder = (x * 0.35 + 0.65 * x * x * (3 - 2 * x)) * 255
    return ramp[harder.round().astype(int)].round().clip(0, 255).astype(np.uint8)


def duotone(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    return _blend(c, _mapped(c, _inks(e["color"], e["color2"]), _stretched(c, 0)), min(1, a * 1.1))


# ------------------------------------------------------------------ focus


def vignette(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    return _shade(c, 1 - 0.96 * min(1, a * 1.25) * _corners(*c.shape[:2], mix(0.75, 0.3, a), 1.42))


def soften(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    return blur(c, unit * 0.045 * a**1.3)


def sharpen(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    out = _unsharp(c, unit * 0.022, 0.9 * a)
    return _unsharp(out, unit * 0.0035, 3.2 * a)


def glow(c: np.ndarray, a: float, unit: float, e: dict[str, Any], beat: int) -> np.ndarray:
    light = _matrix(c, _saturation(1.5, 1.35, (1.06, 0.97, 1.02), -0.16))
    halo = cv2.addWeighted(blur(light, unit * 0.016), 0.5, blur(light, unit * 0.05), 0.5, 0)
    base = _blend(c, blur(c, unit * 0.004), 0.5 * a)
    # Screen: light adds up but never clips to flat white.
    lit = 255 - cv2.multiply(255 - base, 255 - cv2.convertScaleAbs(halo, alpha=0.85 * a), scale=1 / 255)
    return _matrix(lit, _saturation(1 + 0.3 * a, 1 + 0.24 * a, (1, 1, 1), -0.09 * a))


# ------------------------------------------------------------------ warps: where each pixel comes from


def _middle(h: int, w: int, alpha: np.ndarray | None) -> tuple[float, float, float]:
    """The centre and reach of a warp: the subject's when there is one, else the picture's."""
    if alpha is not None and alpha.min() < 128:
        x, y, bw, bh = cv2.boundingRect((alpha > 40).astype(np.uint8))
        if bw and bh:
            return x + bw / 2, y + bh * 0.46, 0.62 * max(bw, bh)
    return w / 2, h / 2, 0.56 * min(h, w) + 0.12 * max(h, w)


def _polar(h: int, w: int, alpha: np.ndarray | None) -> tuple[np.ndarray, ...]:
    cx, cy, reach = _middle(h, w, alpha)
    x, y = grid(h, w)
    dx, dy = x - cx, y - cy
    return dx, dy, np.sqrt(dx * dx + dy * dy) / reach, cx, cy


def bulge(h: int, w: int, a: float, unit: float, alpha: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    dx, dy, r, cx, cy = _polar(h, w, alpha)
    t = np.clip(1 - r, 0, 1)
    k = 1 - 0.78 * a * t * t * (3 - 2 * t)
    return cx + dx * k, cy + dy * k


def pinch(h: int, w: int, a: float, unit: float, alpha: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    dx, dy, r, cx, cy = _polar(h, w, alpha)
    t = np.clip(1 - r, 0, 1)
    k = 1 + 1.6 * a * t**1.6
    return cx + dx * k, cy + dy * k


def swirl(h: int, w: int, a: float, unit: float, alpha: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    dx, dy, r, cx, cy = _polar(h, w, alpha)
    angle = 5.2 * a * np.clip(1 - r, 0, 1) ** 2
    c, s = np.cos(angle), np.sin(angle)
    return cx + dx * c - dy * s, cy + dx * s + dy * c


def wave(h: int, w: int, a: float, unit: float, alpha: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    x, y = grid(h, w)
    far, long = unit * 0.06 * a, unit * 0.36
    return x + far * np.sin(y * 2 * np.pi / long), y + far * 0.7 * np.sin(x * 2 * np.pi / (long * 1.25) + 1)


def mirror(h: int, w: int, a: float, unit: float, alpha: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """What is left of the line is shown again on its right. The amount moves the line in from the right edge."""
    x, y = grid(h, w)
    line = max(1 - a, 0.12) * w  # at the very left edge nothing would be mirrored
    return np.where(x > line, 2 * line - x, x), y


LOOKS: dict[str, Look] = {
    "deepfry": deepfry, "morejpeg": morejpeg, "saturate": saturate, "glitch": glitch, "vhs": vhs, "crt": crt, "grain": grain,
    "sepia": sepia, "noir": noir, "invert": invert, "thermal": thermal, "halftone": halftone, "posterize": posterize,
    "duotone": duotone, "comic": comic, "pixel": pixel, "vignette": vignette, "blur": soften, "sharpen": sharpen, "glow": glow,
    "scanlines": scanlines,
}  # fmt: skip
RESTLESS = {"grain", "vhs"}  # their noise moves with the beat
WARPS = {"bulge": bulge, "pinch": pinch, "swirl": swirl, "wave": wave, "mirror": mirror}


def _carry_on(color: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Give see-through pixels the colour of their neighbours, so blurs and blocks don't pull black in."""
    hidden = alpha < 250
    if not hidden.any():
        return color
    h, w = alpha.shape
    seen = (alpha >= 250).astype(np.float32)
    size = max(1, w // 6), max(1, h // 6)
    c = cv2.resize(color * seen[..., None], size, interpolation=cv2.INTER_AREA)
    s = cv2.resize(seen, size, interpolation=cv2.INTER_AREA)
    total, weight = np.zeros_like(c), np.zeros_like(s)
    for sigma, share in ((1.5, 1.0), (6, 1e-2), (30, 1e-4), (120, 1e-6)):
        total += blur(c, sigma) * share
        weight += blur(s, sigma) * share
    fill = cv2.resize(total / np.maximum(weight, 1e-9)[..., None], (w, h), interpolation=cv2.INTER_LINEAR)
    return np.where(hidden[..., None], np.clip(fill, 0, 255), color).astype(np.uint8)


def _follow(e: dict[str, Any], alpha: np.ndarray, unit: float, beat: int) -> np.ndarray:
    """The shape of a cutout after a look that moves or coarsens its edge."""
    h, w = alpha.shape
    id, a = e["id"], e["amount"]
    if id == "blur":
        return blur(alpha, unit * 0.045 * a**1.3)
    if id == "glitch":
        return _rows(alpha, _slices(h, a, unit))
    if id == "vhs":
        return _rows(alpha, _tape(h, a, unit, beat, e.get("tear")))
    if id == "crt":
        mx, my, _ = _tube(h, w, round(0.13 * a, 4))
        return cv2.remap(alpha, mx, my, cv2.INTER_LINEAR, borderValue=0)
    if id == "pixel":
        size = _block(a, unit)
        small = cv2.resize(alpha, (max(1, round(w / size)), max(1, round(h / size))), interpolation=cv2.INTER_AREA)
        return cv2.resize(np.where(small > 100, 255, 0).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    return alpha


def apply(
    color: np.ndarray, alpha: np.ndarray | None, effects: list[dict[str, Any]], unit: float, beat: int = 0
) -> tuple[np.ndarray, np.ndarray | None]:
    effects = [e for e in effects if e["amount"] > 0]
    if not effects:
        return color, alpha
    if alpha is not None:
        color = _carry_on(color, alpha)
    h, w = color.shape[:2]
    for e in effects:
        id, a = e["id"], e["amount"]
        if id in WARPS:
            mx, my = (m.astype(np.float32) for m in WARPS[id](h, w, a, unit, alpha))
            color = cv2.remap(color, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            if alpha is not None:
                edge = cv2.BORDER_REFLECT_101 if id == "mirror" else cv2.BORDER_CONSTANT
                alpha = cv2.remap(alpha, mx, my, cv2.INTER_LINEAR, borderMode=edge, borderValue=0)
            continue
        color = LOOKS[id](color, a, unit, e, beat)
        if alpha is not None:
            alpha = _follow(e, alpha, unit, beat)
    return color, alpha
