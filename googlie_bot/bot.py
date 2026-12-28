import logging
from pathlib import Path

from dotenv import load_dotenv
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    InlineQueryHandler,
    MessageHandler,
    filters,
)

from . import __version__
from .config import ConfigError, Settings
from .formatting import (
    page_messages,
    search_results_text,
    shorten,
    snippet_answer,
    without_urls,
)
from .memory import MemoryStore
from .pages import PageError, PageReader, extract_url
from .quota import QuotaCounter
from .search import (
    DuckDuckGoSearch,
    FreeSearch,
    GoogleSearch,
    SearchClient,
    SearchError,
    SearchResult,
)


logger = logging.getLogger(__name__)

HELP_TEXT = (
    "Googlie searches the web through your PC using free providers.\n\n"
    "/start — open this quick-start\n"
    "/help — show all instructions\n"
    "/ask <query> — direct text from top web snippets, without links\n"
    "/search <query> — numbered web results with Read buttons\n"
    "Google uses a local free-quota cap; DuckDuckGo is the automatic fallback.\n"
    "/read <number> — read a result from the latest search\n"
    "/read <url> or paste a link — fetch and read a page\n"
    "In a private chat, you can also send just a query.\n"
    "In any chat, type @your_bot_username followed by a query for inline results.\n"
    "/clear — erase this chat's temporary data\n"
    "/version — show the bot version\n\n"
    "No database is used. Temporary data expires and is cleared on restart."
)


