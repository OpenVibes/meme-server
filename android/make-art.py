#!/usr/bin/env python3
"""Turns the brand SVGs into Android vector drawables, and Lucide's SVGs (ISC) into ui/Icons.kt.

  ./make-art.py brand                 ../brand/*.svg -> app/src/main/res/drawable/
  ./make-art.py icons <lucide-static> <lucide-static>/icons/*.svg -> app/src/main/java/.../ui/Icons.kt
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "app/src/main/res"
ICONS_KT = HERE / "app/src/main/java/com/openvibes/memeserver/ui/Icons.kt"

ICONS = {
    "Shelf": "layout-grid", "Friends": "users", "Person": "user", "Settings": "settings", "Add": "plus", "Close": "x", "Check": "check",
    "Search": "search", "Filter": "sliders-horizontal", "Heart": "heart", "Back": "arrow-left", "Next": "chevron-right", "Down": "chevron-down",
    "More": "ellipsis", "Share": "share-2", "Link": "link", "Trash": "trash-2", "Undo": "undo-2", "Redo": "redo-2", "Reset": "rotate-ccw",
    "Text": "type", "Picture": "image", "Background": "paint-bucket", "Sticker": "sticker", "Effects": "wand", "Move": "clapperboard", "Size": "ratio",
    "Serve": "hand-platter", "Remix": "shapes", "Cut": "scissors", "Bigger": "maximize-2", "Erase": "eraser", "Flip": "flip-horizontal-2",
    "Crop": "crop", "Idea": "lightbulb", "Play": "play", "Pause": "pause", "Save": "download", "File": "file-down", "Copy": "copy",
    "Edit": "pencil", "Key": "key-round", "Models": "cpu", "Activity": "history", "Bell": "bell", "Alert": "circle-alert", "Offline": "wifi-off",
    "Refresh": "refresh-cw", "SignOut": "log-out", "Server": "server", "Clock": "clock", "Tag": "tag", "Quote": "quote", "AddPicture": "image-plus",
    "Film": "film", "Left": "align-left", "Center": "align-center", "Right": "align-right", "Upper": "case-upper", "Turn": "rotate-cw",
    "Front": "bring-to-front", "Behind": "send-to-back", "Shadow": "blend", "Chat": "message-circle", "Shuffle": "shuffle", "Phone": "smartphone",
    "Paste": "clipboard", "Outline": "square-dashed", "Corner": "radius",
}


def num(v):
    return f"{float(v):.3f}".rstrip("0").rstrip(".")


def ellipse(cx, cy, rx, ry):
    cx, cy, rx, ry = map(float, (cx, cy, rx, ry))
    return (f"M{num(cx - rx)} {num(cy)}a{num(rx)} {num(ry)} 0 1 0 {num(2 * rx)} 0"
            f"a{num(rx)} {num(ry)} 0 1 0 {num(-2 * rx)} 0Z")


def rect(x, y, w, h, r):
    x, y, w, h, r = map(float, (x, y, w, h, r))
    if r == 0:
        return f"M{num(x)} {num(y)}h{num(w)}v{num(h)}h{num(-w)}Z"
    r = min(r, w / 2, h / 2)
    a = f"a{num(r)} {num(r)} 0 0 1"
    return (f"M{num(x + r)} {num(y)}h{num(w - 2 * r)}{a} {num(r)} {num(r)}v{num(h - 2 * r)}{a} {num(-r)} {num(r)}"
            f"h{num(2 * r - w)}{a} {num(-r)} {num(-r)}v{num(2 * r - h)}{a} {num(r)} {num(-r)}Z")


def outline(el):
    """The element as path data, or None if it isn't a shape."""
    tag, g = el.tag.split("}")[-1], el.get
    if tag == "path":
        return g("d")
    if tag == "circle":
        return ellipse(g("cx"), g("cy"), g("r"), g("r"))
    if tag == "ellipse":
        return ellipse(g("cx"), g("cy"), g("rx"), g("ry"))
    if tag == "rect":
        return rect(g("x", "0"), g("y", "0"), g("width"), g("height"), g("rx") or g("ry") or "0")
    if tag == "line":
        return f"M{g('x1')} {g('y1')}L{g('x2')} {g('y2')}"
    if tag in ("polyline", "polygon"):
        pts = re.findall(r"-?[\d.]+", g("points"))
        pairs = [f"{a} {b}" for a, b in zip(pts[::2], pts[1::2])]
        return "M" + "L".join(pairs) + ("Z" if tag == "polygon" else "")
    return None


def color(v):
    if len(v) == 4:
        v = "#" + "".join(c * 2 for c in v[1:])
    return v.upper()


PASSED_DOWN = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin")


