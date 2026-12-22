import json

import httpx
import pytest
from conftest import API, Api, gif, png
from test_fetch import Web, picture

from meme_server.mcp_tools import READ, WRITE


@pytest.fixture
def agent(api) -> Api:
    return Api(api.http, api("POST", "/keys", json={"name": "claude", "scope": "full"})["token"])


@pytest.fixture
def reader(api) -> Api:
    return Api(api.http, api("POST", "/keys", json={"name": "reader", "scope": "read"})["token"])


def test_only_keys_get_in(api):
    """A session, a cookie or nothing at all isn't enough."""
    assert api.raw("POST", "/mcp", json={}).status_code == 401
    assert api.http.post("/mcp", json={}, headers={"Authorization": "Bearer mmk_made-up"}).status_code == 401
    assert api.http.get("/mcp").status_code == 401


def test_tools_by_scope(agent, reader):
    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    assert {t["name"] for t in agent.rpc(ask)["result"]["tools"]} == {*READ, *WRITE}
    tools = reader.rpc(ask)["result"]["tools"]
    assert {t["name"] for t in tools} == set(READ) and all(t["annotations"]["readOnlyHint"] for t in tools)
    hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
    got = agent.rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello})["result"]
    assert got["serverInfo"]["name"] == "Meme Server" and "make_version" in got["instructions"]


def test_a_day_of_an_agent(api, agent):
    m = api.settle(api.add(title="Loaf")["id"])
    n = api.settle(api.add(gif(), title="Dance")["id"])

    def do(tool, **d):
        refused, text = agent.mcp(tool, **d)
        assert not refused, text
        return json.loads(text)

    assert [x["title"] for x in do("overview")["newest"]] == ["Dance", "Loaf"]
    found = do("list_memes", q="loaf")["memes"][0]
    assert found["id"] == m["id"] and api.http.get(found["picture"]).status_code == 200  # an absolute link that opens
    for name in (m["id"], "loaf", "LOAF"):
        got = do("get_meme", meme=name)
        assert got["id"] == m["id"] and got["recipe"]["layers"] and got["assets"][0]["id"] == "original"

    made = do("make_version", meme="Loaf", top="Five more minutes", platform="wa-sticker", cutout=True, effects=["glow"], motion="boil", background="transparent")
    v = made["versions"][0]
    assert (made["state"], v["format"], v["file_name"]) == ("done", "webp", "loaf-wa-sticker.webp") and api.http.get(v["file"]).status_code == 200
    entry = do("recent_activity", limit=1)[0]
    assert (entry["who"], entry["via"], entry["undoable"]) == ("claude", "mcp", True)
    assert do("undo", activity_id=entry["id"])["ok"] and do("get_meme", meme="loaf")["versions"] == []

    assert len(do("serve_meme", meme="dance", platforms=["discord-emoji", "yt-thumb"])["versions"]) == 2
    assert len(do("suggest_captions", meme="loaf", count=2)["captions"]) == 2
    moved = do("animate_meme", meme="loaf", prompt="it blinks", seconds=2, top="hello")
    if moved["state"] != "done":
        moved = do("wait_job", job=moved["id"], seconds=30)
    assert moved["versions"][0]["format"] == "mp4"
    assert do("update_meme", meme="loaf", tags=["bread"], favourite=True, friend_name="Leo")["friend"] == "Leo"
    assert "/p/" in do("get_link", meme="loaf")["url"]
    assert {p["id"] for p in do("list_catalogue", part="platforms")} >= {"wa-sticker", "ig-story"}
    assert do("list_catalogue")["stickers"][0]
    assert do("delete_meme", meme=n["id"])["ok"] and api("GET", "/memes")["total"] == 1


def test_uploads_and_links(api, agent, tmp_path):
    refused, text = agent.mcp("start_upload", path="/home/you/it's here/$(rm -rf).png", title="Sent")
    got = json.loads(text)
    assert got["run"].startswith("curl -fsS -T '/home/you/it'\\''s here/$(rm -rf).png' http://testserver/api/v1/uploads/")
    assert "NOT DONE" in agent.mcp("finish_upload", ticket=got["ticket"])[1]
    assert api.http.put(got["run"].rsplit(" ", 1)[1].replace("http://testserver", ""), content=png()).status_code == 200
    refused, text = agent.mcp("finish_upload", ticket=got["ticket"])
    assert not refused and json.loads(text)["title"] == "Sent"

    api.http.app.state.fetcher = Web(tmp_path, {"https://pics.example.com/a.png": picture(png(seed=8))}).fetcher
    assert not agent.mcp("add_meme_from_url", url="https://pics.example.com/a.png", title="Linked")[0]
    refused, text = agent.mcp("add_meme_from_url", url="http://100.64.0.1/a.png")
    assert refused and text.startswith("NOT DONE:") and "private" in text


def test_refusals_say_so(api, agent, reader):
    m = api.add(title="Loaf")
    for who, tool, d, words in (
        (reader, "delete_meme", {"meme": "loaf"}, "This key can only read."),
        (reader, "undo", {"activity_id": 1}, "This key can only read."),
        (reader, "no_such_tool", {}, "no tool called"),
        (agent, "get_meme", {"meme": "Nothing like it"}, "no meme called"),
        (agent, "get_meme", {}, "'meme' is a required property"),
        (agent, "get_meme", {"meme": "../../me"}, "no meme called"),
        (agent, "make_version", {"meme": "loaf", "platform": "myspace"}, "no platform called"),
        (agent, "make_version", {"meme": "loaf", "effects": ["sparkles"]}, "no effect called"),
        (agent, "make_version", {"meme": "loaf", "sudo": True}, "sudo"),
        (agent, "serve_meme", {"meme": "loaf", "platforms": []}, "platforms"),
        (agent, "wait_job", {"job": "job_x/../../me"}, "job id"),
        (agent, "finish_upload", {"ticket": "../../memes"}, "ticket"),
        (agent, "undo", {"activity_id": 9999}, "No such entry."),
    ):
        refused, text = who.mcp(tool, **d)
        assert refused and text.startswith("NOT DONE: ") and words in text, (tool, text)
    assert api("GET", f"/memes/{m['id']}")["title"] == "Loaf"
    # The same title twice is a question, not a guess.
    api.add(gif(), title="Loaf")
    assert "several" in agent.mcp("get_meme", meme="LOAF")[1]


def test_failures_say_so(api, agent):
    m = api.settle(api.add(title="Loaf")["id"])

    def broken(task):
        raise ValueError("inside")

    api.http.app.state.jobs.handlers["render"] = broken
    refused, text = agent.mcp("make_version", meme=m["id"])
    assert refused and text.startswith("FAILED: ") and "log" in text


def test_a_twin_is_named(api, agent, tmp_path):
    m = api.add()
    api.http.app.state.fetcher = Web(tmp_path, {"https://pics.example.com/a.png": httpx.Response(200, content=png(), headers={"content-type": "image/png"})}).fetcher
    refused, text = agent.mcp("add_meme_from_url", url="https://pics.example.com/a.png")
    assert refused and m["id"] in text
    assert api("GET", "/memes")["total"] == 1 and API
