"""Turns a checked recipe into frames: layout, layers, motion and effects, in that order."""

from __future__ import annotations

import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterator, Protocol

import cv2
import numpy as np

from .. import catalogue as cat
from ..db import jdump
from ..media import Media, decode_frames, load_still, video_frame
from ..recipe import MAX_FPS, MAX_FRAMES, MAX_SECONDS
from . import effects, ground, motions
from .pixels import Sprite, blur, draw, grow, join, over, premultiply, scale_to, straight, tint
from .stickers import draw_sticker
from .text import TextBlock

LONG_SIDE = 1600
MOVING_SIDE = 1080
WORKING_SIDE = 1080  # small memes are drawn at least this large, so captions on them stay sharp


@dataclass(frozen=True)
class AssetFile:
    id: str
    media: Media


class Assets(Protocol):
    def get(self, ref: str) -> AssetFile: ...

    def depth(self, ref: str) -> Path | None: ...


class PixelCache:
    """Recently used pictures, up to a number of bytes. Values are never changed once stored."""

    def __init__(self, limit: int):
        self.limit, self.used = limit, 0
        self.items: OrderedDict[str, np.ndarray] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: str, make: Callable[[], np.ndarray]) -> np.ndarray:
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        value = make()
        with self.lock:
            if key not in self.items and value.nbytes <= self.limit // 2:
                self.items[key] = value
                self.used += value.nbytes
                while self.used > self.limit:
                    _, old = self.items.popitem(last=False)
                    self.used -= old.nbytes
        return value


CACHE = PixelCache(320 << 20)


@dataclass(frozen=True)
class Layout:
    """The output size and the part of it the composition fills, all in pixels."""

    w: int
    h: int
    x: float
    y: float
    box_w: float
    box_h: float
    see_through: bool  # a transparent ground stays transparent
    bare: bool  # with no ground at all, holes stay holes instead of showing a soft copy of the picture

    @property
    def unit(self) -> float:
        return min(self.box_w, self.box_h)


def moving(recipe: dict[str, Any], assets: Assets) -> bool:
    if recipe["motion"]:
        return True
    return any(assets.get(x["asset"]).media.moving for x in recipe["layers"] if x["type"] == "picture")


def _picture_shape(recipe: dict[str, Any], assets: Assets) -> tuple[float, float]:
    """The shape a canvas without a fixed size takes: the first picture's, after its crop."""
    for layer in recipe["layers"]:
        if layer["type"] == "picture":
            m = assets.get(layer["asset"]).media
            return m.width * layer["crop"]["w"], m.height * layer["crop"]["h"]
    m = assets.get("original").media
    return m.width, m.height


def _plain(recipe: dict[str, Any]) -> bool:
    layers = recipe["layers"]
    return len(layers) == 1 and layers[0]["type"] == "picture" and not layers[0]["outline"] and not recipe["effects"]


def layout(recipe: dict[str, Any], assets: Assets, platform: str | None = None, max_side: int | None = None) -> Layout:
    size = recipe["size"]
    own = cat.PLATFORM.get(size.get("platform", ""))
    target = cat.PLATFORM[platform] if platform else own

    if "width" in size:
        cw, ch = float(size["width"]), float(size["height"])
    elif own["width"]:
        cw, ch = float(own["width"]), float(own["height"])
        if target is not own and not target["width"]:
            # Made for a 128 px emoji, now going to a chat that takes any size: keep the shape, not the smallness.
            k = max(1.0, WORKING_SIDE / max(cw, ch))
            cw, ch = cw * k, ch * k
    else:
        cw, ch = _picture_shape(recipe, assets)
        bars = size.get("bars")
        if bars:
            ch *= 1 + bars["top"] + bars["bottom"]
        top = MOVING_SIDE if moving(recipe, assets) else LONG_SIDE
        low = 0 if _plain(recipe) and not recipe["motion"] else WORKING_SIDE
        k = min(max(max(cw, ch), low), top) / max(cw, ch)
        cw, ch = max(cw * k, 16), max(ch * k, 16)

    w, h, x, y, box_w, box_h = cw, ch, 0.0, 0.0, cw, ch
    if target and target["width"]:
        w, h = float(target["width"]), float(target["height"])
        if abs((w / h) / (cw / ch) - 1) < 0.01:
            box_w, box_h = w, h
        else:
            s = target["safe"]
            x, y = s["left"] * w, s["top"] * h
            free_w, free_h = w - x - s["right"] * w, h - y - s["bottom"] * h
            k = min(free_w / cw, free_h / ch)
            box_w, box_h = cw * k, ch * k
            x, y = x + (free_w - box_w) / 2, y + (free_h - box_h) / 2
    k = 1.0 if not max_side else min(1.0, max_side / max(w, h))
    out_w, out_h = max(2, 2 * round(w * k / 2)), max(2, 2 * round(h * k / 2))
    kx, ky = out_w / w, out_h / h
    see_through = target is None or bool(target["transparent"])
    return Layout(out_w, out_h, x * kx, y * ky, box_w * kx, box_h * ky, see_through, see_through and target is not None)


