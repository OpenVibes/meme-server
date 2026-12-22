"""Draws the made-up demo memes (used by the demo server, the site and every screenshot). Needs Playwright + Chrome."""
import json
from pathlib import Path

HERE = Path(__file__).parent / "memes"
INK, W = "#3A2317", 1000
S = f'stroke="{INK}" stroke-width="20" stroke-linejoin="round" stroke-linecap="round"'
T = f'fill="none" stroke="{INK}" stroke-linecap="round" stroke-linejoin="round"'


def eyes(x1, x2, y, r=36, dx=8, dy=-10, look=0):
    out = ""
    for x in (x1, x2):
        out += f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r*1.1}" fill="{INK}"/><circle cx="{x+dx+look}" cy="{y+dy}" r="{r*.38}" fill="#fff"/><circle cx="{x-dx*1.4+look}" cy="{y+r*.45}" r="{r*.16}" fill="#fff"/>'
    return out


def flat_eyes(x1, x2, y, w=52):
    return "".join(f'<path d="M{x-w} {y}H{x+w}" {T} stroke-width="20"/><path d="M{x-w*.55} {y}Q{x} {y+w*.95} {x+w*.55} {y}Z" fill="{INK}"/>' for x in (x1, x2))


def blush(x1, x2, y, c="#E8695F", r=44):
    return "".join(f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r*.7}" fill="{c}" opacity=".45"/>' for x in (x1, x2))


def floor(c, y=760, h=1000):
    return f'<rect y="{y}" width="{W}" height="{h}" fill="{c}"/><path d="M0 {y}H{W}" {T} stroke-width="16"/>'


def cat_loaf():
    return (f'<rect width="1000" height="1000" fill="#8FC7C4"/>{floor("#E9D9B8", 730)}'
            f'<g fill="none" stroke="#7BB5B2" stroke-width="14">' + "".join(f'<path d="M{x} 0V722"/>' for x in range(80, 1000, 140)) + '</g>'
            f'<ellipse cx="500" cy="842" rx="392" ry="44" fill="{INK}" opacity=".18"/>'
            f'<path d="M140 800C96 560 190 424 330 404L300 262L432 356C476 346 524 346 568 356L700 262L670 404C810 424 904 560 860 800C850 846 150 846 140 800Z" fill="#E9A35A" {S}/>'
            f'<path d="M150 806C140 760 140 716 148 676C300 748 700 748 852 676C860 716 860 760 850 806C840 838 160 838 150 806Z" fill="#D98A41" opacity=".75"/>'
            f'<path d="M322 312L352 392M678 312L648 392" {T} stroke-width="12" opacity=".0"/><path d="M328 318L346 396L402 362Z" fill="#F6B9A6"/><path d="M672 318L654 396L598 362Z" fill="#F6B9A6"/>'
            f'<path d="M470 372V432M500 366V446M530 372V432" {T} stroke-width="18" opacity=".8"/>'
            f'{flat_eyes(390, 610, 524)}{blush(300, 700, 604)}<path d="M480 588H520L500 610Z" fill="{INK}" {S}/><path d="M500 618Q470 656 436 636M500 618Q530 656 564 636" {T} stroke-width="16"/>'
            f'<path d="M252 566L150 548M254 602L148 616M748 566L850 548M746 602L852 616" {T} stroke-width="11"/>'
            f'<path d="M350 800Q400 762 450 800M550 800Q600 762 650 800" {T} stroke-width="16"/>')


