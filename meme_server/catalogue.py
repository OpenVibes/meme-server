"""Everything the pickers offer: platforms and their limits, effects, motions, fonts, text styles, patterns."""

from __future__ import annotations

from typing import Any

MB = 1_000_000
KB = 1_000


def _platform(
    id: str,
    name: str,
    group: str,
    size: tuple[int, int] | None,
    formats: list[str],
    animated: str | None,
    max_bytes: int | None,
    hint: str,
    *,
    seconds: tuple[float | None, float | None] = (None, None),
    transparent: bool = False,
    safe: tuple[float, float, float, float] = (0, 0, 0, 0),
    max_bytes_animated: int | None = None,
    max_fps: int = 24,
    max_frames: int | None = None,
) -> dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "group": group,
        "width": size[0] if size else None,
        "height": size[1] if size else None,
        "formats": formats,
        "animated": animated,
        "max_bytes": max_bytes,
        "max_bytes_animated": max_bytes_animated or max_bytes,
        "max_seconds": seconds[1],
        "min_seconds": seconds[0],
        "max_fps": max_fps,
        "max_frames": max_frames,
        "transparent": transparent,
        "safe": dict(zip(("top", "bottom", "left", "right"), safe)),
        "hint": hint,
    }


STILL = ["jpg", "png"]
STORY = (0.13, 0.18, 0, 0)

PLATFORMS = [
    _platform(
        "original", "Its own shape", "Files", None, ["png", "jpg", "webp"], "gif", None,
        "The picture as it is, for keeping or for anywhere that takes any shape.", transparent=True,
    ),
    _platform(
        "wa-chat", "WhatsApp chat", "WhatsApp", None, STILL, "mp4", 16 * MB,
        "Keeps its own shape; moving ones go as a short video that loops.", seconds=(None, 180),
    ),
    _platform(
        "wa-sticker", "WhatsApp sticker", "WhatsApp", (512, 512), ["webp"], "webp", 100 * KB,
        "A cutout works best: WhatsApp shows stickers without a frame.", seconds=(None, 10),
        transparent=True, max_bytes_animated=500 * KB, safe=(0.03, 0.03, 0.03, 0.03),
    ),
    _platform(
        "wa-status", "WhatsApp status", "WhatsApp", (1080, 1920), STILL, "mp4", 16 * MB,
        "Full screen; the name sits on top and the reply box at the bottom.", seconds=(3, 60), safe=STORY,
    ),
    _platform(
        "ig-post", "Instagram post", "Instagram", (1080, 1350), STILL, "mp4", 8 * MB,
        "4:5 takes more of the feed than a square.", seconds=(3, 60), max_bytes_animated=100 * MB,
    ),
    _platform(
        "ig-square", "Instagram square", "Instagram", (1080, 1080), STILL, "mp4", 8 * MB,
        "The classic square.", seconds=(3, 60), max_bytes_animated=100 * MB,
    ),
    _platform(
        "ig-story", "Instagram story", "Instagram", (1080, 1920), STILL, "mp4", 8 * MB,
        "Full screen; the top and bottom are covered by Instagram's own buttons.", seconds=(3, 60),
        safe=STORY, max_bytes_animated=100 * MB,
    ),
    _platform(
        "x-post", "X post", "X", None, STILL, "mp4", 5 * MB,
        "Keeps its own shape; the timeline trims only very tall pictures.", seconds=(0.5, 140),
        max_bytes_animated=512 * MB,
    ),
    _platform(
        "fb-post", "Facebook post", "Facebook", (1080, 1350), STILL, "mp4", 10 * MB,
        "4:5 takes the most room in the feed.", seconds=(1, 240), max_bytes_animated=1000 * MB,
    ),
    _platform(
        "reddit", "Reddit post", "Reddit", None, STILL, "mp4", 20 * MB,
        "Any shape; very tall pictures are folded until someone opens them.", seconds=(2, 900),
        max_bytes_animated=1000 * MB,
    ),
    _platform(
        "discord", "Discord message", "Discord", None, ["png", "jpg", "webp"], "gif", 10 * MB,
        "GIFs play by themselves; 10 MB is the limit without Nitro.",
    ),
    _platform(
        "discord-emoji", "Discord emoji", "Discord", (128, 128), ["png"], "gif", 256 * KB,
        "Shown tiny, so one face beats a whole scene.", transparent=True,
    ),
    _platform(
        "slack-emoji", "Slack emoji", "Slack", (128, 128), ["png"], "gif", 128 * KB,
        "Shown tiny; moving ones can have 50 frames at most.", transparent=True, max_frames=50,
    ),
    _platform(
        "tg-sticker", "Telegram sticker", "Telegram", (512, 512), ["webp", "png"], None, 512 * KB,
        "Send it to the Stickers bot; a moving one goes as a Telegram video sticker.", transparent=True,
        safe=(0.02, 0.02, 0.02, 0.02),
    ),
    _platform(
        "tg-video-sticker", "Telegram video sticker", "Telegram", (512, 512), ["webm"], "webm", 256 * KB,
        "Three seconds at most, without sound.", seconds=(None, 3), transparent=True, max_fps=30,
        safe=(0.02, 0.02, 0.02, 0.02),
    ),
    _platform(
        "snap", "Snapchat", "Snapchat", (1080, 1920), STILL, "mp4", 5 * MB,
        "Full screen; keep the words away from the top and bottom.", seconds=(3, 60),
        safe=(0.14, 0.17, 0, 0), max_bytes_animated=32 * MB,
    ),
    _platform(
        "tiktok", "TikTok", "TikTok", (1080, 1920), STILL, "mp4", 20 * MB,
        "The buttons cover the right side and the caption covers the bottom.", seconds=(3, 60),
        safe=(0.08, 0.2, 0.0, 0.12), max_bytes_animated=280 * MB,
    ),
    _platform(
        "yt-thumb", "YouTube thumbnail", "YouTube", (1280, 720), STILL, None, 2 * MB,
        "16:9; the length of the video covers the bottom right corner.",
    ),
    _platform(
        "linkedin", "LinkedIn post", "LinkedIn", (1200, 1200), STILL, "mp4", 5 * MB,
        "Square reads well on phones and desks.", seconds=(3, 600), max_bytes_animated=75 * MB,
    ),
    _platform(
        "pinterest", "Pinterest pin", "Pinterest", (1000, 1500), STILL, "mp4", 20 * MB,
        "2:3, as tall as a pin gets before it is cut.", seconds=(4, 900), max_bytes_animated=1000 * MB,
    ),
]
PLATFORM = {p["id"]: p for p in PLATFORMS}
STICKER_PLATFORMS = {"wa-sticker", "tg-sticker", "tg-video-sticker", "discord-emoji", "slack-emoji"}

