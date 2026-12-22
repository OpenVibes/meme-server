"""The two clients against made-up services: what they send, and what they make of the answers."""

import base64
import json

import httpx
import pytest

from meme_server.db import Invalid
from meme_server.jobs import Busy
from meme_server.models import ModelsClient, Turns
from meme_server.ollama import Ollama, tidy_read


def models(answer) -> ModelsClient:
    return ModelsClient("http://127.0.0.1:8745", "the-token", httpx.MockTransport(answer))


def test_models_get_the_picture_and_the_token():
    seen = []

    def answer(r):
        seen.append((r.url.path, dict(r.url.params), r.headers["x-models-token"], r.content))
        return httpx.Response(200, content=b"PNG")

    c = models(answer)
    assert c.cutout(b"pic") == c.plate(b"pic") == c.depth(b"pic") == b"PNG"
    c.upscale(b"pic", 4, "photo")
    c.erase(b"pic", [{"x": 0.1, "y": 0, "w": 1, "h": 0.2}])
    assert [s[0] for s in seen] == ["/cutout", "/plate", "/depth", "/upscale", "/erase"]
    assert all(s[2:] == ("the-token", b"pic") for s in seen)
    assert seen[3][1] == {"scale": "4", "style": "photo"} and json.loads(seen[4][1]["boxes"])[0]["x"] == 0.1


@pytest.mark.parametrize(
    "answer, kind, text",
    [
        (httpx.Response(503, json={"detail": "The GPU is full.", "retry_after": 30}), Busy, "The GPU is full."),
        (httpx.Response(502), Busy, "502"),
        (httpx.Response(400, json={"detail": "That isn't a picture."}), Invalid, "That isn't a picture."),
        (httpx.ConnectError("no"), Busy, "isn't answering"),
        (httpx.ReadTimeout("slow"), Invalid, "too long"),
    ],
)
def test_models_away_or_unhappy(answer, kind, text):
    def reply(r):
        if isinstance(answer, Exception):
            raise answer
        return answer

    with pytest.raises(kind) as e:
        models(reply).cutout(b"x")
    said = e.value.note if kind is Busy else e.value.detail
    assert text in said
    if text == "The GPU is full.":
        assert e.value.retry_after == 30


def test_a_clip_is_followed_and_fetched():
    lines = [{"progress": 0.1, "note": "Loading"}, {"progress": 0.8, "note": "Step 4 of 5"}, {"done": True, "file": "abc.mp4"}]

    def answer(r):
        if r.url.path == "/files/abc.mp4":
            return httpx.Response(200, content=b"FILM")
        assert dict(r.url.params) == {"prompt": "it blinks", "frames": "33", "loop": "true"}
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    told = []
    c = models(answer)
    assert c.clip(b"x", lambda p, n: told.append((round(p, 3), n)), prompt="it blinks", frames=33, loop="true", seed=None) == b"FILM"
    assert told == [(0.095, "Loading"), (0.76, "Step 4 of 5")]
    lines[-1] = {"error": "Out of memory.", "retry_after": 12}
    with pytest.raises(Busy) as e:
        c.clip(b"x", lambda *a: None, prompt="it blinks", frames=33, loop="true")
    assert e.value.retry_after == 12
    for last in ({"error": "That prompt is empty."}, {"done": True, "file": "../secret"}, {"progress": 0.9}):
        lines[-1] = last
        with pytest.raises(Invalid):
            c.clip(b"x", lambda *a: None, prompt="it blinks", frames=33, loop="true")
    # The first use loads the model, so there is time for that.
    seen = []
    models(lambda r: (seen.append(r.extensions["timeout"]["read"]), httpx.Response(200, content=b'{"error":"x"}'))[1])
    slow = models(lambda r: (seen.append(r.extensions["timeout"]["read"]), httpx.Response(400))[1])
    for work in (lambda: slow.clip(b"x", lambda *a: None), lambda: slow.background(lambda *a: None)):
        with pytest.raises(Invalid):
            work()
    assert min(seen) >= 300


def test_models_health():
    off = models(lambda r: httpx.Response(500))
    h = off.health()
    assert not h["gpu"] and len(h["models"]) == 7 and not off.has("depth") and off.name("cutout") == "BiRefNet"
    on = models(lambda r: httpx.Response(200, json={"gpu": True, "free_mb": 100, "models": [{"id": "depth", "name": "D", "ready": True}]}))
    assert on.has("depth") and not on.has("clip") and on.health()["gpu"]


