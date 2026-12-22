import io
import os
import threading
import time
import zipfile

import pytest
from conftest import gif, hold, png

from meme_server import studio
from meme_server.db import SYSTEM
from meme_server.draw import stage
from meme_server.library import Library, empty_trash
from meme_server.scope import MemeFile


def test_add_reads_names_and_cuts_out(api):
    go = hold(api, "ollama", "models")
    m = api.add(friend_name="Leo", note="look at him", source="whatsapp", came_on="2026-12-20", tags="Monday, #soup, monday")
    assert m["id"].startswith("mem_") and m["title"] == "Untitled meme"  # IMG_2044 isn't a name
    assert (m["kind"], m["width"], m["height"], m["friend"]["name"], m["came_on"]) == ("image", 320, 260, "Leo", "2026-12-20")
    assert m["tags"] == ["monday", "soup"] and set(m["theme"]) == {"bg", "panel", "ink", "accent", "soft", "scheme"}
    for url in m["urls"].values():
        assert api.raw("GET", url).status_code == 200
    assert (m["reading"] in ("waiting", "running"), m["cutout"], m["plate"]) == (True, None, None)
    go.set()
    m = api.settle(m["id"])
    assert m["reading"] == "done" and m["title"] != "Untitled meme" and m["mood"]
    assert m["cutout"]["transparent"] and m["plate"]["kind"] == "plate"
    # The old address still finds it after the title changed the slug.
    assert api("GET", "/memes/untitled-meme")["id"] == m["id"] and m["slug"] != "untitled-meme"


def test_a_name_someone_chose_stays(api):
    api.http.app.state.ollama.on = False
    m = api.add(name="soup of regret.png")
    assert (m["title"], m["slug"]) == ("Soup of regret", "soup-of-regret")
    assert m["reading"] == "off"
    api("POST", f"/memes/{m['id']}/read", 503)
    api("POST", f"/memes/{m['id']}/captions", 503, json={})
    api.http.app.state.ollama.on = True
    n = api.add(png(seed=5), title="Tuesday")
    assert api.settle(n["id"])["title"] == "Tuesday"
    k = api.add(png(seed=6), title="Tuesday")
    assert k["slug"] == "tuesday-2"
    assert api.add(png(seed=7), title="¿¡!?")["slug"].startswith("meme-")


def test_the_same_file_twice(api):
    m = api.add()
    again = api.add(want=409)
    assert again["meme_id"] == m["id"] and "already" in again["detail"]
    api("DELETE", f"/memes/{m['id']}")
    assert "trash" in api.add(want=409)["detail"]
    assert api("GET", "/memes")["total"] == 0


def test_gif_is_animated(api):
    m = api.add(gif())
    assert (m["kind"], m["seconds"], m["urls"]["large"]) == ("animated", 0.6, m["urls"]["original"])
    assert api.raw("GET", m["urls"]["original"]).headers["content-type"] == "image/gif"


def test_trash_restore_purge(api, tmp_path):
    m = api.settle(api.add()["id"])
    v = api.make(m["id"], "versions", {})["result"]["version_ids"][0]
    api("DELETE", f"/versions/{v}")
    t = api("GET", "/trash")
    assert [x["id"] for x in t["versions"]] == [v] and t["memes"] == [] and t["days"] == 30
    assert api("GET", f"/memes/{m['id']}/versions") == []
    api("POST", f"/versions/{v}/restore")
    api("DELETE", f"/trash/{v}", 409)
    api("DELETE", f"/memes/{m['id']}")
    api("GET", f"/memes/{m['id']}", 404)
    assert [x["id"] for x in api("GET", "/trash")["memes"]] == [m["id"]]
    assert api("POST", f"/memes/{m['id']}/restore")["versions_count"] == 1
    api("DELETE", f"/trash/{m['id']}", 409)
    api("DELETE", f"/memes/{m['id']}")
    assert (tmp_path / "store" / m["slug"]).is_dir()
    api("DELETE", f"/trash/{m['id']}")
    assert not (tmp_path / "store" / m["slug"]).exists()
    api("POST", f"/memes/{m['id']}/restore", 404)
    api.add()  # the same file is welcome again


def test_the_trash_empties_itself(api):
    m, n = api.settle(api.add()["id"]), api.settle(api.add(png(seed=3))["id"])
    api("DELETE", f"/memes/{m['id']}")
    api("DELETE", f"/memes/{n['id']}")
    core = api.http.app.state.core
    core.db.x("UPDATE memes SET deleted_at=? WHERE id=?", (time.time() - 31 * 86400, m["id"]))
    empty_trash(core)
    assert [x["id"] for x in api("GET", "/trash")["memes"]] == [n["id"]]


