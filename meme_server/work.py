"""What the jobs do."""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from . import catalogue as cat
from . import media, studio
from .core import Core
from .db import Invalid, NotFound, jdump, now
from .draw import encode
from .jobs import Handler, Task
from .models import Turns

READ_SIDE = 1024
MODEL_SIDE = 2048
CLIP_FPS = 24  # what the video model draws


class Work:
    def __init__(self, core: Core, models: Any, ollama: Any):
        self.core, self.models, self.ollama = core, Turns(models, ollama), ollama

    def handlers(self) -> dict[str, Handler]:
        names = "read render serve cutout upscale erase clip background captions words"
        return {n: getattr(self, n) for n in names.split()}

    # ------------------------------------------------------------ pictures in and out

    def picture(self, task: Task, ref: str, side: int, form: str = "PNG") -> bytes:
        """An asset as a still for a model, not larger than `side`."""

        def load(box: studio.AssetBox) -> np.ndarray:
            m = box.get(ref).media
            return media.video_frame(m.path, m.format, 0) if m.kind == "video" else media.load_still(m.path, m.format)

        px = studio.with_files(task.lib, task.meme_id, load)
        px = media.resize(px, media.fit(px.shape[1], px.shape[0], side))
        im = Image.fromarray(px)
        out = io.BytesIO()
        if form == "JPEG":
            if im.mode == "RGBA":
                ground = Image.new("RGB", im.size, "white")
                ground.paste(im, mask=im.getchannel("A"))
                im = ground
            im.convert("RGB").save(out, "JPEG", quality=88)
        else:
            im.save(out, "PNG", compress_level=2)
        return out.getvalue()

    def keep(self, task: Task, data: bytes, kind: str, label: str, model: str, made_from: str) -> str:
        fd, name = tempfile.mkstemp(dir=self.core.tmp, suffix=".new")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        id = task.lib.add_asset(task.meme_id, Path(name), kind, label, self.models.name(model), made_from)
        task.result["asset_ids"].append(id)
        task.keep()
        return id

    # ------------------------------------------------------------ the models

    def cutout(self, task: Task) -> None:
        kinds = [task.lib.asset(id)["kind"] for id in task.result["asset_ids"]]
        picture = self.picture(task, "original", MODEL_SIDE)
        if "cutout" not in kinds:
            task.progress(0.1, "Cutting the subject out")
            data = self.models.cutout(picture)
            alpha = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA").getchannel("A"))
            if (alpha > 128).mean() < 0.004:
                raise Invalid("Nothing stands out enough here to cut out.")
            self.keep(task, data, "cutout", "Cutout", "cutout", "original")
        if "plate" not in kinds:
            task.progress(0.6, "Painting what was behind")
            self.keep(task, self.models.plate(picture), "plate", "Without the subject", "erase", "original")

    def upscale(self, task: Task) -> None:
        ref, scale = task.input["asset"], task.input["scale"]
        task.progress(0.1, "Adding pixels")
        data = self.models.upscale(self.picture(task, ref, MODEL_SIDE), scale, task.input["style"])
        self.keep(task, data, "upscaled", f"{scale} times larger", "upscale", ref)

    def words(self, task: Task) -> None:
        task.progress(0.1, "Looking for words")
        boxes = self.models.words(self.picture(task, "original", MODEL_SIDE))
        task.result["boxes"] = [{k: b[k] for k in ("x", "y", "w", "h", "text")} for b in boxes]

    def erase(self, task: Task) -> None:
        ref = task.input["asset"]
        task.progress(0.1, "Painting over the words")
        data = self.models.erase(self.picture(task, ref, MODEL_SIDE), task.input["boxes"])
        self.keep(task, data, "erased", "Words gone", "erase", ref)

    def clip(self, task: Task) -> None:
        d = task.input
        if not task.result["asset_ids"]:
            self._clip(task, d)
        if d.get("then") is not None:
            r = studio.captioned(task.result["asset_ids"][0], **d["then"])
            r = studio.checked(task.lib, task.lib.meme(task.meme_id, deleted=True), r)
            name = d["prompt"][:60].capitalize()
            task.result["version_ids"] = [self.draw(task, r, None, "mp4", name, (0.95, 0.04))]
            task.lib.changed(task.meme_id)

    def _clip(self, task: Task, d: dict[str, Any]) -> None:
        seconds = d["seconds"]
        # Played there and back, half the frames fill the time.
        frames = round(seconds * CLIP_FPS / (2 if d["loop"] else 1)) // 4 * 4 + 1
        data = self.models.clip(
            self.picture(task, d["asset"], 1280),
            task.progress,
            prompt=d["prompt"],
            frames=max(17, frames),
            motion=d["motion"],
            seed=d["seed"],
            loop=str(d["loop"]).lower(),
        )
        self.keep(task, data, "clip", d["prompt"][:60] or "Moving", "clip", d["asset"])

    def background(self, task: Task) -> None:
        d = task.input
        data = self.models.background(task.progress, prompt=d["prompt"], width=d["width"], height=d["height"])
        self.keep(task, data, "background", d["prompt"][:60], "background", "")

    def ensure(self, task: Task, recipe: dict[str, Any]) -> None:
        """Make what a recipe names but the meme doesn't have yet: its cutout, or depth for the 3D sway."""
        box = studio.AssetBox(task.lib, task.lib.meme(task.meme_id, deleted=True))
        refs = [x["asset"] for x in recipe["layers"] if x["type"] == "picture"]
        named = {*refs, recipe["background"].get("asset")}
        if named & {"cutout", "plate"}:
            try:
                for ref in named & {"cutout", "plate"}:
                    box.row(ref)
            except NotFound:
                made = list(task.result["asset_ids"])
                self.cutout(task)
                task.result["asset_ids"] = made
        # Without the depth model the sway still works: the drawing guesses from the subject's outline.
        if (recipe["motion"] or {}).get("id") == "depth" and self.models.has("depth"):
            for ref in refs:
                if box.depth(ref) is None and not box.get(ref).media.moving:
                    task.progress(0.02, "Working out what is near")
                    root = box.root(ref)
                    self.keep(task, self.models.depth(self.picture(task, root, READ_SIDE)), "depth", "Depth", "depth", root)

    # ------------------------------------------------------------ drawing

    def draw(self, task: Task, recipe: dict[str, Any], platform: str | None, format: str, name: str, part: tuple[float, float]) -> str:
        start, width = part

        def progress(p: float, note: str) -> None:
            task.progress(start + p * width, note)

        self.ensure(task, recipe)
        out = studio.with_files(
            task.lib, task.meme_id, lambda box: encode.render(recipe, box, self.core.tmp, platform, format, progress)
        )
        own = recipe["size"].get("platform")
        shown = platform or (own if own != "original" else None)
        return task.lib.add_version(task.meme_id, out, name, shown, recipe)

    def render(self, task: Task) -> None:
        d = task.input
        name = d["name"] or studio.name_for(d["recipe"], d["platform"])
        task.result["version_ids"] = [self.draw(task, d["recipe"], d["platform"], d["format"], name, (0.0, 0.95))]
        task.lib.save_recipe(task.meme_id, d["recipe"])
        task.lib.changed(task.meme_id)

    def serve(self, task: Task) -> None:
        d, made = task.input, task.result["version_ids"]
        platforms = d["platforms"]
        for i, platform in enumerate(platforms):
            if i < len(made):  # done before a restart
                continue
            name = cat.PLATFORM[platform]["name"]
            task.progress(i / len(platforms), f"Making {name}, {i + 1} of {len(platforms)}")
            made.append(self.draw(task, d["recipe"], platform, "auto", name, (i / len(platforms), 0.95 / len(platforms))))
            task.keep()
            task.lib.changed(task.meme_id)

    # ------------------------------------------------------------ the language model

    def read(self, task: Task) -> None:
        task.progress(0.1, "Looking at the meme")
        got = self.models.ask(self.ollama.read, self.picture(task, "original", READ_SIDE, "JPEG"))
        task.check()
        m = task.lib.meme(task.meme_id, deleted=True)
        fields = {k: got[k] for k in ("about", "words", "mood")}
        if m["tags"] == "[]" and got["tags"]:
            fields["tags"] = jdump(got["tags"])
        self.core.db.update("memes", m["id"], {**fields, "updated_at": now()})
        if got["title"]:
            task.lib.name_meme(m["id"], got["title"])
        task.lib.log("meme.read", f"Read {task.lib.meme(m['id'], deleted=True)['title']}", m["id"])

    def captions(self, task: Task) -> None:
        d, m = task.input, task.lib.meme(task.meme_id, deleted=True)
        task.progress(0.1, "Thinking of captions")
        picture = self.picture(task, "original", 768, "JPEG")
        task.result["captions"] = self.models.ask(
            self.ollama.captions, picture, m["about"], m["words"], d["hint"], d["language"], d["count"]
        )
