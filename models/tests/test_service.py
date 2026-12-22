"""No model is loaded here: a small stand-in shelf shows that the service queues, refuses and answers as the contract says."""
import io
import json
import time

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient
from PIL import Image

from meme_models import config, main, video
from meme_models.shelf import Busy, Model, Shelf
from meme_models.tiny import TinyDecoder


@pytest.fixture
def client(tmp_path, monkeypatch):
    token = tmp_path / "models.token"
    token.write_text("t0ken\n")
    monkeypatch.setattr(config, "TOKEN_FILE", token)
    monkeypatch.setattr(main.weights, "fetch_missing", lambda: None)
    ready = lambda: True  # noqa: E731
    monkeypatch.setattr(main, "shelf", Shelf([Model(i, i.title(), "MIT", 0, lambda i=i: i, ready) for i in ("cutout", "depth", "upscale", "erase", "words", "clip")]))
    monkeypatch.setattr(main, "_have_room", lambda _: None)
    with TestClient(main.app, headers={"X-Models-Token": "t0ken"}) as c:
        yield c


def png(size=(40, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "#F2A59D").save(out, "PNG")
    return out.getvalue()


def test_token_is_needed_except_for_health(client):
    assert client.get("/health", headers={"X-Models-Token": ""}).json()["ok"] is True
    assert client.post("/depth", content=png(), headers={"X-Models-Token": "no"}).status_code == 401


def test_health_lists_the_models(client):
    rows = client.get("/health").json()["models"]
    assert {"id", "name", "license", "ready", "loaded", "note"} <= rows[0].keys()


def test_a_picture_comes_back(client, monkeypatch):
    monkeypatch.setattr(main.pictures, "depth", lambda m, im: Image.new("L", im.size, 9))
    r = client.post("/depth", content=png())
    assert r.headers["content-type"] == "image/png" and Image.open(io.BytesIO(r.content)).size == (40, 30)


def test_not_a_picture_and_bad_options(client):
    assert client.post("/cutout", content=b"hello").status_code == 415
    assert client.post("/upscale?scale=3", content=png()).status_code == 422
    assert client.post("/erase?boxes=nope", content=png()).status_code == 422


def test_boxes_are_clamped(client, monkeypatch):
    seen = []
    monkeypatch.setattr(main.pictures, "erase", lambda m, im, boxes: seen.extend(boxes) or im)
    client.post("/erase", params={"boxes": json.dumps([{"x": -1, "y": 0.5, "w": 9, "h": 0.1}])}, content=png())
    assert seen == [{"x": 0.0, "y": 0.5, "w": 1.0, "h": 0.1}]


def test_busy_answers_503_with_a_reason(client, monkeypatch):
    def full(*_):
        raise Busy("The GPU is busy.")
    monkeypatch.setattr(main.pictures, "cutout", full)
    r = client.post("/cutout", content=png())
    assert r.status_code == 503 and r.json()["retry_after"] > 0


def test_out_of_memory_means_wait_and_frees_the_model(client, monkeypatch):
    def full(*_):
        raise torch.OutOfMemoryError("CUDA out of memory")
    for name in ("cutout", "paint_away"):
        monkeypatch.setattr(main.pictures, name, full)
    monkeypatch.setattr(main.video, "clip", full)
    for path in ("/cutout", "/plate"):
        r = client.post(path, content=png())
        assert r.status_code == 503 and "memory" in r.json()["detail"]
    last = json.loads(client.post("/clip?prompt=x", content=png()).text.splitlines()[-1])
    assert "memory" in last["error"] and last["retry_after"] > 0
    assert not any(m.loaded for m in main.shelf.models.values())


def test_it_rests_when_asked(client):
    main.shelf.get("cutout")
    assert client.post("/rest").json()["ok"] and main.shelf.models["cutout"].loaded is None
    assert client.post("/rest", headers={"X-Models-Token": "no"}).status_code == 401


def test_clip_streams_progress_then_a_file(client, monkeypatch):
    def fake(m, im, prompt, frames, motion, seed, loop, say, path):
        say(0.5, "Moving things, step 1 of 3")
        path.write_bytes(b"mp4")
    monkeypatch.setattr(main.video, "clip", fake)
    lines = [json.loads(x) for x in client.post("/clip?prompt=wave&frames=17", content=png()).text.splitlines()]
    assert lines[-1]["done"] and any(x.get("progress") == 0.5 for x in lines)
    assert client.get("/files/" + lines[-1]["file"]).content == b"mp4"
    assert client.get("/files/..%2Fsecret").status_code == 404


def test_a_crash_is_reported_and_frees_the_model(client, monkeypatch):
    def boom(*_):
        raise RuntimeError("no luck")
    monkeypatch.setattr(main.video, "clip", boom)
    lines = client.post("/clip?prompt=x", content=png()).text.splitlines()
    assert "no luck" in json.loads(lines[-1])["error"] and main.shelf.models["clip"].loaded is None


def test_idle_models_are_put_away():
    s = Shelf([Model("a", "A", "MIT", 0, lambda: "a", lambda: True), Model("b", "B", "MIT", 0, lambda: "b", lambda: True)])
    s.get("a")
    s.get("b")
    assert s.models["a"].loaded is None and s.models["b"].loaded == "b"
    s.models["b"].used_at = time.monotonic() - 999
    s.put_away(keep=None, idle=90)
    assert s.models["b"].loaded is None


def test_video_sizes_keep_the_shape_and_fit_the_grid():
    for w, h in ((266, 288), (1920, 1080), (400, 1600)):
        a, b = video._grid(w, h, 640 * 640)
        assert a % 32 == b % 32 == 0 and abs(a / b - w / h) / (w / h) < 0.2


def test_the_small_decoder_makes_every_frame_and_forgets_the_last_clip():
    net = TinyDecoder().eval()
    x = torch.randn(1, 48, 4, 4, 6)
    once = torch.cat(list(net.frames(x, at_once=4)))
    assert once.shape == (13, 64, 96, 3) and once.dtype == torch.uint8
    assert torch.equal(once, torch.cat(list(net.frames(x, at_once=1)))) or (once.int() - torch.cat(list(net.frames(x, at_once=1))).int()).abs().max() <= 1


def test_colours_go_back_to_the_picture():
    picture = np.full((160, 160, 3), (242, 165, 157), np.uint8)
    picture[20:60, 20:60] = (58, 35, 23)
    picture[100:140, 40:120] = (255, 223, 130)
    louder = (((picture / 255 - 0.5) * 1.15 + 0.46).clip(0, 1) * 255).astype(np.uint8)
    moved = np.roll(louder, 3, axis=1)
    out = video.like_the_first(np.stack([picture] + [louder] * 7 + [moved] * 5))
    off = lambda a, b: np.abs(a.astype(int) - b.astype(int)).mean()  # noqa: E731
    assert off(out[1], picture) < 4 < off(louder, picture)
    assert (out[0] == picture).all()


def test_colours_survive_things_moving_early():
    """Ink that moved away in the first frames must not drag black towards the colour that is there now."""
    def drawing(shift: int) -> np.ndarray:
        im = np.full((200, 200, 3), (232, 150, 146), np.uint8)
        im[:, 150:] = (6, 6, 8)
        im[30 + shift : 60 + shift, 20:130] = (58, 35, 23)
        im[90 + shift : 120 + shift, 20:130] = (255, 223, 130)
        im[150:170, 40 + shift : 70 + shift] = (250, 250, 250)
        return im
    frames = np.stack([drawing(0)] + [((drawing(min(26, 9 * n)) / 255 * 0.86) * 255).astype(np.uint8) for n in range(1, 16)])
    out = video.like_the_first(frames)[-1].astype(int)
    for at, want in (((190, 10), (232, 150, 146)), ((100, 180), (6, 6, 8)), ((70, 60), (58, 35, 23)), ((130, 60), (255, 223, 130))):
        assert np.abs(out[at] - want).max() < 22, (at, out[at])
