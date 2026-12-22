"""Recipes: checking what clients send and filling in what they left out. Nothing else is ever drawn."""

from __future__ import annotations

import re
from typing import Any, Callable

from . import catalogue as cat
from .db import Unprocessable

HEX = re.compile(r"#[0-9a-fA-F]{6}")
MAX_LAYERS = 40
MAX_TEXT = 500
MAX_SECONDS = 8.0
MIN_SECONDS = 0.4
MAX_FPS = 24
MAX_FRAMES = 144
LAYER_ID = re.compile(r"[\w.:-]{1,64}")


def bad(field: str, message: str) -> Unprocessable:
    return Unprocessable(f"{field}: {message}")


class _Reader:
    """Reads one object's fields, naming the field in every complaint."""

    def __init__(self, value: Any, where: str):
        if not isinstance(value, dict):
            raise bad(where or "recipe", "send an object.")
        self.d, self.where = value, where

    def name(self, key: str) -> str:
        return f"{self.where}.{key}" if self.where else key

    def raw(self, key: str) -> Any:
        return self.d.get(key)

    def number(self, key: str, default: float, low: float, high: float, clamp: bool = False) -> float:
        v = self.d.get(key)
        if v is None:
            return default
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            raise bad(self.name(key), "send a number.")
        if clamp:
            return float(min(max(v, low), high))
        if not low <= v <= high:
            raise bad(self.name(key), f"must be between {low:g} and {high:g}.")
        return float(v)

    def flag(self, key: str, default: bool) -> bool:
        v = self.d.get(key)
        if v is None:
            return default
        if not isinstance(v, bool):
            raise bad(self.name(key), "send true or false.")
        return v

    def color(self, key: str, default: str) -> str:
        v = self.d.get(key)
        if v is None:
            return default
        if not isinstance(v, str) or not HEX.fullmatch(v):
            raise bad(self.name(key), "send a colour like #F2A59D.")
        return v.upper()

    def choice(self, key: str, default: str | None, allowed: Any, what: str) -> str | None:
        v = self.d.get(key)
        if v is None:
            return default
        if not isinstance(v, str) or v not in allowed:
            raise bad(self.name(key), f"there is no {what} called {str(v)[:40]!r}.")
        return v


def _effects(items: Any, where: str) -> list[dict[str, Any]]:
    if items is None:
        return []
    if not isinstance(items, list) or len(items) > 12:
        raise bad(where, "send a list of up to 12 effects.")
    out = []
    for i, item in enumerate(items):
        r = _Reader({"id": item} if isinstance(item, str) else item, f"{where}[{i}]")
        id = r.choice("id", None, cat.EFFECT, "effect")
        if id is None:
            raise bad(r.name("id"), "say which effect.")
        e: dict[str, Any] = {"id": id, "amount": r.number("amount", cat.EFFECT[id]["amount"], 0, 1, clamp=True)}
        if id == "duotone":
            e["color"] = r.color("color", cat.DUOTONE[0])
            e["color2"] = r.color("color2", cat.DUOTONE[1])
        out.append(e)
    return out


def _size(value: Any) -> dict[str, Any]:
    r = _Reader(value if value is not None else {"platform": "original"}, "size")
    if r.raw("width") is not None or r.raw("height") is not None:
        w, h = r.number("width", 0, 64, 2160), r.number("height", 0, 64, 2160)
        if not w or not h:
            raise bad("size", "send both width and height.")
        return {"width": round(w), "height": round(h)}
    platform = r.choice("platform", "original", cat.PLATFORM, "platform")
    out: dict[str, Any] = {"platform": platform}
    if platform == "original" and r.raw("bars") is not None:
        b = _Reader(r.raw("bars"), "size.bars")
        out["bars"] = {
            "top": b.number("top", 0, 0, 1),
            "bottom": b.number("bottom", 0, 0, 1),
            "color": b.color("color", "#FFFFFF"),
        }
    return out


def _background(value: Any, check_asset: Callable[[str, str], str]) -> dict[str, Any]:
    r = _Reader(value or {}, "background")
    kind = r.choice("kind", "none", cat.BACKGROUNDS, "background")
    pattern = r.choice("pattern", "dots", cat.PATTERN, "pattern")
    out: dict[str, Any] = {
        "kind": kind,
        "color": r.color("color", "#F2A59D"),
        "color2": r.color("color2", "#FFE08A"),
        "angle": r.number("angle", 90, -360, 360),
        "pattern": pattern,
        "amount": r.number("amount", 0.6, 0, 1, clamp=True),
    }
    if kind == "picture":
        out["asset"] = check_asset(r.raw("asset") or "original", "background.asset")
    return out


def _picture(r: _Reader, check_asset: Callable[[str, str], str], picture_y: float) -> dict[str, Any]:
    crop = _Reader(r.raw("crop") or {}, r.name("crop"))
    c = {"x": crop.number("x", 0, 0, 1), "y": crop.number("y", 0, 0, 1)}
    c["w"], c["h"] = crop.number("w", 1, 0.01, 1, clamp=True), crop.number("h", 1, 0.01, 1, clamp=True)
    c["w"], c["h"] = min(c["w"], 1 - c["x"]), min(c["h"], 1 - c["y"])
    if c["w"] < 0.005 or c["h"] < 0.005:
        raise bad(r.name("crop"), "that leaves nothing of the picture.")
    out = {
        "asset": check_asset(r.raw("asset") or "original", r.name("asset")),
        "x": r.number("x", 0.5, -3, 4),
        "y": r.number("y", picture_y, -3, 4),
        "w": r.number("w", 1.0, 0.005, 5),
        "flip": r.flag("flip", False),
        "crop": c,
        "radius": r.number("radius", 0, 0, 0.5, clamp=True),
        "outline": None,
        "shadow": r.flag("shadow", False),
        "effects": _effects(r.raw("effects"), r.name("effects")),
    }
    if r.raw("outline"):
        o = _Reader(r.raw("outline"), r.name("outline"))
        out["outline"] = {"color": o.color("color", "#FFFFFF"), "width": o.number("width", 0.012, 0, 0.1, clamp=True)}
    return out


