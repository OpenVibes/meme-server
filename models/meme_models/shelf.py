"""Keeps the models: at most one big one in memory, loaded when asked, put away when idle.

The GPU is shared with other programs, so a load that would not fit is refused (Busy) instead of tried; the caller
waits and asks again.
"""
from __future__ import annotations

import gc
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import torch

from . import config

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DTYPE = torch.float16 if DEVICE == "cuda" else torch.float32


class Busy(Exception):
    """The GPU has too little free memory right now."""


def free_mb() -> int | None:
    if DEVICE != "cuda":
        return None
    free, _ = torch.cuda.mem_get_info()
    # memory torch holds but does not use is ours to give back
    return int((free + torch.cuda.memory_reserved() - torch.cuda.memory_allocated()) / 1e6)


def _give_back() -> None:
    gc.collect()
    if DEVICE == "cuda":
        torch.cuda.empty_cache()


@dataclass
class Model:
    id: str
    name: str
    license: str
    needs_mb: int
    load: Callable[[], Any]
    is_ready: Callable[[], bool]
    gpu_only: bool = False
    note: str = ""
    loaded: Any = field(default=None, repr=False)
    used_at: float = 0.0


class Shelf:
    def __init__(self, models: list[Model]) -> None:
        self.models = {m.id: m for m in models}
        self.lock = threading.RLock()

    def state(self) -> list[dict]:
        out = []
        for m in self.models.values():
            note = m.note
            if m.gpu_only and DEVICE != "cuda":
                note = "Needs an NVIDIA GPU."
            out.append({"id": m.id, "name": m.name, "license": m.license, "loaded": m.loaded is not None, "note": note,
                        "ready": m.is_ready() and not (m.gpu_only and DEVICE != "cuda")})
        return out

    def get(self, model_id: str) -> Any:
        """The loaded model. Hold ``lock`` while using it."""
        m = self.models[model_id]
        m.used_at = time.monotonic()
        if m.loaded is not None:
            return m.loaded
        if not m.is_ready() or (m.gpu_only and DEVICE != "cuda"):
            raise Busy(m.note or f"{m.name} is not ready yet.")
        self.put_away(keep=None)
        if DEVICE == "cuda" and (free_mb() or 0) < m.needs_mb:
            raise Busy(f"The GPU is busy: {m.name} needs {m.needs_mb / 1000:.1f} GB and {free_mb() / 1000:.1f} GB is free.")
        try:
            m.loaded = m.load()
        except torch.OutOfMemoryError as e:
            self.put_away(keep=None)
            raise Busy("The GPU ran out of memory.") from e
        m.used_at = time.monotonic()
        return m.loaded

    def turn(self, work: Callable[[], Any]) -> Any:
        """One job at a time. Another program can take the memory in the middle of one: then the job has to wait as well."""
        with self.lock:
            try:
                return work()
            except torch.OutOfMemoryError:
                pass  # leave this block first: the error holds on to the tensors that filled the memory
            self.put_away(keep=None)
            _give_back()
            raise Busy("Another program took the GPU's memory.")

    def put_away(self, keep: str | None, idle: float = 0) -> None:
        now, freed = time.monotonic(), False
        for m in self.models.values():
            if m.loaded is not None and m.id != keep and now - m.used_at >= idle:
                m.loaded, freed = None, True
        if freed:
            _give_back()

    def tidy_forever(self) -> None:
        while True:
            time.sleep(10)
            if self.lock.acquire(blocking=False):
                try:
                    self.put_away(keep=None, idle=config.IDLE_SECONDS)
                finally:
                    self.lock.release()