def test_undo(api):
    m = api.settle(api.add(title="Before")["id"])
    api("PATCH", f"/memes/{m['id']}", json={"title": "After", "tags": ["soup"], "favourite": True, "friend_name": "Leo"})
    edit = next(a for a in api("GET", "/activity") if a["action"] == "meme.edit")
    assert edit["undoable"] and edit["meme_id"] == m["id"]
    assert api("POST", f"/activity/{edit['id']}/undo")["ok"]
    m = api("GET", f"/memes/{m['id']}")
    assert (m["title"], m["favourite"], m["friend"]) == ("Before", False, None)
    api("POST", f"/activity/{edit['id']}/undo", 409)

    api("DELETE", f"/memes/{m['id']}")
    api("POST", f"/activity/{api('GET', '/activity?limit=1')[0]['id']}/undo")
    api("GET", f"/memes/{m['id']}")

    api("PATCH", f"/memes/{m['id']}", json={"title": "Two"})
    edit = api("GET", "/activity?limit=1")[0]["id"]
    api("PATCH", f"/memes/{m['id']}", json={"title": "Three"})
    assert "changed since" in api("POST", f"/activity/{edit}/undo", 409)["detail"]


def test_friends(api):
    f = api("POST", "/friends", 201, json={"name": "Leo"})
    assert f["color"].startswith("#") and f["emoji"]
    api("POST", "/friends", 409, json={"name": "leo"})
    api("POST", "/friends", 400, json={"name": " "})
    api("PATCH", f"/friends/{f['id']}", 400, json={"color": "red;}"})
    assert api("PATCH", f"/friends/{f['id']}", json={"name": "Leonie", "color": "#112233"})["color"] == "#112233"
    m = api.add(friend_id=f["id"])
    assert api("GET", "/friends")[0]["memes_count"] == 1
    api("DELETE", f"/friends/{f['id']}")
    assert api("GET", f"/memes/{m['id']}")["friend"] is None
    gone = next(a for a in api("GET", "/activity") if a["action"] == "friend.remove")
    api("POST", f"/activity/{gone['id']}/undo")
    assert api("GET", f"/memes/{m['id']}")["friend"]["name"] == "Leonie"


def test_find(api):
    a = api.add(png(seed=1), title="Soup of regret", friend_name="Leo", tags="soup,monday")
    b = api.add(png(seed=2), title="100% bread", tags="bread")
    c = api.add(gif(), title="Dance", friend_name="Sara", tags="monday", came_on="2025-01-02")
    api("PATCH", f"/memes/{b['id']}", json={"favourite": True})

    def ids(q):
        return [m["id"] for m in api("GET", "/memes?" + q)["memes"]]

    assert ids("") == [c["id"], b["id"], a["id"]] and ids("sort=old") == [a["id"], b["id"], c["id"]] and ids("sort=came")[-1] == c["id"]
    assert ids("q=regret leo") == [a["id"]] and ids("q=100%25") == [b["id"]] and ids("q=_") == []
    assert ids("tag=monday") == [c["id"], a["id"]] and ids("friend=sara") == [c["id"]] and ids("friend=none") == [b["id"]]
    assert ids("kind=animated") == [c["id"]] and ids("favourite=true") == [b["id"]]
    api("GET", "/memes?sort=sideways", 400)
    first = api("GET", "/memes?sort=random&limit=2")
    rest = api("GET", f"/memes?sort=random&limit=2&cursor={first['cursor']}")
    assert {m["id"] for m in first["memes"] + rest["memes"]} == {a["id"], b["id"], c["id"]} and rest["cursor"] is None
    assert api("GET", "/tags")[0] == {"tag": "monday", "count": 2}
    home = api("GET", "/home")
    assert home["memes_count"] == 3 and home["today"]["id"] == c["id"] and home["store_bytes"] > 0


@pytest.mark.parametrize("body", [{"source": "carrier pigeon"}, {"came_on": "yesterday"}, {"title": ""}, {"tags": 4}])
def test_fields_are_checked(api, body):
    m = api.add()
    api("PATCH", f"/memes/{m['id']}", 400, json=body)


def test_versions_rename_and_pack(api):
    m = api.settle(api.add(title="Loaf")["id"])
    text = {"layers": [{"type": "picture"}, {"type": "text", "text": "hello"}]}
    a, b = (api.make(m["id"], "versions", {"recipe": text, "platform": p})["result"]["version_ids"][0] for p in ("wa-sticker", "yt-thumb"))
    api("PATCH", f"/versions/{a}", 400, json={"name": ""})
    assert api("PATCH", f"/versions/{a}", json={"name": "Hello"})["name"] == "Hello"
    r = api("GET", f"/memes/{m['id']}/serve.zip?versions={a},{b}")
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ["loaf-wa-sticker.webp", "loaf-yt-thumb.jpg"]
    assert "loaf-yt-thumb.jpg" in api("GET", f"/versions/{b}/file").headers["content-disposition"]
    api("GET", f"/memes/{m['id']}/serve.zip", 400)
    assert not list(api.http.app.state.core.tmp.iterdir())


def test_assets(api):
    m = api.settle(api.add()["id"])
    a = api("POST", f"/memes/{m['id']}/assets", 201, files={"file": ("my_plant.png", png((90, 90), mode="RGBA"))})
    assert (a["kind"], a["label"], a["transparent"]) == ("upload", "my plant", True)
    assert [x["kind"] for x in api("GET", f"/memes/{m['id']}/assets")] == ["original", "upload", "plate", "cutout"]
    api("DELETE", "/assets/original", 409)
    api("DELETE", f"/assets/{a['id']}")
    assert api.raw("GET", a["url"]).status_code == 404


