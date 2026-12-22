"""Draws Slurp, the Meme Server mascot, and every icon size. Run: python brand/make-brand.py (needs Playwright + Chrome)."""
from pathlib import Path

HERE = Path(__file__).parent
PINK, DEEP, INK, NOODLE, NOODLE_D = "#F2A59D", "#E58A82", "#462B1C", "#FFE08A", "#F0C45C"
BOWL, BOWL_L, CREAM, GREEN, GREEN_D = "#2F211A", "#4A3529", "#FFF4E4", "#8CCB5E", "#5E9E3A"
BODY = "M86 446C52 286 126 92 302 86C482 82 556 292 514 446C500 520 424 546 300 546C178 546 102 520 86 446Z"


def noodle(d, w=15, line=9):
    return (f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="{w + line * 2}" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{d}" fill="none" stroke="{NOODLE}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')


def eye(x, y, look=(0, 0), r=38, sad=False):
    lid = f'<path d="M{x-46} {y-34}Q{x} {y-62} {x+46} {y-26}" fill="none" stroke="{INK}" stroke-width="13" stroke-linecap="round"/>' if sad else ""
    dx, dy = look
    return (f'<g class="eye"><ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r+4}" fill="{INK}"/>'
            f'<g class="shine"><circle cx="{x+10+dx}" cy="{y-14+dy}" r="15" fill="#fff"/><circle cx="{x-13+dx}" cy="{y+16+dy}" r="6.5" fill="#fff" opacity=".85"/></g></g>{lid}')


def sprout():
    return (f'<g class="sprout" stroke="{INK}" stroke-width="13" stroke-linejoin="round" stroke-linecap="round">'
            f'<path d="M300 92C292 62 262 40 226 40C232 74 262 96 300 92Z" fill="{GREEN_D}"/>'
            f'<path d="M300 92C300 52 326 22 366 16C370 58 342 92 300 92Z" fill="{GREEN}"/></g>')


def body(extra=""):
    return (f'<g class="body"><path d="{BODY}" fill="{PINK}"/>'
            f'<path d="M514 446C500 520 424 546 300 546C178 546 102 520 86 446C84 436 82 426 81 416C110 480 190 504 300 504C410 504 492 480 519 416C518 426 516 436 514 446Z" fill="{DEEP}" opacity=".55"/>'
            f'<path d="M150 190C172 152 200 132 232 122" fill="none" stroke="#fff" stroke-width="15" stroke-linecap="round" opacity=".5"/>'
            f'<path d="{BODY}" fill="none" stroke="{INK}" stroke-width="17" stroke-linejoin="round"/></g>'
            f'<g class="blush" fill="#E8695F" opacity=".5"><ellipse cx="136" cy="332" rx="40" ry="29"/><ellipse cx="464" cy="332" rx="40" ry="29"/></g>{extra}')


def bowl(full=True):
    pile = "" if not full else (
        f'<g class="pile">{noodle("M150 442C160 404 206 400 218 434", 15)}{noodle("M382 436C396 398 442 404 452 442", 15)}'
        f'{noodle("M196 442C210 398 262 396 276 438", 15)}{noodle("M322 438C338 394 390 398 404 442", 15)}{noodle("M252 442C268 410 332 410 348 442", 15)}'
        f'<g stroke="{INK}" stroke-width="10"><path d="M404 446C392 396 424 372 454 384C484 396 488 430 474 452Z" fill="#fff"/><circle cx="443" cy="420" r="18" fill="#FFB43C"/></g>'
        f'<g stroke="{INK}" stroke-width="7" fill="{GREEN}"><ellipse cx="172" cy="420" rx="16" ry="12"/><ellipse cx="172" cy="420" rx="5" ry="3.5" fill="{CREAM}" stroke-width="4"/></g></g>')
    leds = "".join(f'<circle class="led" cx="{x}" cy="506" r="7.5" fill="{c}"/>' for x, c in ((188, GREEN), (214, GREEN), (240, NOODLE)))
    vents = "".join(f'<path d="M{x} 494V518" stroke="{INK}" stroke-width="9" stroke-linecap="round" opacity=".9"/>' for x in range(306, 420, 20))
    return (f'{pile}<g class="bowl"><path d="M118 454H482C484 538 424 586 300 586C176 586 116 538 118 454Z" fill="{BOWL}" stroke="{INK}" stroke-width="17" stroke-linejoin="round"/>'
            f'<path d="M150 484H450C448 502 442 518 431 530H169C158 518 152 502 150 484Z" fill="{BOWL_L}"/>{leds}{vents}'
            f'<rect x="98" y="436" width="404" height="34" rx="17" fill="{CREAM}" stroke="{INK}" stroke-width="15"/></g>')


def strands():
    return ('<g class="strands">' + noodle("M278 322C260 352 292 372 276 398C266 416 280 430 276 446", 13)
            + noodle("M322 322C342 354 306 374 324 398C334 416 320 430 324 446", 13)
            + noodle("M300 320C286 350 314 370 300 396C290 414 306 428 300 446", 13) + "</g>")


def mouth():
    return (f'<g class="mouth"><ellipse cx="300" cy="318" rx="47" ry="29" fill="{INK}"/><path d="M268 330Q300 350 332 330Q318 318 300 318Q282 318 268 330Z" fill="#E8695F"/></g>')


def lips():
    return (f'<g class="lips" fill="none" stroke="{INK}" stroke-width="10" stroke-linecap="round"><path d="M240 304Q234 318 242 332"/><path d="M360 304Q366 318 358 332"/></g>')


def sticks():
    return (f'<g class="sticks" stroke-linecap="round"><g fill="none"><path d="M262 398L534 300" stroke="{INK}" stroke-width="27"/><path d="M262 398L534 300" stroke="#C9A27E" stroke-width="11"/>'
            f'<path d="M262 374L540 338" stroke="{INK}" stroke-width="27"/><path d="M262 374L540 338" stroke="#B4896A" stroke-width="11"/></g>'
            f'<path d="M452 372C440 338 462 306 492 312C524 318 534 356 516 382C500 404 462 402 452 372Z" fill="{PINK}" stroke="{INK}" stroke-width="15"/>'
            f'<path d="M462 340Q474 334 484 340" fill="none" stroke="{INK}" stroke-width="9"/></g>')


def crumbs():
    return f'<g class="crumbs" fill="{INK}"><circle cx="222" cy="352" r="6.5"/><circle cx="384" cy="300" r="6"/><circle cx="206" cy="378" r="5"/></g>'


def svg(inner, box="30 -10 550 616", extra=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" {extra}>{inner}</svg>\n'


slurp = sprout() + body() + eye(206, 246) + eye(394, 246) + mouth() + strands() + lips() + crumbs() + bowl() + sticks()
empty = (sprout() + body() + eye(206, 262, (0, 12), sad=False) + eye(394, 262, (0, 12)) +
         f'<ellipse cx="300" cy="346" rx="15" ry="18" fill="{INK}"/>' + bowl(False))

# The icon is the face alone: big eyes, noodles going up. It has to read at 24 px.
face_noodles = "".join(noodle(d, 24, 12) for d in ("M206 292C180 346 232 392 200 446C184 478 200 520 200 600",
                                                  "M306 292C332 346 280 392 312 446C328 478 312 520 312 600",
                                                  "M256 292C236 346 278 392 256 446C242 478 256 520 256 600"))
face = (f'<g transform="translate(0 10)"><ellipse cx="256" cy="288" rx="98" ry="56" fill="{INK}"/>{face_noodles}'
        f'<g fill="{INK}"><ellipse cx="116" cy="172" rx="56" ry="62"/><ellipse cx="396" cy="172" rx="56" ry="62"/></g>'
        f'<g fill="#fff"><circle cx="136" cy="148" r="24"/><circle cx="416" cy="148" r="24"/><circle cx="96" cy="198" r="10"/><circle cx="376" cy="198" r="10"/></g>'
        f'<g fill="#E8695F" opacity=".5"><ellipse cx="66" cy="292" rx="42" ry="30"/><ellipse cx="446" cy="292" rx="42" ry="30"/></g></g>')
icon = (f'<defs><clipPath id="r"><rect width="512" height="512" rx="116"/></clipPath></defs><g clip-path="url(#r)">'
        f'<rect width="512" height="512" fill="{PINK}"/>{face}</g>'
        f'<rect x="11" y="11" width="490" height="490" rx="106" fill="none" stroke="{INK}" stroke-width="22"/>')
flat = f'<rect width="512" height="512" fill="{PINK}"/>{face}'
fg = f'<g transform="translate(118 112) scale(.54)">{face}</g>'
mono_noodles = "".join(f'<path d="{d}" fill="none" stroke="#fff" stroke-width="30" stroke-linecap="round"/>' for d in
                       ("M206 330C184 366 228 404 200 450", "M306 330C328 366 284 404 312 450", "M256 330C238 366 274 404 256 450"))
mono = (f'<g transform="translate(118 122) scale(.54)"><ellipse cx="256" cy="276" rx="84" ry="34" fill="#fff"/>'
        f'<g fill="#fff"><ellipse cx="116" cy="172" rx="50" ry="56"/><ellipse cx="396" cy="172" rx="50" ry="56"/></g>{mono_noodles}</g>')

files = {"slurp.svg": svg(slurp), "slurp-empty.svg": svg(empty), "icon.svg": svg(icon, "0 0 512 512"),
         "icon-flat.svg": svg(flat, "0 0 512 512"), "icon-foreground.svg": svg(fg, "0 0 512 512"), "icon-mono.svg": svg(mono, "0 0 512 512")}
for name, text in files.items():
    (HERE / name).write_text(text)

if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    jobs = [("slurp.svg", "slurp.png", 1100, 1232), ("slurp-empty.svg", "slurp-empty.png", 1100, 1232)]
    jobs += [("icon.svg", f"icon-{s}.png", s, s) for s in (32, 180, 192, 512, 1024)]
    jobs += [("icon-flat.svg", "icon-flat-1024.png", 1024, 1024), ("icon-foreground.svg", "icon-foreground-432.png", 432, 432)]
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page()
        for src, out, w, h in jobs:
            page.set_viewport_size({"width": w, "height": h})
            page.set_content(f'<style>*{{margin:0}}svg{{display:block;width:{w}px;height:{h}px}}</style>{files[src]}')
            page.screenshot(path=str(HERE / out), omit_background=True)
        b.close()
