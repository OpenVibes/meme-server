"""Pages people open: signed files, a meme's own page, the web app, the landing page and the fonts."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote

from fastapi import APIRouter, Request
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from . import catalogue as cat
from .db import SYSTEM, NotFound
from .library import Library
from .media import MIME
from .scope import MemeFile, lib

HERE = Path(__file__).parent
WEB = HERE / "web"
# The image has the landing page inside the package. In a checkout it's served from the folder it is written in.
LANDING = next((f for f in (WEB / "landing", HERE.parent / "site") if (f / "index.html").is_file()), WEB / "landing")
SHOWN = 24  # versions on a meme's page
INLINE_LIMIT = 8 << 20  # a version larger than this shows as a still in the one-file page
PAGE_CSP = (
    "default-src 'none'; img-src 'self' data:; media-src 'self' data:; font-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
)
SITE_CSP = (
    "default-src 'self'; img-src 'self' data: blob:; media-src 'self' data: blob:; font-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-src 'self'; "
    "frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
)
for _type, _ext in (
    ("text/javascript", ".js"), ("text/javascript", ".mjs"), ("application/manifest+json", ".webmanifest"),
    ("font/woff2", ".woff2"), ("font/ttf", ".ttf"), ("image/webp", ".webp"), ("image/svg+xml", ".svg"),
):  # fmt: skip
    mimetypes.add_type(_type, _ext)

router = APIRouter(include_in_schema=False)
# The web part's own page wins; the plain one keeps the address working without it.
templates = Environment(
    loader=FileSystemLoader([WEB / "page", HERE / "fallback"]), autoescape=select_autoescape(default=True, default_for_string=True)
)


@router.api_route("/m/{token}/{path:path}", methods=["GET", "HEAD"])
def signed(token: str, path: str, request: Request) -> MemeFile:
    core = request.app.state.core
    uid = core.check(token, path)
    if uid is None:
        raise NotFound("That link has run out. Open the page again.")
    l = Library(core, core.auth.get_user(uid), SYSTEM)
    headers = {
        "Cache-Control": "private, max-age=3600",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cross-Origin-Resource-Policy": "same-site",
    }
    return MemeFile(core, lambda: l.file_for(path), headers=headers)


def _page(l: Library, m: dict[str, Any], inline: bool) -> str:
    meme = {**l.meme_out(m), "link": None}
    # Nothing that leads to the original file goes on this page.
    meme["urls"] = {"show": l.to_show(m), "card": meme["urls"]["card"], "poster": meme["urls"]["poster"]}
    versions = l.versions(m["id"])[:SHOWN]

    def file(link: str) -> Path | None:
        if not link.startswith("/m/"):
            return None
        return l.file_for(unquote(link.split("/", 3)[3]))

    def data(link: str) -> str:
        path = file(link)
        if path is None:
            return link
        return f"data:{MIME[path.suffix[1:]]};base64,{base64.b64encode(path.read_bytes()).decode()}"

    asset: Callable[[str], str] = data if inline else lambda link: link
    if inline:
        for v in versions:
            if v["bytes"] > INLINE_LIMIT:
                v["urls"] = {**v["urls"], "file": v["urls"]["card"]}
    return templates.get_template("page.html").render(
        meme=meme, theme=meme["theme"], versions=versions, inline=inline, asset=asset, platforms=cat.PLATFORM
    )


@router.get("/p/{token}")
def shared(token: str, request: Request) -> HTMLResponse:
    core = request.app.state.core
    m = core.db.one("SELECT * FROM memes WHERE link_token=? AND deleted_at IS NULL", (token,)) if len(token) > 15 else None
    if not m:
        return HTMLResponse(templates.get_template("gone.html").render(), 404, headers={"Content-Security-Policy": PAGE_CSP})
    html = _page(Library(core, core.auth.get_user(m["uid"]), SYSTEM), m, inline=False)
    headers = {"Content-Security-Policy": PAGE_CSP, "Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
    return HTMLResponse(html, headers=headers)


@router.get("/api/v1/memes/{ref}/page.html")
def one_file(ref: str, request: Request) -> Response:
    l = lib(request)
    m = l.meme(ref)
    headers = {
        "Content-Disposition": f'attachment; filename="{m["slug"]}.html"',
        "Content-Security-Policy": PAGE_CSP,
    }
    with l.core.files:  # no folder is renamed while its files go into the page
        html = _page(l, m, inline=True)
    return HTMLResponse(html, headers=headers)


@router.get("/fonts/{name}")
def font(name: str) -> FileResponse:
    allowed = {f["file"].rsplit("/", 1)[1] for f in cat.FONTS} | {"NotoColorEmoji.ttf"}
    if name not in allowed:
        raise NotFound("No such font.")
    return FileResponse(HERE / "fonts" / name, headers={"Cache-Control": "public, max-age=604800"})


@router.get("/app")
def app_redirect() -> RedirectResponse:
    return RedirectResponse("/app/", status_code=307)


class Site(StaticFiles):
    """A folder of static files that may not be there yet."""

    def __init__(self, folder: Path, spa: bool):
        super().__init__(directory=folder, html=True, check_dir=False)
        self.folder, self.spa, self.config_checked = folder, spa, True

    async def get_response(self, path: str, scope: Scope) -> Response:
        if not (self.folder / "index.html").is_file():
            return HTMLResponse(templates.get_template("soon.html").render())
        try:
            return await super().get_response(path, scope)
        except HTTPException as e:
            if e.status_code == 404 and self.spa and "." not in path.rsplit("/", 1)[-1]:
                # The app's own addresses come after a "#", so this one is a slip.
                # Its files are found from /app/ only: go there instead of a bare page.
                return RedirectResponse("/app/", status_code=307)
            raise
