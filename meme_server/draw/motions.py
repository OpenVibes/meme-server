"""The 22 motions. Each is a function of a phase that runs 0..1 and starts where the picture is whole, so the first
frame is a good poster and the last one meets the first.

A motion moves a group: `picture` = the pictures with the stickers on them, `text` = every text by itself,
`all` = everything but the ground. Nothing here changes the brightness of a large area more than three times a second."""

from __future__ import annotations

import math
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from ..db import NotFound
from . import effects, overlays
from .pixels import blur, draw, join, over, straight

if TYPE_CHECKING:
    from .stage import Item, Scene

TAU = 2 * math.pi


@dataclass(frozen=True)
class Pose:
    """How far a group is from rest: moved, stretched and turned about a point given from its centre."""

    dx: float = 0
    dy: float = 0
    sx: float = 1
    sy: float = 1
    rot: float = 0
    pivot: tuple[float, float] = (0, 0)
    opacity: float = 1


@dataclass
class Group:
    items: list[Item]
    cx: float
    cy: float
    w: float
    h: float
    covers: bool = False
    zoom: float = 1.0
    order: int = 0


@dataclass
class Piece:
    """Neighbouring layers of one group, drawn together. `group` is None for layers that stay put."""

    group: Group | None
    items: list[Item] = field(default_factory=list)
    px: np.ndarray | None = None  # the layers on an empty canvas, once drawn


def ease(t: float) -> float:
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


def part(p: float, start: float, end: float) -> float:
    return min(max((p - start) / (end - start), 0), 1)


def spring(t: float) -> float:
    """0 to 1 with a hop over the mark."""
    return 0.0 if t <= 0 else 1 - math.exp(-6.5 * t) * math.cos(8.2 * t)