def _text(r: _Reader) -> dict[str, Any]:
    text = r.raw("text")
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise bad(r.name("text"), "send words.")
    if len(text) > MAX_TEXT:
        raise bad(r.name("text"), f"use {MAX_TEXT} characters at most.")
    style = r.choice("style", "classic", cat.TEXT_STYLE, "text style")
    d = cat.TEXT_STYLE[style]["defaults"]
    return {
        "text": text.replace("\r\n", "\n").replace("\r", "\n"),
        "style": style,
        "font": r.choice("font", d["font"], cat.FONT, "font"),
        "x": r.number("x", 0.5, -3, 4),
        "y": r.number("y", 0.09, -3, 4),
        "w": r.number("w", d["w"], 0.01, 4),
        "size": r.number("size", d["size"], 0.004, 1, clamp=True),
        "color": r.color("color", d["color"]),
        "stroke": r.color("stroke", d["stroke"]),
        "stroke_width": r.number("stroke_width", d["stroke_width"], 0, 0.5, clamp=True),
        "box": r.color("box", d["box"]),
        "align": r.choice("align", "center", ("left", "center", "right"), "alignment"),
        "upper": r.flag("upper", d["upper"]),
        "tail": r.choice("tail", "left", ("left", "right", "none"), "tail"),
    }


def _sticker(r: _Reader, sticker_ids: Any) -> dict[str, Any]:
    s = r.raw("sticker")
    if not isinstance(s, str) or not s.strip() or len(s) > 32:
        raise bad(r.name("sticker"), "send one emoji or a sticker from the catalogue.")
    s = s.strip()
    if s not in sticker_ids and s.isascii():
        raise bad(r.name("sticker"), f"there is no sticker called {s!r}.")
    return {
        "sticker": s,
        "x": r.number("x", 0.5, -3, 4),
        "y": r.number("y", 0.5, -3, 4),
        "w": r.number("w", 0.18, 0.005, 5),
        "flip": r.flag("flip", False),
    }


def _motion(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    r = _Reader({"id": value} if isinstance(value, str) else value, "motion")
    id = r.choice("id", None, cat.MOTION, "motion")
    if id is None:
        raise bad("motion.id", "say which motion.")
    m = cat.MOTION[id]
    target = r.choice("target", m["targets"][0], ("picture", "text", "all"), "target")
    seconds = r.number("seconds", m["seconds"], MIN_SECONDS, MAX_SECONDS)
    fps = r.number("fps", 15, 1, MAX_FPS)
    if round(seconds * fps) > MAX_FRAMES:
        raise bad("motion.fps", f"{seconds:g} seconds at {fps:g} frames is too long. Keep it to {MAX_FRAMES} frames.")
    return {
        "id": id,
        "amount": r.number("amount", m["amount"], 0, 1, clamp=True),
        "target": target if target in m["targets"] else m["targets"][0],
        "seconds": seconds,
        "fps": round(fps),
        "loop": r.choice("loop", "loop", ("loop", "pingpong"), "loop"),
    }


def normalise(
    recipe: Any, check_asset: Callable[[str, str], str] = lambda ref, field: ref, sticker_ids: Any = ()
) -> dict[str, Any]:
    """The full recipe with every default filled in, or 422 naming the field that's wrong."""
    r = _Reader(recipe, "")
    if r.raw("v") not in (None, 1):
        raise bad("v", "this server knows recipe version 1.")
    size = _size(r.raw("size"))
    bars = size.get("bars") or {"top": 0, "bottom": 0}
    # Without a y, a picture sits in the middle of its own part of the canvas, between the caption bars.
    picture_y = (bars["top"] + 0.5) / (1 + bars["top"] + bars["bottom"])

    items = r.raw("layers")
    if items is None:
        items = [{"id": "pic", "type": "picture"}]
    if not isinstance(items, list):
        raise bad("layers", "send a list.")
    if len(items) > MAX_LAYERS:
        raise bad("layers", f"use {MAX_LAYERS} layers at most.")
    layers, seen = [], set()
    for i, item in enumerate(items):
        lr = _Reader(item, f"layers[{i}]")
        kind = lr.choice("type", None, ("picture", "text", "sticker"), "layer type")
        if kind is None:
            raise bad(lr.name("type"), "say picture, text or sticker.")
        id = str(lr.raw("id") or f"{kind[0]}{i + 1}")
        if not LAYER_ID.fullmatch(id):
            raise bad(lr.name("id"), "use letters, numbers and dashes.")
        while id in seen:
            id = f"{id[:60]}-{i}"
        seen.add(id)
        if kind == "picture":
            body = _picture(lr, check_asset, picture_y)
        elif kind == "text":
            body = _text(lr)
        else:
            body = _sticker(lr, sticker_ids)
        body["rotate"] = lr.number("rotate", 0, -3600, 3600)
        body["opacity"] = lr.number("opacity", 1, 0, 1, clamp=True)
        layers.append({"id": id, "type": kind, **body})
    return {
        "v": 1,
        "size": size,
        "background": _background(r.raw("background"), check_asset),
        "layers": layers,
        "effects": _effects(r.raw("effects"), "effects"),
        "motion": _motion(r.raw("motion")),
    }
