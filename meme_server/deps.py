"""Who is calling and what they may do."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from starlette.requests import Request

from .db import Actor, Forbidden, Unauthorized

COOKIE = "mms"
CSRF_HEADER = "x-meme"
CLIENT_HEADER = "x-meme-client"
CLIENTS = ("web", "android", "mcp", "api")


@dataclass(frozen=True)
class Ctx:
    user: dict[str, Any]
    token: dict[str, Any]
    client: str | None = None

    @property
    def uid(self) -> int:
        return self.user["id"]

    @property
    def is_key(self) -> bool:
        return self.token["kind"] == "key"

    @property
    def actor(self) -> Actor:
        via = self.client if self.client in CLIENTS else ("api" if self.is_key else "web")
        return Actor(self.token["name"] if self.is_key else "you", via)


def bearer(request: Request) -> str | None:
    h = request.headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return None


def current(request: Request) -> Ctx:
    """The caller, or 401. The guard has already refused writes that a read key or a bare cookie can't make."""
    ctx = getattr(request.state, "ctx", None)
    if ctx is None:
        got = request.app.state.auth.check(bearer(request) or request.cookies.get(COOKIE))
        if not got:
            raise Unauthorized("Sign in first.")
        ctx = Ctx(got[0], got[1], (request.headers.get(CLIENT_HEADER) or "").strip().lower() or None)
        request.state.ctx = ctx
    return ctx


def need_full(request: Request) -> Ctx:
    c = current(request)
    if c.token["scope"] != "full":
        raise Forbidden("This key can only read.")
    return c
