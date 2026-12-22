"""Recipes drawn straight from files, without a server."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
from conftest import drawing, gif
from PIL import Image

from meme_server import media
from meme_server.draw import stage
from meme_server.draw.stickers import DRAWN
from meme_server.recipe import normalise

WORDS = {"type": "text", "text": "Monday could be an email", "y": 0.12}
COVER = {"layers": [{"type": "picture"}, WORDS]}
CUT = {
    "size": {"platform": "ig-square"},
    "background": {"kind": "pattern", "pattern": "checks"},
    "layers": [{"type": "picture", "asset": "cutout", "w": 0.7}, {"type": "sticker", "sticker": "😂", "x": 0.8, "y": 0.75}, WORDS],
}


class Box:
    """What a recipe can name: the face on its wall, the face alone, a GIF and pure noise."""

    def __init__(self, folder: Path):
        noise = np.random.default_rng(1).normal(128, 80, (420, 340, 3)).clip(0, 255).astype(np.uint8)
        for name, im in {"original": drawing(), "cutout": drawing(mode="RGBA"), "noise": Image.fromarray(noise)}.items():
            im.save(folder / f"{name}.png")
        (folder / "moving.gif").write_bytes(gif())
        self.files = {p.stem: stage.AssetFile(f"{folder.name}-{p.stem}", media.identify(p)) for p in folder.iterdir()}

    def get(self, ref: str) -> stage.AssetFile:
        return self.files[ref]

    def depth(self, ref: str) -> Path | None:
        return None


def scene(recipe: dict[str, Any], box: Box, tmp: Path, side: int = 160, platform: str | None = None) -> stage.Scene:
    r = normalise(recipe, sticker_ids=DRAWN)
    return stage.Scene(r, box, stage.layout(r, box, platform, side), tmp, stage.timeline(r, box))


def opened(data: bytes | Path) -> Image.Image:
    return Image.open(io.BytesIO(data) if isinstance(data, bytes) else data)
