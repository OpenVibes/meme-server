import json

import numpy as np
import pytest
from conftest import png
from drawing import COVER, CUT, WORDS, Box, opened, scene

from meme_server import catalogue as cat
from meme_server.draw.stickers import DRAWN


@pytest.fixture(scope="module")
def box(tmp_path_factory):
    return Box(tmp_path_factory.mktemp("box"))


@pytest.mark.parametrize("effect", [e["id"] for e in cat.EFFECTS])
def test_every_effect_draws_on_the_picture_and_on_the_whole(box, tmp_path, effect):
    before = scene(COVER, box, tmp_path).frame()
    for amount in (0, 0.5, 1):
        e = [{"id": effect, "amount": amount}]
        px = scene({**COVER, "effects": e}, box, tmp_path).frame()
        assert px.shape == before.shape and px.dtype == np.uint8 and px[..., 3].min() == 255
        if amount == 1:
            assert np.abs(px.astype(int) - before).mean() > 1, "nothing changed"
    # On one layer, the shape of a cutout is what stays.
    alone = {"size": {"platform": "tg-sticker"}, "background": {"kind": "transparent"}}
    px = scene({**alone, "layers": [{"type": "picture", "asset": "cutout", "effects": [{"id": effect}]}]}, box, tmp_path).frame()
    assert px[..., 3].min() == 0 and px[..., 3].max() == 255
    assert (px[..., :3] <= px[..., 3:]).all(), "colour outside the shape"


@pytest.mark.parametrize("kind", cat.BACKGROUNDS)
def test_backgrounds(box, tmp_path, kind):
    r = {**CUT, "background": {"kind": kind, "color": "#102030"}}
    px = scene(r, box, tmp_path).frame()
    assert px[..., 3].min() == 255  # a feed post has no holes
    clear = scene(r, box, tmp_path, platform="tg-sticker").frame()
    assert (clear[..., 3].min() == 0) == (kind in ("none", "transparent"))
    if kind == "color":
        assert tuple(px[1, 1, :3]) == (0x10, 0x20, 0x30)


@pytest.mark.parametrize("pattern", [p["id"] for p in cat.PATTERNS])
def test_patterns(box, tmp_path, pattern):
    px = scene({"size": {"width": 200, "height": 120}, "layers": [], "background": {"kind": "pattern", "pattern": pattern}}, box, tmp_path).frame()
    assert px[..., 3].min() == 255 and px[..., :3].reshape(-1, 3).std(0).max() > 2


@pytest.mark.parametrize("style", [s["id"] for s in cat.TEXT_STYLES])
def test_text_styles(box, tmp_path, style):
    for text in ("When the fix works", "जब मम्मी पूछें खाना खाया", "one 😂 emoji\nand a line", "Loooooooooooooooooooooooooooooooooooooooong"):
        white = {"size": {"width": 300, "height": 200}, "layers": [], "background": {"kind": "color", "color": "#FFFFFF"}}
        s = scene({**white, "layers": [{"type": "text", "text": text, "style": style, "y": 0.5}]}, box, tmp_path, 300)
        assert (s.frame()[..., :3].min(2) < 215).sum() > 40, f"{text} can't be seen on white"
        handle = s.handles()[0]
        assert abs(handle["y"] - 0.5) < 0.2 and 0.1 < handle["w"] <= 1.02 and handle["h"] > 0.03


def test_every_font_and_sticker(box, tmp_path):
    seen = set()
    for font in cat.FONTS:
        layer = {"type": "text", "text": "Gravy 42", "font": font["id"], "y": 0.5}
        px = scene({"size": {"width": 300, "height": 160}, "layers": [layer], "background": {"kind": "color"}}, box, tmp_path, 300).frame()
        seen.add(px.tobytes())
    assert len(seen) == len(cat.FONTS)
    blank = scene({"size": {"width": 64, "height": 64}, "layers": [], "background": {"kind": "color"}}, box, tmp_path).frame()
    for sticker in [*DRAWN, *cat.EMOJI_STICKERS]:
        px = scene({"size": {"width": 64, "height": 64}, "background": {"kind": "color"}, "layers": [{"type": "sticker", "sticker": sticker, "w": 0.8}]}, box, tmp_path).frame()
        assert (px != blank).any(2).mean() > 0.1, sticker


