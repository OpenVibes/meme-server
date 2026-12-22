"""Takes the README's pictures from a running demo:  python docs/screenshots/shoot.py http://127.0.0.1:8741"""
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

base, out = sys.argv[1], Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    c = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    api = {"headers": {"X-Meme": "1"}}
    c.request.post(f"{base}/api/v1/auth/login", data={"email": "demo@example.com", "password": "demo-password-1"}, **api)
    link = c.request.post(f"{base}/api/v1/memes/toast-medium-well/link", **api).json()["url"]
    g = c.new_page()

    def shot(name: str, wait: int = 2500) -> None:
        g.wait_for_timeout(wait)
        Image.open(io.BytesIO(g.screenshot())).convert("RGB").resize((1920, 1200), Image.LANCZOS).save(out / f"{name}.webp", quality=86, method=6)
        print(name)

    for name, path in (("shelf", "/app/"), ("page", "/app/#/m/duck-with-a-plan"), ("studio", "/app/#/m/fully-loafed/studio"), ("public", "/p/" + link.rsplit("/", 1)[1])):
        g.goto("about:blank")
        g.goto(base + path)
        shot(name)
    g.goto("about:blank")
    g.goto(base + "/app/#/m/potato-ships-on-friday/serve")
    shot("serve", 5000)
    b.close()
