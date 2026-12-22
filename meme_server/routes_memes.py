"""Memes, what was made from them, friends, tags, the trash and the activity log."""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from .db import Conflict, Invalid, NotFound, TooLarge, Unavailable, jdump, jload, now
from .library import Library
from .scope import MemeFile, lib

router = APIRouter(prefix="/api/v1")
TICKET_SECONDS = 15 * 60
Body = dict[str, Any]


def scratch(library: Library) -> Path:
    fd, name = tempfile.mkstemp(dir=library.core.tmp, suffix=".upload")
    os.close(fd)
    return Path(name)


def spool(library: Library, file: UploadFile) -> Path:
    out = scratch(library)
    with out.open("wb") as f:
        shutil.copyfileobj(file.file, f, 1 << 20)
    size = out.stat().st_size
    if not size or size > library.core.settings.max_upload:
        out.unlink()
        raise TooLarge(f"That's larger than {library.core.settings.max_upload_mb} MB.") if size else Invalid("That file is empty.")
    return out


def add(request: Request, library: Library, upload: Path, name: str | None, fields: Body) -> dict[str, Any]:
    """Keep the file and start reading it and cutting its subject out."""
    m = library.add_meme(upload, name, fields)
    jobs, state = request.app.state.jobs, request.app.state
    if state.ollama.on:
        jobs.submit(library, "read", "ollama", m["id"], {})
    else:
        library.db.update("memes", m["id"], {"reading": "off"})
    jobs.submit(library, "cutout", "models", m["id"], {})
    return library.meme_out(m["id"])


@router.get("/memes")
def list_memes(
    request: Request,
    q: str = "",
    friend: str = "",
    tag: str = "",
    kind: str = "",
    favourite: bool | None = None,
    sort: str = "new",
    limit: int = 40,
    cursor: str = "",
) -> dict[str, Any]:
    return lib(request).find(q, friend, tag, kind, favourite, sort, limit, cursor)


@router.post("/memes", status_code=201)
def add_meme(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    note: str | None = Form(None),
    friend_id: str | None = Form(None),
    friend_name: str | None = Form(None),
    source: str | None = Form(None),
    came_on: str | None = Form(None),
    tags: str | None = Form(None),
) -> dict[str, Any]:
    l = lib(request)
    fields = {
        "title": title, "note": note, "friend_id": friend_id, "friend_name": friend_name,
        "source": source, "came_on": came_on, "tags": tags,
    }  # fmt: skip
    return add(request, l, spool(l, file), file.filename, fields)


