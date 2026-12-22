import httpx
import pytest
from conftest import png

from meme_server.db import Invalid, TooLarge, Unsupported
from meme_server.fetch import Fetcher, is_public

PUBLIC = "93.184.216.34"
HOSTS = {
    "pics.example.com": [PUBLIC],
    "home.example.com": ["192.168.1.10"],
    "tailnet.example.com": ["100.64.0.1"],
    "both.example.com": [PUBLIC, "127.0.0.1"],
    "six.example.com": ["::ffff:10.0.0.1"],
    "nowhere.example.com": [],
}


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "127.8.8.8", "0.0.0.0", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "100.127.255.254",
     "224.0.0.1", "240.0.0.1", "255.255.255.255", "192.0.2.1", "::1", "::", "fe80::1%en0", "fc00::1", "fd7a:115c:a1e0::1", "ff02::1",
     "::ffff:127.0.0.1", "::ffff:100.64.0.1", "64:ff9b::a00:1", "2002:7f00:1::", "::127.0.0.1"],
)  # fmt: skip
def test_private_addresses(address):
    assert not is_public(address)


@pytest.mark.parametrize("address", [PUBLIC, "8.8.8.8", "100.63.255.255", "100.128.0.1", "2606:4700::1111", "::ffff:8.8.8.8"])
def test_public_addresses(address):
    assert is_public(address)


class Web:
    """A made-up internet: pages by address, and a list of what was asked for."""

    def __init__(self, tmp_path, pages, limit=1 << 20):
        self.pages, self.asked = pages, []
        self.out = tmp_path / "out"

        def resolver(host, port):
            if host[0].isdigit() or ":" in host:
                return [host.strip("[]")]
            return HOSTS[host]

        self.fetcher = Fetcher(limit, tmp_path, resolver, httpx.MockTransport(self.answer))

    def answer(self, r: httpx.Request) -> httpx.Response:
        assert is_public(r.url.host), "it connected to a private address"
        url = f"{r.url.scheme}://{r.headers['host']}{r.url.raw_path.decode()}"
        self.asked.append((url, r.url.host, r.extensions["sni_hostname"]))
        assert "authorization" not in r.headers and "cookie" not in r.headers
        got = self.pages[url]
        return got if isinstance(got, httpx.Response) else httpx.Response(302, headers={"location": got})

    def get(self, url):
        return self.fetcher.fetch(url, self.out)


def picture(data=None):
    return httpx.Response(200, content=data or png(), headers={"content-type": "image/png"})


def page(meta: str):
    return httpx.Response(200, html=f"<html><head>{meta}</head></html>")


def test_a_picture(tmp_path):
    web = Web(tmp_path, {"https://pics.example.com/soup.png?w=2": picture()})
    assert web.get(" https://pics.example.com/soup.png?w=2 ") == "soup.png"
    assert web.out.read_bytes() == png()
    # The checked address is what it connects to; the name stays in Host and SNI.
    assert web.asked == [("https://pics.example.com/soup.png?w=2", PUBLIC, "pics.example.com")]


@pytest.mark.parametrize(
    "where",
    ["http://home.example.com/a.png", "http://tailnet.example.com:8740/api/v1/memes", "http://both.example.com/a.png", "http://six.example.com/",
     "http://127.0.0.1:8740/", "http://100.64.0.1/", "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://[::ffff:100.64.0.1]/"],
)  # fmt: skip
def test_private_places_are_refused_first_or_after_a_redirect(tmp_path, where):
    first = "https://pics.example.com/a"
    with pytest.raises(Invalid, match="private"):
        Web(tmp_path, {}).get(where)
    web = Web(tmp_path, {first: "/b", "https://pics.example.com/b": where})
    with pytest.raises(Invalid, match="private"):
        web.get(first)
    assert [a[0] for a in web.asked] == [first, "https://pics.example.com/b"]
    # The same for the picture a page points at.
    web = Web(tmp_path, {first: page(f'<meta property="og:image" content="{where}">')})
    with pytest.raises(Invalid, match="private"):
        web.get(first)
    assert len(web.asked) == 1


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://pics.example.com/a", "gopher://x", "soup", "//pics.example.com/a", "http://",
                                 "https://user:pass@pics.example.com/a.png", "http://nowhere.example.com/", "javascript:alert(1)", "data:image/png,x"])  # fmt: skip
def test_only_plain_web_links(tmp_path, url):
    with pytest.raises(Invalid):
        Web(tmp_path, {}).get(url)
    web = Web(tmp_path, {"https://pics.example.com/a": url if "://" in url else "file:///etc/passwd"})
    with pytest.raises(Invalid):
        web.get("https://pics.example.com/a")


def test_the_picture_of_a_page(tmp_path):
    html = '<meta property="og:image" content="/logo.svg"><meta name="twitter:image" content="big.png?a=1&amp;b=2">'
    web = Web(
        tmp_path,
        {
            "https://pics.example.com/post/1": page(html),
            "https://pics.example.com/logo.svg": httpx.Response(200, content=b"<svg/>", headers={"content-type": "image/svg+xml"}),
            "https://pics.example.com/post/big.png?a=1&b=2": picture(),
        },
    )
    assert web.get("https://pics.example.com/post/1") == "big.png"
    assert web.out.read_bytes() == png()
    only = {"https://pics.example.com/post/1": page('<meta property="og:image" content="/logo.svg">'), "https://pics.example.com/logo.svg": web.pages["https://pics.example.com/logo.svg"]}
    only["https://pics.example.com/logo.svg"] = httpx.Response(200, content=b"<svg/>", headers={"content-type": "image/svg+xml"})
    with pytest.raises(Unsupported):
        Web(tmp_path, only).get("https://pics.example.com/post/1")
    with pytest.raises(Invalid, match="no picture"):
        Web(tmp_path, {"https://pics.example.com/": page("<title>x</title>")}).get("https://pics.example.com/")


def test_limits(tmp_path):
    url = "https://pics.example.com/a"
    with pytest.raises(TooLarge):
        Web(tmp_path, {url: picture(bytes(5000))}, limit=4000).get(url)
    loop = Web(tmp_path, {url: url})
    with pytest.raises(Invalid, match="too many"):
        loop.get(url)
    assert len(loop.asked) == 6
    with pytest.raises(Invalid, match="404"):
        Web(tmp_path, {url: httpx.Response(404)}).get(url)


def test_from_url(api, tmp_path):
    web = Web(tmp_path, {"https://pics.example.com/soup-of-regret.png": picture()})
    api.http.app.state.fetcher = web.fetcher
    m = api("POST", "/memes/from-url", 201, json={"url": "https://pics.example.com/soup-of-regret.png", "friend_name": "Leo"})
    assert m["friend"]["name"] == "Leo" and m["title"]
    twice = httpx.Response(200, content=png(), headers={"content-type": "image/png"})
    web.pages["https://pics.example.com/soup-of-regret.png"] = twice
    assert api("POST", "/memes/from-url", 409, json={"url": "https://pics.example.com/soup-of-regret.png"})["meme_id"] == m["id"]
    api("POST", "/memes/from-url", 400, json={"url": "http://tailnet.example.com/x.png"})
    api("POST", "/memes/from-url", 400, json={})
    api.settle(m["id"])
    assert not list(api.http.app.state.core.tmp.iterdir())
