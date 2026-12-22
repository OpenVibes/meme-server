"""One person's memes: adding, finding, changing, throwing away and getting back."""

from __future__ import annotations

import hashlib
import os
import random
import re
import secrets
import shutil
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

from . import catalogue as cat
from . import colors, media
from .core import Core
from .db import (
    Actor,
    Conflict,
    Invalid,
    NotFound,
    iso,
    jdump,
    jload,
    new_id,
    now,
)
from .draw.pixels import straight
from .draw.stickers import DRAWN, draw_sticker
from .names import slugify, title_from_file

SOURCES = ("whatsapp", "instagram", "telegram", "x", "reddit", "discord", "snapchat", "other")
FRIEND_COLORS = ("#F2A59D", "#FFE08A", "#9CD67A", "#7CC7F2", "#C9A7F0", "#F5B56B", "#7FD6C2", "#F08FB6")
FRIEND_EMOJI = ("🍜", "🥟", "🍩", "🌮", "🍉", "🥨", "🍋", "🧇", "🫐", "🍕", "🥑", "🍓")
MEME_FIELDS = ("title", "note", "friend_id", "source", "came_on", "tags", "favourite", "words", "about", "mood")
LATEST = 4


def clean_tags(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        raise Invalid("Tags are a list of words.")
    out: list[str] = []
    for t in value:
        t = re.sub(r"\s+", " ", str(t)).strip().lstrip("#").lower()[:40]
        if t and t not in out:
            out.append(t)
    return out[:30]


def _text(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


class Library:
    def __init__(self, core: Core, user: dict[str, Any], actor: Actor, base: str = ""):
        self.core, self.db, self.user, self.uid, self.actor = core, core.db, user, user["id"], actor
        self.base = core.settings.public_url or base

    # ------------------------------------------------------------ small things

    def url(self, path: str) -> str:
        return self.core.sign(self.uid, self.user["epoch"], path)

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.core.settings.tz)).date()

    def event(self, kind: str, data: dict[str, Any]) -> None:
        self.core.bus.publish({"uid": self.uid, "event": kind, "data": data})

    def changed(self, meme_id: str, change: str = "updated") -> None:
        self.event("meme", {"id": meme_id, "change": change})

    def log(self, action: str, summary: str, meme_id: str | None = None, undo: dict[str, Any] | None = None) -> None:
        self.db.insert(
            "activity",
            {
                "uid": self.uid,
                "at": now(),
                "who": self.actor.who,
                "via": self.actor.via,
                "action": action,
                "summary": summary,
                "meme_id": meme_id,
                "undo": jdump(undo) if undo else None,
            },
        )

    # ------------------------------------------------------------ friends

    def friend_row(self, id: str) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM friends WHERE uid=? AND id=?", (self.uid, id))
        if not row:
            raise NotFound("No such friend.")
        return row

    def friends(self) -> list[dict[str, Any]]:
        rows = self.db.q(
            "SELECT f.*, COUNT(m.id) AS n, MAX(m.came_on) AS last FROM friends f "
            "LEFT JOIN memes m ON m.friend_id=f.id AND m.deleted_at IS NULL WHERE f.uid=? "
            "GROUP BY f.id ORDER BY last IS NULL, last DESC, f.name",
            (self.uid,),
        )
        return [
            {**self._friend_short(r), "memes_count": r["n"], "last_meme_at": f"{r['last']}T00:00:00Z" if r["last"] else None}
            for r in rows
        ]

    def friend(self, id: str) -> dict[str, Any]:
        self.friend_row(id)
        return next(f for f in self.friends() if f["id"] == id)

    @staticmethod
    def _friend_short(r: dict[str, Any]) -> dict[str, Any]:
        return {"id": r["id"], "name": r["name"], "color": r["color"], "emoji": r["emoji"]}

    @staticmethod
    def _friend_fields(d: dict[str, Any]) -> dict[str, Any]:
        out = {}
        if d.get("name") is not None:
            out["name"] = _text(d["name"], 60)
            if not out["name"]:
                raise Invalid("Give your friend a name.")
        if d.get("emoji"):
            out["emoji"] = _text(d["emoji"], 16)
        if d.get("color"):
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(d["color"])):
                raise Invalid("Send a colour like #F2A59D.")
            out["color"] = d["color"].upper()
        return out

    def _find_friend(self, name: str) -> dict[str, Any] | None:
        wanted = name.casefold()
        rows = self.db.q("SELECT * FROM friends WHERE uid=?", (self.uid,))
        return next((r for r in rows if r["name"].casefold() == wanted), None)

    def add_friend(self, d: dict[str, Any]) -> str:
        f = self._friend_fields({**d, "name": d.get("name") or ""})
        with self.db.tx():
            if self._find_friend(f["name"]):
                raise Conflict(f"{f['name']} is already on your list.")
            n = self.db.val("SELECT COUNT(*) FROM friends WHERE uid=?", (self.uid,), default=0)
            row = {
                "id": new_id("frd"),
                "uid": self.uid,
                "color": FRIEND_COLORS[n % len(FRIEND_COLORS)],
                "emoji": FRIEND_EMOJI[n % len(FRIEND_EMOJI)],
                "created_at": now(),
                **f,
            }
            self.db.insert("friends", row)
            self.log("friend.add", f"Added {f['name']}", undo={"do": "friend.remove", "id": row["id"]})
        return row["id"]

    def edit_friend(self, id: str, d: dict[str, Any]) -> None:
        with self.db.tx():
            row, f = self.friend_row(id), self._friend_fields(d)
            other = self._find_friend(f["name"]) if "name" in f else None
            if other and other["id"] != id:
                raise Conflict(f"{f['name']} is already on your list.")
            before = {k: row[k] for k in f if row[k] != f[k]}
            if before:
                self.db.update("friends", id, f)
                after = {k: f[k] for k in before}
                self.log("friend.edit", f"Changed {row['name']}", undo={"do": "friend.fields", "id": id, "before": before, "after": after})

    def remove_friend(self, id: str) -> None:
        with self.db.tx():
            row = self.friend_row(id)
            ids = [r["id"] for r in self.db.q("SELECT id FROM memes WHERE friend_id=?", (id,))]
            self.db.x("DELETE FROM friends WHERE id=?", (id,))
            self.log("friend.remove", f"Removed {row['name']}", undo={"do": "friend.back", "row": row, "memes": ids})

    def _friend_id(self, d: dict[str, Any]) -> str | None:
        """The friend named in a request, found or made."""
        if d.get("friend_id"):
            return self.friend_row(str(d["friend_id"]))["id"]
        name = _text(d.get("friend_name"), 60)
        if not name:
            return None
        found = self._find_friend(name)
        return found["id"] if found else self.add_friend({"name": name})

    # ------------------------------------------------------------ files

    def folder(self, m: dict[str, Any]) -> Path:
        return self.core.settings.store / m["folder"]

    def original(self, m: dict[str, Any]) -> Path:
        return self.folder(m) / m["file"]

    def small(self, m: dict[str, Any], name: str) -> Path:
        """Where the copies for screens live: out of the way of the files a person would look for."""
        return self.folder(m) / ".web" / name

    def to_show(self, m: dict[str, Any]) -> str:
        """The picture for pages other people open. The original can say where it was taken, so it isn't linked there."""
        still = self.url(f"{m['id']}/still.webp")
        if m["kind"] == "image":
            return still
        fmt = Path(m["file"]).suffix[1:]
        name = f"shared.{fmt}"
        with self.core.files:
            out = self.small(m, name)
            if not out.exists():
                made = self.core.tmp / f"{new_id('tmp')}.{fmt}"
                try:
                    if not media.bare_copy(self.original(m), fmt, made):
                        return still
                    os.replace(made, out)
                finally:
                    made.unlink(missing_ok=True)
        return self.url(f"{m['id']}/{name}")

    def meme_media(self, m: dict[str, Any]) -> media.Media:
        path = self.original(m)
        return media.Media(path, path.suffix[1:], m["kind"], m["width"], m["height"], m["seconds"], bool(m["transparent"]))

    # ------------------------------------------------------------ reading memes

    def meme(self, ref: str, deleted: bool = False) -> dict[str, Any]:
        """A meme's row by id or by any slug it ever had."""
        row = self.db.one("SELECT * FROM memes WHERE uid=? AND id=?", (self.uid, ref)) or self.db.one(
            "SELECT m.* FROM slugs s JOIN memes m ON m.id=s.meme_id WHERE s.uid=? AND s.slug=?", (self.uid, ref)
        )
        if not row or (row["deleted_at"] is not None and not deleted):
            raise NotFound("No such meme.")
        return row

    def memes_out(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []
        marks = ",".join("?" * len(rows))
        ids = [r["id"] for r in rows]
        friends = {f["id"]: self._friend_short(f) for f in self.db.q("SELECT * FROM friends WHERE uid=?", (self.uid,))}
        pop: dict[tuple[str, str], dict[str, Any]] = {}
        for a in self.db.q(f"SELECT * FROM assets WHERE kind IN ('cutout','plate') AND meme_id IN ({marks}) ORDER BY created_at, rowid", ids):
            pop[a["meme_id"], a["kind"]] = self.asset_out(a)
        counts: dict[str, int] = {}
        latest: dict[str, list[dict[str, Any]]] = {}
        for v in self.db.q(
            f"SELECT *, COUNT(*) OVER (PARTITION BY meme_id) AS n, "
            f"ROW_NUMBER() OVER (PARTITION BY meme_id ORDER BY created_at DESC, rowid DESC) AS nth "
            f"FROM versions WHERE deleted_at IS NULL AND meme_id IN ({marks}) ORDER BY meme_id, nth",
            ids,
        ):
            counts[v["meme_id"]] = v["n"]
            if v["nth"] <= LATEST:
                latest.setdefault(v["meme_id"], []).append(self.version_out(v))
        out = []
        for m in rows:
            id = m["id"]
            original = self.url(f"{id}/{m['file']}")
            out.append(
                {
                    "id": id,
                    "slug": m["slug"],
                    "title": m["title"],
                    "note": m["note"],
                    "friend": friends.get(m["friend_id"]),
                    "source": m["source"],
                    "came_on": m["came_on"],
                    "added_at": iso(m["added_at"]),
                    "updated_at": iso(m["updated_at"]),
                    "kind": m["kind"],
                    "width": m["width"],
                    "height": m["height"],
                    "seconds": m["seconds"],
                    "bytes": m["bytes"],
                    "tags": jload(m["tags"], []),
                    "favourite": bool(m["favourite"]),
                    "words": m["words"],
                    "about": m["about"],
                    "mood": m["mood"],
                    "theme": jload(m["theme"], {}),
                    "urls": {
                        "original": original,
                        "card": self.url(f"{id}/card.webp"),
                        "large": original if m["kind"] == "animated" else self.url(f"{id}/still.webp"),
                        "poster": self.url(f"{id}/still.webp"),
                    },
                    "cutout": pop.get((id, "cutout")),
                    "plate": pop.get((id, "plate")),
                    "versions_count": counts.get(id, 0),
                    "latest_versions": latest.get(id, []),
                    "reading": m["reading"],
                    "link": self.link_out(m),
                    "transparent": bool(m["transparent"]),
                    "deleted_at": iso(m["deleted_at"]),
                }
            )
        return out

    def meme_out(self, m: dict[str, Any] | str) -> dict[str, Any]:
        return self.memes_out([self.meme(m, deleted=True) if isinstance(m, str) else m])[0]

    def link_out(self, m: dict[str, Any]) -> dict[str, str] | None:
        t = m["link_token"]
        return {"url": f"{self.base}/p/{t}", "token": t} if t else None

    def find(
        self,
        q: str = "",
        friend: str = "",
        tag: str = "",
        kind: str = "",
        favourite: bool | None = None,
        sort: str = "new",
        limit: int = 40,
        cursor: str = "",
    ) -> dict[str, Any]:
        where, args = ["m.uid=?", "m.deleted_at IS NULL"], [self.uid]
        for word in q.split()[:8]:
            like = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            fields = ("m.title", "m.note", "m.words", "m.about", "m.mood", "m.tags", "f.name")
            where.append("(" + " OR ".join(f"{f} LIKE ? ESCAPE '\\'" for f in fields) + ")")
            args += [like] * len(fields)
        if friend == "none":
            where.append("m.friend_id IS NULL")
        elif friend:
            where.append("(m.friend_id=? OR f.name=? COLLATE NOCASE)")
            args += [friend, friend]
        if tag:
            where.append("EXISTS (SELECT 1 FROM json_each(m.tags) WHERE value=?)")
            args.append(tag.lower())
        if kind:
            if kind not in ("image", "animated", "video"):
                raise Invalid("The kind is image, animated or video.")
            where.append("m.kind=?")
            args.append(kind)
        if favourite is not None:
            where.append("m.favourite=?")
            args.append(int(favourite))
        rows = self.db.q(
            "SELECT m.id, m.added_at, m.came_on FROM memes m LEFT JOIN friends f ON f.id=m.friend_id WHERE " + " AND ".join(where),
            args,
        )
        seed, _, after = cursor.partition("~")
        if sort == "random":
            seed = seed or format(random.getrandbits(32), "x")
            rows.sort(key=lambda r: hashlib.sha1((seed + r["id"]).encode()).digest())
        elif sort in ("new", "old", "came"):
            seed = ""
            rows.sort(key=lambda r: (r["came_on"], r["added_at"], r["id"]) if sort == "came" else (r["added_at"], r["id"]))
            if sort != "old":
                rows.reverse()
        else:
            raise Invalid("Sort by new, old, came or random.")
        ids = [r["id"] for r in rows]
        start = ids.index(after) + 1 if after in ids else 0
        page = ids[start : start + max(1, min(limit, 200))]
        more = start + len(page) < len(ids)
        found = {r["id"]: r for r in self.db.q(f"SELECT * FROM memes WHERE id IN ({','.join('?' * len(page))})", page)}
        return {
            "memes": self.memes_out([found[i] for i in page if i in found]),
            "cursor": f"{seed}~{page[-1]}" if more and page else None,
            "total": len(ids),
        }

    def throwback(self) -> dict[str, Any] | None:
        """One older meme a day, the same one all day."""
        today = self.today().isoformat()
        rows = self.db.q("SELECT id FROM memes WHERE uid=? AND deleted_at IS NULL AND came_on<? ORDER BY id", (self.uid, today))
        if not rows:
            return None
        pick = min(rows, key=lambda r: hashlib.sha1((today + r["id"]).encode()).digest())
        return self.meme_out(pick["id"])

    def tags(self) -> list[dict[str, Any]]:
        return self.db.q(
            "SELECT value AS tag, COUNT(*) AS count FROM memes, json_each(memes.tags) "
            "WHERE uid=? AND deleted_at IS NULL GROUP BY value ORDER BY count DESC, tag",
            (self.uid,),
        )

    def store_bytes(self) -> int:
        total = 0
        with self.core.files:  # no folder is renamed half-way through
            for r in self.db.q("SELECT folder FROM memes WHERE uid=?", (self.uid,)):
                for root, _, files in os.walk(self.core.settings.store / r["folder"]):
                    for f in files:
                        try:
                            total += os.lstat(os.path.join(root, f)).st_size
                        except FileNotFoundError:  # someone tidies up by hand
                            pass
        return total

    # ------------------------------------------------------------ adding

    def _free_slug(self, title: str, meme_id: str) -> str:
        base = slugify(title, "meme-" + meme_id[-4:])
        slug, n = base, 1
        while (
            self.db.one("SELECT 1 FROM slugs WHERE uid=? AND slug=? AND meme_id<>?", (self.uid, slug, meme_id))
            or slug.startswith("mem_")
        ):
            n += 1
            slug = f"{base}-{n}"
        return slug

    def _free_folder(self, slug: str) -> str:
        folder, n = slug, 1
        while (self.core.settings.store / folder).exists() or self.db.one("SELECT 1 FROM memes WHERE folder=?", (folder,)):
            n += 1
            folder = f"{slug}-{n}"
        return folder

    def _meme_fields(self, d: dict[str, Any]) -> dict[str, Any]:
        """Checked columns from a request; only what was sent."""
        out: dict[str, Any] = {}
        for key, limit in (("title", 120), ("note", 4000), ("words", 4000), ("about", 2000), ("mood", 40)):
            if d.get(key) is not None:
                out[key] = _text(d[key], limit)
        if d.get("source") is not None:
            source = str(d["source"]).strip().lower()
            if source and source not in SOURCES:
                raise Invalid("The source is one of: " + ", ".join(SOURCES) + ".")
            out["source"] = source or None
        if d.get("came_on"):
            try:
                out["came_on"] = date.fromisoformat(str(d["came_on"])[:10]).isoformat()
            except ValueError as e:
                raise Invalid("Send the day as 2026-12-22.") from e
        if d.get("tags") is not None:
            out["tags"] = jdump(clean_tags(d["tags"]))
        if d.get("favourite") is not None:
            out["favourite"] = int(bool(d["favourite"]))
        return out

    def add_meme(self, upload: Path, file_name: str | None, d: dict[str, Any]) -> dict[str, Any]:
        """Keep an uploaded file as a meme. `upload` is a scratch file; it is moved or removed."""
        extra: list[Path] = [upload]
        try:
            fields = self._meme_fields(d)
            digest = hashlib.file_digest(upload.open("rb"), "sha256").hexdigest()
            self._refuse_twin(digest)
            found = media.identify(upload)
            extra.append(found.path)
            id = new_id("mem")
            card, still = (self.core.tmp / f"{id}-{n}.webp" for n in ("card", "still"))
            extra += [card, still]
            media.make_card(found, card, self.core.tmp)
            media.make_still(found, still)
            theme = colors.theme_from(media.load_still(found.path, found.format))
            title = fields.pop("title", "")
            title_by = "person" if title else "file"
            title = title or title_from_file(file_name) or "Untitled meme"
            t = now()
            with self.core.files, self.db.tx():
                self._refuse_twin(digest)
                fields["friend_id"] = self._friend_id(d)
                slug = self._free_slug(title, id)
                row = {
                    "id": id,
                    "uid": self.uid,
                    "slug": slug,
                    "folder": self._free_folder(slug),
                    "file": f"original.{found.format}",
                    "title": title,
                    "title_by": title_by,
                    "came_on": self.today().isoformat(),
                    "added_at": t,
                    "updated_at": t,
                    "kind": found.kind,
                    "width": found.width,
                    "height": found.height,
                    "seconds": found.seconds,
                    "bytes": found.path.stat().st_size,
                    "sha256": digest,
                    "transparent": int(found.transparent),
                    "theme": jdump(theme),
                    **fields,
                }
                self.db.insert("memes", row)
                self.db.insert("slugs", {"uid": self.uid, "slug": slug, "meme_id": id})
                m = self.meme(id)
                self.small(m, "x").parent.mkdir(parents=True)
                (self.folder(m) / "versions").mkdir()
                (self.folder(m) / "assets").mkdir()
                os.replace(found.path, self.original(m))
                os.replace(card, self.small(m, "card.webp"))
                os.replace(still, self.small(m, "still.webp"))
                self.log("meme.add", f"Added {title}", id, {"do": "meme.remove", "id": id})
            self.changed(id, "added")
            return m
        finally:
            for p in extra:
                p.unlink(missing_ok=True)

    def _refuse_twin(self, digest: str) -> None:
        twin = self.db.one("SELECT id, deleted_at FROM memes WHERE uid=? AND sha256=?", (self.uid, digest))
        if twin:
            where = " It's in the trash." if twin["deleted_at"] else ""
            raise Conflict("You already have this one." + where, meme_id=twin["id"])

    # ------------------------------------------------------------ changing

    def edit_meme(self, ref: str, d: dict[str, Any]) -> dict[str, Any]:
        with self.db.tx():
            m = self.meme(ref)
            f = self._meme_fields(d)
            if "title" in f and not f["title"]:
                raise Invalid("Give the meme a title.")
            if d.get("friend_id") or d.get("friend_name"):
                f["friend_id"] = self._friend_id(d)
            elif d.get("friend_id", "x") in (None, "") or d.get("friend_name", "x") in (None, ""):
                f["friend_id"] = None
            if d.get("source", "x") is None:
                f["source"] = None
            before = {k: m[k] for k in f if m[k] != f[k]}
            if "title" in d and d["title"] is not None:
                f["title_by"] = "person"
            if before:
                after = {k: f[k] for k in before}
                self.db.update("memes", m["id"], {**f, "updated_at": now()})
                what = ", ".join("friend" if k == "friend_id" else k.replace("_", " ") for k in before)
                undo = {"do": "meme.fields", "id": m["id"], "before": before, "after": after}
                self.log("meme.edit", f"Changed the {what} of {m['title']}", m["id"], undo)
            elif "title_by" in f:
                self.db.update("memes", m["id"], {"title_by": "person"})
        self.changed(m["id"])
        return self.meme(m["id"])

    def name_meme(self, meme_id: str, title: str) -> None:
        """The model's title for a meme nobody named. The first time, the address and the folder follow it."""
        with self.core.files, self.db.tx():
            m = self.meme(meme_id, deleted=True)
            if m["title_by"] == "person":
                return
            slug = m["slug"]
            if m["title_by"] == "file":
                slug = self._free_slug(title, meme_id)
            changes = {"title": title, "title_by": "model", "slug": slug, "updated_at": now()}
            if slug != m["slug"]:
                self.db.x("INSERT OR IGNORE INTO slugs(uid, slug, meme_id) VALUES(?,?,?)", (self.uid, slug, meme_id))
                changes["folder"] = self._free_folder(slug)
                os.rename(self.folder(m), self.core.settings.store / changes["folder"])
            self.db.update("memes", meme_id, changes)

    def remove_meme(self, ref: str) -> None:
        with self.db.tx():
            m = self.meme(ref)
            self.db.update("memes", m["id"], {"deleted_at": now()})
            self.log("meme.remove", f"Moved {m['title']} to the trash", m["id"], {"do": "meme.back", "id": m["id"]})
        self.changed(m["id"], "removed")

    def restore_meme(self, ref: str) -> dict[str, Any]:
        with self.db.tx():
            m = self.meme(ref, deleted=True)
            if m["deleted_at"] is not None:
                self.db.update("memes", m["id"], {"deleted_at": None})
                self.log("meme.back", f"Took {m['title']} out of the trash", m["id"], {"do": "meme.remove", "id": m["id"]})
        self.changed(m["id"], "added")
        return self.meme(m["id"])

    def purge_meme(self, ref: str) -> None:
        """Gone for good: the row, its files and everything made from it."""
        with self.core.files, self.db.tx():
            m = self.meme(ref, deleted=True)
            if m["deleted_at"] is None:
                raise Conflict("Move it to the trash first.")
            self.db.x("DELETE FROM memes WHERE id=?", (m["id"],))
            self.log("meme.gone", f"Deleted {m['title']} for good")
            shutil.rmtree(self.folder(m), ignore_errors=True)

    def trash(self) -> list[dict[str, Any]]:
        q = "SELECT * FROM memes WHERE uid=? AND deleted_at IS NOT NULL ORDER BY deleted_at DESC"
        return self.memes_out(self.db.q(q, (self.uid,)))

    def share(self, ref: str, on: bool) -> dict[str, Any]:
        with self.db.tx():
            m = self.meme(ref)
            if on and not m["link_token"]:
                self.db.update("memes", m["id"], {"link_token": secrets.token_urlsafe(18)})
                self.log("link.on", f"Made a link to {m['title']}", m["id"])
            elif not on and m["link_token"]:
                self.db.update("memes", m["id"], {"link_token": None})
                self.log("link.off", f"Took the link to {m['title']} away", m["id"])
        self.changed(m["id"])
        return self.meme(m["id"])

    def save_recipe(self, meme_id: str, recipe: dict[str, Any]) -> None:
        self.db.update("memes", meme_id, {"recipe": jdump(recipe)})

    # ------------------------------------------------------------ versions

    def version(self, id: str, deleted: bool = False) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM versions WHERE uid=? AND id=?", (self.uid, id))
        if not row or (row["deleted_at"] is not None and not deleted):
            raise NotFound("No such version.")
        return row

    def versions(self, meme_id: str) -> list[dict[str, Any]]:
        q = "SELECT * FROM versions WHERE meme_id=? AND deleted_at IS NULL ORDER BY created_at DESC, rowid DESC"
        return [self.version_out(v) for v in self.db.q(q, (meme_id,))]

    def version_path(self, v: dict[str, Any]) -> Path:
        return self.folder(self.meme(v["meme_id"], deleted=True)) / "versions" / v["file"]

    def version_out(self, v: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": v["id"],
            "meme_id": v["meme_id"],
            "name": v["name"],
            "kind": v["kind"],
            "platform": v["platform"],
            "format": v["format"],
            "width": v["width"],
            "height": v["height"],
            "seconds": v["seconds"],
            "bytes": v["bytes"],
            "over_limit": bool(v["over_limit"]),
            "recipe": jload(v["recipe"]),
            "made_by": v["made_by"],
            "via": v["via"],
            "created_at": iso(v["created_at"]),
            "urls": {
                "file": self.url(f"{v['id']}/{v['file']}"),
                "card": self.url(f"{v['id']}/card.webp"),
                "poster": self.url(f"{v['id']}/still.webp"),
            },
            "file_name": v["file"],
        }

    def add_version(self, meme_id: str, out: Any, name: str, platform: str | None, recipe: dict[str, Any] | None) -> str:
        """Keep a rendered file (an encode.Output). Its small copies are made here."""
        id = new_id("ver")
        video = out.format in ("mp4", "webm")
        moving = out.seconds is not None
        kind = "sticker" if platform in cat.STICKER_PLATFORMS else "video" if video else "animated" if moving else "image"
        found = media.Media(
            out.path, out.format, "video" if video else "animated" if moving else "image", out.width, out.height, out.seconds,
            out.format in ("png", "webp", "gif"),
        )
        card, still = (self.core.tmp / f"{id}-{n}.webp" for n in ("card", "still"))
        try:
            media.make_card(found, card, self.core.tmp)
            media.make_still(found, still)
            with self.core.files, self.db.tx():
                m = self.meme(meme_id, deleted=True)
                folder = self.folder(m) / "versions"
                stem = f"{m['slug']}-{platform or slugify(name, 'version')}"[:90]
                file, n = f"{stem}.{out.format}", 1
                while (folder / file).exists():
                    n += 1
                    file = f"{stem}-{n}.{out.format}"
                self.db.insert(
                    "versions",
                    {
                        "id": id,
                        "uid": self.uid,
                        "meme_id": meme_id,
                        "name": name[:120],
                        "kind": kind,
                        "platform": platform,
                        "format": out.format,
                        "width": out.width,
                        "height": out.height,
                        "seconds": out.seconds,
                        "bytes": out.bytes,
                        "over_limit": int(out.over_limit),
                        "recipe": jdump(recipe) if recipe else None,
                        "made_by": self.actor.who,
                        "via": self.actor.via,
                        "file": file,
                        "created_at": now(),
                    },
                )
                folder.mkdir(exist_ok=True)
                os.replace(out.path, folder / file)
                os.replace(card, self.small(m, f"{id}-card.webp"))
                os.replace(still, self.small(m, f"{id}-still.webp"))
                self.log("version.add", f"Made {name} from {m['title']}", meme_id, {"do": "version.remove", "id": id})
            return id
        finally:
            for p in (card, still, out.path):
                p.unlink(missing_ok=True)

    def rename_version(self, id: str, name: Any) -> dict[str, Any]:
        name = _text(name, 120)
        if not name:
            raise Invalid("Give the version a name.")
        with self.db.tx():
            v = self.version(id)
            if v["name"] != name:
                self.db.update("versions", id, {"name": name})
                undo = {"do": "version.fields", "id": id, "before": {"name": v["name"]}, "after": {"name": name}}
                self.log("version.edit", f"Renamed {v['name']} to {name}", v["meme_id"], undo)
        self.changed(v["meme_id"])
        return self.version(id)

    def remove_version(self, id: str) -> None:
        with self.db.tx():
            v = self.version(id)
            self.db.update("versions", id, {"deleted_at": now()})
            self.log("version.remove", f"Moved {v['name']} to the trash", v["meme_id"], {"do": "version.back", "id": id})
        self.changed(v["meme_id"])

    def restore_version(self, id: str) -> dict[str, Any]:
        with self.db.tx():
            v = self.version(id, deleted=True)
            if v["deleted_at"] is not None:
                self.db.update("versions", id, {"deleted_at": None})
                self.log("version.back", f"Took {v['name']} out of the trash", v["meme_id"], {"do": "version.remove", "id": id})
        self.changed(v["meme_id"])
        return self.version(id)

    def forget_version(self, v: dict[str, Any]) -> None:
        with self.core.files, self.db.tx():
            m = self.meme(v["meme_id"], deleted=True)
            self.db.x("DELETE FROM versions WHERE id=?", (v["id"],))
            for p in (self.version_path(v), self.small(m, f"{v['id']}-card.webp"), self.small(m, f"{v['id']}-still.webp")):
                p.unlink(missing_ok=True)

    # ------------------------------------------------------------ assets

    def asset(self, id: str) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM assets WHERE uid=? AND id=?", (self.uid, id))
        if not row:
            raise NotFound("No such asset.")
        return row

    def asset_path(self, a: dict[str, Any]) -> Path:
        return self.folder(self.meme(a["meme_id"], deleted=True)) / "assets" / a["file"]

    def asset_media(self, a: dict[str, Any]) -> media.Media:
        path = self.asset_path(a)
        fmt = path.suffix[1:]
        kind = "video" if fmt in media.DEMUXER else "animated" if a["seconds"] else "image"
        return media.Media(path, fmt, kind, a["width"], a["height"], a["seconds"], bool(a["transparent"]))

    def latest_asset(self, meme_id: str, kind: str) -> dict[str, Any] | None:
        q = "SELECT * FROM assets WHERE uid=? AND meme_id=? AND kind=? ORDER BY created_at DESC, rowid DESC LIMIT 1"
        return self.db.one(q, (self.uid, meme_id, kind))

    def asset_out(self, a: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": a["id"],
            "meme_id": a["meme_id"],
            "kind": a["kind"],
            "label": a["label"],
            "width": a["width"],
            "height": a["height"],
            "seconds": a["seconds"],
            "transparent": bool(a["transparent"]),
            "url": self.url(f"{a['id']}/{a['file']}"),
            "card_url": self.url(f"{a['id']}/card.webp"),
            "made_with": a["made_with"],
            "created_at": iso(a["created_at"]),
        }

    def assets(self, meme_id: str) -> list[dict[str, Any]]:
        """The original first, then everything made for the Studio, newest first."""
        m = self.meme(meme_id, deleted=True)
        first = {
            "id": "original",
            "meme_id": meme_id,
            "kind": "original",
            "label": "Original",
            "width": m["width"],
            "height": m["height"],
            "seconds": m["seconds"],
            "transparent": bool(m["transparent"]),
            "url": self.url(f"{meme_id}/{m['file']}"),
            "card_url": self.url(f"{meme_id}/card.webp"),
            "made_with": None,
            "created_at": iso(m["added_at"]),
        }
        q = "SELECT * FROM assets WHERE meme_id=? ORDER BY created_at DESC, rowid DESC"
        return [first, *(self.asset_out(a) for a in self.db.q(q, (meme_id,)))]

    def add_asset(
        self, meme_id: str, path: Path, kind: str, label: str, made_with: str | None = None, made_from: str = ""
    ) -> str:
        """Keep a scratch file as raw material for the Studio."""
        id = new_id("ast")
        extra = [path]
        card = self.core.tmp / f"{id}-card.webp"
        try:
            found = media.identify(path)
            extra += [found.path, card]
            media.make_card(found, card, self.core.tmp)
            with self.core.files, self.db.tx():
                m = self.meme(meme_id, deleted=True)
                file = f"{kind}-{id[-6:]}.{found.format}"
                self.db.insert(
                    "assets",
                    {
                        "id": id,
                        "uid": self.uid,
                        "meme_id": meme_id,
                        "kind": kind,
                        "label": label[:80],
                        "width": found.width,
                        "height": found.height,
                        "seconds": found.seconds,
                        "transparent": int(found.transparent),
                        "made_with": made_with,
                        "made_from": made_from,
                        "file": file,
                        "created_at": now(),
                    },
                )
                (self.folder(m) / "assets").mkdir(exist_ok=True)
                os.replace(found.path, self.folder(m) / "assets" / file)
                os.replace(card, self.small(m, f"{id}-card.webp"))
            self.changed(meme_id)
            return id
        finally:
            for p in extra:
                p.unlink(missing_ok=True)

    def remove_asset(self, id: str) -> None:
        if id == "original":
            raise Conflict("The original stays. Delete the meme instead.")
        with self.core.files, self.db.tx():
            a = self.asset(id)
            m = self.meme(a["meme_id"], deleted=True)
            path = self.asset_path(a)
            self.db.x("DELETE FROM assets WHERE id=?", (id,))
            self.log("asset.remove", f"Deleted {a['label']} of {m['title']}", m["id"])
            path.unlink(missing_ok=True)
            self.small(m, f"{id}-card.webp").unlink(missing_ok=True)
        self.changed(a["meme_id"])

    # ------------------------------------------------------------ any file by its signed path

    def file_for(self, path: str) -> Path:
        """The file behind /m/<token>/<id>/<name>, or 404."""
        id, _, name = path.partition("/")
        if id.startswith("mem_"):
            m = self.meme(id, deleted=True)
            if name == m["file"]:
                return self.original(m)
            if name in ("card.webp", "still.webp", "shared" + Path(m["file"]).suffix):
                return self.small(m, name)
        elif id.startswith("ver_"):
            v = self.version(id, deleted=True)
            if name == v["file"]:
                return self.version_path(v)
            if name in ("card.webp", "still.webp"):
                return self.small(self.meme(v["meme_id"], deleted=True), f"{id}-{name}")
        elif id.startswith("ast_"):
            a = self.asset(id)
            if name == a["file"]:
                return self.asset_path(a)
            if name == "card.webp":
                return self.small(self.meme(a["meme_id"], deleted=True), f"{id}-{name}")
        elif id == "sticker" and name.removesuffix(".webp") in DRAWN:
            path = self.core.settings.data / "stickers" / name
            if not path.exists():
                path.parent.mkdir(exist_ok=True)
                color, alpha = straight(draw_sticker(name.removesuffix(".webp"), 240))
                media.save_webp(np.dstack([color, alpha]), path)
            return path
        raise NotFound("That file isn't here any more.")

    # ------------------------------------------------------------ activity and undo

    def activity(self, limit: int = 50, meme: str = "") -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM activity WHERE uid=?", [self.uid]
        if meme:
            sql += " AND meme_id=?"
            args.append(self.meme(meme, deleted=True)["id"])
        rows = self.db.q(sql + " ORDER BY id DESC LIMIT ?", [*args, max(1, min(limit, 500))])
        return [
            {
                "id": r["id"],
                "at": iso(r["at"]),
                "who": r["who"],
                "via": r["via"],
                "action": r["action"],
                "summary": r["summary"],
                "meme_id": r["meme_id"],
                "undoable": bool(r["undo"]) and not r["undone"],
            }
            for r in rows
        ]

    def undo(self, id: int) -> dict[str, Any]:
        with self.db.tx():
            row = self.db.one("SELECT * FROM activity WHERE uid=? AND id=?", (self.uid, id))
            if not row:
                raise NotFound("No such entry.")
            if row["undone"]:
                raise Conflict("That was undone already.")
            u = jload(row["undo"])
            if not u:
                raise Conflict("That can't be undone.")
            try:
                self._undo(u)
            except NotFound as e:
                raise Conflict("It isn't here any more, so this can't be undone.") from e
            self.db.x("UPDATE activity SET undone=1 WHERE id=?", (id,))
        if row["meme_id"]:
            self.changed(row["meme_id"])
        return {"ok": True, "summary": f"Undone: {row['summary']}", "meme_id": row["meme_id"]}

    def _undo(self, u: dict[str, Any]) -> None:
        do = u["do"]
        if do.endswith(".fields"):
            table = {"meme": "memes", "friend": "friends", "version": "versions"}[do.split(".")[0]]
            row = {"memes": self.meme, "friends": self.friend_row, "versions": self.version}[table](u["id"])
            if any(row[k] != v for k, v in u["after"].items()):
                raise Conflict("It has changed since, so this can't be undone.")
            gone = u["before"].get("friend_id")
            if gone and not self.db.one("SELECT 1 FROM friends WHERE id=?", (gone,)):
                raise Conflict("That friend isn't on your list any more.")
            self.db.update(table, u["id"], u["before"])
            self.log(do.replace("fields", "edit"), "Put back " + ", ".join(k.replace("_", " ") for k in u["before"]), u["id"] if table == "memes" else None)
        elif do == "meme.back":
            if self.meme(u["id"], deleted=True)["deleted_at"] is None:
                raise Conflict("It's already back.")
            self.restore_meme(u["id"])
        elif do == "meme.remove":
            self.remove_meme(u["id"])
        elif do == "version.back":
            if self.version(u["id"], deleted=True)["deleted_at"] is None:
                raise Conflict("It's already back.")
            self.restore_version(u["id"])
        elif do == "version.remove":
            self.remove_version(u["id"])
        elif do == "friend.remove":
            self.remove_friend(u["id"])
        elif do == "friend.back":
            if self._find_friend(u["row"]["name"]) or self.db.one("SELECT 1 FROM friends WHERE id=?", (u["row"]["id"],)):
                raise Conflict(f"{u['row']['name']} is on your list already.")
            self.db.insert("friends", u["row"])
            for id in u["memes"]:
                self.db.x("UPDATE memes SET friend_id=? WHERE id=? AND friend_id IS NULL", (u["row"]["id"], id))
            self.log("friend.back", f"Brought {u['row']['name']} back")


def empty_trash(core: Core) -> None:
    """Delete for good what has been in the trash longer than it's kept."""
    cutoff = time.time() - core.settings.trash_days * 86400
    for v in core.db.q("SELECT * FROM versions WHERE deleted_at<?", (cutoff,)):
        Library(core, core.auth.get_user(v["uid"]), Actor("Meme Server", "system")).forget_version(v)
    for m in core.db.q("SELECT id, uid FROM memes WHERE deleted_at<?", (cutoff,)):
        Library(core, core.auth.get_user(m["uid"]), Actor("Meme Server", "system")).purge_meme(m["id"])
    core.db.x("DELETE FROM uploads WHERE expires_at<?", (time.time(),))
    core.db.x("DELETE FROM jobs WHERE finished_at<?", (time.time() - 30 * 86400,))