@dataclass(frozen=True)
class Timeline:
    frames: int
    fps: float
    cycles: int  # how often the motion repeats

    @property
    def seconds(self) -> float:
        return self.frames / self.fps


STILL = Timeline(1, 1.0, 1)


def timeline(recipe: dict[str, Any], assets: Assets, max_fps: float = MAX_FPS) -> Timeline:
    """How long the result is. Clips play whole, and a motion repeats a whole number of times over them."""
    motion = recipe["motion"]
    longest = 0.0
    for layer in recipe["layers"]:
        if layer["type"] == "picture":
            m = assets.get(layer["asset"]).media
            if m.moving:
                longest = max(longest, min(m.seconds or 1.0, MAX_SECONDS))
    if not motion and not longest:
        return STILL
    fps = float(min(motion["fps"] if motion else 15, max_fps))
    cycles = 1
    if not motion:
        seconds = longest
    elif not longest:
        seconds = motion["seconds"]
    elif longest <= motion["seconds"]:
        seconds = min(MAX_SECONDS, longest * max(1, round(motion["seconds"] / longest)))
    else:
        seconds, cycles = longest, max(1, round(longest / motion["seconds"]))
    fps = min(fps, MAX_FRAMES / seconds)
    return Timeline(max(2, round(seconds * fps)), fps, cycles)


