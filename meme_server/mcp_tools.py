"""MCP at /mcp. Every tool goes through the same REST API as the apps, so the same rules hold."""

from __future__ import annotations

import json
import re
from contextvars import ContextVar
from typing import Any
from urllib.parse import quote

import httpx
from jsonschema import ValidationError, validate
from mcp import types
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from .catalogue import STICKER_PLATFORMS
from .studio import captioned

ENDED = ("done", "failed", "cancelled")
caller: ContextVar[tuple[str, str]] = ContextVar("caller")

S, N, I, B = {"type": "string"}, {"type": "number"}, {"type": "integer"}, {"type": "boolean"}
LIST = {"type": "array", "items": S}
EFFECTS = {
    "type": "array",
    "description": 'Effect ids, or {"id":"deepfry","amount":0.8}',
    "items": {"anyOf": [S, {"type": "object", "properties": {"id": S, "amount": N}, "required": ["id"]}]},
}
MOTION = {"description": 'A motion id, or {"id","amount","target","seconds","fps"}', "anyOf": [S, {"type": "object"}]}
BACKGROUND = {
    "description": 'A colour (#F2A59D), a pattern id, "blur", "transparent", or a full background object',
    "anyOf": [S, {"type": "object"}],
}
MEME = {**S, "description": "Meme id, slug or exact title"}
FIELDS = {
    "title": S,
    "note": {**S, "description": "What the person who sent it said"},
    "friend_name": {**S, "description": "Who sent it; added to the friends if new"},
    "source": {**S, "enum": ["whatsapp", "instagram", "telegram", "x", "reddit", "discord", "snapchat", "other"]},
    "came_on": {**S, "description": "The day it came, 2026-12-22"},
    "tags": LIST,
}
WAIT = {**N, "minimum": 0, "maximum": 120, "description": "Seconds to wait for it, 120 at most"}

# name: (what it does, its fields, the ones it needs)
READ: dict[str, tuple[str, dict[str, Any], list[str]]] = {
    "overview": ("Counts, friends, the newest memes and what is running now.", {}, []),
    "list_memes": (
        "Find memes by words, friend, tag or kind.",
        {
            "q": S,
            "friend": {**S, "description": "Friend id or name"},
            "tag": S,
            "kind": {**S, "enum": ["image", "animated", "video"]},
            "favourite": B,
            "sort": {**S, "enum": ["new", "old", "came", "random"]},
            "limit": {**I, "minimum": 1, "maximum": 50},
            "cursor": S,
        },
        [],
    ),
    "get_meme": ("One meme with its versions and the assets a recipe can use.", {"meme": MEME}, ["meme"]),
    "list_catalogue": (
        "Platforms with their limits, effects, motions, fonts, text styles, patterns and stickers.",
        {"part": {**S, "enum": ["platforms", "effects", "motions", "fonts", "text_styles", "patterns", "backgrounds", "stickers", "models"]}},
        [],
    ),
    "wait_job": ("Wait for a job and get its result.", {"job": S, "seconds": WAIT}, ["job"]),
    "recent_activity": ("What changed lately, by whom, and what can be undone.", {"limit": {**I, "minimum": 1, "maximum": 200}, "meme": MEME}, []),
}
WRITE: dict[str, tuple[str, dict[str, Any], list[str]]] = {
    "add_meme_from_url": (
        "Keep a meme from a public link: a picture, a video, or a page that shows one.",
        {"url": S, **FIELDS},
        ["url"],
    ),
    "start_upload": (
        "Get a curl command that sends one local file (single use, 15 minutes). Run it, then call finish_upload.",
        {"path": {**S, "description": "The file on the computer where curl runs"}, **FIELDS},
        ["path"],
    ),
    "finish_upload": ("Turn the uploaded file into a meme.", {"ticket": S}, ["ticket"]),
    "update_meme": (
        "Change a meme's title, note, friend, day, tags, favourite or description.",
        {"meme": MEME, **FIELDS, "favourite": B, "words": S, "about": S, "mood": S},
        ["meme"],
    ),
    "delete_meme": ("Move a meme to the trash. It stays there for 30 days.", {"meme": MEME}, ["meme"]),
    "make_version": (
        "Make a picture or a moving file from a meme: caption, platform size, effects, motion, background. "
        "Pass a full recipe instead for complete control (get_meme shows the last one).",
        {
            "meme": MEME,
            "top": {**S, "description": "Caption at the top"},
            "bottom": {**S, "description": "Caption at the bottom"},
            "platform": {**S, "description": "Platform id, see list_catalogue"},
            "effects": EFFECTS,
            "motion": MOTION,
            "background": BACKGROUND,
            "cutout": {**B, "description": "Use only the subject, cut out"},
            "format": {**S, "enum": ["auto", "png", "jpg", "webp", "gif", "mp4", "webm"]},
            "name": S,
            "recipe": {"type": "object"},
        },
        ["meme"],
    ),
    "serve_meme": (
        "Make files that fit several platforms at once, each inside its size and byte limits.",
        {"meme": MEME, "platforms": {**LIST, "minItems": 1}, "version_id": S, "recipe": {"type": "object"}},
        ["meme", "platforms"],
    ),
    "animate_meme": (
        "Move the picture itself from a sentence with a video model, then put captions on top. Takes a minute or so, longer the first time.",
        {
            "meme": MEME,
            "prompt": {**S, "description": "What moves, like: slurps the noodles and blinks"},
            "seconds": {**N, "minimum": 2, "maximum": 4},
            "top": S,
            "bottom": S,
        },
        ["meme", "prompt"],
    ),
    "suggest_captions": (
        "Ideas for a top and bottom line from the local language model.",
        {
            "meme": MEME,
            "hint": {**S, "description": "What it should be about"},
            "language": {**S, "enum": ["en", "hi", "hinglish"]},
            "count": {**I, "minimum": 1, "maximum": 12},
        },
        ["meme"],
    ),
    "get_link": ("A link to the meme's own page that opens without an account.", {"meme": MEME}, ["meme"]),
    "undo": ("Undo an entry from recent_activity.", {"activity_id": I}, ["activity_id"]),
}
INSTRUCTIONS = """Meme Server keeps a page for every meme the user's friends send, and makes new versions of them.
Start with overview or list_memes. A meme can be named by its id, its slug or its exact title.
To make something: make_version (one file) or serve_meme (one file for each platform). Captions are short: a few words on top,
a few at the bottom. Ask suggest_captions for ideas.
Making things returns a job. When it isn't finished in the first answer, call wait_job.
Links in the answers last 12 hours; get_link gives one to share that stays."""


