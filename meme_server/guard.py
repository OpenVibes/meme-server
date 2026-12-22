"""Turns bad requests away before their bodies are read: sign-in, the `X-Meme: 1` header for cookie writes,
read-only keys and the body size. Also renews the sliding session cookie."""

from __future__ import annotations

import re

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .auth import SESSION_DAYS
from .deps import CLIENT_HEADER, COOKIE, CSRF_HEADER, Ctx, bearer

MAX_JSON = 2 << 20
OPEN = {"/api/v1/health", "/api/v1/auth/state", "/api/v1/auth/login", "/api/v1/auth/register"}
TICKET = re.compile(r"/api/v1/uploads/[A-Za-z0-9_-]+")
# POSTs that change nothing, so a read key may use them.
READ_POSTS = re.compile(r"/api/v1/(memes/[^/]+/preview|auth/logout)")
RAW_BODY = re.compile(r"/api/v1/(memes|memes/[^/]+/assets|uploads/[A-Za-z0-9_-]+)/?")


def set_session_cookie(response: Response, raw: str, secure: bool) -> None:
    response.set_cookie(
        COOKIE, raw, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax", secure=secure, path="/"
    )


def is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.app.state.settings.public_url.startswith("https://")


class Guard:
    def __init__(self, app: ASGIApp, fastapi_app) -> None:  # type: ignore[no-untyped-def]
        self.app, self.fastapi_app = app, fastapi_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/v1/"):
            await self.app(scope, receive, send)
            return
        scope.setdefault("app", self.fastapi_app)
        request = Request(scope)
        refusal = self.check(request)
        if refusal:
            await refusal(scope, receive, send)
            return
        if not getattr(request.state, "renew", False):
            await self.app(scope, receive, send)
            return

        async def with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] < 400:
                headers = message.setdefault("headers", [])
                if not any(k.lower() == b"set-cookie" for k, _ in headers):
                    r = Response()
                    set_session_cookie(r, request.cookies[COOKIE], is_https(request))
                    headers.append((b"set-cookie", r.headers["set-cookie"].encode("latin1")))
            await send(message)

        await self.app(scope, receive, with_cookie)

    def check(self, r: Request) -> JSONResponse | None:
        def say(status: int, detail: str) -> JSONResponse:
            return JSONResponse({"detail": detail}, status_code=status, headers={"Connection": "close"})

        path = r.url.path
        write = r.method not in ("GET", "HEAD", "OPTIONS")
        ticket = bool(TICKET.fullmatch(path)) and r.method in ("PUT", "POST")
        if write:
            limit = MAX_JSON
            if RAW_BODY.fullmatch(path):
                limit = self.fastapi_app.state.settings.max_upload + (1 << 20)
            length = r.headers.get("content-length")
            if length is None and r.headers.get("transfer-encoding"):
                return say(411, "Send a Content-Length.")
            if length is not None and (not length.isdigit() or int(length) > limit):
                return say(413, f"That's larger than {limit >> 20} MB.")
        if path in OPEN or ticket:
            return None
        token = bearer(r)
        got = self.fastapi_app.state.auth.check(token or r.cookies.get(COOKIE))
        if not got:
            return say(401, "Sign in first.")
        r.state.ctx = Ctx(got[0], got[1], (r.headers.get(CLIENT_HEADER) or "").strip().lower() or None)
        if token is None and got[1].get("renew"):
            r.state.renew = True
        if write:
            if token is None and r.headers.get(CSRF_HEADER) != "1":
                return say(403, "Send the header X-Meme: 1.")
            if got[1]["scope"] == "read" and not READ_POSTS.fullmatch(path):
                return say(403, "This key can only read.")
        return None