class Item:
    """One layer, ready to be drawn at any moment of the loop."""

    def __init__(self, layer: dict[str, Any], scene: Scene):
        self.layer, self.scene = layer, scene
        self.kind = layer["type"]
        self.sprite: Sprite | None = None
        self.block: TextBlock | None = None
        self.clip: np.ndarray | None = None
        lay = scene.lay
        if self.kind == "text":
            self.block = TextBlock(layer, lay.box_w, lay.box_h, lay.x, lay.y)
            self.cx, self.cy = self.block.cx, self.block.cy
            self.w, self.h = self.block.box_w, self.block.h
        else:
            self.cx, self.cy = lay.x + layer["x"] * lay.box_w, lay.y + layer["y"] * lay.box_h
            self.w = max(2.0, layer["w"] * lay.box_w)
            if self.kind == "picture":
                self._picture_size()
            else:
                px = draw_sticker(layer["sticker"], round(self.w))
                self.h = float(px.shape[0])
        self.covers = self._covers()

    def _picture_size(self) -> None:
        self.asset = self.scene.assets.get(self.layer["asset"])
        m, c = self.asset.media, self.layer["crop"]
        self.h = max(2.0, self.w * (m.height * c["h"]) / (m.width * c["w"]))
        # A picture meant to fill the canvas fills it to the last pixel.
        lay = self.scene.lay
        if abs(self.w - lay.box_w) < 1.6 and abs(self.h - lay.box_h) < 1.6:
            self.w, self.h = lay.box_w, lay.box_h

    def _covers(self) -> bool:
        lay = self.scene.lay
        if self.kind != "picture" or self.layer["rotate"] % 360 or self.asset.media.transparent:
            return False
        if self.layer["opacity"] < 1 or self.layer["radius"] or self.layer["outline"] or self.layer["asset"] == "cutout":
            return False
        left, top = self.cx - self.w / 2, self.cy - self.h / 2
        return left <= 0.6 and top <= 0.6 and left + self.w >= lay.w - 0.6 and top + self.h >= lay.h - 0.6

    @property
    def moves(self) -> bool:
        return self.clip is not None

    # -------------------------------------------------------- pixels

    def _pixel_size(self, density: float) -> tuple[int, int]:
        """Pixels to draw this picture with: never many more than the canvas can show."""
        k = min(density, 2400 / max(self.w, self.h))
        return max(1, round(self.w * k)), max(1, round(self.h * k))

    def prepare(self, density: float) -> None:
        """Make the pixels once, before frames are drawn (several threads read them afterwards)."""
        layer = self.layer
        if self.kind == "text":
            self.sprite = self.block.sprite(density)
            return
        if self.kind == "sticker":
            px = draw_sticker(layer["sticker"], round(self.w * density))
            if layer["flip"]:
                px = np.ascontiguousarray(px[:, ::-1])
            self.sprite = Sprite(px, self.cx, self.cy, px.shape[1] / self.w, layer["opacity"], layer["rotate"])
            return
        size = self._pixel_size(density)
        m = self.asset.media
        still = self.scene.time is STILL
        if m.moving and not still:
            t = self.scene.time
            crop = self.crop_pixels()
            self.clip = decode_frames(m, size, t.fps, min(t.frames, round(MAX_SECONDS * t.fps)), self.scene.tmp, crop)
            self._finish_as(self.clip[0], density)
            return
        at = self.scene.still_at if m.moving else 0.0
        key = jdump([self.asset.id, size, at, *(layer[k] for k in ("crop", "flip", "effects", "radius", "outline", "shadow"))])
        px = CACHE.get(key + jdump([round(self.scene.lay.unit), round(density, 4)]), lambda: self._still(size, at, density))
        self.sprite = Sprite(px, self.cx, self.cy, size[0] / self.w, layer["opacity"], layer["rotate"])

    def crop_pixels(self) -> tuple[int, int, int, int] | None:
        m, c = self.asset.media, self.layer["crop"]
        if c == {"x": 0, "y": 0, "w": 1, "h": 1}:
            return None
        w, h = max(1, round(m.width * c["w"])), max(1, round(m.height * c["h"]))
        return min(round(m.width * c["x"]), m.width - w), min(round(m.height * c["y"]), m.height - h), w, h

    def _still(self, size: tuple[int, int], at: float, density: float) -> np.ndarray:
        px = self.scene.source(self.asset, at)
        crop = self.crop_pixels()
        if crop:
            x, y, w, h = crop
            px = px[y : y + h, x : x + w]
        return self._finish(px, size, density)

    def _finish_as(self, px: np.ndarray, density: float) -> None:
        done = self._finish(px, (px.shape[1], px.shape[0]), density)
        self.sprite = Sprite(done, self.cx, self.cy, px.shape[1] / self.w, self.layer["opacity"], self.layer["rotate"])

    def _finish(self, px: np.ndarray, size: tuple[int, int], density: float) -> np.ndarray:
        """Crop is done; now size, flip, effects, corners, outline and shadow."""
        layer = self.layer
        if px.shape[2] == 4:  # resize premultiplied, or hidden colours bleed into the edge
            out = scale_to(premultiply(px), *size)
            color, alpha = straight(out)
        else:
            color, alpha = scale_to(px, *size), None
        if layer["flip"]:
            color = np.ascontiguousarray(color[:, ::-1])
            alpha = None if alpha is None else np.ascontiguousarray(alpha[:, ::-1])
        unit = self.scene.lay.unit * density
        if layer["effects"]:
            color, alpha = effects.apply(color, alpha, layer["effects"], unit)
        w, h = size
        if layer["radius"]:
            corners = _rounded_mask(w, h, layer["radius"] * min(w, h))
            alpha = corners if alpha is None else cv2.multiply(alpha, corners, scale=1 / 255)
        out = premultiply(color) if alpha is None else join(color, alpha)
        if layer["outline"] and layer["outline"]["width"] > 0:
            out = _outline(out, layer["outline"]["width"] * self.scene.lay.box_w * density, layer["outline"]["color"])
        if layer["shadow"]:
            out = _shadow(out, unit)
        return out

    def at(self, i: int) -> Sprite:
        """The layer's own pixels at frame i."""
        if self.clip is None:
            return self.sprite
        px = self.clip[i % len(self.clip)]
        done = self._finish(np.asarray(px), (px.shape[1], px.shape[0]), self.sprite.density)
        return replace(self.sprite, px=done)


