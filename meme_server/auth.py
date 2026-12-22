"""Accounts, passwords, web sessions and API keys.

The first account is the owner; later ones need MEMESERVER_REGISTRATION=open. Sessions (`mms_…`) last 30 days
and slide while in use; keys (`mmk_…`) last until deleted. Passwords use scrypt, tokens are stored as hashes.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from typing import Any

from .db import DB, Conflict, Forbidden, Invalid, NotFound, TooMany, Unauthorized, iso

SESSION_PREFIX = "mms_"
KEY_PREFIX = "mmk_"
MIN_PASSWORD = 10
SESSION_DAYS = 30
SCOPES = ("full", "read")


def _h(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=1, maxmem=64 << 20, dklen=32)
    return f"scrypt$32768$8$1${salt.hex()}${dk.hex()}"


def verify_password(stored: str | None, password: str) -> bool:
    try:
        algo, n, r, p, salt, dk = (stored or "").split("$")
        if algo != "scrypt":
            return False
        want = bytes.fromhex(dk)
        got = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=64 << 20,
            dklen=len(want),
        )
        return hmac.compare_digest(got, want)
    except (ValueError, TypeError):
        return False


# Checked for unknown emails too, so a wrong email takes as long as a wrong password.
_DECOY = hash_password(secrets.token_hex(8))


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if "@" not in email or "." not in email.split("@")[-1] or " " in email or len(email) > 320:
        raise Invalid("Enter a valid email address.")
    return email


def check_password_rules(password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise Invalid(f"Use at least {MIN_PASSWORD} characters for the password.")
    if len(password) > 256:
        raise Invalid("That password is too long.")


class Throttle:
    """At most `limit` failures per key in `window` seconds."""

    def __init__(self, limit: int = 10, window: float = 300) -> None:
        self.limit, self.window = limit, window
        self.fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        with self._lock:
            t = time.time()
            for k in [k for k, v in self.fails.items() if t - v[-1] >= self.window]:
                del self.fails[k]
            recent = [x for x in self.fails.get(key, []) if t - x < self.window]
            if len(recent) >= self.limit:
                raise TooMany("Too many wrong tries. Wait five minutes and try again.")

    def fail(self, key: str) -> None:
        with self._lock:
            self.fails.setdefault(key, []).append(time.time())
            self.fails[key] = self.fails[key][-self.limit :]

    def reset(self, key: str) -> None:
        with self._lock:
            self.fails.pop(key, None)


class Auth:
    def __init__(self, db: DB, registration: str = "closed"):
        self.db = db
        self.registration = registration
        self.throttle = Throttle()
        self._touch: dict[int, float] = {}

    @staticmethod
    def user_out(u: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": u["id"],
            "email": u["email"],
            "name": u["name"] or u["email"].split("@")[0],
            "role": u["role"],
            "created_at": iso(u["created_at"]),
        }

    @staticmethod
    def key_out(t: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": t["id"],
            "name": t["name"],
            "scope": t["scope"],
            "created_at": iso(t["created_at"]),
            "last_used_at": iso(t["last_used_at"]),
            "prefix": t["prefix"],
        }

    def has_owner(self) -> bool:
        return bool(self.db.val("SELECT COUNT(*) FROM users", default=0))

    def registration_open(self) -> bool:
        return not self.has_owner() or self.registration == "open"

    def get_user(self, user_id: int) -> dict[str, Any]:
        u = self.db.one("SELECT * FROM users WHERE id=?", (user_id,))
        if not u:
            raise NotFound("No such account.")
        return u

    def find_user(self, email: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM users WHERE email=?", ((email or "").strip().lower(),))

    def register(self, email: str, password: str, name: str = "") -> dict[str, Any]:
        email = normalize_email(email)
        check_password_rules(password)
        if not self.registration_open():
            raise Forbidden("Sign-up is closed on this server.")
        hashed = hash_password(password)
        with self.db.tx():
            first = not self.has_owner()
            if not first and self.registration != "open":
                raise Forbidden("Sign-up is closed on this server.")
            if self.find_user(email):
                raise Conflict("An account with this email already exists.")
            uid = self.db.insert(
                "users",
                {
                    "email": email,
                    "name": (name or "").strip()[:80],
                    "password": hashed,
                    "role": "owner" if first else "member",
                    "created_at": time.time(),
                },
            ).lastrowid
        return self.get_user(uid)

    def login(self, email: str, password: str, ip: str) -> dict[str, Any]:
        email = (email or "").strip().lower()
        key = f"{ip}|{email}"
        self.throttle.check(key)
        u = self.find_user(email)
        ok = verify_password(u["password"] if u else _DECOY, password or "")
        if not u or not ok:
            self.throttle.fail(key)
            raise Unauthorized("Wrong email or password.")
        self.throttle.reset(key)
        return u

    def set_password(self, user_id: int, new_password: str, keep_token: int | None = None) -> None:
        check_password_rules(new_password)
        hashed = hash_password(new_password)
        with self.db.tx():
            self.db.x("UPDATE users SET epoch=epoch+1, password=? WHERE id=?", (hashed, user_id))
            self.db.x("DELETE FROM tokens WHERE user_id=? AND kind='session' AND id IS NOT ?", (user_id, keep_token))

    def change_password(self, user_id: int, current: str, new_password: str, keep_token: int | None) -> None:
        key = f"pw:{user_id}"
        self.throttle.check(key)
        if not verify_password(self.get_user(user_id)["password"], current or ""):
            self.throttle.fail(key)
            raise Forbidden("Your current password isn't right.")
        self.throttle.reset(key)
        self.set_password(user_id, new_password, keep_token)

    def issue(self, user_id: int, kind: str, name: str = "", scope: str = "full") -> tuple[str, dict[str, Any]]:
        if scope not in SCOPES:
            raise Invalid("A key is either full or read.")
        raw = (SESSION_PREFIX if kind == "session" else KEY_PREFIX) + secrets.token_urlsafe(32)
        t = time.time()
        row = {
            "user_id": user_id,
            "kind": kind,
            "name": ((name or "").strip() or ("Browser" if kind == "session" else "API key"))[:80],
            "prefix": raw[:8],
            "hash": _h(raw),
            "scope": scope,
            "created_at": t,
            "last_used_at": t if kind == "session" else None,
            "expires_at": t + SESSION_DAYS * 86400 if kind == "session" else None,
        }
        row["id"] = self.db.insert("tokens", row).lastrowid
        return raw, row

    def check(self, raw: str | None) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """(user, token) for a valid session or key, else None. Sessions slide; `renew` asks for a fresh cookie."""
        if not raw or not raw.startswith((SESSION_PREFIX, KEY_PREFIX)):
            return None
        t = self.db.one("SELECT * FROM tokens WHERE hash=?", (_h(raw),))
        if not t:
            return None
        n = time.time()
        if t["expires_at"] and n > t["expires_at"]:
            self.db.x("DELETE FROM tokens WHERE id=?", (t["id"],))
            return None
        u = self.db.one("SELECT * FROM users WHERE id=?", (t["user_id"],))
        if not u:
            return None
        if n - self._touch.get(t["id"], 0) > 300:
            self._touch[t["id"]] = n
            t["renew"] = t["kind"] == "session"
            expires = n + SESSION_DAYS * 86400 if t["kind"] == "session" else None
            self.db.x(
                "UPDATE tokens SET last_used_at=?, expires_at=COALESCE(?, expires_at) WHERE id=?",
                (n, expires, t["id"]),
            )
        return u, t

    def revoke(self, user_id: int, token_id: int, kind: str) -> bool:
        q = "DELETE FROM tokens WHERE id=? AND user_id=? AND kind=?"
        return self.db.x(q, (token_id, user_id, kind)).rowcount > 0

    def revoke_all(self, user_id: int) -> None:
        """Every session ends and every signed link stops working. Keys stay: they are removed one by one."""
        with self.db.tx():
            self.db.x("UPDATE users SET epoch=epoch+1 WHERE id=?", (user_id,))
            self.db.x("DELETE FROM tokens WHERE user_id=? AND kind='session'", (user_id,))

    def rename(self, user_id: int, name: str) -> None:
        self.db.x("UPDATE users SET name=? WHERE id=?", ((name or "").strip()[:80], user_id))

    def keys(self, user_id: int) -> list[dict[str, Any]]:
        return self.db.q("SELECT * FROM tokens WHERE user_id=? AND kind='key' ORDER BY created_at", (user_id,))
