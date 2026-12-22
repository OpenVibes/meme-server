"""Fetching a picture someone linked to, without letting the link reach anything private."""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin

import httpx

from .db import Invalid, TooLarge, Unsupported
from .media import sniff

HOPS = 6
PAGE_BYTES = 3 << 20
DEADLINE = 90
AGENT = "Mozilla/5.0 (compatible; meme-server; link preview)"
PRIVATE = "That address is private, so this server won't open it."
WANTED = ("og:video:secure_url", "og:video:url", "og:video", "og:image:secure_url", "og:image:url", "og:image", "twitter:image")
Resolver = Callable[[str, int], list[str]]


def lookup(host: str, port: int) -> list[str]:
    return [str(a[4][0]) for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        # Addresses that carry an IPv4 address inside are judged by that one too.
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if ip in ipaddress.ip_network("64:ff9b::/96") or ip in ipaddress.ip_network("::/96"):
            inner = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if inner is not None and not is_public(str(inner)):
            return False
        if ip.ipv4_mapped:
            return True
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "meta":
            a = dict(attrs)
            key, value = (a.get("property") or a.get("name") or "").lower(), a.get("content")
            if key and value:
                self.meta.setdefault(key, unescape(value.strip()))


class Fetcher:
    def __init__(self, limit: int, tmp: Path, resolver: Resolver = lookup, transport: httpx.BaseTransport | None = None):
        self.limit, self.tmp, self.resolver, self.transport = limit, tmp, resolver, transport

    def _addresses(self, url: str) -> tuple[httpx.URL, list[str]]:
        """The host's addresses, all of them public. One private answer refuses the lot."""
        try:
            u = httpx.URL(url)
        except (httpx.InvalidURL, ValueError) as e:
            raise Invalid("That isn't a link.") from e
        if u.scheme not in ("http", "https") or not u.host:
            raise Invalid("Send a link that starts with http or https.")
        if u.userinfo:
            raise Invalid("Links with a password inside aren't opened.")
        try:
            found = self.resolver(u.raw_host.decode(), u.port or (443 if u.scheme == "https" else 80))
        except (OSError, UnicodeError) as e:
            raise Invalid("That address doesn't exist.") from e
        if not found:
            raise Invalid("That address doesn't exist.")
        try:
            if not all(is_public(a) for a in found):
                raise Invalid(PRIVATE)
        except ValueError as e:
            raise Invalid(PRIVATE) from e
        return u, sorted(dict.fromkeys(found), key=lambda a: ":" in a)

    def _get(self, url: str, out: Path, limit: int, until: float) -> tuple[str, bool]:
        """Download to `out`. Returns the final address and whether it is a web page."""
        for _ in range(HOPS):
            u, addresses = self._addresses(url)
            for i, address in enumerate(addresses[:3]):
                try:
                    done = self._one(u, address, out, limit, until)
                    break
                except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                    if i == len(addresses[:3]) - 1:
                        raise Invalid("That site didn't answer.") from e
            if isinstance(done, bool):
                return url, done
            url = urljoin(url, done)
        raise Invalid("That link redirects too many times.")

    def _one(self, u: httpx.URL, address: str, out: Path, limit: int, until: float) -> bool | str:
        # The checked address is the one connected to, so a second DNS answer can't change it.
        with httpx.Client(transport=self.transport, timeout=httpx.Timeout(20, connect=8), trust_env=False) as client:
            try:
                with client.stream(
                    "GET",
                    u.copy_with(host=address),
                    headers={"Host": u.netloc.decode(), "User-Agent": AGENT, "Accept": "image/*,video/*,text/html;q=0.9,*/*;q=0.5"},
                    extensions={"sni_hostname": u.raw_host.decode()},
                    follow_redirects=False,
                ) as r:
                    if r.has_redirect_location:
                        return r.headers["location"]
                    if not r.is_success:
                        raise Invalid(f"That site answered {r.status_code}.")
                    page = r.headers.get("content-type", "").split(";")[0].strip().lower() in ("text/html", "application/xhtml+xml")
                    most = PAGE_BYTES if page else limit
                    size = 0
                    with out.open("wb") as f:
                        for chunk in r.iter_bytes(65536):
                            size += len(chunk)
                            if size > most:
                                if page:
                                    break
                                raise TooLarge(f"That file is larger than {limit >> 20} MB.")
                            if time.monotonic() > until:
                                raise Invalid("That site is too slow.")
                            f.write(chunk)
                    return page
            except (httpx.ConnectError, httpx.ConnectTimeout):
                raise
            except (httpx.HTTPError, httpx.InvalidURL) as e:
                raise Invalid("That link couldn't be read.") from e

    def fetch(self, url: str, out: Path) -> str:
        """Put the picture or video behind a link into `out`. Returns the name in its address."""
        until = time.monotonic() + DEADLINE
        where, page = self._get(url.strip(), out, self.limit, until)
        if not page:
            return self._name(where)
        p = Page()
        p.feed(out.read_bytes().decode("utf-8", "replace"))
        problem: Exception | None = None
        for found in dict.fromkeys(p.meta[k] for k in WANTED if p.meta.get(k)):
            try:
                file, page = self._get(urljoin(where, found), out, self.limit, until)
                if not page:
                    with out.open("rb") as f:
                        sniff(f.read(64))
                    return self._name(file)
            except (Invalid, Unsupported, TooLarge) as e:
                problem = problem or e
        if isinstance(problem, Exception):
            raise problem
        raise Invalid("That page has no picture to take. Send the picture's own link.")

    @staticmethod
    def _name(url: str) -> str:
        return re.sub(r"[?#].*", "", url).rstrip("/").rsplit("/", 1)[-1]