class Act:
    bares = False  # the ground shows where a full picture was
    after = False  # works on the finished frame

    def __init__(self, scene: Scene):
        m = scene.recipe["motion"]
        self.scene, self.id, self.a, self.target, self.seconds = scene, m["id"], m["amount"], m["target"], m["seconds"]
        self.unit = scene.lay.unit
        self.groups = self._groups()
        self.lock = threading.Lock()
        self.kept: dict[Any, Any] = {}

    def _groups(self) -> list[Group]:
        items, lay = self.scene.items, self.scene.lay
        if self.target == "text":
            texts = [x for x in items if x.kind == "text"]
            return [Group([x], x.cx, x.cy, x.w, x.h, order=i) for i, x in enumerate(texts)]
        moved = items if self.target == "all" else [x for x in items if x.kind != "text"]
        if not moved:
            return []
        covers = any(x.covers for x in moved)
        first = next((x for x in moved if x.kind == "picture"), moved[0])
        if self.target == "all" or covers:
            return [Group(list(moved), lay.x + lay.box_w / 2, lay.y + lay.box_h / 2, lay.box_w, lay.box_h, covers)]
        return [Group(list(moved), first.cx, first.cy, first.w, first.h)]

    def density(self, item: Item) -> float:
        """How many pixels to prepare for each one shown, so what grows stays sharp."""
        return 1.0

    def ready(self) -> None:
        """Called once the layers have their pixels: draw what never changes."""
        owner = {id(x): g for g in self.groups for x in g.items}
        self.pieces: list[Piece] = []
        for item in self.scene.items:
            g = owner.get(id(item))
            if not self.pieces or self.pieces[-1].group is not g:
                self.pieces.append(Piece(g))
            self.pieces[-1].items.append(item)
        for g in self.groups:
            self._tighten(g)
        self.base = self.scene.rest.copy()
        while self.pieces and self.pieces[0].group is None and not any(x.moves for x in self.pieces[0].items):
            for item in self.pieces.pop(0).items:
                draw(self.base, item.sprite)

    def _tighten(self, g: Group) -> None:
        """A cutout's box is its subject, not the empty frame round it."""
        first = next((x for x in g.items if x.kind == "picture"), None)
        if g.covers or first is None or self.target == "all":
            return
        x, y, w, h = self.subject(first)
        g.cx, g.cy, g.w, g.h = x + w / 2, y + h / 2, w, h

    def subject(self, item: Item) -> tuple[float, float, float, float]:
        """Where the subject of a picture is on the canvas: left, top, width, height."""
        left, top = item.cx - item.w / 2, item.cy - item.h / 2
        alpha = item.sprite.px[..., 3]
        inner = None
        if alpha.min() < 100:
            w, h = item.sprite.size
            inner, left, top = (alpha > 90).astype(np.uint8), item.cx - w / 2, item.cy - h / 2
        elif item.layer["asset"] == "original":
            try:
                cut = self.scene.source(self.scene.assets.get("cutout"))
            except NotFound:
                cut = None
            if cut is not None and cut.shape[2] == 4:
                x, y, cw, ch = item.crop_pixels() or (0, 0, item.asset.media.width, item.asset.media.height)
                kx, ky = cut.shape[1] / item.asset.media.width, cut.shape[0] / item.asset.media.height
                inner = (cut[round(y * ky) : round((y + ch) * ky), round(x * kx) : round((x + cw) * kx), 3] > 90).astype(np.uint8)
                inner = inner[:, ::-1] if item.layer["flip"] else inner
        if inner is None or not inner.any():
            return left, top, item.w, item.h
        x, y, w, h = cv2.boundingRect(np.ascontiguousarray(inner))
        across, down = (item.sprite.size if alpha.min() < 100 else (item.w, item.h))
        kx, ky = across / inner.shape[1], down / inner.shape[0]
        return left + x * kx, top + y * ky, w * kx, h * ky

    def compose(self, i: int, p: float) -> np.ndarray:
        """Everything up to the top-level effects."""
        canvas = self.base.copy()
        for piece in self.pieces:
            if piece.group is None:
                for item in piece.items:
                    draw(canvas, item.at(i))
            else:
                self.move(canvas, piece, i, p)
        return canvas

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        for item in piece.items:
            draw(canvas, item.at(i))

    def finish(self, canvas: np.ndarray, i: int, p: float) -> np.ndarray:
        """After the top-level effects."""
        return canvas

    @property
    def holds(self) -> bool:
        """True when `compose` gives the same picture every time."""
        return self.after and not any(x.moves for x in self.scene.items)

    # ------------------------------------------------------------ for the kinds below

    def layer(self, piece: Piece, i: int) -> np.ndarray:
        """A piece on its own see-through canvas."""
        if piece.px is not None:
            return piece.px
        px = np.zeros_like(self.base)
        for item in piece.items:
            draw(px, item.at(i))
        if not any(x.moves for x in piece.items):
            piece.px = px
        return px

    def once(self, key: Any, make: Callable[[], Any]) -> Any:
        if key not in self.kept:
            value = make()
            with self.lock:
                self.kept.setdefault(key, value)
        return self.kept[key]

    def step(self, p: float, rate: float, every: int = 1) -> int:
        """Which of the steps of a jerky motion this is, `rate` a second, a whole number of times `every`."""
        n = max(every, round(self.seconds * rate / every) * every)
        return int(p * n + 1e-6) % n


# ------------------------------------------------------------------ moved whole


def shake(g: Group, p: float, act: Act) -> Pose:
    n = act.step(p, 12)
    angle = n * 2.39996 + 0.7 + g.order * 1.3  # the golden angle: every jump goes somewhere new
    far = act.unit * (0.012 + 0.038 * act.a) * (0.72 + 0.28 * math.sin(n * 1.7))
    return Pose(far * math.cos(angle), far * math.sin(angle), rot=(0.8 + 4.5 * act.a) * math.sin(n * 2.1 + 0.5))


def bounce(g: Group, p: float, act: Act) -> Pose:
    p = (p + 0.17 + g.order * 0.12) % 1  # on the way up, so the first frame isn't the squashed one
    near = math.exp(-((min(p, 1 - p) / 0.085) ** 2))
    high = 4 * p * (1 - p)
    if g.covers:
        return Pose(dy=act.unit * 0.15 * act.a * (0.5 - high), sx=1 + 0.09 * act.a * near, sy=1 - 0.09 * act.a * near)
    squash = 0.34 * act.a * near - 0.09 * act.a * math.sin(math.pi * high) * (1 - near)
    top = min(act.unit * 0.3 * act.a, max(g.h * 0.75, act.unit * 0.05))
    return Pose(dy=-top * high, sx=1 + squash * 0.85, sy=1 - squash, pivot=(0, g.h / 2))


