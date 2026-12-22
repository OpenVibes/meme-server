import copy

import pytest

from meme_server import catalogue as cat
from meme_server.db import Unprocessable
from meme_server.recipe import normalise


def test_empty_means_the_picture_itself():
    r = normalise({})
    assert r["size"] == {"platform": "original"} and r["motion"] is None and r["effects"] == [] and r["background"]["kind"] == "none"
    assert [(x["type"], x["asset"], x["x"], x["y"], x["w"]) for x in r["layers"]] == [("picture", "original", 0.5, 0.5, 1.0)]


def test_a_full_recipe_comes_back_the_same():
    r = normalise(
        {
            "v": 1,
            "size": {"width": 640, "height": 480},
            "background": {"kind": "gradient", "color": "#f2a59d", "angle": 45},
            "layers": [
                {"type": "picture", "asset": "cutout", "flip": True, "outline": {"color": "#ffffff", "width": 0.02}, "effects": ["deepfry"]},
                {"type": "text", "text": "HELLO", "style": "bubble", "tail": "right"},
                {"type": "sticker", "sticker": "😂", "rotate": -12},
            ],
            "effects": [{"id": "duotone", "color": "#112233"}],
            "motion": {"id": "shake", "target": "text", "loop": "pingpong"},
        }
    )
    assert normalise(copy.deepcopy(r)) == r
    assert r["background"]["color"] == "#F2A59D" and len({x["id"] for x in r["layers"]}) == 3
    assert r["layers"][0]["effects"][0]["amount"] == cat.EFFECT["deepfry"]["amount"]


@pytest.mark.parametrize(
    "recipe, field",
    [
        ("x", "recipe"),
        ({"v": 2}, "v"),
        ({"size": {"platform": "myspace"}}, "size.platform"),
        ({"size": {"width": 5000, "height": 100}}, "size.width"),
        ({"size": {"width": 500}}, "size"),
        ({"size": {"width": float("nan"), "height": 100}}, "size.width"),
        ({"layers": {}}, "layers"),
        ({"layers": [{"type": "picture"}] * 41}, "layers"),
        ({"layers": [{}]}, "layers[0].type"),
        ({"layers": [{"type": "video"}]}, "layers[0].type"),
        ({"layers": [{"type": "text", "text": "x" * 501}]}, "layers[0].text"),
        ({"layers": [{"type": "text", "text": 4}]}, "layers[0].text"),
        ({"layers": [{"type": "text", "font": "papyrus"}]}, "layers[0].font"),
        ({"layers": [{"type": "text", "color": "red"}]}, "layers[0].color"),
        ({"layers": [{"type": "text", "x": "left"}]}, "layers[0].x"),
        ({"layers": [{"type": "text", "upper": "yes"}]}, "layers[0].upper"),
        ({"layers": [{"type": "sticker", "sticker": "../../etc"}]}, "layers[0].sticker"),
        ({"layers": [{"type": "sticker"}]}, "layers[0].sticker"),
        ({"layers": [{"id": "a b<c>", "type": "picture"}]}, "layers[0].id"),
        ({"layers": [{"type": "picture", "crop": {"x": 1, "w": 1}}]}, "layers[0].crop"),
        ({"layers": [{"type": "picture", "effects": ["sparkles"]}]}, "layers[0].effects[0].id"),
        ({"effects": ["deepfry"] * 13}, "effects"),
        ({"effects": [{}]}, "effects[0].id"),
        ({"background": {"kind": "holographic"}}, "background.kind"),
        ({"background": {"kind": "pattern", "pattern": "plaid"}}, "background.pattern"),
        ({"motion": {"id": "teleport"}}, "motion.id"),
        ({"motion": {"id": "shake", "seconds": 60}}, "motion.seconds"),
        ({"motion": {"id": "shake", "fps": 0}}, "motion.fps"),
        ({"motion": {"id": "shake", "seconds": 8, "fps": 24}}, "motion.fps"),
        ({"motion": {"id": "shake", "seconds": True}}, "motion.seconds"),
    ],
)
def test_the_wrong_field_is_named(recipe, field):
    with pytest.raises(Unprocessable) as e:
        normalise(recipe)
    assert e.value.detail.startswith(field + ":"), e.value.detail
    assert e.value.status == 422


def test_kept_within_reason():
    r = normalise(
        {
            "layers": [{"id": "a", "type": "picture", "opacity": 7, "crop": {"x": 0.5, "w": 1}}, {"id": "a", "type": "text", "text": "a\r\nb"}],
            "effects": [{"id": "vhs", "amount": -4}],
            "motion": {"id": "typewriter", "target": "picture"},
        }
    )
    pic, text = r["layers"]
    assert pic["opacity"] == 1 and pic["crop"]["w"] == 0.5 and text["id"] != "a" and text["text"] == "a\nb"
    assert r["effects"][0]["amount"] == 0 and r["motion"]["target"] == "text"


def test_missing_assets(api):
    m = api.settle(api.add()["id"])
    for ref in ("ast_nope", "../original", "mem_x"):
        e = api("POST", f"/memes/{m['id']}/preview", 422, json={"recipe": {"layers": [{"type": "picture", "asset": ref}]}})
        assert e["detail"].startswith("layers[0].asset:")
    e = api("POST", f"/memes/{m['id']}/preview", 422, json={"recipe": {"background": {"kind": "picture", "asset": "ast_nope"}}})
    assert e["detail"].startswith("background.asset:")
    assert "platform" in api("POST", f"/memes/{m['id']}/preview", 422, json={"platform": "myspace"})["detail"]
    api("POST", f"/memes/{m['id']}/versions", 422, json={"format": "exe"})
    api("POST", f"/memes/{m['id']}/serve", 422, json={"platforms": []})
    api("POST", f"/memes/{m['id']}/serve", 422, json={"platforms": ["myspace"]})


def test_the_catalogue_is_whole(api):
    c = api("GET", "/catalogue")
    assert (len(c["platforms"]), len(c["effects"]), len(c["motions"])) == (20, 26, 22)
    for part in ("platforms", "effects", "motions", "fonts", "text_styles", "patterns", "stickers"):
        assert len({x["id"] for x in c[part]}) == len(c[part]) and all(x["name"] for x in c[part])
    for f in c["fonts"]:
        assert api.http.get(f["file"]).status_code == 200
    assert api.http.get("/fonts/secret.key").status_code == 404
    drawn = [s for s in c["stickers"] if s["url"]]
    assert drawn and api.raw("GET", drawn[0]["url"]).headers["content-type"] == "image/webp"
    normalise({"layers": [{"type": "sticker", "sticker": s["id"]} for s in c["stickers"][:40]]}, sticker_ids={s["id"] for s in drawn})