def schema(spec: tuple[str, dict[str, Any], list[str]]) -> dict[str, Any]:
    return {"type": "object", "properties": spec[1], "required": spec[2], "additionalProperties": False}


class Refused(Exception):
    pass


class Tools:
    def __init__(self, client: httpx.AsyncClient, base: str):
        self.http, self.base = client, base

    async def api(self, method: str, path: str, body: Any = None, **params: Any) -> Any:
        params = {k: v for k, v in params.items() if v is not None}
        r = await self.http.request(method, "/api/v1/" + path, json=body, params=params)
        d = r.json()
        if r.is_success:
            return d
        detail = str(d.get("detail") or f"The server answered {r.status_code}.")
        if d.get("meme_id"):
            detail += f" It is {d['meme_id']}."
        if r.status_code >= 500 and r.status_code != 503:
            raise RuntimeError(detail)
        raise Refused(detail)

    async def meme(self, ref: str) -> str:
        """A meme's id from its id, slug or exact title."""
        ref = ref.strip()
        try:
            return (await self.api("GET", "memes/" + quote(ref, safe="")))["id"] if ref else ""
        except Refused:
            found = [m for m in (await self.api("GET", "memes", q=ref, limit=50))["memes"] if m["title"].casefold() == ref.casefold()]
        if len(found) != 1:
            raise Refused(f"There {'is no meme' if not found else 'are several memes'} called {ref!r}. Use list_memes to find its id.")
        return found[0]["id"]

    def whole(self, x: Any) -> Any:
        """Links an agent can open: absolute ones."""
        if isinstance(x, dict):
            return {k: self.whole(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self.whole(v) for v in x]
        return self.base + x if isinstance(x, str) and x.startswith("/m/") else x

    @staticmethod
    def short(m: dict[str, Any]) -> dict[str, Any]:
        keep = ("id", "slug", "title", "note", "source", "came_on", "kind", "width", "height", "tags", "words", "about", "mood", "versions_count")
        return {
            **{k: m[k] for k in keep},
            "friend": m["friend"]["name"] if m["friend"] else None,
            "picture": m["urls"]["original"],
            "cutout": bool(m["cutout"]),
        }

    async def finished(self, job: dict[str, Any], seconds: float) -> dict[str, Any]:
        """Follow a job for a while, then say what it made."""
        left = seconds
        while job["state"] not in ENDED and left > 0:
            job = await self.api("GET", "jobs/" + job["id"], wait=min(left, 5))
            left -= 5
        out: dict[str, Any] = {k: job[k] for k in ("id", "kind", "state", "note", "meme_id")}
        if job["state"] == "failed":
            raise RuntimeError(job["error"] or "The job failed.")
        ids = job["result"]["version_ids"]
        if ids:
            made = {v["id"]: v for v in await self.api("GET", f"memes/{job['meme_id']}/versions")}
            keep = ("id", "name", "platform", "format", "width", "height", "seconds", "bytes", "over_limit", "file_name")
            out["versions"] = [{**{k: made[i][k] for k in keep}, "file": made[i]["urls"]["file"]} for i in ids if i in made]
        for k in ("captions", "boxes", "asset_ids"):
            if job["result"][k]:
                out[k] = job["result"][k]
        if job["state"] not in ENDED:
            out["next"] = f"Call wait_job with job {job['id']} to keep waiting."
        return out

    async def call(self, name: str, d: dict[str, Any]) -> Any:
        if "meme" in d and name != "recent_activity":
            d["meme"] = await self.meme(d["meme"])
        return self.whole(await getattr(self, name)(**d))

    # ------------------------------------------------------------ reading

    async def overview(self) -> Any:
        h = await self.api("GET", "home")
        newest = await self.api("GET", "memes", limit=8)
        return {
            "memes_count": h["memes_count"],
            "versions_count": h["versions_count"],
            "friends": [{"id": f["id"], "name": f["name"], "memes_count": f["memes_count"]} for f in h["friends"]],
            "newest": [self.short(m) for m in newest["memes"]],
            "running": [{k: j[k] for k in ("id", "kind", "meme_id", "state", "note")} for j in h["running"]],
        }

    async def list_memes(self, limit: int = 20, **d: Any) -> Any:
        got = await self.api("GET", "memes", limit=limit, **d)
        return {**got, "memes": [self.short(m) for m in got["memes"]]}

    async def get_meme(self, meme: str) -> Any:
        m = await self.api("GET", "memes/" + meme)
        return {
            **{k: v for k, v in m.items() if k not in ("theme", "latest_versions", "cutout", "plate")},
            "versions": [{k: v for k, v in x.items() if k != "recipe"} for x in await self.api("GET", f"memes/{meme}/versions")],
            "assets": await self.api("GET", f"memes/{meme}/assets"),
            "recipe": await self.api("GET", f"memes/{meme}/recipe"),
        }

    async def list_catalogue(self, part: str = "") -> Any:
        got = await self.api("GET", "catalogue")
        if part:
            return got[part]
        got["stickers"] = [x["id"] for x in got["stickers"]]
        got["fonts"] = [x["id"] for x in got["fonts"]]
        return got

    async def wait_job(self, job: str, seconds: float = 60) -> Any:
        if not re.fullmatch(r"job_\w+", job):
            raise Refused("Use a job id.")
        return await self.finished(await self.api("GET", "jobs/" + job), seconds)

    async def recent_activity(self, limit: int = 30, meme: str = "") -> Any:
        return await self.api("GET", "activity", limit=limit, meme=await self.meme(meme) if meme else None)

    # ------------------------------------------------------------ changing

    async def add_meme_from_url(self, **d: Any) -> Any:
        return self.short(await self.api("POST", "memes/from-url", d))

    async def start_upload(self, path: str, **d: Any) -> Any:
        got = await self.api("POST", "uploads", {**d, "file_name": re.split(r"[/\\]", path)[-1]})
        safe = "'" + path.replace("'", "'\\''") + "'"
        return {
            "ticket": got["ticket"],
            "run": f"curl -fsS -T {safe} {got['url']}",
            "then": f"finish_upload with ticket {got['ticket']}",
            "minutes": got["expires_in"] // 60,
        }

    async def finish_upload(self, ticket: str) -> Any:
        if not re.fullmatch(r"[\w-]{20,60}", ticket):
            raise Refused("Use the ticket from start_upload.")
        return await self.api("POST", f"uploads/{ticket}/finish")

    async def update_meme(self, meme: str, **d: Any) -> Any:
        return self.short(await self.api("PATCH", "memes/" + meme, d))

    async def delete_meme(self, meme: str) -> Any:
        await self.api("DELETE", "memes/" + meme)
        return {"ok": True, "note": "It's in the trash for 30 days."}

    @staticmethod
    def recipe(
        asset: str,
        top: str = "",
        bottom: str = "",
        platform: str | None = None,
        effects: list[Any] | None = None,
        motion: Any = None,
        background: Any = None,
    ) -> dict[str, Any]:
        r = captioned(asset, top, bottom)
        r["size"] = {"platform": platform or "original"}
        r["effects"] = [{"id": e} if isinstance(e, str) else e for e in effects or []]
        if motion:
            r["motion"] = {"id": motion} if isinstance(motion, str) else motion
        if isinstance(background, dict):
            r["background"] = background
        elif background:
            kind = {"kind": background}
            if background.startswith("#"):
                kind = {"kind": "color", "color": background}
            elif background not in ("blur", "transparent", "none"):
                kind = {"kind": "pattern", "pattern": background}
            r["background"] = kind
        elif asset == "cutout" and platform and platform not in STICKER_PLATFORMS:
            r["background"] = {"kind": "pattern", "pattern": "rays"}
        return r

    async def make_version(
        self, meme: str, recipe: dict[str, Any] | None = None, cutout: bool = False, format: str = "auto", name: str = "", **d: Any
    ) -> Any:
        platform = d.get("platform")
        body = {"recipe": recipe or self.recipe("cutout" if cutout else "original", **d), "format": format, "name": name, "platform": platform}
        return await self.finished(await self.api("POST", f"memes/{meme}/versions", body), 40)

    async def serve_meme(self, meme: str, platforms: list[str], **d: Any) -> Any:
        return await self.finished(await self.api("POST", f"memes/{meme}/serve", {"platforms": platforms, **d}), 50)

    async def animate_meme(self, meme: str, prompt: str, seconds: float = 3, top: str = "", bottom: str = "") -> Any:
        job = await self.api("POST", f"memes/{meme}/clip", {"prompt": prompt, "seconds": seconds, "then": {"top": top, "bottom": bottom}})
        return await self.finished(job, 50)

    async def suggest_captions(self, meme: str, **d: Any) -> Any:
        return await self.finished(await self.api("POST", f"memes/{meme}/captions", d), 60)

    async def get_link(self, meme: str) -> Any:
        return await self.api("POST", f"memes/{meme}/link")

    async def undo(self, activity_id: int) -> Any:
        return await self.api("POST", f"activity/{activity_id}/undo")


def _server(app: Any, scope: str) -> FastMCP:
    m = FastMCP(
        "Meme Server",
        instructions=INSTRUCTIONS,
        stateless_http=True,
        streamable_http_path="/",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    specs = READ | WRITE if scope == "full" else READ

    async def run(name: str, arguments: dict[str, Any]) -> str:
        try:
            if name not in specs:
                raise Refused("This key can only read." if name in WRITE else f"There is no tool called {name}.")
            try:
                validate(arguments, schema(specs[name]))
            except ValidationError as e:
                raise Refused(f"{'.'.join(str(p) for p in e.path) or 'The call'}: {e.message}") from e
            token, base = caller.get()
            headers = {"Authorization": token, "X-Meme-Client": "mcp"}
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url=base, headers=headers, timeout=None) as client:
                return json.dumps(await Tools(client, base).call(name, dict(arguments)), ensure_ascii=False)
        except Refused as e:
            return f"NOT DONE: {e}"
        except Exception as e:  # an agent needs an answer whatever broke
            return f"FAILED: {e}"

    @m._mcp_server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(name=n, description=s[0], inputSchema=schema(s), annotations=types.ToolAnnotations(readOnlyHint=n in READ))
            for n, s in specs.items()
        ]

    @m._mcp_server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        text = await run(name, arguments or {})
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)], isError=text.startswith(("NOT DONE:", "FAILED:")))

    return m


class Endpoint:
    def __init__(self, app: Any, servers: dict[str, FastMCP]):
        self.app = app
        self.targets = {scope: m.streamable_http_app() for scope, m in servers.items()}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        r = Request(scope, receive)
        auth = r.headers.get("authorization", "")
        raw = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        got = self.app.state.auth.check(raw) if raw.startswith("mmk_") else None
        if not got:
            await JSONResponse({"detail": "Send an API key: Authorization: Bearer mmk_…"}, 401)(scope, receive, send)
            return
        base = self.app.state.settings.public_url or str(r.base_url).rstrip("/")
        reset = caller.set((auth, base))
        try:
            await self.targets[got[1]["scope"]]({**scope, "path": "/", "raw_path": b"/", "root_path": ""}, receive, send)
        finally:
            caller.reset(reset)


def create_mcp(app: Any) -> tuple[dict[str, FastMCP], Endpoint]:
    servers = {scope: _server(app, scope) for scope in ("read", "full")}
    return servers, Endpoint(app, servers)
