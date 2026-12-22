import base64
import re

import pytest
from conftest import API, drawing, gif, png
from PIL import Image, ImageOps
from PIL.PngImagePlugin import PngInfo

from meme_server import pages
from meme_server.media import CARD_SIDE, identify, run_ffmpeg

NASTY = "</title><script>alert(1)</script><img src=x onerror=alert(2)>\"'"


def test_words_from_people_are_only_words(api):
    m = api.add(title=NASTY, note=NASTY, friend_name=NASTY[:60], tags=["<b>x</b>"])
    m = api.settle(m["id"])
    api("PATCH", f"/memes/{m['id']}", json={"words": NASTY, "about": NASTY, "mood": "<i>odd"})
    api.make(m["id"], "versions", {"name": NASTY})
    link = api("POST", f"/memes/{m['id']}/link")
    for html in (api.http.get(f"/p/{link['token']}").text, api("GET", f"/memes/{m['id']}/page.html").text):
        assert "alert(1)" in html, "the words are there"
        assert "<script>alert(1)" not in html and "<img src=x" not in html and "<i>odd" not in html and "<b>x" not in html


def test_a_shared_page(api):
    m = api.settle(api.add(title="Soup of regret", note="Sent at 2 am.", friend_name="Leo")["id"])
    link = api("POST", f"/memes/{m['id']}/link")
    assert api("POST", f"/memes/{m['id']}/link") == link and link["url"].endswith("/p/" + link["token"])
    api.http.cookies.clear()
    r = api.http.get(f"/p/{link['token']}")
    assert r.status_code == 200 and "Soup of regret" in r.text and "2 am" in r.text
    assert "script-src 'unsafe-inline'" in r.headers["content-security-policy"] and "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-robots-tag"] == "noindex"
    for url in set(re.findall(r'(?:src|href)="(/m/[^"]+)"', r.text)):
        assert api.http.get(url).status_code == 200, url
    assert set(re.findall(r'(?:src|href)="(https?:[^"]+)"', r.text)) <= {link["url"]}
    # Taken away, thrown away, guessed.
    api("DELETE", f"/memes/{m['id']}")
    assert api.http.get(f"/p/{link['token']}").status_code == 404
    api("POST", f"/memes/{m['id']}/restore")
    api("DELETE", f"/memes/{m['id']}/link")
    gone = api.http.get(f"/p/{link['token']}")
    assert gone.status_code == 404 and "Soup" not in gone.text
    assert api.http.get("/p/x").status_code == api.http.get("/p/" + "x" * 24).status_code == 404
    assert api("POST", f"/memes/{m['id']}/link")["token"] != link["token"]


@pytest.mark.parametrize("data", [png(), gif()], ids=["still", "moving"])
def test_the_one_file_page_needs_nothing_else(api, data):
    m = api.settle(api.add(data, title="Loaf")["id"])
    api.make(m["id"], "versions", {"recipe": {"layers": [{"type": "picture"}, {"type": "text", "text": "hello"}]}})
    r = api("GET", f"/memes/{m['id']}/page.html")
    assert r.headers["content-disposition"] == 'attachment; filename="loaf.html"'
    assert not re.search(r"/m/\d+\.\d+\.", r.text) and "data:image/" in r.text
    loaded = re.findall(r'(?:src|poster|data-src)="([^"]+)"|url\(["\']?([^"\')]+)', r.text)
    assert loaded and all((a or b).startswith(("data:", "#", "%23")) for a, b in loaded)


SPOT = "+48.8577+002.295"  # the notes phones write beside a picture say where it was taken


def _noted(fmt: str, folder) -> bytes:
    """A moving picture with a place, a camera and a comment written in it."""
    out = folder / f"noted.{fmt}"
    if fmt == "mp4":
        run_ffmpeg(
            ["-f", "lavfi", "-i", "testsrc=s=96x64:d=1:r=8", "-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", "yuv420p", "-c:v", "libx264"]
            + ["-metadata", f"location={SPOT}/", "-metadata", f"comment={SPOT}", "-metadata:s:v", f"title={SPOT}", f"file:{out}"]
        )
        return out.read_bytes()
    frames = [ImageOps.expand(drawing((90 - 20 * n, 70 - 16 * n)), (10 * n, 8 * n), (60 * n, 0, 90)) for n in range(4)]
    exif = Image.Exif()
    exif[0x010E] = SPOT
    more = {"gif": {"comment": SPOT.encode(), "loop": 0}, "webp": {"exif": exif, "xmp": SPOT.encode(), "loop": 0}, "png": {"exif": exif}}[fmt]
    if fmt == "png":
        more["pnginfo"] = PngInfo()
        more["pnginfo"].add_text("Comment", SPOT)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=120, **more)
    return out.read_bytes()


