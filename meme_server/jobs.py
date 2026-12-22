"""The job queue. Four lanes, one worker each, so a quick picture never waits behind a video or a model."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from .core import Core
from .db import Actor, Conflict, MemeError, NotFound, iso, jdump, jload, new_id, now
from .library import Library, empty_trash

LOG = logging.getLogger(__name__)
LANES = ("quick", "heavy", "models", "ollama")
OPEN = ("queued", "running", "waiting")
GIVE_UP_AFTER = 24 * 3600
EMPTY = {"version_ids": [], "asset_ids": [], "captions": [], "boxes": []}


class Busy(Exception):
    """The models service, the GPU or Ollama is away. The job waits and is tried again."""

    def __init__(self, note: str, retry_after: float | None = None):
        super().__init__(note)
        self.note, self.retry_after = note, retry_after


class Cancelled(Exception):
    pass


class Task:
    """What a handler gets: the job's input, the library it works in, and a way to report."""

    def __init__(self, jobs: Jobs, row: dict[str, Any]):
        self.jobs, self.id, self.kind = jobs, row["id"], row["kind"]
        self.input: dict[str, Any] = jload(row["input"], {})
        self.result: dict[str, Any] = {**EMPTY, **jload(row["result"], {})}
        self.meme_id: str = row["meme_id"]
        user = jobs.core.auth.get_user(row["uid"])
        self.lib = Library(jobs.core, user, Actor(row["who"], row["via"]))
        self._last = (0.0, "", 0.0)

    def check(self) -> None:
        if self.id in self.jobs.stopping or self.jobs.stop.is_set():
            raise Cancelled

    def progress(self, part: float, note: str) -> None:
        self.check()
        part = round(min(max(part, 0.0), 1.0), 3)
        before, said, at = self._last
        t = time.monotonic()
        # Clients redraw on every event, so small steps are kept to a few a second.
        if t - at < 0.3 and part < 1 and (note == said or part - before < 0.2):
            return
        self._last = (part, note, t)
        self.jobs.change(self.id, progress=part, note=note)

    def keep(self) -> None:
        """Save partial results, so a restart goes on from here."""
        self.jobs.db.update("jobs", self.id, {"result": jdump(self.result)})


Handler = Callable[[Task], None]


