from googlie_bot.formatting import (
    page_messages,
    search_results_text,
    snippet_answer,
)
from googlie_bot.pages import Page
from googlie_bot.search import SearchResult


def make_result() -> SearchResult:
    return SearchResult(
        title="Example https://example.com",
        snippet="Read https://example.com for details",
        url="https://example.com",
    )


def test_snippet_answer_does_not_include_links():
    text = snippet_answer([make_result()])

    assert "Top Google snippets:" in text
    assert "https://" not in text


def test_search_results_text_does_not_include_links():
    text = search_results_text([make_result()])

    assert "Read buttons" in text
    assert "https://" not in text


def test_fallback_source_is_shown():
    result = SearchResult(
        title="Example",
        snippet="Snippet",
        url="https://example.com",
        source="DuckDuckGo",
    )

    assert "Top DuckDuckGo snippets:" in snippet_answer([result])
    assert "DuckDuckGo results" in search_results_text([result])


def test_page_messages_are_bounded():
    page = Page(title="Example", text="word " * 5000, truncated=True)

    messages = page_messages(page)

    assert 1 <= len(messages) <= 3
    assert all(len(message) <= 3500 for message in messages)
    assert messages[0].startswith("Page: Example")
    assert "[Additional text omitted]" in messages[-1]
