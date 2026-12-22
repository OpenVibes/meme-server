import io
import os
import struct
import subprocess
import zlib
from pathlib import Path

import numpy as np
import pytest
from conftest import API, drawing, gif, png
from PIL import Image

from meme_server import media
from meme_server.db import SYSTEM, NotFound, Unsupported
from meme_server.library import Library


def film(tmp_path, *args: str, name: str = "a.mp4") -> bytes:
    out = tmp_path / name
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x120:d=1:r=10", *args, str(out)]
    subprocess.run(cmd, check=True)
    return out.read_bytes()


def huge_png(side: int) -> bytes:
    """A few hundred bytes that claim side x side pixels."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(bytes(1000))) + chunk(b"IEND", b"")


@pytest.mark.parametrize(
    "data, status",
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', 415),
        (b"<!doctype html><script>alert(1)</script>", 415),
        (b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n", 415),
        (b"\x89PNG\r\n\x1a\nnot really", 415),
        (b"\x1a\x45\xdf\xa3 not a film", 400),
        (b"\x00\x00\x00\x18ftypmp42" + bytes(40), 400),
        (b"%PDF-1.7", 415),
        (b"", 400),
        (huge_png(20_000), 413),
        (huge_png(7_200), 413),
    ],
    ids=["svg", "html", "playlist", "broken-png", "broken-webm", "broken-mp4", "pdf", "empty", "bomb", "just-over"],
)
def test_refused_whatever_it_is_called(api, data, status):
    r = api.raw("POST", "/memes", files={"file": ("cute-cat.png", data or b"")})
    assert r.status_code == status, r.text
    assert r.json()["detail"]
    core = api.http.app.state.core
    assert not list(core.tmp.iterdir()) and api("GET", "/memes")["total"] == 0


def test_the_name_never_decides(api):
    """A GIF called .png is a GIF, and a name can't lead out of the folder."""
    m = api.settle(api.add(gif(), name="../../../../etc/passwd.png")["id"])
    assert m["kind"] == "animated" and m["urls"]["original"].endswith("/original.gif")
    store = api.http.app.state.settings.store
    assert {p.name for p in store.iterdir()} == {".incoming", m["slug"]}


@pytest.mark.parametrize("fmt", ["jpg", "webp", "avif", "webp-moving", "mp4", "webm", "mov", "mpeg4"])
def test_accepted(api, tmp_path, fmt):
    out = io.BytesIO()
    if fmt in ("jpg", "webp", "avif"):
        drawing().save(out, {"jpg": "JPEG"}.get(fmt, fmt.upper()))
        data, kind = out.getvalue(), "image"
    elif fmt == "webp-moving":
        ims = [drawing((100, 80), i * 30) for i in range(4)]
        ims[0].save(out, "WEBP", save_all=True, append_images=ims[1:], duration=100)
        data, kind = out.getvalue(), "animated"
    else:
        codec = {"webm": ["-c:v", "libvpx-vp9"], "mpeg4": ["-c:v", "mpeg4"]}.get(fmt, ["-c:v", "libx264", "-pix_fmt", "yuv420p"])
        data, kind = film(tmp_path, *codec, name="a." + fmt.replace("mpeg4", "mp4")), "video"
    m = api.add(data, name="x.bin")
    assert m["kind"] == kind
    ext = {"webp-moving": "webp", "mov": "mp4", "mpeg4": "mp4"}.get(fmt, fmt)
    assert m["urls"]["original"].endswith("." + ext)
    assert api.raw("GET", m["urls"]["original"]).headers["content-type"] == media.MIME[ext]
    if kind == "video":
        assert (m["width"], m["height"], m["seconds"]) == (160, 120, 1.0)


def test_turned_phone_pictures_stand_up(api):
    im, out = drawing((200, 100)), io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6
    im.save(out, "JPEG", exif=exif)
    m = api.add(out.getvalue())
    assert (m["width"], m["height"]) == (100, 200)