EFFECTS = [
    {"id": id, "name": name, "group": group, "amount": amount}
    for id, name, group, amount in [
        ("deepfry", "Deep fried", "Loud", 0.6),
        ("morejpeg", "Needs more JPEG", "Loud", 0.6),
        ("saturate", "Too much colour", "Loud", 0.5),
        ("glitch", "Glitch", "Loud", 0.5),
        ("vhs", "VHS tape", "Retro", 0.6),
        ("crt", "Old television", "Retro", 0.6),
        ("scanlines", "Scan lines", "Retro", 0.5),
        ("grain", "Film grain", "Retro", 0.5),
        ("pixel", "Pixels", "Retro", 0.4),
        ("comic", "Comic book", "Print", 0.6),
        ("halftone", "Newspaper dots", "Print", 0.5),
        ("posterize", "Poster", "Print", 0.6),
        ("bulge", "Big nose", "Warp", 0.5),
        ("pinch", "Tiny face", "Warp", 0.5),
        ("swirl", "Swirl", "Warp", 0.4),
        ("wave", "Wavy", "Warp", 0.4),
        ("mirror", "Mirror", "Warp", 0.5),
        ("sepia", "Sepia", "Colour", 0.8),
        ("noir", "Black and white", "Colour", 0.7),
        ("invert", "Negative", "Colour", 1.0),
        ("thermal", "Heat camera", "Colour", 0.9),
        ("duotone", "Two colours", "Colour", 0.9),
        ("vignette", "Dark corners", "Focus", 0.5),
        ("blur", "Blur", "Focus", 0.3),
        ("sharpen", "Crunchy sharp", "Focus", 0.5),
        ("glow", "Dreamy glow", "Focus", 0.5),
    ]
]
DUOTONE = "#2B1055", "#FFD36E"
for _e in EFFECTS:
    if _e["id"] == "duotone":
        _e["colors"] = list(DUOTONE)
EFFECT = {e["id"]: e for e in EFFECTS}