def pulse(g: Group, p: float, act: Act) -> Pose:
    def beat(at: float) -> float:
        t = ((p - at) % 1) / 0.055
        return t * math.exp(1 - t)

    s = 1 + 0.26 * act.a * (beat(0.08) + 0.62 * beat(0.3))
    return Pose(sx=s, sy=s)


def zoompunch(g: Group, p: float, act: Act) -> Pose:
    t = spring(part(p, 0.24, 0.5)) * (1 - ease(part(p, 0.84, 0.97)))
    s = 1 + (0.18 + 1.0 * act.a) * t + 0.05 * part(p, 0.4, 0.84) * (1 - ease(part(p, 0.84, 0.97)))
    kick = math.exp(-part(p, 0.24, 1) * 16) * (p >= 0.24)
    return Pose(act.unit * 0.02 * kick * math.sin(p * 190), act.unit * 0.02 * kick * math.cos(p * 230), s, s, 3 * act.a * t)


def spin(g: Group, p: float, act: Act) -> Pose:
    s = 0.86 if g.covers else 1
    return Pose(sx=s, sy=s, rot=360 * p * (2 if act.a > 0.7 else 1))


def swing(g: Group, p: float, act: Act) -> Pose:
    far = 9 * act.a if g.covers else 30 * act.a
    return Pose(rot=far * math.sin(TAU * (p + g.order * 0.13)), pivot=(0, -g.h * 0.56))


def float_(g: Group, p: float, act: Act) -> Pose:
    t = TAU * (p + g.order * 0.21)
    far = act.unit * 0.085 * act.a * (0.5 if g.covers else 1)
    return Pose(far * 0.35 * math.sin(t + 1.1), -far * math.sin(t), rot=(2.4 if g.covers else 6) * act.a * math.sin(t + 0.8))


def slide(g: Group, p: float, act: Act) -> Pose:
    out, into = part(p, 0.4, 0.62) ** 2.4, part(p, 0.66, 0.92)
    w = act.scene.lay.w
    if p < 0.64:
        right = (w - g.cx + g.w * 0.62) * out
        drift = 0 if g.covers else act.unit * 0.02 * p
        return Pose(right + drift, rot=7 * act.a * out, sx=1 + 0.12 * act.a * out)
    left = -(g.cx + g.w * 0.62) * (1 - spring(into))
    return Pose(left, rot=5 * act.a * (1 - ease(into)), sx=1 + 0.1 * act.a * (1 - ease(into)))


def pop(g: Group, p: float, act: Act) -> Pose:
    p = min(1, p + 0.05 * (g.order % 4) * (p > 0.7) * (1 - p) / 0.3)
    if p < 0.66:
        t = part(p, 0.54, 0.66)
        s = 1 + 0.1 * math.sin(math.pi * min(1, t * 1.6)) * (t < 0.625) - ease((t - 0.35) / 0.65) * (t > 0.35)
    else:
        s = spring(part(p, 0.7, 0.98)) * (1 + 0.1 * act.a * math.sin(math.pi * part(p, 0.7, 0.98)))
    s = max(0.0, s)
    return Pose(sx=s, sy=s, rot=-14 * act.a * (1 - min(1, s)))