def test_sniffing_what_phones_send():
    assert media.sniff(b"\x00\x00\x00\x24ftypheic\x00\x00\x00\x00mif1heic") == "heic"
    assert media.sniff(b"\x00\x00\x00\x24ftypmif1\x00\x00\x00\x00mif1avif") == "avif"
    assert media.sniff(b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  ") == "mov"


@pytest.mark.parametrize("old_ffmpeg", [False, True])
def test_a_heic_in_tiles(tmp_path, monkeypatch, old_ffmpeg):
    """Six tiles and a turn, like a phone's. An ffmpeg that knows nothing of tiles gives the first one only."""
    path = tmp_path / "a"
    path.write_bytes((Path(__file__).parent / "tiles.heic").read_bytes())
    run = media.run_ffmpeg

    def one_tile(args, *a):
        return run(args if "-filter_complex" in args else [*args[:-9], "-filter_complex", "[0:0]null[o]", "-map", "[o]", *args[-9:]], *a)

    if old_ffmpeg:
        monkeypatch.setattr(media, "run_ffmpeg", one_tile)
    try:
        m = media.identify(path)
    except Unsupported as e:
        pytest.skip(e.detail)
    assert (m.format, m.width, m.height) == ("jpg", 700, 1100)
    want = drawing((1100, 700)).rotate(-90, expand=True).resize((70, 110))
    got = Image.open(m.path).convert("RGB").resize((70, 110))
    assert np.abs(np.asarray(want).astype(int) - np.asarray(got)).mean() < 4


def test_size_limit(serve):
    from conftest import sign_up

    api = sign_up(serve(max_upload_mb=1))
    noise = io.BytesIO()
    Image.fromarray(np.random.default_rng(0).integers(0, 255, (700, 700, 3), np.uint8)).save(noise, "PNG")
    api.add(noise.getvalue(), want=413)  # between the file limit and the request limit
    api.add(noise.getvalue() * 2, want=413)
    r = api.http.post(f"{API}/memes", content=iter([b"x"] * 3), headers=api.headers)
    assert r.status_code == 411
    big = {"title": "x" * (3 << 20)}
    assert api.raw("POST", "/friends", json=big).status_code == 413


def test_files_are_served_so_a_browser_only_shows_them(api):
    m = api.add()
    r = api.raw("GET", m["urls"]["original"])
    assert r.headers["x-content-type-options"] == "nosniff" and "sandbox" in r.headers["content-security-policy"]
    # Changing anything about a signed link voids it.
    token, id, name = m["urls"]["original"].split("/")[2:]
    uid, exp, sig = token.split(".")
    for bad in (
        f"/m/{uid}.{exp}.{'0' * 32}/{id}/{name}", f"/m/{uid}.{int(exp) + 3600}.{sig}/{id}/{name}", f"/m/2.{exp}.{sig}/{id}/{name}",
        f"/m/{token}/{id}/card.webp", f"/m/{token}/{id}/..%2f..%2fdata%2fsecret.key", f"/m/{token}/{id}/%2e%2e/{id}/{name}", "/m/x/y", "/m/a.b.c/d",
    ):  # fmt: skip
        assert api.raw("GET", bad).status_code == 404, bad
    core = api.http.app.state.core
    library = Library(core, core.auth.get_user(1), SYSTEM)
    for path in (f"{id}/../../data/secret.key", "sticker/../secret.key", "sticker/../../x.webp", f"{id}/.web/card.webp", "../x", f"{id}/"):
        with pytest.raises(NotFound):
            library.file_for(path)


def test_a_link_runs_out(api, monkeypatch):
    import time

    link = api.add()["urls"]["original"]
    later = time.time() + 14 * 3600
    monkeypatch.setattr("meme_server.core.time.time", lambda: later)
    assert api.raw("GET", link).status_code == 404


def test_upload_by_ticket(api):
    t = api("POST", "/uploads", 201, json={"title": "Sent by curl", "file_name": "x.png"})
    assert t["url"].endswith("/api/v1/uploads/" + t["ticket"])
    path = f"/uploads/{t['ticket']}"
    api("POST", path + "/finish", 409)
    r = api.http.put(API + path, content=png())  # no key: the address is the permission
    assert r.status_code == 200 and r.json()["bytes"] == len(png())
    assert api.http.put(API + path, content=png()).status_code == 409
    assert api("POST", path + "/finish", 201)["title"] == "Sent by curl"
    api("POST", path + "/finish", 404)
    assert api.http.put(f"{API}/uploads/{'x' * 32}", content=png()).status_code == 404
    api("POST", "/uploads", 400, json={"source": "nowhere"})


def test_ffmpeg_is_kept_to_one_local_file(tmp_path, monkeypatch):
    """Every call to ffmpeg names a demuxer, whitelists files and has the path as one argument."""
    (tmp_path / "a.mp4").write_bytes(film(tmp_path, "-c:v", "libx264", "-pix_fmt", "yuv420p"))
    calls = []
    run = subprocess.run
    monkeypatch.setattr(media.subprocess, "run", lambda cmd, **k: (calls.append((cmd, k)), run(cmd, **k))[1])
    found = media.identify(tmp_path / "a.mp4")
    media.decode_frames(found, (80, 60), 5, 10, tmp_path)
    assert len(calls) >= 3
    for cmd, k in calls:
        assert isinstance(cmd, list) and not k.get("shell")
        assert cmd[cmd.index("-protocol_whitelist") + 1] in ("file", "file,pipe") and "mov" in cmd[cmd.index("-f") + 1]
    assert os.listdir(tmp_path) == ["a.mp4"]
