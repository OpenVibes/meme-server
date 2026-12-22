"""Between a meme and the drawing code: which files a recipe may use, and what to call the result."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, TypeVar

from . import catalogue as cat
from . import recipe as recipes
from .db import NotFound
from .draw.stage import AssetFile
from .draw.stickers import DRAWN
from .library import Library

PLAIN = {"v": 1, "size": {"platform": "original"}, "layers": [{"id": "pic", "type": "picture", "asset": "original"}]}
NAMED = {"cutout": "The cutout isn't ready yet.", "plate": "The picture without its subject isn't ready yet."}
T = TypeVar("T")


class AssetBox:
    """The pictures one meme's recipes can use, by the names recipes use for them."""

    def __init__(self, lib: Library, meme: dict[str, Any]):
        self.lib, self.meme = lib, meme
        self.found: dict[str, AssetFile] = {}

    def get(self, ref: str) -> AssetFile:
        if ref not in self.found:
            self.found[ref] = self._find(ref)
        return self.found[ref]

    def _find(self, ref: str) -> AssetFile:
        if ref == "original":
            return AssetFile(self.meme["id"], self.lib.meme_media(self.meme))
        row = self.row(ref)
        return AssetFile(row["id"], self.lib.asset_media(row))

    def row(self, ref: str) -> dict[str, Any]:
        if ref in NAMED:
            row = self.lib.latest_asset(self.meme["id"], ref)
            if not row:
                raise NotFound(NAMED[ref])
            return row
        return self.lib.asset(ref)

    def root(self, ref: str) -> str:
        """The picture this one was made from, going back to the first. They all share its depth."""
        for _ in range(20):
            if ref == "original":
                break
            row = self.row(ref)
            if not row["made_from"]:
                return row["id"]
            ref = row["made_from"]
        return ref

    def depth(self, ref: str) -> Path | None:
        try:
            root = self.root(ref)
        except NotFound:
            return None
        q = "SELECT * FROM assets WHERE uid=? AND meme_id=? AND kind='depth' AND made_from=? ORDER BY created_at DESC"
        row = self.lib.db.one(q, (self.lib.uid, self.meme["id"], root))
        return self.lib.asset_path(row) if row else None


def captioned(asset: str, top: str = "", bottom: str = "") -> dict[str, Any]:
    """A picture with a line above and a line below, the way memes are made."""
    layers: list[dict[str, Any]] = [{"id": "pic", "type": "picture", "asset": asset}]
    layers += [{"id": id, "type": "text", "text": t, "y": y} for id, t, y in (("top", top, 0.1), ("bottom", bottom, 0.9)) if t]
    return {"v": 1, "size": {"platform": "original"}, "layers": layers}


def checked(lib: Library, meme: dict[str, Any], recipe: Any, promised: tuple[str, ...] = ()) -> dict[str, Any]:
    """The full recipe, or 422. `promised` names assets that may still be missing because a job makes them first."""
    box = AssetBox(lib, meme)

    def check(ref: str, field: str) -> str:
        if ref == "original" or ref in promised:
            return ref
        try:
            box.row(ref)
        except NotFound as e:
            raise recipes.bad(field, NAMED.get(ref, "there is no such asset.")) from e
        return ref

    return recipes.normalise(recipe, check, DRAWN)


def starting(lib: Library, meme: dict[str, Any], saved: Any) -> dict[str, Any]:
    """The meme's last recipe if it can still be drawn, else the plain picture."""
    if saved:
        try:
            return checked(lib, meme, saved)
        except recipes.Unprocessable:
            pass
    return checked(lib, meme, PLAIN)


def name_for(recipe: dict[str, Any], platform: str | None) -> str:
    """A plain name for a version nobody named: where it goes and what it does."""
    p = cat.PLATFORM.get(platform or recipe["size"].get("platform", ""))
    parts = [p["name"]] if p and p["id"] != "original" else []
    if recipe["motion"]:
        parts.append(cat.MOTION[recipe["motion"]["id"]]["name"])
    effects = recipe["effects"] or [e for x in recipe["layers"] if x["type"] == "picture" for e in x["effects"]]
    if effects:
        parts.append(cat.EFFECT[effects[0]["id"]]["name"])
    if not parts and any(x["type"] == "text" for x in recipe["layers"]):
        parts.append("With words")
    return ", ".join([parts[0], *(x.lower() for x in parts[1:])]) if parts else "Copy"


def with_files(lib: Library, meme_id: str, work: Callable[[AssetBox], T]) -> T:
    """Run `work` on a meme's files; once more if its folder was renamed meanwhile."""
    try:
        return work(AssetBox(lib, lib.meme(meme_id, deleted=True)))
    except FileNotFoundError:
        with lib.core.files:  # wait until the new name is written down as well
            m = lib.meme(meme_id, deleted=True)
        return work(AssetBox(lib, m))