class Move(Act):
    POSES = {
        "shake": shake, "bounce": bounce, "pulse": pulse, "zoompunch": zoompunch, "spin": spin, "swing": swing, "float": float_,
        "slide": slide, "pop": pop,
    }  # fmt: skip

    def __init__(self, scene: Scene):
        super().__init__(scene)
        self.pose = self.POSES[self.id]
        self.bares = self.id in ("spin", "slide", "pop") and any(g.covers for g in self.groups)
        phases = np.linspace(0, 1, 64, endpoint=False)
        for g in self.groups:
            poses = [self.pose(g, float(p), self) for p in phases]
            if g.covers and not self.bares:
                g.zoom = self._cover(g, poses)
            self.grown = max(getattr(self, "grown", 1.0), g.zoom * max(max(q.sx, q.sy) for q in poses))

    def _cover(self, g: Group, poses: list[Pose]) -> float:
        """The least a full picture must grow so its edges never come into view."""
        lay = self.scene.lay
        corners = np.array([[0, 0], [lay.w, 0], [0, lay.h], [lay.w, lay.h]], float)
        middle = np.array([g.cx, g.cy])
        zoom = 1.0
        for q in poses:
            at = np.array([g.cx + q.pivot[0], g.cy + q.pivot[1]])
            c, s = math.cos(math.radians(q.rot)), math.sin(math.radians(q.rot))
            back = at + (corners - at - (q.dx, q.dy)) @ np.array([[c, -s], [s, c]]) / (q.sx, q.sy)
            zoom = max(zoom, float((np.abs(back - middle) / (lay.w / 2, lay.h / 2)).max()) + 0.004)
        return min(zoom, 1.8)

    def density(self, item: Item) -> float:
        mine = any(item is x for g in self.groups for x in g.items)
        return min(1.6, max(1.0, self.grown)) if mine else 1.0

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        g = piece.group
        q = self.pose(g, p, self)
        x, y = g.cx + q.pivot[0], g.cy + q.pivot[1]
        for item in piece.items:
            s = item.at(i)
            if g.zoom > 1 and item.kind != "text":
                z = g.zoom
                s = replace(s, cx=g.cx + (s.cx - g.cx) * z, cy=g.cy + (s.cy - g.cy) * z, density=s.density / z)
            draw(canvas, s, q.dx, q.dy, q.sx, q.sy, q.rot, (x - s.cx, y - s.cy), q.opacity)


# ------------------------------------------------------------------ bent