ANY = ["picture", "text", "all"]
OVER = ["picture", "all"]
MOTIONS = [
    {"id": id, "name": name, "needs_model": id == "depth", "targets": targets, "seconds": seconds, "amount": amount}
    for id, name, targets, seconds, amount in [
        ("shake", "Shake", ANY, 1.0, 0.5),
        ("bounce", "Bounce", ANY, 0.8, 0.5),
        ("pulse", "Heartbeat", ANY, 1.0, 0.5),
        ("zoompunch", "Zoom punch", ANY, 1.6, 0.5),
        ("spin", "Spin", ANY, 2.0, 0.5),
        ("swing", "Swing", ANY, 1.8, 0.5),
        ("wobble", "Jelly", ANY, 1.2, 0.5),
        ("float", "Float", ANY, 3.0, 0.5),
        ("slide", "Drive by", ANY, 2.4, 0.5),
        ("pop", "Pop in", ANY, 2.0, 0.5),
        ("boil", "Boiling lines", ["picture", "text", "all"], 1.0, 0.5),
        ("glitch", "Glitch", ["all", "picture", "text"], 2.0, 0.5),
        ("vhs", "Worn tape", ["all", "picture"], 2.0, 0.5),
        ("rainbow", "Rainbow", ANY, 2.0, 0.6),
        ("steam", "Steam", OVER, 3.0, 0.5),
        ("confetti", "Confetti", ["all", "picture"], 3.0, 0.5),
        ("sparkle", "Sparkle", OVER, 2.0, 0.5),
        ("speedlines", "Speed lines", OVER, 1.0, 0.5),
        ("snow", "Snow", OVER, 4.0, 0.5),
        ("typewriter", "Typewriter", ["text"], 3.0, 0.5),
        ("wordpop", "Word by word", ["text"], 2.4, 0.5),
        ("depth", "3D sway", ["picture"], 3.0, 0.5),
    ]
]
MOTION = {m["id"]: m for m in MOTIONS}

FONTS = [
    {"id": id, "name": name, "scripts": scripts, "file": "/fonts/" + file}
    for id, name, scripts, file in [
        ("anton", "Anton", ["latin"], "Anton-Regular.ttf"),
        ("bangers", "Bangers", ["latin"], "Bangers-Regular.ttf"),
        ("comic", "Comic Neue", ["latin"], "ComicNeue-Bold.ttf"),
        ("fredoka", "Fredoka", ["latin"], "Fredoka.ttf"),
        ("marker", "Permanent Marker", ["latin"], "PermanentMarker-Regular.ttf"),
        ("baloo", "Baloo", ["latin", "devanagari"], "Baloo2.ttf"),
        ("pixel", "Pixelify", ["latin"], "PixelifySans.ttf"),
        ("inter", "Inter", ["latin"], "Inter.ttf"),
    ]
]
FONT = {f["id"]: f for f in FONTS}

# The defaults a client should set when someone picks the style.
TEXT_STYLES = [
    {
        "id": id,
        "name": name,
        "defaults": {
            "font": font, "color": color, "stroke": stroke, "stroke_width": width, "box": box, "upper": upper, "size": size,
            "w": 1.0 if id == "bar" else 0.92,
        },
    }
    for id, name, font, color, stroke, width, box, upper, size in [
        ("classic", "Classic", "anton", "#FFFFFF", "#000000", 0.08, "#FFFFFF", True, 0.09),
        ("bar", "Caption bar", "inter", "#111111", "#000000", 0.0, "#FFFFFF", False, 0.055),
        ("bubble", "Speech bubble", "comic", "#111111", "#1A1210", 0.08, "#FFFFFF", False, 0.055),
        ("label", "Label", "fredoka", "#FFFFFF", "#000000", 0.0, "#E5484D", False, 0.055),
        ("plain", "Plain", "fredoka", "#FFFFFF", "#000000", 0.0, "#FFFFFF", False, 0.07),
        ("neon", "Neon", "fredoka", "#FF5FA2", "#000000", 0.0, "#FFFFFF", False, 0.09),
    ]
]
TEXT_STYLE = {s["id"]: s for s in TEXT_STYLES}

PATTERNS = [
    {"id": id, "name": name, "color": color, "color2": color2}
    for id, name, color, color2 in [
        ("dots", "Dots", "#F2A59D", "#FFC9BE"),
        ("checks", "Checks", "#F7D9D3", "#F2A59D"),
        ("rays", "Rays", "#FFD25E", "#FFB347"),
        ("stripes", "Stripes", "#7FC8C2", "#9ADAD3"),
        ("noodles", "Noodles", "#C9542E", "#FFE08A"),
        ("paper", "Paper", "#F3EBDD", "#CBB99B"),
        ("halftone", "Halftone", "#FFE08A", "#F2796B"),
        ("hearts", "Hearts", "#FFC7D1", "#F2849A"),
    ]
]
PATTERN = {p["id"]: p for p in PATTERNS}
BACKGROUNDS = ["none", "color", "gradient", "blur", "pattern", "picture", "transparent"]

EMOJI_STICKERS = list("😂🤣💀😭🥹😎🤡👀🔥💯🙃🫠😤🤯👍🙏💅✨❤💔🍜🚨🏆👑")