class GooglieBot:
    def __init__(
        self,
        settings: Settings,
        search_client: SearchClient,
        reader: PageReader,
        store: MemoryStore,
    ) -> None:
        self.settings = settings
        self.search_client = search_client
        self.reader = reader
        self.store = store

    def build_application(self) -> Application:
        async def post_init(application: Application) -> None:
            await application.bot.set_my_commands(
                [
                    BotCommand("start", "Start and quick help"),
                    BotCommand("help", "Show instructions"),
                    BotCommand("version", "Show bot version"),
                    BotCommand("ask", "Get text from web snippets"),
                    BotCommand("search", "Search the web with Read buttons"),
                    BotCommand("read", "Read a result number or URL"),
                    BotCommand("clear", "Clear temporary chat data"),
                ]
            )

        application = (
            Application.builder()
            .token(self.settings.telegram_token)
            .post_init(post_init)
            .build()
        )
        application.add_handler(CommandHandler("start", self.start))
        application.add_handler(CommandHandler("help", self.help))
        application.add_handler(CommandHandler("version", self.version))
        application.add_handler(CommandHandler("ask", self.ask))
        application.add_handler(CommandHandler("search", self.search))
        application.add_handler(CommandHandler("read", self.read))
        application.add_handler(CommandHandler("clear", self.clear))
        application.add_handler(
            CallbackQueryHandler(self.read_callback, pattern=r"^read:[a-f0-9]{32}$")
        )
        application.add_handler(InlineQueryHandler(self.inline_query))
        application.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text)
        )
        application.add_error_handler(self.on_error)
        return application

    @staticmethod
    def _ids(update: Update) -> tuple[int, int] | None:
        chat = update.effective_chat
        user = update.effective_user
        if chat is None or user is None:
            return None
        return chat.id, user.id

    def _remember(self, update: Update) -> None:
        ids = self._ids(update)
        message = update.effective_message
        if ids is not None and message is not None and message.text:
            self.store.remember_message(ids[0], ids[1], message.text)

    async def _reply(self, update: Update, text: str, **kwargs) -> None:
        message = update.effective_message
        if message is not None:
            await message.reply_text(
                text, disable_web_page_preview=True, **kwargs
            )

    def _cache_results(
        self, update: Update, results: list[SearchResult]
    ) -> list[str]:
        ids = self._ids(update)
        if ids is None:
            return []
        chat_id, user_id = ids
        result_ids = [
            self.store.put_result(result, user_id, chat_id) for result in results
        ]
        self.store.set_recent_results(chat_id, user_id, result_ids)
        return result_ids

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        await self._reply(update, HELP_TEXT)

    async def help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        await self._reply(update, HELP_TEXT)

    async def version(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        await self._reply(update, f"googlie_bot {__version__}")

    async def clear(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        ids = self._ids(update)
        if ids is None:
            return
        chat_id, user_id = ids
        self.store.clear_chat(chat_id, user_id)
        await self._reply(update, "Temporary data for this chat was cleared.")

    async def _ask_query(self, update: Update, query: str) -> None:
        try:
            results = await self.search_client.search(
                query, self.settings.search_count
            )
        except SearchError as exc:
            await self._reply(update, str(exc))
            return
        if not results:
            await self._reply(update, "No search results found.")
            return
        self._cache_results(update, results)
        await self._reply(update, snippet_answer(results))

    async def ask(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        query = " ".join(context.args or []).strip()
        if not query:
            await self._reply(update, "Usage: /ask <query>")
            return
        await self._ask_query(update, query)

    async def search(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        query = " ".join(context.args or []).strip()
        if not query:
            await self._reply(update, "Usage: /search <query>")
            return
        try:
            results = await self.search_client.search(
                query, self.settings.search_count
            )
        except SearchError as exc:
            await self._reply(update, str(exc))
            return
        if not results:
            await self._reply(update, "No search results found.")
            return

        result_ids = self._cache_results(update, results)
        keyboard = [
            [
                InlineKeyboardButton(
                    f"Read {index}", callback_data=f"read:{result_id}"
                )
            ]
            for index, result_id in enumerate(result_ids, 1)
        ]
        await self._reply(
            update,
            search_results_text(results),
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    async def _send_page(
        self, context: ContextTypes.DEFAULT_TYPE, chat_id: int, url: str
    ) -> None:
        try:
            page = await self.reader.read(url)
        except PageError as exc:
            await context.bot.send_message(
                chat_id,
                f"Could not read page: {exc}",
                disable_web_page_preview=True,
            )
            return
        for text in page_messages(page):
            await context.bot.send_message(
                chat_id, text, disable_web_page_preview=True
            )

    async def read(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._remember(update)
        ids = self._ids(update)
        if ids is None:
            return
        chat_id, user_id = ids
        args = context.args or []
        if not args:
            await self._reply(
                update, "Usage: /read <number> or /read <url>"
            )
            return
        target = " ".join(args).strip().strip("<>")
        if target.isdigit():
            result = self.store.get_recent_result(
                chat_id, user_id, int(target)
            )
            if result is None:
                await self._reply(
                    update,
                    "That result is unavailable or expired. Run /search again.",
                )
                return
            await self._send_page(context, chat_id, result.url)
            return
        await self._send_page(context, chat_id, target)

    async def handle_text(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        self._remember(update)
        ids = self._ids(update)
        message = update.effective_message
        if ids is None or message is None or not message.text:
            return
        chat_id, _ = ids
        text = message.text.strip()
        url = extract_url(text)
        if url is not None:
            await self._send_page(context, chat_id, url)
            return
        if update.effective_chat.type == "private" and text:
            await self._ask_query(update, text)

    async def read_callback(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        ids = self._ids(update)
        if query is None or ids is None:
            return
        chat_id, user_id = ids
        await query.answer("Fetching page…")
        result_id = query.data.split(":", 1)[1] if query.data else ""
        result = self.store.get_result(result_id, user_id)
        if result is None:
            await context.bot.send_message(
                chat_id,
                "This Read button expired. Run /search again.",
                disable_web_page_preview=True,
            )
            return
        await self._send_page(context, chat_id, result.url)

    async def inline_query(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        inline_query = update.inline_query
        if inline_query is None:
            return
        query = inline_query.query.strip()
        if not query:
            articles = [
                InlineQueryResultArticle(
                    id="help",
                    title="Googlie help",
                    input_message_content=InputTextMessageContent(HELP_TEXT),
                )
            ]
            await inline_query.answer(
                articles, cache_time=0, is_personal=True
            )
            return

        try:
            results = await self.search_client.search(query, 5)
        except SearchError as exc:
            articles = [
                InlineQueryResultArticle(
                    id="error",
                    title="Search unavailable",
                    input_message_content=InputTextMessageContent(str(exc)),
                )
            ]
            await inline_query.answer(
                articles, cache_time=0, is_personal=True
            )
            return
        if not results:
            articles = [
                InlineQueryResultArticle(
                    id="empty",
                    title="No results",
                    input_message_content=InputTextMessageContent(
                        "No search results found."
                    ),
                )
            ]
            await inline_query.answer(
                articles, cache_time=0, is_personal=True
            )
            return

        articles = []
        for index, result in enumerate(results, 1):
            title = shorten(without_urls(result.title), 60) or f"Result {index}"
            snippet = shorten(without_urls(result.snippet), 1000)
            text = f"{title}\n\n{snippet}".strip()
            articles.append(
                InlineQueryResultArticle(
                    id=str(index),
                    title=title,
                    description=shorten(without_urls(result.snippet), 200) or None,
                    input_message_content=InputTextMessageContent(
                        without_urls(text)
                    ),
                )
            )
        await inline_query.answer(articles, cache_time=0, is_personal=True)

    async def on_error(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        logger.error("Bot handler failed: %s", type(context.error).__name__)


def main() -> None:
    load_dotenv()
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        raise SystemExit(str(exc)) from None

    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    store = MemoryStore(settings.cache_ttl_seconds)
    google = None
    quota = None
    if (
        settings.google_api_key
        and settings.google_cse_id
        and settings.google_daily_limit > 0
    ):
        google = GoogleSearch(
            api_key=settings.google_api_key,
            cse_id=settings.google_cse_id,
            timeout=settings.http_timeout_seconds,
        )
        quota = QuotaCounter(
            Path(".googlie_quota.json"), settings.google_daily_limit
        )
    search_client = FreeSearch(
        google=google,
        fallback=DuckDuckGoSearch(timeout=settings.http_timeout_seconds),
        quota=quota,
    )
    googlie = GooglieBot(
        settings=settings,
        search_client=search_client,
        reader=PageReader(timeout=settings.http_timeout_seconds),
        store=store,
    )
    application = googlie.build_application()
    application.run_polling(allowed_updates=Update.ALL_TYPES)
