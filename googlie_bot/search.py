from dataclasses import dataclass
import re

import httpx
from bs4 import BeautifulSoup


class SearchError(RuntimeError):
    pass


@dataclass(frozen=True)
class SearchResult:
    title: str
    snippet: str
    url: str


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = BeautifulSoup(value, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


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
        query = query.strip()
        if not query:
            raise ValueError("Search query cannot be empty")
        if not 1 <= count <= 10:
            raise ValueError("Search count must be between 1 and 10")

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
                )
            )
        return results
