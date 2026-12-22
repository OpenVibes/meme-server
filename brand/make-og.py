"""Draws site/assets/og.jpg, the picture links to the site show: the page's own opening, without its buttons."""
import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).parent.parent / "site"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(SITE)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    g = b.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=2)
    g.goto(f"http://127.0.0.1:{srv.server_address[1]}/")
    g.add_style_tag(content=".nav,.tray,.hint,.actions,.skip{display:none!important}.hero{height:630px!important;min-height:0!important}"
                            ".hero-text{top:64px!important}.hero-text .lede{font-size:25px!important;max-width:17em!important}")
    g.wait_for_timeout(1500)
    g.screenshot(path=str(SITE / "assets/og.png"), clip={"x": 0, "y": 0, "width": 1200, "height": 630})
    b.close()
from PIL import Image  # noqa: E402

im = Image.open(SITE / "assets/og.png").convert("RGB").resize((1200, 630), Image.LANCZOS)
im.save(SITE / "assets/og.jpg", quality=88, optimize=True)
(SITE / "assets/og.png").unlink()
