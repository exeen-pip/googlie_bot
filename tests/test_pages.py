import socket

import httpx
import pytest

from googlie_bot.pages import PageError, PageReader, extract_url, validate_web_url


@pytest.mark.asyncio
async def test_page_reader_extracts_readable_article_text():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text="""<html><head><title>Example title</title></head><body>
            <nav>Navigation</nav><article><h1>Heading</h1>
            <p>Visible article text</p><script>Script text</script>
            </article></body></html>""",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        reader = PageReader(client=client, validator=lambda url: None)
        page = await reader.read("https://example.com/article")

    assert page.title == "Example title"
    assert "Visible article text" in page.text
    assert "Script text" not in page.text
    assert "Navigation" not in page.text


@pytest.mark.asyncio
async def test_page_reader_validates_redirect_targets():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302, headers={"location": "http://127.0.0.1/private"}
        )

    def validator(url: str) -> None:
        if "127.0.0.1" in url:
            raise PageError("blocked")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        reader = PageReader(client=client, validator=validator)
        with pytest.raises(PageError, match="blocked"):
            await reader.read("https://example.com")


def test_validate_web_url_blocks_private_addresses(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))
        ],
    )

    with pytest.raises(PageError, match="private"):
        validate_web_url("http://example.com")


def test_validate_web_url_rejects_non_web_schemes():
    with pytest.raises(PageError, match="http"):
        validate_web_url("file:///etc/passwd")


def test_extract_url_removes_surrounding_punctuation():
    assert extract_url("Read (https://example.com/page).") == (
        "https://example.com/page"
    )
    assert extract_url("no link") is None