class Jobs:
    def __init__(self, core: Core, handlers: dict[str, Handler]):
        self.core, self.db, self.handlers = core, core.db, handlers
        self.stop = threading.Event()
        self.stopping: set[str] = set()
        self.wake = {lane: threading.Event() for lane in LANES}
        self.threads: list[threading.Thread] = []

    def start(self) -> None:
        self.db.x("UPDATE jobs SET state='queued', note='Starting again' WHERE state='running'")
        for lane in LANES:
            self.threads.append(threading.Thread(target=self._run, args=(lane,), name=f"lane-{lane}", daemon=True))
        self.threads.append(threading.Thread(target=self._keep_house, name="housekeeping", daemon=True))
        for t in self.threads:
            t.start()

    def shutdown(self) -> None:
        self.stop.set()
        for e in self.wake.values():
            e.set()
        for t in self.threads:
            t.join(timeout=15)

    # ------------------------------------------------------------ for the API

    def submit(self, lib: Library, kind: str, lane: str, meme_id: str, input: dict[str, Any], note: str = "In line") -> dict[str, Any]:
        row = {
            "id": new_id("job"),
            "uid": lib.uid,
            "meme_id": meme_id,
            "kind": kind,
            "lane": lane,
            "state": "queued",
            "note": note,
            "input": jdump(input),
            "result": jdump(EMPTY),
            "who": lib.actor.who,
            "via": lib.actor.via,
            "created_at": now(),
        }
        self._reading(row, "waiting")
        self.db.insert("jobs", row)
        self._tell(row["id"])
        self.wake[lane].set()
        return self.get(lib.uid, row["id"])

    @staticmethod
    def out(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": r["id"],
            "kind": r["kind"],
            "meme_id": r["meme_id"],
            "state": r["state"],
            "progress": r["progress"],
            "note": r["note"],
            "error": r["error"],
            "result": {**EMPTY, **jload(r["result"], {})},
            "created_at": iso(r["created_at"]),
            "finished_at": iso(r["finished_at"]),
        }

    def get(self, uid: int, id: str) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM jobs WHERE uid=? AND id=?", (uid, id))
        if not row:
            raise NotFound("No such job.")
        return self.out(row)

    def list(self, uid: int, state: str = "", meme_id: str = "", limit: int = 100) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM jobs WHERE uid=?", [uid]
        if state in ("open", "active"):
            sql += " AND state IN ('queued','running','waiting')"
        elif state:
            states = state.split(",")
            sql += f" AND state IN ({','.join('?' * len(states))})"
            args += states
        if meme_id:
            sql += " AND meme_id=?"
            args.append(meme_id)
        return [self.out(r) for r in self.db.q(sql + " ORDER BY created_at DESC, rowid DESC LIMIT ?", [*args, limit])]

    def cancel(self, uid: int, id: str) -> dict[str, Any]:
        job = self.get(uid, id)
        if job["state"] not in OPEN:
            raise Conflict("That job is finished already.")
        self.stopping.add(id)
        q = "UPDATE jobs SET state='cancelled', note='Cancelled', finished_at=? WHERE id=? AND state IN ('queued','waiting')"
        if self.db.x(q, (now(), id)).rowcount:
            self.stopping.discard(id)
            self._read_ended(id, "off")
        self._tell(id)
        return self.get(uid, id)

    # ------------------------------------------------------------ inside

    def change(self, id: str, **fields: Any) -> None:
        self.db.update("jobs", id, fields)
        self._tell(id)

    def _tell(self, id: str) -> None:
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (id,))
        if row:
            self.core.bus.publish({"uid": row["uid"], "event": "job", "data": self.out(row)})

    def _next(self, lane: str) -> dict[str, Any] | None:
        with self.db.tx():
            row = self.db.one(
                "SELECT * FROM jobs WHERE lane=? AND (state='queued' OR (state='waiting' AND next_try<=?)) "
                "ORDER BY state='waiting', created_at, rowid LIMIT 1",
                (lane, now()),
            )
            if row:
                self.db.update("jobs", row["id"], {"state": "running", "note": row["note"] if row["state"] == "waiting" else "Starting"})
        return row

    def _run(self, lane: str) -> None:
        while not self.stop.is_set():
            self.wake[lane].clear()
            row = self._next(lane)
            if row is None:
                self.wake[lane].wait(2.0)
                continue
            self._tell(row["id"])
            self._do(row)

    def _do(self, row: dict[str, Any]) -> None:
        id = row["id"]
        end: dict[str, Any]
        try:
            task = Task(self, row)
            self._reading(row, "running")
            self.handlers[row["kind"]](task)
            end = {"state": "done", "progress": 1.0, "note": "Done", "result": jdump(task.result)}
        except Cancelled:
            if self.stop.is_set() and id not in self.stopping:
                self.db.update("jobs", id, {"state": "queued"})  # the server is going down; go on after it's back
                return
            end = {"state": "cancelled", "note": "Cancelled"}
        except Busy as e:
            if now() - row["created_at"] < GIVE_UP_AFTER:
                tries = row["tries"] + 1
                pause = e.retry_after or min(300, 8 * 2 ** min(tries, 6))
                self.db.update("jobs", id, {"state": "waiting", "note": e.note, "tries": tries, "next_try": now() + pause, "progress": 0})
                self._reading(row, "waiting")
                if id in self.stopping:
                    self.cancel(row["uid"], id)
                self._tell(id)
                return
            end = {"state": "failed", "note": "Gave up", "error": e.note + " Tried for a day."}
        except MemeError as e:
            end = {"state": "failed", "note": "Failed", "error": e.detail}
        except Exception:
            LOG.exception("Job %s (%s) failed", id, row["kind"])
            end = {"state": "failed", "note": "Failed", "error": "Something went wrong here. The server's log has the details."}
        self.stopping.discard(id)
        self.db.update("jobs", id, {**end, "finished_at": now()})
        self._read_ended(id, "done" if end["state"] == "done" else "off" if end["state"] == "cancelled" else "failed")
        self._tell(id)

    def _reading(self, row: dict[str, Any], state: str) -> None:
        """The meme shows how far its `read` job is."""
        if row["kind"] == "read" and row["meme_id"]:
            self.db.update("memes", row["meme_id"], {"reading": state})
            self.core.bus.publish({"uid": row["uid"], "event": "meme", "data": {"id": row["meme_id"], "change": "updated"}})

    def _read_ended(self, id: str, state: str) -> None:
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (id,))
        if row:
            self._reading(row, state)

    def _keep_house(self) -> None:
        pause = 5.0
        while not self.stop.wait(pause):
            pause = 3600.0
            try:
                empty_trash(self.core)
            except Exception:
                LOG.exception("Housekeeping failed")