def duck_bread():
    return (f'<rect width="1000" height="1000" fill="#F7C95C"/>'
            + "".join(f'<path d="M500 640L{x} {y}L{x2} {y2}Z" fill="#F3BB3E"/>' for x, y, x2, y2 in ((-60, -60, 140, -60), (330, -60, 520, -60), (720, -60, 930, -60), (1060, 120, 1060, 330), (1060, 560, 1060, 760), (-60, 160, -60, 380), (-60, 600, -60, 800)))
            + f'<ellipse cx="500" cy="912" rx="330" ry="38" fill="{INK}" opacity=".18"/>'
            f'<path d="M250 900C210 700 250 610 336 560C270 470 288 300 400 232C520 160 680 208 716 340C744 440 712 520 664 566C750 620 790 720 750 900Z" fill="#FFFDF6" {S}/>'
            f'<path d="M388 250C372 196 400 160 442 150C430 186 444 204 470 214" fill="#FFFDF6" {S}/>'
            f'{eyes(436, 610, 372, 30)}{blush(392, 668, 440)}'
            f'<path d="M440 430C480 398 570 398 612 430C640 452 634 486 600 490C556 500 498 500 452 490C418 484 412 452 440 430Z" fill="#F08A33" {S}/><path d="M446 458Q526 480 606 458" {T} stroke-width="12"/>'
            f'<g transform="rotate(-24 520 700)"><path d="M190 660C180 610 240 596 300 598H760C830 596 880 616 874 668C870 726 820 738 760 738H290C230 738 196 716 190 660Z" fill="#D9924A" {S}/>'
            f'<path d="M330 612L380 700M450 610L500 700M570 610L620 700M690 612L740 700" {T} stroke-width="16" stroke="#8C5426"/></g>'
            f'<path d="M262 720C330 660 420 690 424 760C426 820 350 850 280 824" fill="#FFFDF6" {S}/><path d="M738 640C690 586 610 600 598 656C592 706 650 744 712 730" fill="#FFFDF6" {S}/>'
            f'<path d="M420 900V936M580 900V936" {T} stroke-width="22" stroke="#F08A33"/>')


def burnt_toast():
    return (f'<rect width="1000" height="1000" fill="#F4EFE6"/>{floor("#C9DDE8", 800)}'
            f'<g opacity=".9" fill="none" stroke="#BDB4A6" stroke-width="20" stroke-linecap="round"><path d="M330 190C290 140 370 110 330 50"/><path d="M500 170C460 110 540 90 500 20"/><path d="M670 190C630 140 710 110 670 50"/></g>'
            f'<ellipse cx="500" cy="880" rx="330" ry="36" fill="{INK}" opacity=".18"/>'
            f'<path d="M220 430C160 400 150 260 290 236C420 214 580 214 710 236C850 260 840 400 780 430V830C780 870 220 870 220 830Z" fill="#B97A3C" {S}/>'
            f'<path d="M280 420C228 390 236 306 330 294C440 278 560 278 670 294C764 306 772 390 720 420V780C720 806 280 806 280 780Z" fill="#33231A"/>'
            f'<path d="M280 640C330 600 360 670 420 640C480 610 520 690 590 650C640 624 680 668 720 640V780C720 806 280 806 280 780Z" fill="#241610"/>'
            f'<g fill="#fff"><circle cx="404" cy="470" r="50"/><circle cx="596" cy="470" r="50"/></g><g fill="#120A06"><circle cx="412" cy="478" r="22"/><circle cx="588" cy="478" r="22"/></g>'
            f'<path d="M400 600C430 570 460 630 500 600C540 570 570 630 600 600" fill="none" stroke="#FFF4E4" stroke-width="18" stroke-linecap="round"/>'
            f'<path d="M222 600L110 520M778 600L880 690" {T} stroke-width="22"/><path d="M110 520L80 470M110 520L60 520" {T} stroke-width="18"/><path d="M400 860V926H360M600 860V926H640" {T} stroke-width="20"/>')


