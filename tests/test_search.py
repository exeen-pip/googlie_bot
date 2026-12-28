import httpx
import pytest

from googlie_bot.search import GoogleSearch, SearchError, clean_text


def test_clean_text_removes_markup_and_normalizes_whitespace():
    assert clean_text("<b>Python</b> &amp; <i>Telegram</i>\n guide") == (
        "Python & Telegram guide"
    )


@pytest.mark.asyncio
async def test_search_returns_clean_results():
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


@pytest.mark.asyncio
async def test_search_error_does_not_expose_credentials():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": "denied"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SearchError) as error:
            await GoogleSearch("secret-key", "cx", client=client).search("python")

    assert "403" in str(error.value)
    assert "secret-key" not in str(error.value)


@pytest.mark.asyncio
async def test_search_rejects_invalid_json():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SearchError, match="invalid response"):
            await GoogleSearch("key", "cx", client=client).search("python")
