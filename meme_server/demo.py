"""A throwaway server with made-up friends and drawn memes, for screenshots and for building the clients."""

from __future__ import annotations

import json
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import Any

from .app import create_app
from .config import Settings
from .core import Core
from .db import Actor, now
from .draw import encode
from .draw.stage import AssetFile
from .library import Library
from .media import identify
from .models import FakeModels
from .ollama import FakeOllama
from .recipe import normalise
from .studio import AssetBox, checked, name_for

HERE = Path(__file__).parent / "demo_memes"
EMAIL, PASSWORD = "demo@example.com", "demo-password-1"
FRIENDS = {
    "Maya": ("#F2A59D", "🍜"), "Leo": ("#FFE08A", "🥟"), "Sara": ("#9CD67A", "🍉"), "Tom": ("#7CC7F2", "🥨"), "Ivy": ("#C9A7F0", "🫐"),
}  # fmt: skip


def words(text: str, y: float, **more: Any) -> dict[str, Any]:
    return {"type": "text", "text": text, "y": y, **more}


def picture(asset: str = "original", **more: Any) -> dict[str, Any]:
    return {"id": "pic", "type": "picture", "asset": asset, **more}


# Moving memes: these arrive as GIFs, drawn by the renderer itself.
MOVING = {
    "burnt-toast.png": {"motion": {"id": "steam", "amount": 0.7, "target": "picture", "seconds": 2.4, "fps": 12}},
    "ghost-desk.png": {"motion": {"id": "boil", "amount": 0.5, "target": "all", "seconds": 1.0, "fps": 12}},
}
CUT = {"outline": {"color": "#FFFFFF", "width": 0.014}, "shadow": True}
# (meme, platform, days after it came, recipe) for the versions that are there from the start.
MADE: list[tuple[str, str, float, dict[str, Any]]] = [
    ("cat-loaf.png", "ig-post", 0, {
        "size": {"platform": "ig-post"},
        "background": {"kind": "pattern", "pattern": "rays"},
        "layers": [picture("cutout", y=0.6, w=0.92, **CUT), words("Monday could be\nan email", 0.14, style="classic")],
    }),
    ("cat-loaf.png", "wa-sticker", 0, {
        "size": {"platform": "wa-sticker"},
        "layers": [picture("cutout", w=0.94, outline={"color": "#FFFFFF", "width": 0.022})],
        "motion": {"id": "pulse", "amount": 0.4, "target": "picture", "seconds": 1.0, "fps": 15},
    }),
    ("cat-loaf.png", "ig-story", 0, {
        "size": {"platform": "ig-story"},
        "background": {"kind": "gradient", "color": "#F28C3A", "color2": "#7A2E12", "angle": 90},
        "layers": [picture("cutout", y=0.58, w=1.0, **CUT), words("Loaf mode: on", 0.27, style="bubble", size=0.05, w=0.7)],
        "motion": {"id": "bounce", "amount": 0.4, "target": "picture", "seconds": 0.8, "fps": 15},
    }),
    ("duck-bread.png", "x-post", 0.2, {
        "size": {"platform": "original", "bars": {"top": 0.2, "bottom": 0, "color": "#FFFFFF"}},
        "layers": [picture(), words("Me, leaving the shop with one thing I did not need", 0.083, style="bar", size=0.052)],
    }),
    ("duck-bread.png", "discord-emoji", 0.3, {
        "size": {"platform": "discord-emoji"},
        "layers": [picture("cutout", w=0.98)],
        "motion": {"id": "shake", "amount": 0.4, "target": "picture", "seconds": 1.0, "fps": 15},
    }),
    ("potato-laptop.png", "ig-square", 0.1, {
        "size": {"platform": "ig-square"},
        "layers": [picture(effects=[{"id": "deepfry", "amount": 0.55}]), words("Working from home", 0.09), words("Home is a sofa", 0.91)],
    }),
    ("frog-umbrella.png", "wa-status", 0.4, {
        "size": {"platform": "wa-status"},
        "background": {"kind": "blur", "amount": 0.6},
        "layers": [picture(y=0.52), words("Forecast: damp, content", 0.2, style="label", size=0.034)],
        "motion": {"id": "float", "amount": 0.5, "target": "picture", "seconds": 2.4, "fps": 12},
    }),
    ("sad-sock.png", "reddit", 0.5, {
        "size": {"platform": "original", "bars": {"top": 0, "bottom": 0.16, "color": "#141414"}},
        "layers": [
            picture(effects=[{"id": "noir", "amount": 0.7}]),
            words("Only one of us made it out of the dryer", 0.931, style="plain", size=0.05),
        ],
    }),
    ("pigeon-coffee.png", "original", 1, {
        "size": {"platform": "original"},
        "layers": [picture(effects=[{"id": "comic", "amount": 0.6}]), words("Do not talk to me yet", 0.1)],
    }),
    ("server-nap.png", "discord", 0.2, {
        "size": {"platform": "original"},
        "layers": [picture(), words("Uptime: 400 days", 0.09), words("Awake: 3 of them", 0.91)],
        "motion": {"id": "typewriter", "amount": 0.5, "target": "text", "seconds": 3.0, "fps": 12},
    }),
]  # fmt: skip


