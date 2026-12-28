import httpx
import pytest

from googlie_bot.search import (
    DuckDuckGoSearch,
    FreeSearch,
    GoogleSearch,
    SearchError,
    SearchResult,
    clean_text,
)


class FakeSearchClient:
    def __init__(self, results=None, error=None):
        self.results = results or []
        self.error = error
        self.calls = []

    async def search(self, query, count):
        self.calls.append((query, count))
        if self.error is not None:
            raise self.error
        return self.results


class FakeQuota:
    def __init__(self, allowed):
        self.allowed = allowed
        self.calls = 0

    def consume(self):
        self.calls += 1
        return self.allowed


def test_clean_text_removes_markup_and_normalizes_whitespace():
    assert clean_text("<b>Python</b> &amp; <i>Telegram</i>\n guide") == (
        "Python & Telegram guide"
    )


@pytest.mark.asyncio
async def test_google_search_returns_clean_results():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "python"
        assert request.url.params["num"] == "2"
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "title": "<b>Python</b> guide",
                        "snippet": "A &amp; B guide",
                        "link": "https://example.com/python",
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        results = await GoogleSearch("key", "cx", client=client).search("python", 2)

    assert len(results) == 1
    assert results[0].title == "Python guide"
    assert results[0].snippet == "A & B guide"
    assert results[0].url == "https://example.com/python"
    assert results[0].source == "Google"


@pytest.mark.asyncio
async def test_google_search_error_does_not_expose_credentials():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": "denied"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SearchError) as error:
            await GoogleSearch("secret-key", "cx", client=client).search("python")

    assert "403" in str(error.value)
    assert "secret-key" not in str(error.value)


@pytest.mark.asyncio
async def test_google_search_rejects_invalid_json():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SearchError, match="invalid response"):
            await GoogleSearch("key", "cx", client=client).search("python")


@pytest.mark.asyncio
async def test_duckduckgo_search_unwraps_result_urls():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "python"
        return httpx.Response(
            200,
            text="""<div class="result results_links">
            <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage">Example</a>
            <a class="result__snippet">A &amp; B snippet</a>
            </div>""",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        results = await DuckDuckGoSearch(client=client).search("python")

    assert len(results) == 1
    assert results[0].title == "Example"
    assert results[0].snippet == "A & B snippet"
    assert results[0].url == "https://example.com/page"
    assert results[0].source == "DuckDuckGo"


@pytest.mark.asyncio
async def test_free_search_uses_fallback_without_google_credentials():
    fallback = FakeSearchClient(
        [SearchResult("DuckDuckGo", "snippet", "https://example.com", source="DuckDuckGo")]
    )

    results = await FreeSearch(None, fallback).search("python")

    assert len(fallback.calls) == 1
    assert results[0].source == "DuckDuckGo"


@pytest.mark.asyncio
async def test_free_search_uses_google_within_quota():
    google_result = SearchResult("Google", "snippet", "https://example.com")
    google = FakeSearchClient([google_result])
    fallback = FakeSearchClient()
    quota = FakeQuota(True)

    results = await FreeSearch(google, fallback, quota).search("python")

    assert results == [google_result]
    assert len(google.calls) == 1
    assert fallback.calls == []
    assert quota.calls == 1


@pytest.mark.asyncio
async def test_free_search_falls_back_when_google_fails():
    google = FakeSearchClient(error=SearchError("Google unavailable"))
    fallback_result = SearchResult(
        "DuckDuckGo", "snippet", "https://example.com", source="DuckDuckGo"
    )
    fallback = FakeSearchClient([fallback_result])

    results = await FreeSearch(google, fallback, FakeQuota(True)).search("python")

    assert results == [fallback_result]
    assert len(fallback.calls) == 1


@pytest.mark.asyncio
async def test_free_search_falls_back_when_quota_is_exhausted():
    google = FakeSearchClient([SearchResult("Google", "snippet", "https://example.com")])
    fallback = FakeSearchClient(
        [SearchResult("DuckDuckGo", "snippet", "https://example.com", source="DuckDuckGo")]
    )

    results = await FreeSearch(google, fallback, FakeQuota(False)).search("python")

    assert google.calls == []
    assert len(fallback.calls) == 1
    assert results[0].source == "DuckDuckGo"


@pytest.mark.asyncio
async def test_free_search_falls_back_on_empty_google_results():
    google = FakeSearchClient()
    fallback = FakeSearchClient(
        [SearchResult("DuckDuckGo", "snippet", "https://example.com", source="DuckDuckGo")]
    )

    results = await FreeSearch(google, fallback, FakeQuota(True)).search("python")

    assert len(google.calls) == 1
    assert len(fallback.calls) == 1
    assert results[0].source == "DuckDuckGo"