@pytest.mark.parametrize("fmt", ["gif", "webp", "png", "mp4"])
def test_pages_for_others_do_not_say_where_it_was_taken(api, tmp_path, fmt):
    data = _noted(fmt, tmp_path)
    assert SPOT.encode() in data
    m = api.settle(api.add(data, name=f"noted.{fmt}", title="Loaf")["id"])
    assert m["kind"] == ("video" if fmt == "mp4" else "animated")
    assert api.http.get(m["urls"]["original"]).content == data, "the original stays as it came"
    link = api("POST", f"/memes/{m['id']}/link")
    html = api.http.get(f"/p/{link['token']}").text
    assert f"/original.{fmt}" not in html
    (url,) = set(re.findall(rf'src="(/m/[^"]+/shared\.{fmt})"', html))
    shown = api.http.get(url).content
    assert SPOT.encode() not in shown and SPOT[:8].encode() not in shown
    (tmp_path / f"shown.{fmt}").write_bytes(shown)
    a, b = identify(tmp_path / f"noted.{fmt}"), identify(tmp_path / f"shown.{fmt}")
    assert (a.kind, a.width, a.height, a.seconds) == (b.kind, b.width, b.height, b.seconds)
    if fmt != "mp4":
        one, two = Image.open(tmp_path / f"noted.{fmt}"), Image.open(tmp_path / f"shown.{fmt}")
        assert one.n_frames == two.n_frames == 4 and one.info.get("loop") == two.info.get("loop")
        for n in range(4):
            one.seek(n), two.seek(n)
            assert one.convert("RGBA").tobytes() == two.convert("RGBA").tobytes()
    inline = api("GET", f"/memes/{m['id']}/page.html").text
    assert base64.b64encode(shown).decode() in inline and base64.b64encode(data[:300]).decode()[:380] not in inline


def test_the_web_app_and_the_landing_page(api):
    api.http.cookies.clear()
    assert api.http.get("/app", follow_redirects=False).headers["location"] == "/app/"
    for path in ("/app/", "/"):
        r = api.http.get(path)
        assert r.status_code == 200 and "<!doctype html>" in r.text.lower()[:200], path
        assert r.headers["content-security-policy"] == pages.SITE_CSP and r.headers["x-content-type-options"] == "nosniff"
    for path in ("/app/nope.js", "/app/..%2f..%2fapp.py", "/..%2f..%2fmeme_server/app.py", "/%2e%2e/pyproject.toml"):
        assert api.http.get(path).status_code == 404, path
    assert api.http.get(f"{API}/nope").status_code in (401, 404)


def test_a_wrong_address_leads_to_the_app(api):
    """The app's files are found from /app/ only, so it must not be served from anywhere deeper."""
    for slip in ("/app/memes/duck", "/app/studio"):
        r = api.http.get(slip, follow_redirects=False)
        assert (r.status_code, r.headers["location"]) == (307, "/app/")
    assert api.http.get("/app/js/nope.js").status_code == 404


@pytest.mark.skipif(not (pages.LANDING / "index.html").is_file(), reason="no landing page beside this copy of the server")
def test_the_landing_page_keeps_to_its_rules():
    """The policy allows scripts from files only, and nothing from other places."""
    html = (pages.LANDING / "index.html").read_text()
    assert not re.search(r"<script(?![^>]*\bsrc=)", html) and not re.search(r"\son[a-z]+=\"", html)
    for tag, url in re.findall(r"<(script|img|video|source|iframe|link)[^>]*?\b(?:src|href)=\"([^\"]+)\"", html):
        assert not url.startswith(("http:", "https:", "//")), (tag, url)
        assert url.startswith("data:") or (pages.LANDING / url.split("#")[0].split("?")[0].lstrip("/")).is_file(), url


def test_cards_are_small(api):
    big = api.settle(api.add(png((2000, 1500)))["id"])
    r = api("GET", big["urls"]["card"])
    from drawing import opened

    assert max(opened(r.content).size) == CARD_SIDE and len(r.content) < 80_000
    assert max(opened(api("GET", big["urls"]["large"]).content).size) == 1600