@router.post("/memes/from-url", status_code=201)
def add_from_url(request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    url = body.get("url")
    if not isinstance(url, str) or not url.strip():
        raise Invalid("Send a url.")
    out = scratch(l)
    try:
        name = request.app.state.fetcher.fetch(url, out)
        return add(request, l, out, name, body)
    finally:
        out.unlink(missing_ok=True)


@router.get("/memes/{ref}")
def get_meme(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    return l.meme_out(l.meme(ref))


@router.patch("/memes/{ref}")
def edit_meme(ref: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    return l.meme_out(l.edit_meme(ref, body))


@router.delete("/memes/{ref}")
def remove_meme(ref: str, request: Request) -> dict[str, Any]:
    lib(request).remove_meme(ref)
    return {"ok": True}


@router.post("/memes/{ref}/restore")
def restore_meme(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    return l.meme_out(l.restore_meme(ref))


@router.get("/trash")
def trash(request: Request) -> dict[str, Any]:
    l = lib(request)
    rows = l.db.q(
        "SELECT v.* FROM versions v JOIN memes m ON m.id=v.meme_id "
        "WHERE v.uid=? AND v.deleted_at IS NOT NULL AND m.deleted_at IS NULL ORDER BY v.deleted_at DESC",
        (l.uid,),
    )
    return {"memes": l.trash(), "versions": [l.version_out(v) for v in rows], "days": l.core.settings.trash_days}


@router.delete("/trash/{ref}")
def purge(ref: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    if ref.startswith("ver_"):
        v = l.version(ref, deleted=True)
        if v["deleted_at"] is None:
            raise Conflict("Move it to the trash first.")
        l.forget_version(v)
    else:
        l.purge_meme(ref)
    return {"ok": True}


@router.get("/memes/{ref}/file")
def meme_file(ref: str, request: Request) -> MemeFile:
    l = lib(request)
    m = l.meme(ref)
    return MemeFile(l.core, lambda: l.original(l.meme(m["id"])), filename=m["slug"] + Path(m["file"]).suffix)


@router.post("/memes/{ref}/link")
def share(ref: str, request: Request) -> dict[str, str] | None:
    l = lib(request)
    return l.link_out(l.share(ref, True))


@router.delete("/memes/{ref}/link")
def unshare(ref: str, request: Request) -> dict[str, Any]:
    lib(request).share(ref, False)
    return {"ok": True}


# ------------------------------------------------------------------ versions and assets


@router.get("/memes/{ref}/versions")
def versions(ref: str, request: Request) -> list[dict[str, Any]]:
    l = lib(request)
    return l.versions(l.meme(ref)["id"])


@router.patch("/versions/{id}")
def rename_version(id: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    return l.version_out(l.rename_version(id, body.get("name")))


@router.delete("/versions/{id}")
def remove_version(id: str, request: Request) -> dict[str, Any]:
    lib(request).remove_version(id)
    return {"ok": True}


@router.post("/versions/{id}/restore")
def restore_version(id: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    return l.version_out(l.restore_version(id))


@router.get("/versions/{id}/file")
def version_file(id: str, request: Request) -> MemeFile:
    l = lib(request)
    v = l.version(id)
    return MemeFile(l.core, lambda: l.version_path(v), filename=v["file"])


@router.get("/memes/{ref}/assets")
def assets(ref: str, request: Request) -> list[dict[str, Any]]:
    l = lib(request)
    return l.assets(l.meme(ref)["id"])


@router.post("/memes/{ref}/assets", status_code=201)
def add_asset(ref: str, request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    l = lib(request)
    m = l.meme(ref)
    label = Path(file.filename or "").stem.replace("_", " ").replace("-", " ").strip() or "Upload"
    return l.asset_out(l.asset(l.add_asset(m["id"], spool(l, file), "upload", label)))


@router.delete("/assets/{id}")
def remove_asset(id: str, request: Request) -> dict[str, Any]:
    lib(request).remove_asset(id)
    return {"ok": True}


# ------------------------------------------------------------------ friends, tags, home


@router.get("/friends")
def friends(request: Request) -> list[dict[str, Any]]:
    return lib(request).friends()


@router.post("/friends", status_code=201)
def add_friend(request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    return l.friend(l.add_friend(body))


@router.patch("/friends/{id}")
def edit_friend(id: str, request: Request, body: Body) -> dict[str, Any]:
    l = lib(request)
    l.edit_friend(id, body)
    return l.friend(id)


@router.delete("/friends/{id}")
def remove_friend(id: str, request: Request) -> dict[str, Any]:
    lib(request).remove_friend(id)
    return {"ok": True}


@router.get("/tags")
def tags(request: Request) -> list[dict[str, Any]]:
    return lib(request).tags()


@router.get("/home")
def home(request: Request) -> dict[str, Any]:
    l = lib(request)
    count = "SELECT COUNT(*) FROM {} WHERE uid=? AND deleted_at IS NULL"
    return {
        "memes_count": l.db.val(count.format("memes"), (l.uid,), default=0),
        "versions_count": l.db.val(
            "SELECT COUNT(*) FROM versions v JOIN memes m ON m.id=v.meme_id "
            "WHERE v.uid=? AND v.deleted_at IS NULL AND m.deleted_at IS NULL",
            (l.uid,),
            default=0,
        ),
        "friends": l.friends(),
        "today": l.throwback(),
        "running": request.app.state.jobs.list(l.uid, "open"),
        "store_bytes": l.store_bytes(),
    }


# ------------------------------------------------------------------ activity


@router.get("/activity")
def activity(request: Request, limit: int = 50, meme: str = "") -> list[dict[str, Any]]:
    return lib(request).activity(limit, meme)


@router.post("/activity/{id}/undo")
def undo(id: int, request: Request) -> dict[str, Any]:
    return lib(request).undo(id)


# ------------------------------------------------------------------ uploads by ticket (for agents)


def _hash(ticket: str) -> str:
    return hashlib.sha256(ticket.encode()).hexdigest()


@router.post("/uploads", status_code=201)
def start_upload(request: Request, body: Body) -> dict[str, Any]:
    """A single-use address one file can be sent to without a key, for 15 minutes."""
    l = lib(request)
    l._meme_fields(body)
    ticket = secrets.token_urlsafe(24)
    row = {"ticket": _hash(ticket), "uid": l.uid, "fields": jdump(body), "expires_at": now() + TICKET_SECONDS}
    l.db.insert("uploads", row)
    return {"ticket": ticket, "url": f"{l.base}/api/v1/uploads/{ticket}", "expires_in": TICKET_SECONDS}


@router.put("/uploads/{ticket}")
@router.post("/uploads/{ticket}")
async def receive(ticket: str, request: Request) -> dict[str, Any]:
    core = request.app.state.core
    row = core.db.one("SELECT * FROM uploads WHERE ticket=? AND expires_at>?", (_hash(ticket), now()))
    if not row:
        raise NotFound("That upload link has run out.")
    if row["file"]:
        raise Conflict("Something was sent to this link already.")
    fd, name = tempfile.mkstemp(dir=core.tmp, suffix=".ticket")
    size = 0
    try:
        with os.fdopen(fd, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > core.settings.max_upload:
                    raise TooLarge(f"That's larger than {core.settings.max_upload_mb} MB.")
                await run_in_threadpool(f.write, chunk)
        if not size:
            raise Invalid("Nothing arrived. Send the file as the body.")
        taken = core.db.x("UPDATE uploads SET file=? WHERE ticket=? AND file IS NULL", (Path(name).name, _hash(ticket)))
        if not taken.rowcount:
            raise Conflict("Something was sent to this link already.")
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
    return {"ok": True, "bytes": size}


@router.post("/uploads/{ticket}/finish", status_code=201)
def finish_upload(ticket: str, request: Request) -> dict[str, Any]:
    l = lib(request)
    q = "SELECT * FROM uploads WHERE ticket=? AND uid=? AND expires_at>?"
    row = l.db.one(q, (_hash(ticket), l.uid, now()))
    if not row:
        raise NotFound("That upload link has run out.")
    if not row["file"]:
        raise Conflict("Nothing was sent to that link yet. Run the curl command first.")
    l.db.x("DELETE FROM uploads WHERE ticket=?", (row["ticket"],))
    path = l.core.tmp / row["file"]
    if not path.is_file():
        raise Unavailable("The server restarted in between. Send the file again.")
    fields = jload(row["fields"], {})
    return add(request, l, path, str(fields.get("file_name") or ""), fields)


