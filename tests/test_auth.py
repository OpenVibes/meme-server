import time

import pytest
from conftest import API, EMAIL, PASSWORD, Api, png, sign_up

from meme_server.guard import OPEN


def test_first_account_owns_the_server_and_closes_the_door(serve):
    http = serve()
    assert http.get(f"{API}/auth/state").json() == {"has_owner": False, "registration_open": True, "signed_in": False}
    short = http.post(f"{API}/auth/register", json={"email": EMAIL, "password": "nine-char"})
    assert short.status_code == 400 and "10 characters" in short.json()["detail"]
    owner = sign_up(http)
    assert owner("GET", "/me")["role"] == "owner"
    r = http.post(f"{API}/auth/register", json={"email": "maya@example.com", "password": PASSWORD})
    assert r.status_code == 403
    assert http.get(f"{API}/auth/state").json() == {"has_owner": True, "registration_open": False, "signed_in": False}


def test_login_wrong_password_and_throttle(serve):
    http = serve()
    sign_up(http)
    good = http.post(f"{API}/auth/login", json={"email": EMAIL.upper(), "password": PASSWORD})
    assert good.status_code == 200 and good.json()["token"].startswith("mms_") and "httponly" in good.headers["set-cookie"].lower()
    codes = [http.post(f"{API}/auth/login", json={"email": EMAIL, "password": "not this one"}).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    # Another email isn't held up by it, and doesn't say whether it exists.
    r = http.post(f"{API}/auth/login", json={"email": "maya@example.com", "password": "not this one"})
    assert (r.status_code, r.json()["detail"]) == (401, "Wrong email or password.")


def test_cookie_writes_need_the_header(serve):
    http = serve()
    sign_up(http)  # leaves the cookie in the client
    assert http.get(f"{API}/auth/state").json()["signed_in"]
    assert http.get(f"{API}/me").status_code == 200
    assert http.patch(f"{API}/me", json={"name": "You"}).status_code == 403
    assert http.patch(f"{API}/me", json={"name": "You"}, headers={"X-Meme": "1"}).json()["name"] == "You"
    assert http.post(f"{API}/memes", files={"file": ("a.png", png())}).status_code == 403
    assert http.post(f"{API}/auth/logout", headers={"X-Meme": "1"}).status_code == 200
    assert http.get(f"{API}/me").status_code == 401


def test_read_only_key(api):
    made = api("POST", "/keys", json={"name": "reader", "scope": "read"})
    assert made["token"].startswith("mmk_") and made["key"]["prefix"] == made["token"][:8]
    m = api.add()
    reader = Api(api.http, made["token"])
    assert reader("GET", f"/memes/{m['id']}")["id"] == m["id"]
    assert reader("POST", f"/memes/{m['id']}/preview", json={"recipe": None}).headers["content-type"] == "image/webp"
    for method, path, body in (
        ("PATCH", f"/memes/{m['id']}", {"title": "No"}), ("DELETE", f"/memes/{m['id']}", None), ("POST", "/keys", {"name": "x", "scope": "full"}),
        ("POST", f"/memes/{m['id']}/versions", {}), ("POST", f"/memes/{m['id']}/link", None), ("POST", "/uploads", {}), ("PATCH", "/me", {"name": "x"}),
    ):  # fmt: skip
        assert reader(method, path, 403, json=body) == {"detail": "This key can only read."}
    api("DELETE", f"/keys/{made['key']['id']}")
    reader("GET", "/memes", 401)
    assert api("GET", "/keys") == []


def test_keys_are_named_in_the_log(api):
    key = api("POST", "/keys", json={"name": "claude", "scope": "full"})["token"]
    Api(api.http, key).add()
    first = api("GET", "/activity?limit=1")[0]
    assert (first["who"], first["via"]) == ("claude", "api")


def test_everything_else_needs_an_account(serve):
    http = serve()
    paths = http.get("/api/openapi.json").json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path in OPEN or path == f"{API}/uploads/{{ticket}}":
            continue
        for method in methods:
            url = path.replace("{ref}", "x").replace("{id}", "1").replace("{key_id}", "1").replace("{ticket}", "x")
            assert http.request(method.upper(), url).status_code == 401, (method, path)
            checked += 1
    assert checked > 45
    assert http.post("/mcp", json={}).status_code == 401


def test_password_change_and_sign_out_everywhere(api):
    m = api.add()
    link = m["urls"]["original"]
    assert api.raw("GET", link).status_code == 200
    other = api.http.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()["token"]
    api("PATCH", "/me", 400, json={"password": "another-good-one"})
    api("PATCH", "/me", 403, json={"password": "another-good-one", "current_password": "wrong"})
    api("PATCH", "/me", json={"password": "another-good-one", "current_password": PASSWORD})
    assert api.raw("GET", link).status_code == 404  # signed links end with the old password
    Api(api.http, other)("GET", "/me", 401)
    key = api("POST", "/keys", json={"name": "k", "scope": "full"})["token"]
    fresh = api("GET", f"/memes/{m['id']}")["urls"]["original"]
    api("POST", "/auth/logout-all")
    api("GET", "/me", 401)
    assert api.raw("GET", fresh).status_code == 404
    Api(api.http, key)("GET", "/me")  # keys are removed one by one


def test_a_session_ends_after_thirty_days(api):
    db = api.http.app.state.core.db
    db.x("UPDATE tokens SET expires_at=?", (time.time() - 1,))
    api("GET", "/me", 401)


@pytest.mark.parametrize("what", ["memes", "versions", "assets", "friends", "jobs"])
def test_one_person_never_reaches_another(pair, what):
    a, b = pair
    m = a.add(friend_name="Leo")
    a.settle(m["id"])
    m = a("GET", f"/memes/{m['id']}")
    if what == "memes":
        for ref in (m["id"], m["slug"]):
            b("GET", f"/memes/{ref}", 404)
            b("PATCH", f"/memes/{ref}", 404, json={"title": "Mine"})
            b("DELETE", f"/memes/{ref}", 404)
            b("POST", f"/memes/{ref}/link", 404)
            b("GET", f"/memes/{ref}/file", 404)
            b("GET", f"/memes/{ref}/page.html", 404)
            b("POST", f"/memes/{ref}/preview", 404, json={})
        assert b("GET", "/memes")["total"] == 0 and b("GET", "/activity") == []
        assert b("GET", "/home")["memes_count"] == 0
        b.add()  # the same bytes are new to someone else
    elif what == "versions":
        v = a.make(m["id"], "versions", {})["result"]["version_ids"][0]
        for method, path in (("GET", f"/versions/{v}/file"), ("DELETE", f"/versions/{v}"), ("POST", f"/versions/{v}/restore"), ("DELETE", f"/trash/{v}")):
            b(method, path, 404)
        mine = b.add(png(seed=9))
        b("GET", f"/memes/{mine['id']}/serve.zip?versions={v}", 404)
        b("POST", f"/memes/{mine['id']}/serve", 404, json={"platforms": ["wa-chat"], "version_id": v})
    elif what == "assets":
        asset = m["cutout"]["id"]
        b("DELETE", f"/assets/{asset}", 404)
        mine = b.add(png(seed=9))
        recipe = {"layers": [{"type": "picture", "asset": asset}]}
        b("POST", f"/memes/{mine['id']}/preview", 422, json={"recipe": recipe})
        b("POST", f"/memes/{mine['id']}/upscale", 404, json={"asset": asset})
        b("GET", f"/memes/{mine['id']}")
    elif what == "friends":
        friend = m["friend"]["id"]
        b("PATCH", f"/friends/{friend}", 404, json={"name": "Mine"})
        b("DELETE", f"/friends/{friend}", 404)
        b.add(png(seed=9), friend_id=friend, want=404)
        assert b("GET", "/friends") == []
    else:
        job = a("GET", "/jobs")[0]["id"]
        b("GET", f"/jobs/{job}", 404)
        b("POST", f"/jobs/{job}/cancel", 404)
        assert b("GET", "/jobs") == []
        entry = a("GET", "/activity")[0]["id"]
        b("POST", f"/activity/{entry}/undo", 404)
