"""What is on the shelf, where the weights come from, and fetching what is missing.

    python -m meme_models.weights        fetches everything now and exits (used to preinstall)
"""
from __future__ import annotations

import shutil
import threading
from pathlib import Path

import httpx
from huggingface_hub import snapshot_download
from huggingface_hub.errors import LocalEntryNotFoundError

from . import config, pictures, video
from .shelf import DEVICE, Model

_ready: dict[str, bool] = {}
_shelf: dict[str, Model] = {}
_lock = threading.Lock()


def _has_repo(repo: str) -> bool:
    try:
        snapshot_download(repo, cache_dir=pictures.HF, local_files_only=True)
        return True
    except (LocalEntryNotFoundError, OSError, ValueError):
        return False


def _get_repo(repo: str) -> None:
    snapshot_download(repo, cache_dir=pictures.HF)


def _get_file(folder: Path, name: str, url: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (name + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r, part.open("wb") as f:
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk)
    part.rename(folder / name)


def _get_ocr() -> None:
    (config.WEIGHTS / "ocr").mkdir(parents=True, exist_ok=True)
    pictures.load_words()
    (config.WEIGHTS / "ocr" / ".ready").touch()


def _files(*names: str):
    return lambda: all((pictures.FILES / n).is_file() for n in names)


SOURCES = {
    "cutout": (lambda: _has_repo(pictures.CUTOUT), lambda: _get_repo(pictures.CUTOUT)),
    "depth": (lambda: _has_repo(pictures.DEPTH), lambda: _get_repo(pictures.DEPTH)),
    "upscale": (_files(*(n for n, _ in pictures.UPSCALE.values())), lambda: [_get_file(pictures.FILES, *f) for f in pictures.UPSCALE.values()]),
    "erase": (_files(pictures.LAMA[0]), lambda: _get_file(pictures.FILES, *pictures.LAMA)),
    "words": (lambda: (config.WEIGHTS / "ocr" / ".ready").is_file(), _get_ocr),
    "clip": (video.is_ready, lambda: video.fetch(_get_file)),
}


def _check(model_id: str):
    def ready() -> bool:
        if not _ready.get(model_id):
            _ready[model_id] = SOURCES[model_id][0]()
        return _ready[model_id]
    return ready


def models() -> list[Model]:
    rows = [
        Model("cutout", "BiRefNet", "MIT", 2200, pictures.load_cutout, _check("cutout")),
        Model("depth", "Depth Anything V2 Small", "Apache-2.0", 700, pictures.load_depth, _check("depth")),
        Model("upscale", "Real-ESRGAN", "BSD-3-Clause", 1500, pictures.load_upscale, _check("upscale")),
        Model("erase", "LaMa", "Apache-2.0", 2500, pictures.load_erase, _check("erase")),
        Model("words", "PP-OCR (RapidOCR)", "Apache-2.0", 0, pictures.load_words, _check("words")),
        Model("clip", "FastWan 2.2 TI2V 5B", "Apache-2.0", video.NEEDS_MB, video.load, _check("clip"), gpu_only=True),
        Model("background", "FastWan 2.2 TI2V 5B", "Apache-2.0", video.NEEDS_MB, lambda: None, _check("clip"), gpu_only=True),
    ]
    _shelf.update({m.id: m for m in rows})
    return rows


def _note(model_id: str, text: str) -> None:
    # Backgrounds come from the same weights as clips.
    for i in (model_id, "background") if model_id == "clip" else (model_id,):
        if i in _shelf:
            _shelf[i].note = text


def fetch_missing() -> None:
    """Small models first, so most of the app works within a minute of the first start."""
    with _lock:
        for model_id, (_, get) in SOURCES.items():
            if _check(model_id)() or (model_id == "clip" and DEVICE != "cuda"):
                continue
            _note(model_id, "Downloading, first start only.")
            try:
                get()
                _note(model_id, "")
                print(f"{model_id}: ready", flush=True)
            except Exception as e:  # noqa: BLE001 - one failed download must not stop the rest
                _note(model_id, f"The download failed ({type(e).__name__}). Restart the service to try again.")
                print(f"{model_id}: failed, {e}", flush=True)


def _tidy_partials() -> None:
    for p in Path(pictures.FILES).glob("*.part"):
        p.unlink(missing_ok=True)
    shutil.rmtree(config.WEIGHTS / "tmp", ignore_errors=True)


if __name__ == "__main__":
    models()
    _tidy_partials()
    fetch_missing()
    missing = [k for k, (ok, _) in SOURCES.items() if not ok()]
    print("missing:", ", ".join(missing) if missing else "nothing", flush=True)
    raise SystemExit(bool(missing))
