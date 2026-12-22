"""What every part shares: settings, database, folders, signed links and the background workers."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import shutil
import threading
import time
from pathlib import Path
from urllib.parse import quote

from .auth import Auth
from .bus import Bus
from .config import Settings
from .db import DB

LINK_HOURS = 12


class Core:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.data.mkdir(parents=True, exist_ok=True)
        settings.store.mkdir(parents=True, exist_ok=True)
        self.tmp = settings.store / ".incoming"
        shutil.rmtree(self.tmp, ignore_errors=True)  # leftovers of an earlier run
        self.tmp.mkdir()
        self.secret = _secret_file(settings.data / "secret.key").encode()
        self.models_token = _secret_file(settings.data / "models.token")
        self.db = DB(settings.data / "memeserver.sqlite")
        self.auth = Auth(self.db, settings.registration)
        self.bus = Bus()
        # Held while files move and rows change together, so nobody reads a folder that is being renamed.
        self.files = threading.RLock()

    # ------------------------------------------------------------ signed links

    def _signature(self, uid: int, epoch: int, exp: int, path: str) -> str:
        text = f"{uid}.{epoch}.{exp}.{path}".encode()
        return hmac.new(self.secret, text, hashlib.sha256).hexdigest()[:32]

    def sign(self, uid: int, epoch: int, path: str) -> str:
        """A link to one file that works for the next 12 hours. It stays the same within the hour, so browsers can cache."""
        exp = (int(time.time()) // 3600 + LINK_HOURS + 1) * 3600
        return f"/m/{uid}.{exp}.{self._signature(uid, epoch, exp, path)}/{quote(path)}"

    def check(self, token: str, path: str) -> int | None:
        """The user whose link this is, or None."""
        try:
            uid, exp, sig = token.split(".")
            user, until = int(uid), int(exp)
        except ValueError:
            return None
        if until <= time.time():
            return None
        epoch = self.db.val("SELECT epoch FROM users WHERE id=?", (user,), default=-1)
        return user if hmac.compare_digest(sig, self._signature(user, epoch, until, path)) else None


def _secret_file(path: Path) -> str:
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(48))
    return path.read_text().strip()