def potato_laptop():
    return (f'<rect width="1000" height="1000" fill="#5B7FB8"/>{floor("#A9713F", 760)}'
            f'<rect x="640" y="90" width="260" height="230" rx="18" fill="#22355A" {S}/><path d="M770 90V320M640 205H900" {T} stroke-width="14"/><circle cx="706" cy="150" r="24" fill="#FFF3C4"/>'
            f'<path d="M196 780C130 560 220 300 440 268C660 240 812 400 790 580C780 680 770 740 750 780Z" fill="#D7A45F" {S}/>'
            f'<g fill="#B17F3E"><ellipse cx="300" cy="470" rx="20" ry="13"/><ellipse cx="690" cy="430" rx="18" ry="12"/><ellipse cx="250" cy="640" rx="16" ry="11"/><ellipse cx="560" cy="318" rx="20" ry="12"/></g>'
            f'{eyes(420, 600, 470, 34, look=4, dy=4)}<path d="M366 412Q410 384 456 408M562 408Q610 384 654 412" {T} stroke-width="16"/>'
            f'<path d="M490 560Q514 548 538 560" {T} stroke-width="16"/>{blush(340, 672, 548)}'
            f'<path d="M560 520c18 28 22 44 6 52c-16 6 -30 -10 -22 -28z" fill="#BFE3FF" stroke="{INK}" stroke-width="0" transform="translate(130 -190)"/>'
            f'<path d="M280 590H730C746 590 756 602 754 618L734 832H276L256 618C254 602 264 590 280 590Z" fill="#D8DCE2" {S}/><circle cx="505" cy="712" r="30" fill="#8FA0B5"/>'
            f'<path d="M190 832H820L842 880H168Z" fill="#B9C0CA" {S}/>'
            f'<g transform="translate(858 690)"><path d="M-46 -20H46L36 86H-36Z" fill="#FFF4E4" {S}/><path d="M46 4C84 0 84 56 40 52" {T} stroke-width="16"/></g>')


def ghost_desk():
    return (f'<rect width="1000" height="1000" fill="#3E3560"/>'
            f'<circle cx="820" cy="150" r="80" fill="#FFE9A8"/><circle cx="850" cy="128" r="66" fill="#3E3560"/>'
            f'<g fill="#7F73B0"><circle cx="130" cy="120" r="7"/><circle cx="320" cy="70" r="6"/><circle cx="560" cy="130" r="7"/><circle cx="640" cy="60" r="5"/></g>'
            f'<rect x="0" y="880" width="1000" height="120" fill="#2B2447"/>'
            f'<path d="M290 890C280 640 300 470 500 460C700 470 720 640 710 890C680 930 650 850 610 890C570 930 540 850 500 890C460 930 430 850 390 890C350 930 320 850 290 890Z" fill="#F6F2FF" {S}/>'
            f'{eyes(430, 570, 640, 34)}{blush(376, 624, 706)}<ellipse cx="500" cy="720" rx="22" ry="28" fill="{INK}"/>'
            f'<rect x="70" y="330" width="860" height="74" rx="18" fill="#A9713F" {S}/><path d="M130 404V884M870 404V884" {T} stroke-width="52"/><path d="M130 412V876M870 412V876" fill="none" stroke="#8C5A30" stroke-width="22"/>'
            f'<rect x="330" y="128" width="300" height="180" rx="18" fill="#22193A" {S}/><path d="M440 308H520L540 330H420Z" fill="#6C6388" {S}/><path d="M370 178H480M370 214H560M370 250H450" fill="none" stroke="#8CCB5E" stroke-width="13" stroke-linecap="round"/>'
            f'<path d="M700 330V286H770V330" fill="#F2A59D" {S}/><path d="M735 286C700 240 760 216 744 178" fill="none" stroke="#8CCB5E" stroke-width="18" stroke-linecap="round"/>')


