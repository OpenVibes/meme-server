import io
import threading
import time

import pytest
from conftest import gif, hold, sign_up
from PIL import Image

from meme_server.jobs import Busy
from meme_server.models import FakeModels


class Slow(FakeModels):
    """Models that are away until told otherwise."""

    def __init__(self):
        super().__init__()
        self.away, self.calls = True, []

    def cutout(self, picture):
        self.calls.append("cutout")
        if self.away:
            raise Busy("The GPU is busy with something else.", 0.05)
        return super().cutout(picture)


def test_captions_words_and_the_rest(api):
    m = api.settle(api.add()["id"])
    path = f"/memes/{m['id']}/"
    got = api.make(m["id"], "captions", {"count": 3, "language": "hinglish", "hint": "monday"})["result"]["captions"]
    assert len(got) == 3 and set(got[0]) == {"top", "bottom"}
    boxes = api.make(m["id"], "words", {})["result"]["boxes"]
    assert set(boxes[0]) == {"x", "y", "w", "h", "text"}
    for kind, body, want, size in (
        ("erase", {"boxes": boxes}, "erased", (320, 260)),
        ("upscale", {"scale": 2, "style": "photo"}, "upscaled", (640, 520)),
        ("background", {"prompt": "a quiet kitchen", "platform": "ig-story"}, "background", (1088, 1920)),
        ("background", {"prompt": "a quiet kitchen"}, "background", (1328, 1088)),
        ("clip", {"prompt": "it blinks", "seconds": 1, "loop": False}, "clip", (320, 260)),
    ):
        made = api.make(m["id"], kind, body)["result"]["asset_ids"]
        a = api("GET", path + "assets")[1]
        assert [a["id"]] == made and a["kind"] == want and (a["width"], a["height"]) == size and a["made_with"], kind
        assert api.raw("GET", a["url"]).status_code == api.raw("GET", a["card_url"]).status_code == 200
    assert a["seconds"] == pytest.approx(1, abs=0.1)
    for seconds, loop in ((2, True), (3, True), (2, False)):
        id = api.make(m["id"], "clip", {"prompt": "it blinks", "seconds": seconds, "loop": loop})["result"]["asset_ids"][0]
        a = next(x for x in api("GET", path + "assets") if x["id"] == id)
        assert a["seconds"] == pytest.approx(seconds, abs=0.1), (seconds, loop)
    # The result of one is what the next one works on.
    again = api.make(m["id"], "upscale", {"asset": api("GET", path + "assets")[-2]["id"]})
    assert api("GET", path + "assets")[1]["id"] == again["result"]["asset_ids"][0]
    actions = {a["action"] for a in api("GET", "/activity?limit=200")}
    assert actions >= {"meme.add", "meme.read"}


@pytest.mark.parametrize(
    "path, body",
    [
        ("captions", {"language": "klingon"}), ("captions", {"count": 90}), ("erase", {}), ("erase", {"boxes": ["x"]}), ("erase", {"boxes": [{"x": 0.1}]}),
        ("upscale", {"scale": 3}), ("upscale", {"style": "oil"}), ("clip", {}), ("clip", {"prompt": "x" * 401}), ("clip", {"prompt": "x", "seconds": 99}),
        ("clip", {"prompt": "x", "motion": True}), ("background", {"prompt": "  "}),
    ],
)  # fmt: skip
def test_requests_are_checked(api, path, body):
    m = api.add()
    api("POST", f"/memes/{m['id']}/{path}", 400, json=body)


def test_a_clip_with_captions_in_one_go(api):
    m = api.settle(api.add()["id"])
    job = api.make(m["id"], "clip", {"prompt": "slurps the noodles", "seconds": 1, "then": {"top": "Five more minutes", "bottom": "said at nine"}})
    assert len(job["result"]["asset_ids"]) == len(job["result"]["version_ids"]) == 1
    v = api("GET", f"/memes/{m['id']}/versions")[0]
    assert (v["kind"], v["format"], v["name"]) == ("video", "mp4", "Slurps the noodles")
    assert [x.get("text") for x in v["recipe"]["layers"]] == [None, "Five more minutes", "said at nine"]


