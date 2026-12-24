"""Read one public web page politely: robots.txt respected, a pause per site, public sites only.

Links come from public posts (Telegram, blogs), so every address, and every redirect, is checked:
only http(s) to a normal public host name, never this PC or the home network.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

MAX_BYTES = 2_500_000
MAX_REDIRECTS = 6
PAUSE = 0.7  # seconds between two pages of one site


@dataclass
class Page:
    url: str  # after redirects
    status: int  # 0 = could not be read
    html: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status == 200


def is_public(url: str) -> bool:
    """A normal web address: no IP numbers, no local names, no odd ports."""
    try:
        p = urlsplit(url)
        host, port = (p.hostname or "").lower().rstrip("."), p.port
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or p.username or port not in (None, 80, 443):
        return False
    if "." not in host or host.endswith((".local", ".localhost", ".internal", ".lan", ".home")):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    # Shorthand IP forms (127.1, 0x7f.0.0.1) end in a number; real domains never do.
    return bool(re.search(r"\.([a-z]{2,}|xn--[a-z0-9-]+)$", host))


class Reader:
    """One per search run: remembers robots.txt answers and spaces out requests per site."""

    def __init__(self, client: httpx.AsyncClient, pause: float = PAUSE) -> None:
        self.client, self.pause = client, pause
        self.agent = str(client.headers.get("User-Agent") or "job-radar").split("/")[0]
        self._robots: dict[str, RobotFileParser | None] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}

    async def _get(self, url: str) -> Page:
        """GET with checked redirects and a size limit (no robots check)."""
        for _ in range(MAX_REDIRECTS):
            if not is_public(url):
                return Page(url, 0, error="address not allowed")
            async with self.client.stream(
                "GET", url, follow_redirects=False,
                headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
            ) as r:
                if r.is_redirect and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    continue
                body = bytearray()
                if r.status_code == 200:
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) >= MAX_BYTES:
                            break
                text = bytes(body).decode(r.charset_encoding or "utf-8", errors="replace")
                return Page(url, r.status_code, text)
        return Page(url, 0, error="too many redirects")

    async def _allowed(self, url: str) -> bool:
        p = urlsplit(url)
        root = f"{p.scheme}://{p.netloc}"
        if root not in self._robots:
            rules: RobotFileParser | None = None
            try:
                page = await self._get(f"{root}/robots.txt")
                if page.ok:
                    rules = RobotFileParser()
                    rules.parse(page.html.splitlines())
            except (httpx.HTTPError, ValueError, LookupError):
                rules = None  # no robots.txt to read: nothing is forbidden
            self._robots[root] = rules
        rules = self._robots[root]
        return rules is None or rules.can_fetch(self.agent, url)

    async def get(self, url: str) -> Page:
        if not is_public(url):
            return Page(url, 0, error="address not allowed")
        host = urlsplit(url).netloc.lower()
        async with self._locks.setdefault(host, asyncio.Lock()):
            try:
                if not await self._allowed(url):
                    return Page(url, 0, error="robots.txt says no")
                wait = self._last.get(host, 0) + self.pause - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last[host] = time.monotonic()
                return await self._get(url)
            except (httpx.HTTPError, ValueError, LookupError) as exc:
                return Page(url, 0, error=f"not reachable ({exc.__class__.__name__})")