def test_a_folder_renamed_meanwhile(api, monkeypatch):
    """The first title renames the folder. Whoever was about to read from the old one still gets the file."""
    api.http.app.state.ollama.on = False
    m = api.settle(api.add(title="")["id"])
    core = api.http.app.state.core
    library = Library(core, core.auth.get_user(1), SYSTEM)

    def rename(title: str) -> None:
        core.db.x("UPDATE memes SET title_by='file' WHERE id=?", (m["id"],))
        library.name_meme(m["id"], title)

    # Between finding a file and sending it.
    where, open_file = MemeFile.where, MemeFile.__call__
    titles = iter(f"Title {i}" for i in range(9))

    async def call(self, *a):
        rename(next(titles))
        await open_file(self, *a)

    monkeypatch.setattr(MemeFile, "__call__", call)
    v = api.make(m["id"], "versions", {})["result"]["version_ids"][0]
    v = next(x for x in api("GET", f"/memes/{m['id']}/versions") if x["id"] == v)
    for path in (m["urls"]["original"], m["urls"]["card"], v["urls"]["file"], f"/memes/{m['id']}/file", f"/versions/{v['id']}/file"):
        r = api("GET", path)
        assert r.headers["content-type"].startswith("image/") and len(r.content) > 100, path
    assert next(titles) == "Title 5" and where is MemeFile.where

    # Between finding a file and drawing it.
    find = studio.AssetBox._find
    moved = iter([lambda: rename("While drawing")])

    def found(self, ref):
        got = find(self, ref)
        next(moved, lambda: None)()
        return got

    monkeypatch.setattr(studio.AssetBox, "_find", found)
    monkeypatch.setattr(stage, "CACHE", stage.PixelCache(1))
    assert api("POST", f"/memes/{m['id']}/preview", json={}).headers["content-type"] == "image/webp"
    assert next(moved, None) is None


def test_a_folder_renamed_before_its_row(api, monkeypatch):
    """The folder moves a moment before the new name is saved. Drawing in between waits for that."""
    api.http.app.state.ollama.on = False
    m = api.settle(api.add()["id"])
    core = api.http.app.state.core
    library = Library(core, core.auth.get_user(1), SYSTEM)
    core.db.x("UPDATE memes SET title_by='file' WHERE id=?", (m["id"],))
    rename, moved = os.rename, threading.Event()

    def slowly(a, b):
        rename(a, b)
        moved.set()
        time.sleep(0.3)

    monkeypatch.setattr("meme_server.library.os.rename", slowly)
    monkeypatch.setattr(stage, "CACHE", stage.PixelCache(1))
    t = threading.Thread(target=library.name_meme, args=(m["id"], "A new name"))
    t.start()
    assert moved.wait(5)
    assert api("POST", f"/memes/{m['id']}/preview", json={}).headers["content-type"] == "image/webp"
    assert api("GET", m["urls"]["original"]).status_code == 200
    t.join()


def test_store_size_while_files_come_and_go(api, monkeypatch):
    m = api.settle(api.add()["id"])
    size = api("GET", "/home")["store_bytes"]
    walk = os.walk

    def tidied(top):
        for root, dirs, files in walk(top):
            yield root, dirs, [*files, "gone.png"]

    monkeypatch.setattr("meme_server.library.os.walk", tidied)
    assert api("GET", "/home")["store_bytes"] == size > 0
    monkeypatch.undo()

    # Reading and renaming at once, many times.
    core = api.http.app.state.core
    library, stop = Library(core, core.auth.get_user(1), SYSTEM), threading.Event()

    def rename():
        for i in range(60):
            core.db.x("UPDATE memes SET title_by='file' WHERE id=?", (m["id"],))
            library.name_meme(m["id"], f"Name {i}")
            time.sleep(0.01)
        stop.set()

    t = threading.Thread(target=rename)
    t.start()
    while not stop.is_set():
        assert api("GET", "/home")["store_bytes"] == size
        assert api("GET", f"/memes/{m['id']}/page.html").status_code == 200
        assert api("GET", m["urls"]["original"]).status_code == 200
    t.join()


def test_events(api):
    """What the clients listen to, without the never-ending answer."""
    seen = []
    bus = api.http.app.state.core.bus
    publish = bus.publish
    bus.publish = lambda e: (seen.append(e), publish(e))
    m = api.settle(api.add()["id"])
    api("DELETE", f"/memes/{m['id']}")
    changes = [e["data"]["change"] for e in seen if e["event"] == "meme"]
    assert changes[0] == "added" and changes[-1] == "removed" and "updated" in changes
    states = [e["data"]["state"] for e in seen if e["event"] == "job" and e["data"]["kind"] == "read"]
    assert (states[0], states[-1]) == ("queued", "done")
    assert all(e["uid"] == 1 for e in seen)
