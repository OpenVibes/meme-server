"""Shared pieces: a server with stand-in models in a scratch folder, small drawn pictures, and a way to wait for jobs."""

from __future__ import annotations

import io
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from meme_server.app import create_app
from meme_server.config import Settings
from meme_server.models import FakeModels
from meme_server.ollama import FakeOllama

API = "/api/v1"
EMAIL, PASSWORD = "you@example.com", "correct-horse-9"


def drawing(size: tuple[int, int] = (320, 260), seed: int = 0, mode: str = "RGB") -> Image.Image:
    """A round face on a plain wall, with one red cheek."""
    w, h = size
    im = Image.new(mode, size, (240, 200, 90) if mode == "RGB" else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((w * 0.25, h * 0.2, w * 0.75, h * 0.85), fill=(200, 60 + seed, 50), outline=(20, 10, 10), width=5)
    for x in (0.4, 0.58):
        d.ellipse((w * x, h * 0.42, w * (x + 0.05), h * 0.5), fill=(20, 10, 10))
    d.ellipse((w * 0.3, h * 0.55, w * 0.4, h * 0.65), fill=(250, 150, 160))
    return im


def png(size: tuple[int, int] = (320, 260), seed: int = 0, mode: str = "RGB") -> bytes:
    out = io.BytesIO()
    drawing(size, seed, mode).save(out, "PNG")
    return out.getvalue()


def gif(frames: int = 6, size: tuple[int, int] = (120, 90)) -> bytes:
    out = io.BytesIO()
    ims = [drawing(size, i * 20) for i in range(frames)]
    ims[0].save(out, "GIF", save_all=True, append_images=ims[1:], duration=100, loop=0)
    return out.getvalue()


class Api:
    """A signed-in client that knows the API's prefix."""

    def __init__(self, http: TestClient, token: str = "", client: str = "api"):
        self.http = http
        self.headers = {"X-Meme-Client": client, **({"Authorization": f"Bearer {token}"} if token else {})}
        self.token = token

    def __call__(self, method: str, path: str, want: int = 200, **k: Any) -> Any:
        r = self.raw(method, path, **k)
        assert r.status_code == want, f"{method} {path}: {r.status_code} {r.text[:300]}"
        return r.json() if "json" in r.headers.get("content-type", "") else r

    def raw(self, method: str, path: str, **k: Any) -> Any:
        headers = {**self.headers, **k.pop("headers", {})}
        self.http.cookies.clear()
        return self.http.request(method, path if path.startswith(("/m/", "/p/", "/mcp")) else API + path, headers=headers, **k)

    def add(self, data: bytes | None = None, name: str = "IMG_2044.png", want: int = 201, **fields: Any) -> Any:
        return self("POST", "/memes", want, files={"file": (name, data or png())}, data=fields)

    def wait(self, job: dict[str, Any], seconds: float = 90) -> dict[str, Any]:
        until = time.monotonic() + seconds
        while job["state"] in ("queued", "running", "waiting") and time.monotonic() < until:
            job = self("GET", f"/jobs/{job['id']}?wait=5")
        return job

    def settle(self, meme_id: str) -> dict[str, Any]:
        """The meme, once the jobs that started with it are finished."""
        for job in self("GET", f"/jobs?meme={meme_id}"):
            assert self.wait(job)["state"] == "done", job
        return self("GET", f"/memes/{meme_id}")

    def make(self, meme_id: str, path: str, body: dict[str, Any], want: str = "done") -> dict[str, Any]:
        job = self.wait(self("POST", f"/memes/{meme_id}/{path}", 202, json=body))
        assert job["state"] == want, job
        return job

    def mcp(self, tool: str, **arguments: Any) -> tuple[bool, str]:
        """(whether it was refused, the text)"""
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
        d = self.rpc(body)["result"]
        return d["isError"], d["content"][0]["text"]

    def rpc(self, body: dict[str, Any]) -> dict[str, Any]:
        r = self.raw("POST", "/mcp", json=body, headers={"Accept": "application/json, text/event-stream"})
        assert r.status_code == 200, r.text
        return json.loads(next(x for x in r.text.splitlines() if x.startswith("data:"))[5:])


def hold(api: Api, *lanes: str) -> threading.Event:
    """Stop these lanes from finishing anything until the event is set."""
    go, jobs = threading.Event(), api.http.app.state.jobs
    for kind, lane in {"read": "ollama", "captions": "ollama", "cutout": "models", "words": "models"}.items():
        if lane in lanes:
            work = jobs.handlers[kind]
            jobs.handlers[kind] = lambda task, work=work: (go.wait(20), work(task))
    return go


def settings(folder: Path, **more: Any) -> Settings:
    fakes = {"fake_models": FakeModels(), "fake_ollama": FakeOllama()}
    return Settings(data=folder / "data", store=folder / "store", **{**fakes, **more})


def sign_up(http: TestClient, email: str = EMAIL) -> Api:
    r = http.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return Api(http, r.json()["token"])


@pytest.fixture
def serve(tmp_path):
    """Start a server with these settings; all of them stop when the test ends."""
    running = []

    def start(folder: Path = tmp_path, **more: Any) -> TestClient:
        http = TestClient(create_app(settings(folder, **more)))
        http.__enter__()
        running.append(http)
        return http

    start.stop = lambda http: (running.remove(http), http.__exit__(None, None, None))
    yield start
    for http in running:
        http.__exit__(None, None, None)


@pytest.fixture
def api(serve) -> Api:
    return sign_up(serve())


@pytest.fixture
def pair(serve) -> tuple[Api, Api]:
    """Two people on one server."""
    http = serve(registration="open")
    return sign_up(http), sign_up(http, "maya@example.com")