def test_waiting_for_the_models(serve):
    models = Slow()
    api = sign_up(serve(fake_models=models))
    m = api.add()
    job = next(j for j in api("GET", "/jobs") if j["kind"] == "cutout")
    until = time.monotonic() + 5
    while job["state"] != "waiting" and time.monotonic() < until:
        job = api("GET", f"/jobs/{job['id']}")
    assert job["note"] == "The GPU is busy with something else." and job["error"] is None
    for other in api("GET", "/jobs"):  # reading the meme needs no models, and may take a moment on a busy computer
        if other["id"] != job["id"]:
            assert api.wait(other)["state"] == "done"
    assert [j["id"] for j in api("GET", "/jobs?state=open")] == [job["id"]] == [j["id"] for j in api("GET", "/home")["running"]]
    # Meanwhile everything that needs no models works, and what does says so.
    assert "isn't ready" in api("POST", f"/memes/{m['id']}/preview", 422, json={"recipe": {"layers": [{"type": "picture", "asset": "cutout"}]}})["detail"]
    api.make(m["id"], "versions", {})
    models.away = False
    api.http.app.state.jobs.wake["models"].set()
    assert api.wait(job)["state"] == "done" and len(models.calls) >= 3  # twice to wait, once for real (and once more for the plate)
    assert api("GET", f"/memes/{m['id']}")["cutout"]


def test_giving_up_after_a_day(serve):
    api = sign_up(serve(fake_models=Slow()))
    api.add()
    job = next(j for j in api("GET", "/jobs") if j["kind"] == "cutout")
    api.http.app.state.core.db.x("UPDATE jobs SET created_at=created_at-90000, next_try=0 WHERE id=?", (job["id"],))
    job = api.wait(api("GET", f"/jobs/{job['id']}"))
    assert job["state"] == "failed" and "day" in job["error"]


def test_a_recipe_with_a_cutout_makes_it_first(serve):
    models = Slow()
    api = sign_up(serve(fake_models=models))
    m = api.add()
    waiting = next(j for j in api("GET", "/jobs") if j["kind"] == "cutout")
    api("POST", f"/jobs/{waiting['id']}/cancel")
    models.away = False
    recipe = {"layers": [{"type": "picture", "asset": "cutout"}], "background": {"kind": "picture", "asset": "plate"}}
    job = api.make(m["id"], "versions", {"recipe": recipe, "platform": "ig-square"})
    assert len(job["result"]["version_ids"]) == 1 and job["result"]["asset_ids"] == []
    m = api("GET", f"/memes/{m['id']}")
    assert m["cutout"] and m["plate"]


def test_depth_only_when_the_model_is_there(serve, tmp_path):
    class NoDepth(FakeModels):
        def has(self, id):
            return id != "depth"

    for models, kinds in ((FakeModels(), 1), (NoDepth(), 0)):
        api = sign_up(serve(tmp_path / str(kinds), fake_models=models))
        m = api.settle(api.add()["id"])
        api.make(m["id"], "versions", {"recipe": {"motion": {"id": "depth", "seconds": 0.5, "fps": 6}}})
        assert [a["kind"] for a in api("GET", f"/memes/{m['id']}/assets")].count("depth") == kinds


def test_cancel(api):
    m = api.settle(api.add()["id"])
    started, jobs = threading.Event(), api.http.app.state.jobs

    def forever(task):
        started.set()
        while True:
            task.check()
            time.sleep(0.01)

    jobs.handlers["words"] = forever
    first, second = (api("POST", f"/memes/{m['id']}/words", 202) for _ in range(2))
    assert started.wait(5)
    assert api("POST", f"/jobs/{second['id']}/cancel")["state"] == "cancelled"  # it was only in line
    api("POST", f"/jobs/{first['id']}/cancel")
    assert api.wait(first)["state"] == "cancelled"
    api("POST", f"/jobs/{first['id']}/cancel", 409)


