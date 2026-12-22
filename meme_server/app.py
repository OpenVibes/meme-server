"""Puts the parts together: REST under /api/v1, the web app, pages, signed files and MCP."""

from __future__ import annotations

import asyncio
import logging
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.routing import Mount, Route

from . import __version__, pages, routes_auth, routes_memes, routes_studio
from .config import Settings
from .core import Core
from .db import MemeError
from .fetch import Fetcher
from .guard import Guard
from .jobs import Jobs
from .mcp_tools import create_mcp
from .models import ModelsClient
from .ollama import Ollama
from .work import Work


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    for chatty in ("httpx", "mcp"):
        logging.getLogger(chatty).setLevel(logging.WARNING)
    core = Core(settings)
    models = settings.fake_models or ModelsClient(settings.models_url, core.models_token)
    ollama = settings.fake_ollama or Ollama(settings.ollama_url, settings.vision_model)
    jobs = Jobs(core, Work(core, models, ollama).handlers())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        core.bus.bind(asyncio.get_running_loop())
        async with AsyncExitStack() as stack:
            for server in app.state.mcp.values():
                await stack.enter_async_context(server.session_manager.run())
            jobs.start()
            try:
                yield
            finally:
                await asyncio.to_thread(jobs.shutdown)
                models.close()
                ollama.close()

    app = FastAPI(
        title="Meme Server",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    state = app.state
    state.core, state.settings, state.auth, state.jobs = core, settings, core.auth, jobs
    state.models, state.ollama = models, ollama
    state.fetcher = Fetcher(settings.max_upload, core.tmp)

    for part in (routes_auth, routes_memes, routes_studio, pages):
        app.include_router(part.router)

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {"app": "meme-server", "version": __version__, "ok": True}

    state.mcp, endpoint = create_mcp(app)
    for path in ("/mcp", "/mcp/"):
        app.router.routes.append(Route(path, endpoint=endpoint, methods=["GET", "POST", "DELETE"], include_in_schema=False))
    app.router.routes.append(Mount("/app", pages.Site(pages.WEB / "app", spa=True)))
    app.router.routes.append(Mount("/", pages.Site(pages.LANDING, spa=False)))

    @app.exception_handler(MemeError)
    async def refused(_: Request, e: MemeError) -> JSONResponse:
        return JSONResponse({"detail": e.detail, **e.extra}, status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def malformed(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0] if e.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ()) if x not in ("body", "query", "path"))
        problem = "is missing" if first.get("type") == "missing" else "isn't right"
        return JSONResponse({"detail": f"{where or 'The request'} {problem}."}, status_code=422)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException) -> JSONResponse:
        plain = {404: "Nothing here.", 405: "That address doesn't do that."}.get(e.status_code, str(e.detail))
        return JSONResponse({"detail": plain}, status_code=e.status_code, headers=getattr(e, "headers", None))

    @app.exception_handler(Exception)
    async def broken(_: Request, e: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Something broke on the server. Its log has the details."}, status_code=500)

    app.add_middleware(Headers)
    app.add_middleware(Guard, fastapi_app=app)
    return app


class Headers:
    """Safe defaults on every answer that doesn't set its own."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]

        async def with_headers(message: Any) -> None:
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                have = {k.lower() for k, _ in headers}
                extra = {b"x-content-type-options": b"nosniff", b"referrer-policy": b"no-referrer"}
                if path.startswith("/api/"):
                    extra[b"cache-control"] = b"no-store"
                else:
                    extra[b"cache-control"] = b"no-cache"
                    extra[b"content-security-policy"] = pages.SITE_CSP.encode()
                headers += [(k, v) for k, v in extra.items() if k not in have]
            await send(message)

        await self.app(scope, receive, with_headers)
