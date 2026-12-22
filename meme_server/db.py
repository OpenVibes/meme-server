"""SQLite storage (WAL), the schema, the errors every layer raises, and small helpers."""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  password TEXT,
  role TEXT NOT NULL DEFAULT 'member',
  epoch INTEGER NOT NULL DEFAULT 0,          -- goes up on "sign out everywhere"; part of every signed link
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,                        -- session | key
  name TEXT NOT NULL DEFAULT '',
  prefix TEXT NOT NULL,
  hash TEXT UNIQUE NOT NULL,
  scope TEXT NOT NULL DEFAULT 'full',        -- full | read
  created_at REAL NOT NULL,
  last_used_at REAL,
  expires_at REAL
);
CREATE INDEX IF NOT EXISTS tokens_user ON tokens(user_id, kind);

CREATE TABLE IF NOT EXISTS friends(
  id TEXT PRIMARY KEY,
  uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  color TEXT NOT NULL,
  emoji TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS friends_uid ON friends(uid);

CREATE TABLE IF NOT EXISTS memes(
  id TEXT PRIMARY KEY,
  uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  slug TEXT NOT NULL,
  folder TEXT UNIQUE NOT NULL,               -- under STORE
  file TEXT NOT NULL,                        -- the original's name inside the folder
  title TEXT NOT NULL,
  title_by TEXT NOT NULL DEFAULT 'file',     -- person | model | file
  note TEXT NOT NULL DEFAULT '',
  friend_id TEXT REFERENCES friends(id) ON DELETE SET NULL,
  source TEXT,
  came_on TEXT NOT NULL,
  added_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  kind TEXT NOT NULL,                        -- image | animated | video
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  seconds REAL,
  bytes INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  transparent INTEGER NOT NULL DEFAULT 0,
  tags TEXT NOT NULL DEFAULT '[]',
  favourite INTEGER NOT NULL DEFAULT 0,
  words TEXT NOT NULL DEFAULT '',
  about TEXT NOT NULL DEFAULT '',
  mood TEXT NOT NULL DEFAULT '',
  theme TEXT NOT NULL,
  recipe TEXT,
  reading TEXT NOT NULL DEFAULT 'off',
  link_token TEXT UNIQUE,
  deleted_at REAL
);
CREATE INDEX IF NOT EXISTS memes_uid ON memes(uid, deleted_at, added_at);
CREATE INDEX IF NOT EXISTS memes_sha ON memes(uid, sha256);

-- Every slug a meme ever had, so old links keep working after the model names it.
CREATE TABLE IF NOT EXISTS slugs(
  uid INTEGER NOT NULL,
  slug TEXT NOT NULL,
  meme_id TEXT NOT NULL REFERENCES memes(id) ON DELETE CASCADE,
  PRIMARY KEY(uid, slug)
);

CREATE TABLE IF NOT EXISTS versions(
  id TEXT PRIMARY KEY,
  uid INTEGER NOT NULL,
  meme_id TEXT NOT NULL REFERENCES memes(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  platform TEXT,
  format TEXT NOT NULL,
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  seconds REAL,
  bytes INTEGER NOT NULL,
  over_limit INTEGER NOT NULL DEFAULT 0,
  recipe TEXT,
  made_by TEXT NOT NULL,
  via TEXT NOT NULL,
  file TEXT NOT NULL,                        -- name inside <folder>/versions
  created_at REAL NOT NULL,
  deleted_at REAL
);
CREATE INDEX IF NOT EXISTS versions_meme ON versions(meme_id, deleted_at, created_at);

CREATE TABLE IF NOT EXISTS assets(
  id TEXT PRIMARY KEY,
  uid INTEGER NOT NULL,
  meme_id TEXT NOT NULL REFERENCES memes(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  label TEXT NOT NULL,
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  seconds REAL,
  transparent INTEGER NOT NULL DEFAULT 0,
  made_from TEXT NOT NULL DEFAULT '',        -- the asset it was made from: 'original' or an id
  made_with TEXT,
  file TEXT NOT NULL,                        -- name inside <folder>/assets
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS assets_meme ON assets(meme_id, created_at);

CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY,
  uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  meme_id TEXT REFERENCES memes(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  lane TEXT NOT NULL,                        -- quick | heavy | models | ollama
  state TEXT NOT NULL,
  progress REAL NOT NULL DEFAULT 0,
  note TEXT NOT NULL DEFAULT '',
  error TEXT,
  input TEXT NOT NULL DEFAULT '{}',
  result TEXT NOT NULL DEFAULT '{}',
  who TEXT NOT NULL,
  via TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0,
  next_try REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  finished_at REAL
);
CREATE INDEX IF NOT EXISTS jobs_lane ON jobs(state, lane, created_at);
CREATE INDEX IF NOT EXISTS jobs_uid ON jobs(uid, created_at);

CREATE TABLE IF NOT EXISTS activity(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  at REAL NOT NULL,
  who TEXT NOT NULL,
  via TEXT NOT NULL,
  action TEXT NOT NULL,
  summary TEXT NOT NULL,
  meme_id TEXT,
  undo TEXT,
  undone INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS activity_uid ON activity(uid, id);

CREATE TABLE IF NOT EXISTS uploads(
  ticket TEXT PRIMARY KEY,                   -- sha256 of the single-use upload ticket
  uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  fields TEXT NOT NULL,
  file TEXT,
  expires_at REAL NOT NULL
);
"""

# Version n -> SQL that upgrades n-1 to n; each runs in one transaction.
MIGRATIONS: dict[int, str] = {}


class MemeError(Exception):
    status = 400

    def __init__(self, detail: str, **extra: Any):
        super().__init__(detail)
        self.detail = detail
        self.extra = extra


class Invalid(MemeError):
    status = 400


class Unauthorized(MemeError):
    status = 401


class Forbidden(MemeError):
    status = 403


class NotFound(MemeError):
    status = 404


class Conflict(MemeError):
    status = 409


class TooLarge(MemeError):
    status = 413


class Unsupported(MemeError):
    status = 415


class Unprocessable(MemeError):
    status = 422


class TooMany(MemeError):
    status = 429


class Unavailable(MemeError):
    status = 503


@dataclass(frozen=True)
class Actor:
    """Who made a change and through what (web, android, mcp, api, system)."""

    who: str
    via: str


SYSTEM = Actor("Meme Server", "system")


def new_id(prefix: str) -> str:
    alphabet = "abcdefghijkmnpqrstuvwxyz23456789"
    return prefix + "_" + "".join(secrets.choice(alphabet) for _ in range(14))


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def jload(v: Any, default: Any = None) -> Any:
    if v is None or v == "":
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


def jdump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


class DB:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._local = threading.local()
        c = sqlite3.connect(self.path, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        row = c.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            c.execute("INSERT INTO schema_version(version) VALUES(?)", (SCHEMA_VERSION,))
            c.commit()
        for v in range((row[0] if row else SCHEMA_VERSION) + 1, SCHEMA_VERSION + 1):
            c.executescript(f"BEGIN;\n{MIGRATIONS[v]}\nUPDATE schema_version SET version={v};\nCOMMIT;")
        c.close()

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA synchronous=NORMAL")
            c.execute("PRAGMA busy_timeout=30000")
            self._local.c = c
        return c

    def q(self, sql: str, args: tuple | list | dict = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn().execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple | list | dict = ()) -> dict[str, Any] | None:
        r = self.conn().execute(sql, args).fetchone()
        return dict(r) if r else None

    def val(self, sql: str, args: tuple | list | dict = (), default: Any = None) -> Any:
        r = self.conn().execute(sql, args).fetchone()
        return r[0] if r and r[0] is not None else default

    def x(self, sql: str, args: tuple | list | dict = ()) -> sqlite3.Cursor:
        return self.conn().execute(sql, args)

    def insert(self, table: str, row: dict[str, Any]) -> sqlite3.Cursor:
        names = ",".join(row)
        return self.x(f"INSERT INTO {table}({names}) VALUES({','.join('?' * len(row))})", list(row.values()))

    def update(self, table: str, row_id: str, changes: dict[str, Any]) -> None:
        if changes:
            sets = ",".join(f"{k}=?" for k in changes)
            self.x(f"UPDATE {table} SET {sets} WHERE id=?", [*changes.values(), row_id])

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        c = self.conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise


def now() -> float:
    return time.time()