def _rounded_mask(w: int, h: int, r: float) -> np.ndarray:
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    qx = np.abs(x + 0.5 - w / 2) - (w / 2 - r)
    qy = np.abs(y + 0.5 - h / 2) - (h / 2 - r)
    d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    return (np.clip(0.5 - d, 0, 1) * 255).astype(np.uint8)


def _outline(px: np.ndarray, width: float, color: str) -> np.ndarray:
    """A sticker edge that follows the shape. The picture grows by the outline on every side."""
    pad = int(np.ceil(width)) + 2
    px = cv2.copyMakeBorder(px, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
    solid = px[..., 3].copy()
    solid[solid < 40] = 0  # faint leftovers around a cutout shouldn't get an outline of their own
    out = tint(grow(solid, width), color)
    over(out, px)
    return out


def _shadow(px: np.ndarray, unit: float) -> np.ndarray:
    soft, drop = unit * 0.018, round(unit * 0.014)
    pad = int(np.ceil(soft * 3)) + drop
    px = cv2.copyMakeBorder(px, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
    a = np.zeros_like(px[..., 3])
    a[drop:] = px[: px.shape[0] - drop, :, 3]
    shade = cv2.convertScaleAbs(blur(a, soft), alpha=0.45)
    out = np.dstack([np.zeros((*shade.shape, 3), np.uint8), shade])
    over(out, px)
    return out


class Scene:
    """A recipe at one size, ready to give any frame. `frame` may be called from several threads."""

    def __init__(
        self, recipe: dict[str, Any], assets: Assets, lay: Layout, tmp: Path, time: Timeline = STILL, still_at: float = 0.0
    ):
        self.recipe, self.assets, self.lay, self.tmp, self.time = recipe, assets, lay, tmp, time
        self.still_at = still_at
        self.motion = recipe["motion"]
        self.items = [Item(layer, self) for layer in recipe["layers"]]
        self.act = motions.make(self) if self.motion else None
        for item in self.items:
            item.prepare(self.act.density(item) if self.act else 1.0)
        self.rest = self._background()
        self._held: np.ndarray | None = None
        if self.act:
            self.act.ready()

    # --------------------------------------------------------- sources

    def source(self, asset: AssetFile, at: float = 0.0) -> np.ndarray:
        m = asset.media

        def load() -> np.ndarray:
            if m.kind == "video" and at > 0:
                return video_frame(m.path, m.format, at * max(0.0, (m.seconds or 0) - 0.05))
            if m.kind == "animated" and at > 0:
                frames = decode_frames(m, (m.width, m.height), 10, 80, self.tmp)
                return np.array(frames[min(len(frames) - 1, int(at * len(frames)))])
            return load_still(m.path, m.format)

        return CACHE.get(f"{asset.id}@{at:.2f}", load)

    def _behind_picture(self) -> np.ndarray:
        """The picture a blurred ground is made of. A cutout has nothing behind it, so the original stands in."""
        spec = self.recipe["background"]
        if spec["kind"] == "picture":
            return self.source(self.assets.get(spec["asset"]))
        for item in self.items:
            if item.kind == "picture" and not item.asset.media.transparent:
                return self.source(item.asset)
        return self.source(self.assets.get("original"))

    # --------------------------------------------------------- ground

    def _background(self) -> np.ndarray:
        """What every frame starts from."""
        lay, spec = self.lay, self.recipe["background"]
        kind = spec["kind"]
        wants = self._behind_picture() if kind in ("blur", "picture") else None
        key = None
        if kind in ("gradient", "pattern"):
            key = jdump([kind, lay.w, lay.h, *(spec[k] for k in ("color", "color2", "angle", "pattern", "amount"))])
        make = lambda: ground.background(spec, lay.w, lay.h, wants)  # noqa: E731
        px = CACHE.get(key, make) if key else make()
        bars = self.recipe["size"].get("bars")
        if px is not None:
            out = premultiply(px)
        else:
            out = np.zeros((lay.h, lay.w, 4), np.uint8)
            if kind == "transparent" and not lay.see_through:
                out[...] = 255
        if bars:
            self._bars(out, bars)
        if kind != "none" or out[..., 3].min() == 255:
            return out
        # `none` shows a soft copy of the picture wherever nothing covers the canvas, unless the
        # place it is going to can show through.
        trial = out.copy()
        for item in self.items:
            draw(trial, item.sprite)
        whole = trial[..., 3].min() >= 250
        if (whole and not self._shows_edges()) or (not whole and lay.bare):
            return out
        under = premultiply(ground.blurred(self._behind_picture(), lay.w, lay.h))
        over(under, out)
        return under

    def _shows_edges(self) -> bool:
        return self.act is not None and self.act.bares

    def _bars(self, out: np.ndarray, bars: dict[str, Any]) -> None:
        lay = self.lay
        whole = 1 + bars["top"] + bars["bottom"]
        x0, x1 = round(lay.x), round(lay.x + lay.box_w)
        top, bottom = round(lay.y), round(lay.y + lay.box_h)
        color = tint(np.full((1, 1), 255, np.uint8), bars["color"])[0, 0]
        out[top : round(lay.y + lay.box_h * bars["top"] / whole), x0:x1] = color
        out[round(lay.y + lay.box_h * (1 - bars["bottom"] / whole)) : bottom, x0:x1] = color

    # --------------------------------------------------------- frames

    def frame(self, i: int = 0, phase: float | None = None) -> np.ndarray:
        """Frame i as premultiplied RGBA. `phase` (0..1) picks a moment of the motion instead."""
        act = self.act
        if act is None:
            canvas = self.rest.copy()
            for item in self.items:
                draw(canvas, item.at(i))
            return self._effects(canvas, i)
        if phase is None:
            phase = i * self.time.cycles / self.time.frames % 1
        if self.motion["loop"] == "pingpong":
            phase = 1 - abs(1 - 2 * phase)
        if not act.holds or any(e["id"] in effects.RESTLESS for e in self.recipe["effects"]):
            return act.finish(self._effects(act.compose(i, phase), i), i, phase)
        if self._held is None:
            self._held = self._effects(act.compose(i, phase), i)
        return act.finish(self._held.copy(), i, phase)

    def _effects(self, canvas: np.ndarray, i: int) -> np.ndarray:
        if not self.recipe["effects"]:
            return canvas
        color, alpha = straight(canvas)
        beat = int(i * 8 / self.time.fps)
        color, alpha = effects.apply(color, None if alpha.min() == 255 else alpha, self.recipe["effects"], self.lay.unit, beat)
        return premultiply(color) if alpha is None else join(color, alpha)

    @property
    def transparent(self) -> bool:
        return bool(self.rest[..., 3].min() < 255) and bool(self.frame(0)[..., 3].min() < 250)

    def frames(self, threads: int = 4, stop: Callable[[], None] = lambda: None) -> Iterator[np.ndarray]:
        """Every frame in order, drawn a few at a time. `stop` may raise to end early."""
        with ThreadPoolExecutor(threads) as pool:
            waiting = []
            for i in range(self.time.frames):
                waiting.append(pool.submit(self.frame, i))
                if len(waiting) >= threads * 2:
                    yield waiting.pop(0).result()
                    stop()
            for f in waiting:
                yield f.result()

    def handles(self) -> list[dict[str, Any]]:
        """Where each layer ended up, as fractions of the canvas, for the client's handles."""
        w, h = self.lay.w, self.lay.h
        return [
            {
                "id": item.layer["id"],
                "x": round(item.cx / w, 5),
                "y": round(item.cy / h, 5),
                "w": round(item.w / w, 5),
                "h": round(item.h / h, 5),
                "rotate": item.layer["rotate"],
            }
            for item in self.items
        ]