def test_coloured_caption_bars(box, tmp_path):
    r = {"size": {"platform": "original", "bars": {"top": 0.3, "bottom": 0.1, "color": "#204060"}}}
    s = scene(r, box, tmp_path, 400)
    px = s.frame()
    assert px.shape[0] / px.shape[1] == pytest.approx(260 * 1.4 / 320, abs=0.02)
    assert tuple(px[4, 4]) == tuple(px[-4, 4]) == (0x20, 0x40, 0x60, 255) and tuple(px[-4, 4]) != tuple(px[px.shape[0] // 2, 4])
    assert s.handles()[0]["y"] == pytest.approx((0.3 + 0.5) / 1.4, abs=0.01)


def test_crop_flip_rotate_outline_shadow(box, tmp_path):
    clear = {"size": {"platform": "tg-sticker"}, "background": {"kind": "transparent"}}

    def draw(**layer):
        return scene({**clear, "layers": [{"type": "picture", "asset": "cutout", "w": 0.6, **layer}]}, box, tmp_path, 200).frame().astype(int)

    plain = draw()
    assert (draw(outline={"color": "#00FF00", "width": 0.05})[..., 3] > 200).sum() > (plain[..., 3] > 200).sum() * 1.1
    assert (draw(shadow=True)[..., 3] > 10).sum() > (plain[..., 3] > 10).sum()
    assert np.abs(draw(flip=True) - plain[:, ::-1]).mean() < 1 < np.abs(draw(flip=True) - plain).max()
    half = draw(crop={"x": 0, "y": 0, "w": 0.5, "h": 1})  # half of it, twice as large each way
    assert (half[..., 3] > 200).sum() == pytest.approx(2 * (plain[..., 3] > 200).sum(), rel=0.05)
    assert np.abs(draw(rotate=180)[..., 3] - plain[..., 3]).mean() > 1 and np.abs(draw(rotate=360) - plain).mean() < 1
    assert draw(opacity=0.5)[..., 3].max() == pytest.approx(128, abs=2)


def test_the_layout_a_client_draws_its_handles_from(api):
    """X-Layers are fractions of the finished canvas, also inside a platform's safe area."""
    m = api.settle(api.add()["id"])
    recipe = {"layers": [{"id": "pic", "type": "picture"}, {**WORDS, "id": "top", "rotate": 5}]}
    r = api("POST", f"/memes/{m['id']}/preview", json={"recipe": recipe, "platform": "ig-story", "max": 300})
    im = opened(r.content)
    assert max(im.size) == 300 and r.headers["x-canvas"] == "1080x1920"
    pic, top = json.loads(r.headers["x-layers"])
    assert (pic["id"], pic["x"], pic["w"], top["id"], top["rotate"]) == ("pic", 0.5, pytest.approx(1, abs=0.01), "top", 5)
    assert pic["h"] == pytest.approx(1080 * 260 / 320 / 1920, abs=0.01)
    safe = cat.PLATFORM["ig-story"]["safe"]
    assert pic["y"] - pic["h"] / 2 >= safe["top"] - 0.001 and pic["y"] + pic["h"] / 2 <= 1 - safe["bottom"] + 0.001
    assert pic["y"] - pic["h"] / 2 < top["y"] < pic["y"]
    # The same recipe in its own shape.
    r = api("POST", f"/memes/{m['id']}/preview", json={"recipe": recipe})
    pic, top = json.loads(r.headers["x-layers"])
    assert (pic["x"], pic["y"], pic["w"], pic["h"]) == (0.5, 0.5, 1, 1) and top["y"] == 0.12


def test_previews_move_and_stand_still(api):
    m = api.settle(api.add()["id"])
    body = {"recipe": {"motion": {"id": "bounce", "seconds": 1, "amount": 1}}, "max": 120}
    moving = opened(api("POST", f"/memes/{m['id']}/preview", json={**body, "animated": True}).content)
    assert moving.n_frames == 12 and moving.info["loop"] == 0
    a, b = (opened(api("POST", f"/memes/{m['id']}/preview", json={**body, "at": at}).content) for at in (0, 0.5))
    assert getattr(a, "n_frames", 1) == 1 and a.tobytes() != b.tobytes()


def test_an_emoji_sent_to_a_chat_is_not_the_size_of_an_emoji(box, tmp_path):
    small = {"size": {"platform": "discord-emoji"}, "layers": [{"type": "picture", "asset": "original"}, WORDS]}
    for free in ("wa-chat", "original"):
        px = scene(small, box, tmp_path, 2160, platform=free).frame()
        assert px.shape[:2] == (1080, 1080), free
    assert scene(small, box, tmp_path, 2160, platform="discord-emoji").frame().shape[:2] == (128, 128)
    # A size somebody typed is what they get.
    typed = {**small, "size": {"width": 200, "height": 100}}
    assert scene(typed, box, tmp_path, 2160, platform="wa-chat").frame().shape[:2] == (100, 200)


@pytest.mark.parametrize("fmt, holes", [("png", True), ("webp", True), ("gif", True), ("webm", True), ("jpg", False), ("mp4", False)])
def test_a_transparent_ground_at_any_size(api, fmt, holes):
    m = api.settle(api.add()["id"])
    recipe = {"size": {"width": 160, "height": 160}, "background": {"kind": "transparent"}, "layers": [{"type": "picture", "asset": "cutout"}]}
    v = api.make(m["id"], "versions", {"recipe": recipe, "format": fmt})["result"]["version_ids"][0]
    v = api("GET", f"/memes/{m['id']}/versions")[0]
    assert (v["width"], v["height"], v["format"]) == (160, 160, fmt)
    im = opened(api("GET", v["urls"]["file" if fmt not in ("webm", "mp4") else "poster"]).content).convert("RGBA")
    if fmt != "webm":
        assert im.getpixel((2, 2)) == ((im.getpixel((2, 2))[:3] + (0,)) if holes else (255, 255, 255, 255))
    if fmt == "png":
        shown = opened(api("POST", f"/memes/{m['id']}/preview", json={"recipe": recipe}).content).convert("RGBA")
        assert shown.getpixel((2, 2))[3] == 0
        there = opened(api("POST", f"/memes/{m['id']}/preview", json={"recipe": recipe, "platform": "ig-square"}).content).convert("RGBA")
        assert there.getpixel((2, 2)) == (255, 255, 255, 255)
        # No ground at all still means a soft copy of the picture, so nobody gets holes they didn't ask for.
        soft = {**recipe, "background": {"kind": "none"}}
        assert opened(api("POST", f"/memes/{m['id']}/preview", json={"recipe": soft}).content).convert("RGBA").getextrema()[3][0] == 255


def test_a_see_through_upload_stays_so(api):
    m = api.settle(api.add(png(mode="RGBA"))["id"])
    assert m["transparent"]
    api.make(m["id"], "versions", {"format": "png"})
    v = api("GET", f"/memes/{m['id']}/versions")[0]
    assert opened(api("GET", v["urls"]["file"]).content).convert("RGBA").getpixel((2, 2))[3] == 0