class Boil(Act):
    """The lines of a hand-drawn film: three drawings of the same thing, held in turn."""

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        n = self.step(p, 8, 3) % 3
        key = None if any(x.moves for x in piece.items) else (id(piece), n)
        px = self.once(key, lambda: self._redraw(piece, i, n)) if key else self._redraw(piece, i, n)
        over(canvas, px)

    def _field(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        h, w = self.base.shape[:2]
        cell = self.unit * 0.062
        rng = np.random.default_rng(70 + n)
        far = self.unit * (0.0015 + 0.0075 * self.a)
        noise = rng.uniform(-1, 1, (2, max(4, round(h / cell)), max(4, round(w / cell)))).astype(np.float32)
        x, y = effects.grid(h, w)
        dx, dy = (cv2.resize(m, (w, h), interpolation=cv2.INTER_CUBIC) * far for m in noise)
        return x + dx, y + dy

    def _redraw(self, piece: Piece, i: int, n: int) -> np.ndarray:
        edge = cv2.BORDER_REPLICATE if piece.group.covers else cv2.BORDER_CONSTANT
        return cv2.remap(self.layer(piece, i), *self.once(n, lambda: self._field(n)), cv2.INTER_LINEAR, borderMode=edge)


class Wobble(Act):
    """Jelly: the foot stays, the rest leans after it a little late."""

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        g, a, u = piece.group, self.a, self.unit
        px = self.layer(piece, i)
        h, w = px.shape[:2]
        x, y = effects.grid(h, w)
        foot = g.cy + g.h / 2
        p = p + g.order * 0.15
        up = np.clip((foot - np.arange(h, dtype=np.float32)) / max(g.h, 1), -0.2, 1.6)
        reach = min(u * 0.17, g.h * 0.5) * a * (0.7 if g.covers else 1)
        lean = reach * np.sign(up) * np.abs(up) ** 1.25 * np.sin(TAU * (p - 0.3 * up))
        tall = 1 + 0.13 * a * math.sin(2 * TAU * p + 0.9) * (0.4 if g.covers else 1)
        wide = 1 / math.sqrt(tall)
        zoom = 1 + 0.1 * a if g.covers else 1
        sx = g.cx + (x - g.cx - lean[:, None].astype(np.float32)) / (wide * zoom)
        sy = foot + (y - foot) / (tall * zoom)
        edge = cv2.BORDER_REFLECT_101 if g.covers else cv2.BORDER_CONSTANT
        over(canvas, cv2.remap(px, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR, borderMode=edge))


class Depth(Act):
    """A small sway of the head: near things move more than far ones."""

    def ready(self) -> None:
        super().ready()
        self.maps = {id(x): self._near(x) for g in self.groups for x in g.items if x.kind == "picture"}

    def _near(self, item: Item) -> np.ndarray:
        path = self.scene.assets.depth(item.layer["asset"])
        m, crop = item.asset.media, item.crop_pixels()
        if path is not None:
            d = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            d = cv2.resize(d, (m.width, m.height), interpolation=cv2.INTER_LINEAR)
            if crop:
                d = d[crop[1] : crop[1] + crop[3], crop[0] : crop[0] + crop[2]]
            d = d[:, ::-1] if item.layer["flip"] else d
        else:  # until the model has looked, the subject is near and the edges are far
            h, w = max(2, round(item.h)), max(2, round(item.w))
            x, y = effects.grid(h, w)
            left, top, sw, sh = self.subject(item)
            cx, cy = left + sw / 2 - item.cx + item.w / 2, top + sh / 2 - item.cy + item.h / 2
            r = np.sqrt(((x - cx) / (sw * 0.75)) ** 2 + ((y - cy) / (sh * 0.75)) ** 2)
            d = (np.clip(1.15 - r, 0, 1) * 255).astype(np.uint8)
        h, w = item.sprite.px.shape[:2]
        iw, ih = min(w, round(item.w * item.sprite.density)), min(h, round(item.h * item.sprite.density))
        d = cv2.resize(np.ascontiguousarray(d), (iw, ih), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        # Near things are made a little fatter, so the stretched part falls on what is behind them.
        d = cv2.dilate(d, np.ones((3, 3), np.uint8), iterations=max(1, round(self.unit * 0.004)))
        low, high = float(d.min()), float(d.max())
        d = blur((d - low) / max(high - low, 0.05), self.unit * 0.012)
        px, py = (w - iw) // 2, (h - ih) // 2
        return cv2.copyMakeBorder(d, py, h - ih - py, px, w - iw - px, cv2.BORDER_REPLICATE)

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        far = self.unit * 0.085 * self.a
        dx, dy = far * math.sin(TAU * p), far * 0.38 * math.cos(TAU * p)
        pictures = [x for x in piece.items if x.kind == "picture"]
        for item in piece.items:
            s = item.at(i)
            if item.kind != "picture":
                near = 0.6
                if pictures:
                    under = pictures[-1]
                    d = self.maps[id(under)]
                    x = int((item.cx - under.cx) * under.sprite.density + d.shape[1] / 2)
                    y = int((item.cy - under.cy) * under.sprite.density + d.shape[0] / 2)
                    near = float(d[min(max(y, 0), d.shape[0] - 1), min(max(x, 0), d.shape[1] - 1)])
                draw(canvas, s, dx * (near - 0.35), dy * (near - 0.35))
                continue
            d = self.maps[id(item)]
            h, w = d.shape
            x, y = effects.grid(h, w)
            # A whole picture sways inside its own frame; a cutout moves freely.
            framed = item.covers or not item.asset.media.transparent and item.sprite.px[..., 3].min() == 255
            z = 1 + 0.075 * self.a if framed else 1.0
            k = (d - 0.35) * s.density
            mx = (x - w / 2) / z + w / 2 - k * dx
            my = (y - h / 2) / z + h / 2 - k * dy
            edge = cv2.BORDER_REFLECT_101 if framed else cv2.BORDER_CONSTANT
            bent = cv2.remap(s.px, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=edge)
            draw(canvas, type(s)(bent, s.cx, s.cy, s.density, s.opacity, s.rotate))


# ------------------------------------------------------------------ looks that move; `all` takes the finished frame


class Look(Act):
    def __init__(self, scene: Scene):
        super().__init__(scene)
        self.after = self.target == "all"

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        if self.after:
            super().move(canvas, piece, i, p)
        else:
            over(canvas, self.change(self.layer(piece, i), p, piece.group.covers, piece))

    def finish(self, canvas: np.ndarray, i: int, p: float) -> np.ndarray:
        return self.change(canvas, p, True, None) if self.after else canvas

    def change(self, px: np.ndarray, p: float, covers: bool, piece: Piece | None) -> np.ndarray:
        raise NotImplementedError


class Glitch(Look):
    BURSTS = ((0.16, 0.34), (0.5, 0.58), (0.7, 0.88))

    def change(self, px: np.ndarray, p: float, covers: bool, piece: Piece | None) -> np.ndarray:
        a, u, h = self.a, self.unit, px.shape[0]
        n = self.step(p, 11)
        rng = np.random.default_rng(500 + n)
        hit = any(s <= p < e for s, e in self.BURSTS)
        shift = np.zeros(h, np.float32)
        split = u * 0.004 * (0.4 + a) * math.sin(TAU * p * 3 + 0.6)
        jump = 0
        if hit:
            for _ in range(round(4 + 12 * a)):
                y, tall = rng.uniform(0, 1), rng.uniform(0.008, 0.12)
                shift[int(y * h) : int((y + tall) * h) + 1] += rng.uniform(-1, 1) * u * 0.24 * a
            split = float(u * (0.012 + 0.045 * a) * rng.choice((-1, 1)) * rng.uniform(0.6, 1))
            jump = round(rng.uniform(-1, 1) * u * 0.03 * a)
        edge = cv2.BORDER_REPLICATE if covers else cv2.BORDER_CONSTANT
        x, y = effects.grid(*px.shape[:2])
        sx, sy = x - shift[:, None], y - jump
        channels = cv2.split(px)
        moved = [cv2.remap(channels[c], sx - o, sy, cv2.INTER_LINEAR, borderMode=edge) for c, o in ((0, split), (1, 0), (2, -split))]
        alpha = channels[3]
        if alpha.min() < 255:
            parts = [cv2.remap(alpha, sx - o, sy, cv2.INTER_LINEAR, borderMode=edge) for o in (split, 0, -split)]
            alpha = cv2.max(cv2.max(parts[0], parts[1]), parts[2])
        out = cv2.merge([*moved, alpha])
        if hit and covers:  # a few blocks from somewhere else in the picture
            w = px.shape[1]
            for _ in range(round(1 + 5 * a)):
                bw, bh = int(rng.uniform(0.08, 0.35) * w), max(2, int(rng.uniform(0.01, 0.05) * h))
                x0, y0, y1 = int(rng.uniform(0, w - bw)), int(rng.uniform(0, h - bh)), int(rng.uniform(0, h - bh))
                out[y0 : y0 + bh, x0 : x0 + bw] = px[y1 : y1 + bh, x0 : x0 + bw][..., (2, 0, 1, 3)]
        return out


class Vhs(Look):
    def change(self, px: np.ndarray, p: float, covers: bool, piece: Piece | None) -> np.ndarray:
        color, alpha = straight(px)
        n = self.step(p, 10)
        # The torn strip climbs through the picture once per loop.
        look = {"id": "vhs", "amount": 0.35 + 0.65 * self.a, "tear": 1.1 - 1.25 * ((p + 0.1) % 1)}
        color, alpha = effects.apply(color, None if alpha.min() == 255 else alpha, [look], self.unit, n)
        hop = round(self.unit * 0.006 * self.a * math.sin(n * 2.4))
        if covers and hop:
            color = np.roll(color, hop, 0)
        return cv2.cvtColor(color, cv2.COLOR_RGB2RGBA) if alpha is None else join(color, alpha)


class Rainbow(Look):
    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        if self.target != "text":
            super().move(canvas, piece, i, p)
            return
        for item in piece.items:
            draw(canvas, item.block.sprite(1.0, rainbow=p))

    def change(self, px: np.ndarray, p: float, covers: bool, piece: Piece | None) -> np.ndarray:
        color, alpha = straight(px)
        h, w = color.shape[:2]
        x, y = effects.grid(h, w)
        band = (x + y * 0.6) / (self.unit * 1.7) - p
        hue = cv2.convertScaleAbs((band % 1) * 179.99)
        full = np.full((h, w), 255, np.uint8)
        light = cv2.cvtColor(cv2.merge([hue, cv2.convertScaleAbs(full, alpha=0.8), full]), cv2.COLOR_HSV2RGB)
        hsv = cv2.cvtColor(color, cv2.COLOR_RGB2HSV)
        turned = (hsv[..., 0].astype(np.int16) + round(p * 180)) % 180
        hsv[..., 0] = turned.astype(np.uint8)
        hsv[..., 1] = cv2.convertScaleAbs(hsv[..., 1], alpha=1 + 0.35 * self.a)
        party = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
        # Coloured light over it, so greys and whites join in; blacks stay black.
        lit = cv2.multiply(party, light, scale=1.18 / 255)
        out = cv2.addWeighted(party, 1 - 0.85 * self.a, lit, 0.85 * self.a, 0)
        return cv2.cvtColor(out, cv2.COLOR_RGB2RGBA) if alpha.min() == 255 else join(out, alpha)


# ------------------------------------------------------------------ things in the air


class Overlay(Act):
    """`picture`: over the pictures but under the words. `all`: on top of everything."""

    def __init__(self, scene: Scene):
        super().__init__(scene)
        self.after = self.target == "all"
        self.paint = getattr(overlays, self.id)

    def ready(self) -> None:
        last = max((i for i, x in enumerate(self.scene.items) if x.kind != "text"), default=-1)
        self.under, self.over = self.scene.items[: last + 1], self.scene.items[last + 1 :]
        self.base, self.pieces = self.scene.rest.copy(), []
        self.fixed = not any(x.moves for x in self.under)
        if self.fixed:
            for item in self.under:
                draw(self.base, item.sprite)
        first = next((x for x in self.scene.items if x.kind == "picture"), None)
        lay = self.scene.lay
        box = self.subject(first) if first else (lay.x, lay.y, lay.box_w, lay.box_h)
        self.air = overlays.Air(lay.w, lay.h, self.unit, self.a, self.seconds, box, self.once, float(self.base[..., :3].mean()))

    def compose(self, i: int, p: float) -> np.ndarray:
        canvas = self.base.copy()
        for item in [] if self.fixed else self.under:
            draw(canvas, item.at(i))
        if not self.after:
            self.paint(canvas, p, self.air)
        for item in self.over:
            draw(canvas, item.at(i))
        return canvas

    def finish(self, canvas: np.ndarray, i: int, p: float) -> np.ndarray:
        if self.after:
            self.paint(canvas, p, self.air)
        return canvas


# ------------------------------------------------------------------ words


class Typewriter(Act):
    """The words are there, get deleted, and are typed again."""

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        for item in piece.items:
            n = item.block.clusters
            hold = 0.42 - 0.12 * self.a  # more amount, slower typing
            if p < hold:
                shown, caret = n, int(p * self.seconds * 2.5) % 2 == 0
            elif p < hold + 0.1:
                shown, caret = round(n * (1 - part(p, hold, hold + 0.1))), True
            else:
                shown, caret = round(n * part(p, hold + 0.14, 0.97)), True
            draw(canvas, self.once((id(item), shown, caret), lambda: item.block.sprite(1.0, shown=shown, caret=caret)))


class Wordpop(Act):
    """The words leave together and come back one by one."""

    def move(self, canvas: np.ndarray, piece: Piece, i: int, p: float) -> None:
        if p < 0.34:
            for item in piece.items:
                draw(canvas, item.sprite)
            return
        for item in piece.items:
            n = max(1, item.block.words)
            if p < 0.42:
                gone = 1 - ease(part(p, 0.34, 0.42))
                draw(canvas, item.sprite, sx=gone, sy=gone)
                continue

            def scale(k: int, n: int = n) -> float:
                start = 0.45 + 0.4 * k / n
                return spring(part(p, start, start + 0.13))

            draw(canvas, item.block.sprite(1.0, word_scale=scale))


ACTS: dict[str, type[Act]] = {
    **dict.fromkeys(Move.POSES, Move),
    "boil": Boil, "wobble": Wobble, "depth": Depth, "glitch": Glitch, "vhs": Vhs, "rainbow": Rainbow,
    **dict.fromkeys(("steam", "confetti", "sparkle", "speedlines", "snow"), Overlay),
    "typewriter": Typewriter, "wordpop": Wordpop,
}  # fmt: skip


def make(scene: Scene) -> Act:
    return ACTS[scene.recipe["motion"]["id"]](scene)