def walk(el, style, alpha, depth, out):
    pad = "    " * depth
    style = {**style, **{k: el.get(k) for k in PASSED_DOWN if el.get(k)}}
    alpha *= float(el.get("opacity", 1))
    d = outline(el)
    if d:
        attrs = [f'android:pathData="{d}"']
        if style.get("fill", "#000000") != "none":
            attrs.append(f'android:fillColor="{color(style.get("fill", "#000000"))}"')
            if alpha < 1:
                attrs.append(f'android:fillAlpha="{num(alpha)}"')
        if style.get("stroke", "none") != "none":
            attrs += [f'android:strokeColor="{color(style["stroke"])}"', f'android:strokeWidth="{style.get("stroke-width", "1")}"',
                      f'android:strokeLineCap="{style.get("stroke-linecap", "butt")}"', f'android:strokeLineJoin="{style.get("stroke-linejoin", "miter")}"']
            if alpha < 1:
                attrs.append(f'android:strokeAlpha="{num(alpha)}"')
        out.append(f"{pad}<path " + " ".join(attrs) + " />")
        return
    move = el.get("transform")
    attrs = []
    if move:
        for name, args in re.findall(r"(\w+)\(([^)]*)\)", move):
            v = [float(x) for x in re.findall(r"-?[\d.]+", args)]
            if name == "translate":
                attrs += [f'android:translateX="{num(v[0])}"', f'android:translateY="{num(v[1] if len(v) > 1 else 0)}"']
            elif name == "scale":
                attrs += [f'android:scaleX="{num(v[0])}"', f'android:scaleY="{num(v[-1])}"']
            elif name == "rotate":
                attrs += [f'android:rotation="{num(v[0])}"']
                if len(v) == 3:
                    attrs += [f'android:pivotX="{num(v[1])}"', f'android:pivotY="{num(v[2])}"']
            else:
                raise SystemExit(f"transform {name} isn't handled")
        out.append(f"{pad}<group " + " ".join(attrs) + ">")
    for child in el:
        walk(child, style, alpha, depth + (1 if move else 0), out)
    if move:
        out.append(f"{pad}</group>")


def drawable(svg, name, dp, box=None):
    """[box] overrides the drawing's own view box."""
    root = ET.parse(svg).getroot()
    x, y, w, h = box or [float(v) for v in root.get("viewBox").split()]
    out = []
    walk(root, {}, 1.0, 2, out)
    size_h = dp * h / w
    text = (f'<?xml version="1.0" encoding="utf-8"?>\n<!-- Made from brand/{Path(svg).name} by make-art.py. -->\n'
            f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n    android:width="{num(dp)}dp" android:height="{num(size_h)}dp"\n'
            f'    android:viewportWidth="{num(w)}" android:viewportHeight="{num(h)}">\n'
            f'    <group android:translateX="{num(-x)}" android:translateY="{num(-y)}">\n'
            + "\n".join(out) + "\n    </group>\n</vector>\n")
    (RES / "drawable" / f"{name}.xml").write_text(text)


def brand():
    src = HERE.parent / "brand"
    drawable(src / "slurp.svg", "slurp", 160)
    drawable(src / "slurp-empty.svg", "slurp_empty", 160)
    drawable(src / "icon-foreground.svg", "ic_launcher_foreground", 108)
    drawable(src / "icon-mono.svg", "ic_launcher_monochrome", 108)
    drawable(src / "icon-mono.svg", "ic_stat_meme", 24, box=(110, 150, 300, 300))


def absolute_start(d):
    """A leading `m` is absolute on its own but would be relative once paths are joined."""
    m = re.match(r"m\s*(-?[\d.]+)[\s,]*(-?[\d.]+)\s*(.*)$", d, re.S)
    if not m:
        return d
    rest = m[3]
    return f"M{m[1]} {m[2]}" + ("l" if re.match(r"[-\d.]", rest) else "") + rest


def icons(lucide):
    lines = []
    for name, file in ICONS.items():
        root = ET.parse(Path(lucide) / "icons" / f"{file}.svg").getroot()
        d = " ".join(absolute_start(outline(el)) for el in root if outline(el))
        lines.append(f'    val {name} by icon("{d}")')
        if name == "Heart":
            lines.append(f'    val HeartFull by icon("{d}", full = true)')
    ICONS_KT.write_text(
        "package com.openvibes.memeserver.ui\n\n"
        "import androidx.compose.ui.graphics.Color\nimport androidx.compose.ui.graphics.SolidColor\nimport androidx.compose.ui.graphics.StrokeCap\n"
        "import androidx.compose.ui.graphics.StrokeJoin\nimport androidx.compose.ui.graphics.vector.ImageVector\n"
        "import androidx.compose.ui.graphics.vector.PathParser\nimport androidx.compose.ui.unit.dp\n\n"
        "/** The app's one icon set: Lucide (ISC, assets/licenses), drawn a little thicker. Written by make-art.py. */\nobject Icons {\n"
        + "\n".join(lines) + "\n\n"
        "    private fun icon(d: String, full: Boolean = false) = lazy(LazyThreadSafetyMode.NONE) {\n"
        "        ImageVector.Builder(defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)\n"
        "            .addPath(\n"
        "                pathData = PathParser().parsePathString(d).toNodes(),\n"
        "                fill = if (full) SolidColor(Color.Black) else null,\n"
        "                stroke = SolidColor(Color.Black),\n"
        "                strokeLineWidth = 2.3f,\n"
        "                strokeLineCap = StrokeCap.Round,\n"
        "                strokeLineJoin = StrokeJoin.Round,\n"
        "            )\n"
        "            .build()\n"
        "    }\n}\n")
    (HERE / "app/src/main/assets/licenses/ISC-Lucide.txt").write_text((Path(lucide) / "LICENSE").read_text())


if __name__ == "__main__":
    if sys.argv[1:] == ["brand"]:
        brand()
    elif len(sys.argv) == 3 and sys.argv[1] == "icons":
        icons(sys.argv[2])
    else:
        sys.exit(__doc__)
