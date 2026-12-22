import json
import subprocess

import pytest
from conftest import gif
from drawing import COVER, WORDS, Box, normalise, opened

from meme_server import catalogue as cat
from meme_server.db import Invalid
from meme_server.draw import encode
from meme_server.media import DEMUXER, run_ffmpeg, sniff

SHAKE = {"id": "shake", "seconds": 1, "fps": 10}
CLEAR = {"size": {"width": 200, "height": 160}, "background": {"kind": "transparent"}, "layers": [{"type": "picture", "asset": "cutout"}, WORDS]}


@pytest.fixture(scope="module")
def box(tmp_path_factory):
    return Box(tmp_path_factory.mktemp("box"))


def make(recipe, box, tmp, platform=None, format="auto", motion=None):
    out = encode.render(normalise({**recipe, "motion": motion}), box, tmp, platform, format)
    with out.path.open("rb") as f:
        assert sniff(f.read(64)) == out.format
    assert out.path.stat().st_size == out.bytes and out.path.suffix == "." + out.format
    assert [p for p in tmp.iterdir()] == [out.path], "scratch files left behind"
    return out


def probe(path):
    fields = "stream=codec_name,pix_fmt,width,height,r_frame_rate:stream_tags=alpha_mode:format=duration"
    d = json.loads(run_ffmpeg(["-show_entries", fields, "-of", "json", str(path)], tool="ffprobe"))
    return d["streams"], float(d["format"]["duration"])


def alpha_of(path) -> bytes:
    """The see-through part of a WebM's first frame, read with the decoder that knows about it."""
    args = ["-c:v", "libvpx-vp9", "-i", f"file:{path}", "-frames:v", "1", "-vf", "alphaextract", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    return run_ffmpeg(args)


@pytest.mark.parametrize("fmt", ["png", "jpg", "webp", "gif", "mp4", "webm"])
@pytest.mark.parametrize("motion", [None, SHAKE], ids=["still", "moving"])
def test_every_format(box, tmp_path, fmt, motion):
    out = make(CLEAR, box, tmp_path, format=fmt, motion=motion)
    assert (out.width, out.height, out.over_limit) == (200, 160, False)
    if fmt in DEMUXER:
        streams, seconds = probe(out.path)
        assert len(streams) == 1 and (streams[0]["width"], streams[0]["height"]) == (200, 160)
        assert seconds == pytest.approx(out.seconds, abs=0.11)
        if fmt == "mp4":
            assert (streams[0]["codec_name"], streams[0]["pix_fmt"]) == ("h264", "yuv420p")
            assert out.seconds >= (3 if motion else 2)  # long enough to be seen where videos don't loop
        else:
            a = alpha_of(out.path)
            assert streams[0]["codec_name"] == "vp9" and a[0] < 20 and max(a) > 235
        return
    im = opened(out.path)
    frames = getattr(im, "n_frames", 1)
    if motion and fmt in ("gif", "webp"):
        assert frames == 10 and out.seconds == 1 and im.info["loop"] == 0
    else:
        assert frames == 1 and out.seconds is None
    assert im.size == (200, 160)
    corner = im.convert("RGBA").getpixel((1, 1))
    assert corner == (255, 255, 255, 255) if fmt == "jpg" else corner[3] == 0


@pytest.mark.parametrize("platform", [p["id"] for p in cat.PLATFORMS])
@pytest.mark.parametrize("moving", [False, True], ids=["still", "moving"])
def test_inside_every_platforms_limits(box, tmp_path, platform, moving):
    """Pure noise is the hardest thing to make small."""
    p = cat.PLATFORM[platform]
    recipe = {"size": {"width": 340, "height": 420}, "layers": [{"type": "picture", "asset": "noise"}, WORDS]}
    out = make(recipe, box, tmp_path, platform, motion=SHAKE if moving else None)
    limit = p["max_bytes_animated"] if out.seconds else p["max_bytes"]
    assert not out.over_limit and (not limit or out.bytes <= limit)
    assert out.format == (p["animated"] if moving and p["animated"] else p["formats"][0])
    assert bool(out.seconds) == bool(out.format in DEMUXER or moving and p["animated"])
    if p["width"] and out.format != "gif":  # a GIF emoji may get smaller to fit
        assert (out.width, out.height) == (p["width"], p["height"])
    if out.seconds:
        assert out.seconds <= (p["max_seconds"] or 1e9) and out.seconds >= (p["min_seconds"] or 0)
        if out.format in DEMUXER:
            top, bottom = probe(out.path)[0][0]["r_frame_rate"].split("/")
            assert int(top) / int(bottom) <= p["max_fps"]
        elif p["max_frames"]:
            assert opened(out.path).n_frames <= p["max_frames"]


def test_a_long_one_fits_a_short_place(box, tmp_path):
    long = {"id": "float", "seconds": 8, "fps": 6}
    assert make(COVER, box, tmp_path, "tg-video-sticker", motion=long).seconds <= 3


def test_a_file_that_cant_fit_says_so(box, tmp_path, monkeypatch):
    monkeypatch.setitem(cat.PLATFORM, "ig-square", {**cat.PLATFORM["ig-square"], "max_bytes": 500, "max_bytes_animated": 500})
    out = make(COVER, box, tmp_path, "ig-square")
    assert out.over_limit and (out.width, out.height) == (1080, 1080)
    out.path.unlink()
    assert make(COVER, box, tmp_path, "ig-square", motion=SHAKE).over_limit


def test_noise_as_a_large_jpeg(box, tmp_path):
    """Pillow's buffer was too small for this one."""
    recipe = {"size": {"width": 1400, "height": 1400}, "layers": [{"type": "picture", "asset": "noise"}], "effects": [{"id": "grain", "amount": 1}]}
    assert make(recipe, box, tmp_path, format="jpg").bytes > 300_000


def test_a_broken_encoder_leaves_nothing(box, tmp_path, monkeypatch):
    monkeypatch.setattr(encode, "run_ffmpeg", lambda *a, **k: (_ for _ in ()).throw(Invalid("broken")))
    with pytest.raises(Invalid):
        encode.render(normalise({**COVER, "motion": SHAKE}), box, tmp_path, None, "mp4")
    assert not list(tmp_path.iterdir())


def test_a_gif_keeps_its_length(box, tmp_path):
    source = opened(gif())
    out = make({"layers": [{"type": "picture", "asset": "moving"}]}, box, tmp_path)
    assert out.format == "gif" and out.seconds == pytest.approx(source.n_frames * 0.1, abs=0.05)
    subprocess.run(["ffprobe", "-v", "error", str(out.path)], check=True)


def test_a_gif_in_its_own_shape_is_light_enough_to_send(box, tmp_path):
    recipe = {"layers": [{"type": "picture"}, WORDS]}
    out = make(recipe, box, tmp_path, "original", "gif", SHAKE)
    assert max(out.width, out.height) == encode.GIF_SIDE == max(opened(out.path).size)
    out.path.unlink()
    exact = make({**recipe, "size": {"width": 900, "height": 760}}, box, tmp_path, None, "gif", SHAKE)
    assert (exact.width, exact.height) == (900, 760), "a size someone typed is kept"