def ollama(answer) -> Ollama:
    return Ollama("http://127.0.0.1:11434", "a-model", httpx.MockTransport(answer))


def say(value) -> httpx.Response:
    return httpx.Response(200, json={"message": {"content": value if isinstance(value, str) else json.dumps(value)}})


def test_reading_a_meme():
    asked = []

    def answer(r):
        asked.append(json.loads(r.content))
        return say({"words": "none", "about": " A round   thing. ", "mood": "Deadpan.", "title": '"quiet dread!" 😂', "tags": ["Meme", "#Soup", "soup", 4, "late night"]})

    got = ollama(answer).read(b"JPEG")
    assert got == {"title": "Quiet dread", "about": "A round thing.", "words": "", "mood": "deadpan", "tags": ["soup", "latenight"]}
    body = asked[0]
    assert body["model"] == "a-model" and not body["stream"] and body["format"]["required"]
    assert base64.b64decode(body["messages"][0]["images"][0]) == b"JPEG"
    assert tidy_read({}) == {"title": "", "about": "", "words": "", "mood": "", "tags": []}


@pytest.mark.parametrize("language", ["en", "hi", "hinglish"])
def test_captions(language):
    asked = []
    same = {"top": '"Monday"', "bottom": "again"}

    def answer(r):
        asked.append(json.loads(r.content)["messages"][0]["content"])
        return say({"captions": [same, same, {"top": "", "bottom": ""}, "x", {"top": "Two"}, {"top": "Three"}]})

    got = ollama(answer).captions(b"x", "A cat sits.", "HELLO", "about work", language, 2)
    assert got == [{"top": "Monday", "bottom": "again"}, {"top": "Two", "bottom": ""}]
    assert "A cat sits." in asked[0] and "HELLO" in asked[0] and "about work" in asked[0]
    with pytest.raises(Invalid):
        ollama(lambda r: say({"captions": []})).captions(None, "", "", "", language, 3)


@pytest.mark.parametrize(
    "answer, kind",
    [
        (httpx.Response(404), Invalid), (httpx.Response(500), Busy), (httpx.Response(400), Invalid), (say("I would rather not"), Invalid),
        (say("[1]"), Invalid), (httpx.ConnectError("no"), Busy), (httpx.ReadTimeout("slow"), Invalid),
    ],
)  # fmt: skip
def test_ollama_away_or_unhappy(answer, kind):
    def reply(r):
        if isinstance(answer, Exception):
            raise answer
        return answer

    with pytest.raises(kind):
        ollama(reply).read(b"x")


def test_ollama_switched_off():
    o = Ollama("", "a-model")
    assert not o.on
    with pytest.raises(Invalid):
        o.read(b"x")


def test_the_language_model_and_the_picture_models_take_turns():
    """One GPU: before one of them works, the other gives its memory back."""
    did, loaded = [], {"llm": False, "pictures": False}

    def pictures(r):
        did.append(r.url.path)
        if r.url.path == "/rest":
            loaded["pictures"] = False
        elif loaded["llm"]:
            return httpx.Response(503, json={"detail": "The GPU is full.", "retry_after": 30})
        else:
            loaded["pictures"] = True
        return httpx.Response(200, content=b"PNG")

    def language(r):
        did.append(r.url.path)
        if r.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "a-model:latest"}] if loaded["llm"] else []})
        if r.url.path == "/api/generate":
            assert json.loads(r.content) == {"model": "a-model", "keep_alive": 0}
            loaded["llm"] = False
            return httpx.Response(200, json={})
        assert not loaded["pictures"], "the picture models are still in the way"
        loaded["llm"] = True
        return httpx.Response(200, json={"message": {"content": json.dumps({"title": "Soup", "about": "", "words": "", "mood": "", "tags": []})}})

    o = Ollama("http://127.0.0.1:11434", "a-model", httpx.MockTransport(language))
    turns = Turns(models(pictures), o)
    assert turns.cutout(b"x") == b"PNG" and did == ["/cutout"]
    assert turns.ask(o.read, b"x")["title"] == "Soup" and did[1:] == ["/rest", "/api/chat"]
    assert turns.cutout(b"x") == b"PNG" and did[3:] == ["/cutout", "/api/generate", "/api/ps", "/cutout"]
    # Memory that someone else holds isn't ours to free: the job waits.
    loaded["llm"] = True
    with pytest.raises(Busy):
        turns.cutout(b"x")
    assert did[-1] == "/cutout" and did.count("/api/generate") == 1