def frog_umbrella():
    rain = "".join(f'<path d="M{x} {y}l-16 52"/>' for x, y in ((90, 80), (250, 160), (130, 330), (60, 560), (900, 90), (760, 40), (930, 330), (880, 560), (420, 40), (600, 90), (180, 700), (830, 740)))
    return (f'<rect width="1000" height="1000" fill="#7D93A8"/><g fill="none" stroke="#B9CBDA" stroke-width="13" stroke-linecap="round">{rain}</g>{floor("#5D7386", 860)}'
            f'<ellipse cx="500" cy="910" rx="330" ry="34" fill="#46596A"/>'
            f''
            f'<path d="M270 900C210 700 260 560 400 520C390 452 436 410 486 432C520 446 560 446 594 432C644 410 690 452 680 520C800 570 830 720 770 900Z" fill="#7FBF5A" {S}/>'
            f'<path d="M352 900C340 760 420 690 520 690C620 690 700 760 688 900Z" fill="#D9EDB0"/>'
            f'<g fill="#fff" {S}><circle cx="444" cy="496" r="50"/><circle cx="636" cy="496" r="50"/></g><g fill="{INK}"><circle cx="444" cy="508" r="22"/><circle cx="636" cy="508" r="22"/></g>'
            f'<path d="M400 622H680" {T} stroke-width="20"/>{blush(380, 700, 590)}'
            f'<path d="M718 330V640" {T} stroke-width="24"/><g transform="translate(118 26) scale(.965 1)"><path d="M286 336C300 180 440 100 610 100C790 100 930 190 956 336C900 300 850 300 800 336C760 300 700 300 656 336C610 300 550 300 500 336C440 300 350 296 286 336Z" fill="#E6574C" {S}/><path d="M500 336C520 220 560 140 610 100C680 140 780 220 800 336" {T} stroke-width="14"/><path d="M620 96V56" {T} stroke-width="22"/></g>'
            f'<path d="M684 650C680 610 760 606 762 650C764 700 690 706 684 650Z" fill="#7FBF5A" {S}/>')