def test_a_failure_says_what_happened(api):
    m = api.settle(api.add()["id"])

    def broken(task):
        raise ZeroDivisionError("secret/path/in/the/message")

    api.http.app.state.jobs.handlers["words"] = broken
    job = api.make(m["id"], "words", {}, want="failed")
    assert "log" in job["error"] and "secret" not in job["error"]
    Image.new("RGB", (60, 60), "white").save(out := io.BytesIO(), "PNG")
    api.http.app.state.models.cutout = lambda picture: _clear()
    empty = api.add(out.getvalue())
    job = api.wait(next(j for j in api("GET", f"/jobs?meme={empty['id']}") if j["kind"] == "cutout"))
    assert job["state"] == "failed" and "Nothing stands out" in job["error"]


def _clear() -> bytes:
    Image.new("RGBA", (60, 60)).save(out := io.BytesIO(), "PNG")
    return out.getvalue()


def test_serve_goes_on_after_a_restart(serve, tmp_path):
    http = serve()
    api = sign_up(http)
    m = api.settle(api.add(title="Loaf")["id"])
    work, seen = http.app.state.jobs.handlers["serve"].__self__, []
    draw = work.draw

    def stopping(task, recipe, platform, *a):
        seen.append(platform)
        if len(seen) == 2:  # the server goes down in the middle of the second one
            http.app.state.jobs.stop.set()
            task.check()
        return draw(task, recipe, platform, *a)

    work.draw = stopping
    job = api("POST", f"/memes/{m['id']}/serve", 202, json={"platforms": ["wa-chat", "yt-thumb", "tg-sticker", "wa-chat"]})
    until = time.monotonic() + 10
    while len(seen) < 2 and time.monotonic() < until:
        time.sleep(0.01)
    serve.stop(http)

    api = type(api)(serve(), api.token)
    done = api.wait(api("GET", f"/jobs/{job['id']}"))
    assert done["state"] == "done" and len(done["result"]["version_ids"]) == 3
    versions = api("GET", f"/memes/{m['id']}/versions")
    assert sorted(v["file_name"] for v in versions) == ["loaf-tg-sticker.webp", "loaf-wa-chat.jpg", "loaf-yt-thumb.jpg"]
    assert not list((tmp_path / "store" / ".incoming").iterdir())


def test_serving_a_moving_meme(api):
    m = api.settle(api.add(gif(), title="Dance")["id"])
    job = api.make(m["id"], "serve", {"platforms": ["wa-sticker", "ig-story", "yt-thumb"]})
    got = {v["platform"]: v for v in api("GET", f"/memes/{m['id']}/versions")}
    assert len(job["result"]["version_ids"]) == 3
    assert [(got[p]["kind"], got[p]["format"]) for p in ("wa-sticker", "ig-story", "yt-thumb")] == [("sticker", "webp"), ("video", "mp4"), ("image", "jpg")]
    assert got["wa-sticker"]["bytes"] <= 500_000 and not any(v["over_limit"] for v in got.values())
    # A version served again keeps its recipe.
    api.make(m["id"], "versions", {"recipe": {"layers": [{"type": "picture"}, {"type": "text", "text": "again"}]}, "name": "Again"})
    v = api("GET", f"/memes/{m['id']}/versions")[0]
    api.make(m["id"], "serve", {"platforms": ["tg-video-sticker"], "version_id": v["id"]})
    assert api("GET", f"/memes/{m['id']}/versions")[0]["recipe"]["layers"][1]["text"] == "again"
    assert api("GET", f"/memes/{m['id']}/recipe")["layers"][1]["text"] == "again"


def test_waiting_for_a_change(api):
    m = api.settle(api.add()["id"])
    go = hold(api, "models")
    job = api("POST", f"/memes/{m['id']}/words", 202)
    threading.Timer(0.3, go.set).start()
    start = time.monotonic()
    while job["state"] != "done":
        job = api("GET", f"/jobs/{job['id']}?wait=20")
    assert time.monotonic() - start < 3
    api("GET", "/jobs/job_nope", 404)


def test_a_quick_picture_never_waits_for_a_model(api):
    m = api.settle(api.add()["id"])
    go = hold(api, "models", "ollama")
    held = [api("POST", f"/memes/{m['id']}/{p}", 202, json={}) for p in ("words", "captions")]
    api.make(m["id"], "versions", {})
    assert all(api("GET", f"/jobs/{j['id']}")["state"] in ("queued", "running") for j in held)
    go.set()
