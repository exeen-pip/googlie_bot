import asyncio
from dataclasses import dataclass
import re
from typing import Protocol
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .quota import QuotaCounter


class SearchError(RuntimeError):
    pass


@dataclass(frozen=True)
class SearchResult:
    title: str
    snippet: str
    url: str
    source: str = "Google"


class SearchClient(Protocol):
    async def search(self, query: str, count: int = 5) -> list[SearchResult]: ...


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = BeautifulSoup(value, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def validate_search(query: str, count: int) -> str:
    query = query.strip()
    if not query:
        raise ValueError("Search query cannot be empty")
    if not 1 <= count <= 10:
        raise ValueError("Search count must be between 1 and 10")
    return query


class GoogleSearch:
    endpoint = "https://www.googleapis.com/customsearch/v1"

    def __init__(
        self,
        api_key: str,
        cse_id: str,
        timeout: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.cse_id = cse_id
        self.timeout = timeout
        self.client = client

    async def search(self, query: str, count: int = 5) -> list[SearchResult]:
        query = validate_search(query, count)
        params = {
            "key": self.api_key,
            "cx": self.cse_id,
            "q": query,
            "num": str(count),
        }
        try:
            if self.client is None:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(self.endpoint, params=params)
            else:
                response = await self.client.get(self.endpoint, params=params)
        except httpx.HTTPError:
            raise SearchError("Google search could not be reached") from None

        if response.status_code != 200:
            raise SearchError(f"Google search returned HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError:
            raise SearchError("Google search returned an invalid response") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
            raise SearchError("Google search returned an invalid response")

        results = []
        for item in payload.get("items", []):
            if not isinstance(item, dict):
                continue
            url = item.get("link")
            if not isinstance(url, str) or not url:
                continue
            title = item.get("title")
            snippet = item.get("snippet")
            results.append(
                SearchResult(
                    title=clean_text(title if isinstance(title, str) else None),
                    snippet=clean_text(snippet if isinstance(snippet, str) else None),
                    url=url,
                    source="Google",
                )
            )
        return results


def duckduckgo_result_url(href: str) -> str:
    absolute = urljoin("https://duckduckgo.com", href)
    parsed = urlsplit(absolute)
    if parsed.netloc.lower().endswith("duckduckgo.com") and parsed.path == "/l/":
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return target
    return absolute


class DuckDuckGoSearch:
    endpoint = "https://html.duckduckgo.com/html/"

    def __init__(
        self,
        timeout: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.timeout = timeout
        self.client = client

    async def search(self, query: str, count: int = 5) -> list[SearchResult]:
        query = validate_search(query, count)
        try:
            if self.client is None:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(
                        self.endpoint,
                        params={"q": query},
                        headers={"User-Agent": "Mozilla/5.0 (compatible; googlie-bot/0.1)"},
                    )
            else:
                response = await self.client.get(
                    self.endpoint,
                    params={"q": query},
                    headers={"User-Agent": "Mozilla/5.0 (compatible; googlie-bot/0.1)"},
                )
        except httpx.HTTPError:
            raise SearchError("DuckDuckGo search could not be reached") from None

        if response.status_code != 200:
            raise SearchError(f"DuckDuckGo search returned HTTP {response.status_code}")
        return self._parse(response.text, count)

    @staticmethod
    def _parse(text: str, count: int) -> list[SearchResult]:
        soup = BeautifulSoup(text, "html.parser")
        results = []
        for link in soup.select("a.result__a"):
            href = link.get("href")
            if not isinstance(href, str):
                continue
            container = link.find_parent("div", class_="result") or link.parent
            snippet_node = (
                container.select_one(".result__snippet")
                if container is not None
                else None
            )
            results.append(
                SearchResult(
                    title=clean_text(link.get_text(" ", strip=True)),
                    snippet=clean_text(
                        snippet_node.get_text(" ", strip=True)
                        if snippet_node is not None
                        else None
                    ),
                    url=duckduckgo_result_url(href),
                    source="DuckDuckGo",
                )
            )
            if len(results) >= count:
                break
        return results


class FreeSearch:
    def __init__(
        self,
        google: SearchClient | None,
        fallback: SearchClient,
        quota: QuotaCounter | None = None,
    ) -> None:
        self.google = google
        self.fallback = fallback
        self.quota = quota

    async def search(self, query: str, count: int = 5) -> list[SearchResult]:
        validate_search(query, count)
        if self.google is not None and self.quota is not None:
            try:
                allowed = await asyncio.to_thread(self.quota.consume)
            except OSError:
                allowed = False
            if allowed:
                try:
                    results = await self.google.search(query, count)
                    if results:
                        return results
                except SearchError:
                    pass
        return await self.fallback.search(query, count)
