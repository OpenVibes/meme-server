"""What the routes reach for on every request."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.types import Receive, Scope, Send

from .core import Core
from .db import Invalid, NotFound
from .deps import current
from .library import Library
from .media import MIME


def lib(request: Request) -> Library:
    """The caller's own library."""
    c = current(request)
    return Library(request.app.state.core, c.user, c.actor, str(request.base_url).rstrip("/"))


def number(d: dict[str, Any], key: str, default: float, low: float, high: float) -> float:
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        raise Invalid(f"{key} is a number from {low:g} to {high:g}.")
    return v


class MemeFile(FileResponse):
    """One of a meme's files. The first title renames the meme's folder, so a file that is gone is looked for again."""

    def __init__(self, core: Core, find: Callable[[], Path], **options: Any):
        self.core, self.find = core, find
        path = self.where()
        super().__init__(path, media_type=MIME[path.suffix[1:]], **options)

    def where(self) -> Path:
        with self.core.files:
            path = self.find()
            if not path.is_file():
                raise NotFound("That file isn't here any more.")
            return path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        for more in (2, 1, 0):
            try:
                return await super().__call__(scope, receive, send)
            except RuntimeError:  # the file is opened before anything is sent, so it can be tried again
                if self.path.is_file() or not more:
                    raise
                self.path = await run_in_threadpool(self.where)
