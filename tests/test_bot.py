from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from googlie_bot import __version__
from googlie_bot.bot import GooglieBot
from googlie_bot.config import Settings
from googlie_bot.memory import MemoryStore
from googlie_bot.pages import Page
from googlie_bot.search import SearchError, SearchResult


class FakeSearch:
    def __init__(self, results=None, error=None):
        self.results = results or []
        self.error = error
        self.calls = []

    async def search(self, query, count):
        self.calls.append((query, count))
        if self.error is not None:
            raise self.error
        return self.results


class FakeReader:
    def __init__(self, page=None, error=None):
        self.page = page
        self.error = error

    async def read(self, url):
        if self.error is not None:
            raise self.error
        return self.page


def make_settings() -> Settings:
    return Settings(
        telegram_token="123456:TEST_TOKEN",
        google_api_key="key",
        google_cse_id="cx",
    )


def make_update(text: str, chat_type: str = "private"):
    return SimpleNamespace(
        effective_message=SimpleNamespace(text=text, reply_text=AsyncMock()),
        effective_chat=SimpleNamespace(id=10, type=chat_type),
        effective_user=SimpleNamespace(id=20),
    )


def make_context(args=None):
    return SimpleNamespace(
        args=args or [], bot=SimpleNamespace(send_message=AsyncMock())
    )


def make_result() -> SearchResult:
    return SearchResult(
        title="Example",
        snippet="A useful snippet https://example.com",
        url="https://example.com",
    )


def make_bot(search=None, reader=None) -> GooglieBot:
    return GooglieBot(
        settings=make_settings(),
        search_client=search or FakeSearch([make_result()]),
        reader=reader or FakeReader(Page(title="Example", text="Page body")),
        store=MemoryStore(),
    )


@pytest.mark.asyncio
async def test_ask_returns_snippet_text_without_links():
    bot = make_bot()
    update = make_update("/ask python")

    await bot.ask(update, make_context(["python"]))

    text = update.effective_message.reply_text.await_args.args[0]
    assert "Top Google snippets:" in text
    assert "https://" not in text


@pytest.mark.asyncio
async def test_search_adds_read_buttons_without_urls():
    bot = make_bot()
    update = make_update("/search python")

    await bot.search(update, make_context(["python"]))

    kwargs = update.effective_message.reply_text.await_args.kwargs
    button = kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.text == "Read 1"
    assert button.callback_data.startswith("read:")
    assert "http" not in button.callback_data


@pytest.mark.asyncio
async def test_private_plain_text_is_searched():
    search = FakeSearch([make_result()])
    bot = make_bot(search=search)
    update = make_update("python tutorials")

    await bot.handle_text(update, make_context())

    assert search.calls == [("python tutorials", 5)]


@pytest.mark.asyncio
async def test_version_reports_package_version():
    bot = make_bot()
    update = make_update("/version")

    await bot.version(update, make_context())

    text = update.effective_message.reply_text.await_args.args[0]
    assert __version__ in text


@pytest.mark.asyncio
async def test_read_callback_fetches_page():
    bot = make_bot()
    result_id = bot.store.put_result(make_result(), owner_id=20, chat_id=10)
    query = SimpleNamespace(data=f"read:{result_id}", answer=AsyncMock())
    update = make_update("")
    update.callback_query = query
    context = make_context()

    await bot.read_callback(update, context)

    query.answer.assert_awaited()
    context.bot.send_message.assert_awaited()
    text = context.bot.send_message.await_args.args[1]
    assert "Page body" in text


@pytest.mark.asyncio
async def test_inline_query_returns_personal_articles():
    bot = make_bot()
    inline_query = SimpleNamespace(query="python", answer=AsyncMock())
    update = SimpleNamespace(inline_query=inline_query)

    await bot.inline_query(update, make_context())

    kwargs = inline_query.answer.await_args.kwargs
    articles = inline_query.answer.await_args.args[0]
    assert kwargs["is_personal"] is True
    assert "https://" not in articles[0].input_message_content.message_text
    assert "https://" not in articles[0].description


@pytest.mark.asyncio
async def test_search_errors_are_shown_without_tracebacks():
    bot = make_bot(search=FakeSearch(error=SearchError("Search failed")))
    update = make_update("/ask python")

    await bot.ask(update, make_context(["python"]))

    text = update.effective_message.reply_text.await_args.args[0]
    assert text == "Search failed"


def test_application_constructs_with_all_handlers():
    application = make_bot().build_application()

    assert sum(len(handlers) for handlers in application.handlers.values()) == 10
    assert len(application.error_handlers) == 1