def sock():
    return (f'<rect width="1000" height="1000" fill="#F2D9E4"/><g fill="#E9C4D4">' + "".join(f'<circle cx="{x}" cy="{y}" r="22"/>' for y in range(60, 1000, 150) for x in range(60 + (y // 150 % 2) * 75, 1000, 150)) + '</g>'
            f'<path d="M340 130H640V520C640 580 690 600 760 640C880 706 900 800 830 860C770 906 600 890 500 850C390 806 340 740 340 640Z" fill="#fff" {S}/>'
            f'<path d="M340 130H640V230H340Z" fill="#4E86C6" {S}/><path d="M340 280H640M340 320H640" fill="none" stroke="#4E86C6" stroke-width="16"/>'
            f'<path d="M760 640C880 706 900 800 830 860C800 882 750 890 696 888C690 800 700 700 760 640Z" fill="#4E86C6" {S}/>'
            f'{eyes(430, 556, 440, 30)}<path d="M462 520Q494 494 526 520" {T} stroke-width="16"/><path d="M424 500c14 26 16 44 0 50c-16 2 -26 -14 -16 -30z" fill="#8CC8F0" stroke="{INK}" stroke-width="8"/>{blush(396, 596, 512)}')


def pigeon_coffee():
    return (f'<rect width="1000" height="1000" fill="#EFA27A"/><circle cx="500" cy="470" r="360" fill="#F6BC98"/>{floor("#7A5A8C", 830)}'
            f'<path d="M300 860C240 640 270 520 370 470C340 330 420 220 530 226C640 232 700 330 674 460C780 520 800 700 740 860Z" fill="#9AA3B8" {S}/>'
            f'<path d="M366 474C440 520 610 520 676 462C692 500 690 530 676 556C600 600 440 600 372 560C358 536 358 500 366 474Z" fill="#6FA892"/>'
            f'<path d="M288 700C330 640 420 650 430 740C436 800 380 850 292 850" fill="#7F88A0" {S}/>'
            f'<g fill="#FFB43C" {S}><circle cx="470" cy="350" r="40"/><circle cx="600" cy="350" r="40"/></g><g fill="{INK}"><circle cx="478" cy="350" r="17"/><circle cx="592" cy="350" r="17"/></g>'
            f'<path d="M430 296L506 322M640 296L564 322" {T} stroke-width="18"/><path d="M506 398H564L535 462Z" fill="#4A4258" {S}/>'
            f'<g transform="translate(700 640)"><path d="M-70 -70H70L52 130H-52Z" fill="#FFF4E4" {S}/><path d="M-62 -10H62L54 70H-54Z" fill="#8C5A30"/><rect x="-82" y="-102" width="164" height="40" rx="14" fill="#5B3A26" {S}/></g>'
            f'<path d="M560 650C620 610 700 640 694 700C680 750 600 750 560 720" fill="#9AA3B8" {S}/><path d="M430 860V910M590 860V910" {T} stroke-width="20" stroke="#E6574C"/>')


def cactus_hug():
    spikes = "".join(f'<path d="M{x} {y}l{dx} {dy}"/>' for x, y, dx, dy in ((420, 300, -34, -16), (580, 300, 34, -16), (408, 420, -36, 0), (592, 640, 36, 0), (408, 660, -36, 0), (470, 214, -10, -36), (530, 214, 10, -36), (500, 640, 0, 34), (460, 700, 0, 30), (545, 710, 0, 30)))
    return (f'<rect width="1000" height="1000" fill="#F6E3A8"/><path d="M0 720Q250 640 520 712T1000 690V1000H0Z" fill="#E8B96A"/><circle cx="800" cy="200" r="92" fill="#F08A33"/>'
            f'<path d="M400 520H300C250 520 240 480 240 430V370C240 320 330 320 330 370V424H400M600 470H690C740 470 760 430 760 380V330C760 280 670 280 670 330V376H600" fill="#6DB36B" {S}/>'
            f'<path d="M400 800V310C400 170 600 170 600 310V800Z" fill="#6DB36B" {S}/><g {T} stroke-width="12">{spikes}</g>'
            f'{eyes(452, 548, 396, 28)}<path d="M462 474Q500 520 538 474Z" fill="#E6574C" {S}/>{blush(426, 574, 460, r=30)}'
            f'<path d="M330 780H670L634 940H366Z" fill="#C8643A" {S}/><rect x="306" y="748" width="388" height="58" rx="16" fill="#DB7A4D" {S}/>'
            f'<g transform="translate(500 226)"><path d="M0 0C-34 -60 -90 -40 -60 -4C-100 0 -80 50 -36 30M0 0C34 -60 90 -40 60 -4C100 0 80 50 36 30" fill="#F28AA8" {S}/><circle r="22" fill="#FFE08A" {S}/></g>')


def server_nap():
    rack = "".join(f'<rect x="250" y="{y}" width="500" height="120" rx="16" fill="#4A4F63" {S}/><circle cx="310" cy="{y+60}" r="13" fill="#8CCB5E"/><circle cx="350" cy="{y+60}" r="13" fill="{c}"/><path d="M430 {y+42}H690M430 {y+78}H690" fill="none" stroke="#2B2E3C" stroke-width="13" stroke-linecap="round"/>' for y, c in ((470, "#8CCB5E"), (610, "#FFE08A"), (750, "#8CCB5E")))
    return (f'<rect width="1000" height="1000" fill="#24384A"/><g fill="#2D4559">' + "".join(f'<rect x="{x}" y="0" width="60" height="900"/>' for x in range(20, 1000, 130)) + f'</g>{floor("#182633", 890)}{rack}'
            f'<path d="M250 480C190 420 230 330 330 336C360 270 470 250 540 286C640 260 760 300 770 380C800 420 790 460 760 484C600 520 380 520 250 480Z" fill="#8B8F98" {S}/>'
            f'<path d="M640 300L672 212L716 296M724 316L790 246L800 346" fill="#8B8F98" {S}/><path d="M620 300C690 270 800 300 810 380C816 450 740 480 670 470C590 458 560 330 620 300Z" fill="#9EA2AB" {S}/>'
            f'<path d="M650 380Q676 404 700 382M740 384Q764 406 786 380" {T} stroke-width="14"/><path d="M712 410H728L720 420Z" fill="{INK}" {S}/>'
            f'<path d="M270 470C200 520 170 600 210 680C224 706 254 700 250 672C236 610 260 560 320 510" fill="#8B8F98" {S}/>'
            f'<g fill="#CFE3F2" font-family="Fredoka, Arial Rounded MT Bold, sans-serif" font-weight="700"><path d="M830 210h54l-54 62h54M900 120h38l-38 44h38" fill="none" stroke="#CFE3F2" stroke-width="16" stroke-linejoin="round" stroke-linecap="round"/></g>')


MEMES = [
    ("cat-loaf", cat_loaf, "Fully loafed", "Maya", "whatsapp", "He has been like this since lunch.", "deadpan", ["cat", "mood"], "An orange cat folded into a perfect loaf stares ahead with half-closed eyes."),
    ("duck-bread", duck_bread, "Duck with a plan", "Leo", "instagram", "Do not ask where the bread came from.", "smug", ["duck", "bread"], "A white duck hugs a baguette longer than itself against yellow rays."),
    ("burnt-toast", burnt_toast, "Toast, medium well", "Sara", "whatsapp", "Me after one meeting.", "fried", ["toast", "monday"], "A slice of toast burnt black in the middle, wide-eyed and still smoking."),
    ("potato-laptop", potato_laptop, "Potato ships on Friday", "Tom", "discord", "Works on my potato.", "worried", ["work", "potato"], "A sweating potato looks over a laptop late at night, coffee beside it."),
    ("ghost-desk", ghost_desk, "The cloud, located", "Ivy", "telegram", "Found it. It was under the desk.", "spooky", ["server", "ghost"], "A small ghost hides under a desk while a terminal glows above."),
    ("frog-umbrella", frog_umbrella, "It is Wednesday somewhere", "Maya", "reddit", "Rain day energy.", "resigned", ["frog", "rain"], "A frog stands in the rain under a red umbrella with a completely flat mouth."),
    ("sad-sock", sock, "Lost my other half", "Sara", "whatsapp", "The dryer took him.", "tragic", ["sock", "laundry"], "A single striped sock sheds one tear on a dotted pink background."),
    ("pigeon-coffee", pigeon_coffee, "Pigeon before coffee", "Leo", "x", "Coo later. Coffee now.", "grumpy", ["pigeon", "coffee"], "A frowning pigeon clutches a large takeaway coffee at sunrise."),
    ("cactus-hug", cactus_hug, "Free hugs, terms apply", "Ivy", "instagram", "He means well.", "hopeful", ["cactus", "hug"], "A smiling cactus with a flower on its head holds both arms up for a hug."),
    ("server-nap", server_nap, "Load balancer", "Tom", "discord", "Uptime: 14 naps.", "sleepy", ["cat", "server"], "A grey cat sleeps on top of a warm server rack with green lights."),
]

if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    HERE.mkdir(exist_ok=True)
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page(viewport={"width": W, "height": W})
        for i, (name, draw, title, friend, source, note, mood, tags, about) in enumerate(MEMES):
            art = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">{draw()}</svg>'
            (HERE / f"{name}.svg").write_text(art)
            page.set_content(f"<style>*{{margin:0}}svg{{display:block}}</style>{art}")
            page.screenshot(path=str(HERE / f"{name}.png"))
            out.append(dict(file=f"{name}.png", title=title, friend=friend, source=source, note=note, mood=mood, tags=tags, about=about, words="", days_ago=i * 3))
        page.set_viewport_size({"width": 1500, "height": 620})
        page.set_content('<body style="margin:0;display:grid;grid-template-columns:repeat(5,300px);background:#17100C">' + "".join((HERE / f"{m[0]}.svg").read_text().replace("<svg ", '<svg width="300" height="300" ') for m in MEMES))
        page.screenshot(path="/private/tmp/claude-501/s/027286242761/scratchpad/memes.png")
        b.close()
    (HERE / "memes.json").write_text(json.dumps(out, indent=1))