def seed(core: Core) -> None:
    user = core.auth.register(EMAIL, PASSWORD, "Demo")
    lib = Library(core, user, Actor("you", "web"))
    for name, (color, emoji) in FRIENDS.items():
        lib.add_friend({"name": name, "color": color, "emoji": emoji})
    ids: dict[str, str] = {}
    came: dict[str, float] = {}
    for d in sorted(json.loads((HERE / "memes.json").read_text()), key=lambda d: -d["days_ago"]):
        file = d["file"]
        at = now() - d["days_ago"] * 86400 - 3600 * (1 + d["days_ago"] % 5)
        path = core.tmp / file
        shutil.copyfile(HERE / file, path)
        if file in MOVING:
            path = _moving(lib, path, MOVING[file])
        day = (lib.today() - timedelta(days=d["days_ago"])).isoformat()
        fields = {k: d[k] for k in ("title", "note", "source", "words", "about", "mood", "tags")}
        m = lib.add_meme(path, file, {**fields, "friend_name": d["friend"], "came_on": day})
        ids[file], came[file] = m["id"], at
        for kind, label, model in (("cutout", "Cutout", "BiRefNet"), ("plate", "Without the subject", "LaMa")):
            made = HERE / "made" / f"{Path(file).stem}-{kind}.png"
            copy = core.tmp / f"{Path(file).stem}-{kind}.png"
            shutil.copyfile(made, copy)
            lib.add_asset(m["id"], copy, kind, label, model, "original")
        core.db.update("memes", m["id"], {"added_at": at, "updated_at": at, "reading": "done"})
        core.db.x("UPDATE assets SET created_at=? WHERE meme_id=?", (at + 20, m["id"]))
    core.db.update("memes", ids["cat-loaf.png"], {"favourite": 1})
    core.db.update("memes", ids["ghost-desk.png"], {"favourite": 1})
    for file, platform, days, recipe in MADE:
        m = lib.meme(ids[file])
        r = checked(lib, m, recipe)
        out = encode.render(r, AssetBox(lib, m), core.tmp, platform)
        id = lib.add_version(m["id"], out, name_for(r, platform), platform, r)
        core.db.update("versions", id, {"created_at": min(came[file] + 600 + days * 86400, now() - 60)})
        lib.save_recipe(m["id"], r)
    lib.share(ids["cat-loaf.png"], True)
    # The log reads like the days it is about, not like one busy second.
    for a in core.db.q("SELECT id, meme_id FROM activity ORDER BY id"):
        file = next((f for f, id in ids.items() if id == a["meme_id"]), None)
        core.db.x("UPDATE activity SET at=? WHERE id=?", ((came[file] if file else min(came.values()) - 600) + a["id"], a["id"]))


def _moving(lib: Library, path: Path, changes: dict[str, Any]) -> Path:
    """Turn a still demo picture into the GIF a friend would have sent."""

    class One:
        file = AssetFile(f"demo-{path.stem}", identify(path))

        def get(self, ref: str) -> AssetFile:
            return self.file

        def depth(self, ref: str) -> None:
            return None

    r = normalise({"size": {"width": 480, "height": 480}, "layers": [picture()], **changes})
    out = encode.render(r, One(), lib.core.tmp, None, "gif")
    path.unlink()
    return out.path


def demo_settings(folder: Path, port: int, pause: float = 0.35) -> Settings:
    return Settings(
        data=folder / "data",
        store=folder / "store",
        host="127.0.0.1",
        port=port,
        demo=True,
        fake_models=FakeModels(pause),
        fake_ollama=FakeOllama(),
    )


def run(port: int, host: str = "127.0.0.1") -> None:
    import uvicorn

    with tempfile.TemporaryDirectory(prefix="meme-server-demo-") as d:
        settings = demo_settings(Path(d), port)
        app = create_app(settings)
        print("Drawing the demo memes.", flush=True)
        seed(app.state.core)
        print(f"Open http://127.0.0.1:{port}/app/ and sign in as {EMAIL} with {PASSWORD}", flush=True)
        uvicorn.run(app, host=host, port=port, log_level="warning")

