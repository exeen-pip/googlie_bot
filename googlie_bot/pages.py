import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .search import clean_text


class PageError(RuntimeError):
    pass


@dataclass(frozen=True)
class Page:
    title: str
    text: str
    truncated: bool = False


def validate_web_url(url: str) -> None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise PageError("Invalid URL") from None
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PageError("Only http and https links are supported")
    if parsed.username or parsed.password:
        raise PageError("Links with embedded credentials are not allowed")
    try:
        port = parsed.port
    except ValueError:
        raise PageError("Invalid URL port") from None
    if port not in (None, 80, 443):
        raise PageError("Only standard web ports are allowed")

    try:
        infos = socket.getaddrinfo(
            parsed.hostname,
            port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except OSError:
        raise PageError("The page host could not be resolved") from None
    addresses = {info[4][0].split("%", 1)[0] for info in infos}
    if not addresses:
        raise PageError("The page host could not be resolved")

    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            raise PageError("The page host could not be resolved") from None
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise PageError("Links to local or private networks are not allowed")


def extract_url(text: str) -> str | None:
    match = re.search(r"https?://[^\s<>]+", text, re.IGNORECASE)
    if match is None:
        return None
    return match.group(0).rstrip(".,;:!?)]}")


class PageReader:
    def __init__(
        self,
        timeout: float = 15.0,
        max_bytes: int = 2_000_000,
        max_chars: int = 12_000,
        client: httpx.AsyncClient | None = None,
        validator: Callable[[str], None] = validate_web_url,
    ) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.max_chars = max_chars
        self.client = client
        self.validator = validator

    async def read(self, url: str) -> Page:
        url = url.strip().strip("<>")
        if not url:
            raise PageError("No URL provided")
        if self.client is None:
            async with httpx.AsyncClient(
                timeout=self.timeout, follow_redirects=False
            ) as client:
                return await self._read(client, url)
        return await self._read(self.client, url)

    async def _read(self, client: httpx.AsyncClient, url: str) -> Page:
        current_url = url
        for _ in range(6):
            await asyncio.to_thread(self.validator, current_url)
            try:
                async with client.stream(
                    "GET", current_url, follow_redirects=False
                ) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise PageError("The page returned an invalid redirect")
                        current_url = urljoin(current_url, location)
                        continue
                    if response.status_code != 200:
                        raise PageError(
                            f"The page returned HTTP {response.status_code}"
                        )
                    content_type = (
                        response.headers.get("content-type", "")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )
                    if content_type not in {
                        "text/html",
                        "application/xhtml+xml",
                        "text/plain",
                    }:
                        raise PageError("Only HTML and plain-text pages can be read")
                    body, body_truncated = await self._read_body(response)
                    charset = response.charset_encoding or "utf-8"
                    try:
                        raw_text = body.decode(charset, errors="replace")
                    except LookupError:
                        raw_text = body.decode("utf-8", errors="replace")
                    return self._parse(
                        current_url, raw_text, content_type, body_truncated
                    )
            except PageError:
                raise
            except httpx.HTTPError:
                raise PageError("The page could not be fetched") from None
        raise PageError("The page redirected too many times")

    async def _read_body(self, response: httpx.Response) -> tuple[bytes, bool]:
        chunks = []
        total = 0
        truncated = False
        async for chunk in response.aiter_bytes():
            remaining = self.max_bytes - total
            if remaining <= 0:
                truncated = True
                break
            if len(chunk) > remaining:
                chunks.append(chunk[:remaining])
                total = self.max_bytes
                truncated = True
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks), truncated

    def _parse(
        self,
        url: str,
        raw_text: str,
        content_type: str,
        body_truncated: bool,
    ) -> Page:
        truncated = body_truncated
        if content_type == "text/plain":
            title = urlsplit(url).hostname or "Plain text"
            text = raw_text
        else:
            soup = BeautifulSoup(raw_text, "html.parser")
            title = (
                clean_text(soup.title.get_text() if soup.title else None)
                or urlsplit(url).hostname
                or "Web page"
            )
            for tag in soup(
                ["script", "style", "noscript", "svg", "nav", "footer", "header", "form", "aside"]
            ):
                tag.decompose()
            root = soup.find("article") or soup.find("main") or soup.body or soup
            text = root.get_text("\n", strip=True)
            lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
            text = "\n".join(line for line in lines if line)
            text = re.sub(r"\n{3,}", "\n\n", text)

        if len(text) > self.max_chars:
            text = text[: self.max_chars].rsplit(" ", 1)[0].rstrip() + "…"
            truncated = True
        if not text.strip():
            raise PageError("No readable text was found on the page")
        return Page(title=title, text=text, truncated=truncated)
