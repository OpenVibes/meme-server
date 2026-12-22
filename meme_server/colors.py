"""A meme's theme: ground, panel, text and accent taken from the picture itself, always readable."""

from __future__ import annotations

import cv2
import numpy as np

# The server's own cocoa ground and pink accent, for pictures without colours of their own.
PLAIN_GROUND = 0.03, 50.0
PLAIN_ACCENT = 0.79, 0.085, 28.0

RGB_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
LMS_TO_LAB = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)
LAB_TO_LMS = np.linalg.inv(LMS_TO_LAB)
LMS_TO_RGB = np.linalg.inv(RGB_TO_LMS)


def to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def srgb_to_oklab(rgb: np.ndarray) -> np.ndarray:
    return np.cbrt(to_linear(rgb) @ RGB_TO_LMS.T) @ LMS_TO_LAB.T


def oklch_to_srgb(lightness: float, chroma: float, hue: float) -> np.ndarray:
    """OKLCH to sRGB, giving up chroma until the colour exists."""
    a, b = np.cos(np.radians(hue)), np.sin(np.radians(hue))
    for _ in range(40):
        lin = LMS_TO_RGB @ (LAB_TO_LMS @ np.array([lightness, chroma * a, chroma * b])) ** 3
        if lin.min() >= -0.002 and lin.max() <= 1.002:
            break
        chroma *= 0.92
    return to_srgb(lin)


def hex_of(rgb: np.ndarray) -> str:
    r, g, b = (int(round(float(x) * 255)) for x in np.clip(rgb, 0, 1))
    return f"#{r:02X}{g:02X}{b:02X}"


def parse_hex(value: str) -> np.ndarray:
    return np.array([int(value[i : i + 2], 16) for i in (1, 3, 5)], dtype=float) / 255


def luminance(rgb: np.ndarray) -> float:
    return float(to_linear(np.asarray(rgb, dtype=float)) @ np.array([0.2126, 0.7152, 0.0722]))


def contrast(a: str, b: str) -> float:
    la, lb = luminance(parse_hex(a)), luminance(parse_hex(b))
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def theme_from(px: np.ndarray) -> dict[str, str]:
    small = cv2.resize(px[..., :3], (72, 72), interpolation=cv2.INTER_AREA).reshape(-1, 3)
    if px.shape[2] == 4:
        seen = cv2.resize(px[..., 3], (72, 72), interpolation=cv2.INTER_AREA).reshape(-1) > 128
        small = small[seen] if seen.sum() > 60 else small
    lab = srgb_to_oklab(small.astype(np.float64) / 255).astype(np.float32)
    stop = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 24, 0.002)
    cv2.setRNGSeed(7)
    _, labels, centres = cv2.kmeans(lab, 7, None, stop, 2, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(labels.reshape(-1), minlength=7) / len(lab)
    chroma = np.hypot(centres[:, 1], centres[:, 2])
    hue = np.degrees(np.arctan2(centres[:, 2], centres[:, 1])) % 360

    ground_c, ground_h = PLAIN_GROUND
    acc_l, acc_c, acc_h = PLAIN_ACCENT
    vivid = np.where(chroma > 0.035, chroma**0.8 * share**0.6, 0)
    if vivid.max() > 0:
        main = int(vivid.argmax())
        acc_l, acc_c, acc_h = float(centres[main, 0]), float(chroma[main]), float(hue[main])
        # The ground leans to another strong colour of the picture when there is one, else to the accent's own.
        apart = np.abs((hue - acc_h + 180) % 360 - 180)
        second = np.where(apart > 35, vivid, 0)
        ground_h = float(hue[int(second.argmax())]) if second.max() > vivid.max() * 0.4 else acc_h
        ground_c = 0.05
    bg = hex_of(oklch_to_srgb(0.255, ground_c, ground_h))
    panel = hex_of(oklch_to_srgb(0.315, ground_c * 1.1, ground_h))
    ink = hex_of(oklch_to_srgb(0.965, min(0.018, ground_c), acc_h))
    soft = hex_of(oklch_to_srgb(0.70, min(acc_c, 0.075), acc_h))
    lightness, acc_c = float(np.clip(acc_l, 0.68, 0.88)), float(np.clip(acc_c, 0.075, 0.17))
    accent = hex_of(oklch_to_srgb(lightness, acc_c, acc_h))
    while contrast(accent, panel) < 4.5 and lightness < 0.95:
        lightness += 0.02
        accent = hex_of(oklch_to_srgb(lightness, acc_c, acc_h))
    return {"bg": bg, "panel": panel, "ink": ink, "accent": accent, "soft": soft, "scheme": "dark"}
