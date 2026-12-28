# googlie_bot

A Telegram bot that searches Google through a PC at home. It returns text instead of opening apps or sending search-result links, and it can fetch a page on your behalf when you press **Read** or paste a URL.

## Features

- `/ask <query>` returns direct text built from the top Google result snippets.
- `/search <query>` returns numbered results with **Read** buttons.
- Inline mode returns personal, link-free results in any Telegram chat.
- `/read <number>` reads a result from the latest search.
- `/read <url>` or a pasted URL fetches and extracts readable page text.
- `/start`, `/help`, `/version`, and `/clear` commands.
- No database, persistent search history, or AI model. Recent messages and search results exist only in memory with an expiry time.

## Commands

| Command | Purpose |
| --- | --- |
| `/start` | Open the quick-start instructions. |
| `/help` | Show all instructions. |
| `/version` | Show the bot version. |
| `/ask <query>` | Return top Google snippets as plain text. |
| `/search <query>` | Return results with private Read buttons. |
| `/read <number>` | Read a result from the latest search. |
| `/read <url>` | Fetch and read a specific page. |
| `/clear` | Clear this chat's temporary data. |

In a private chat, sending only a query performs `/ask`. In any chat, type `@your_bot_username` followed by a query to use inline mode.

## Privacy and safety

- The bot does not write conversations, queries, or search results to a database.
- Temporary messages and results expire after `CACHE_TTL_SECONDS`; `/clear` and restarting the bot also remove them.
- HTTP request logging is kept at warning level so query strings and API keys are not written to normal logs.
- Outgoing search results and page messages have URLs removed and web previews disabled.
- The page reader accepts only HTTP(S), standard web ports, and publicly routable addresses. It blocks local, private, loopback, link-local, and otherwise non-public addresses, including redirect targets.
- Page downloads have timeout, redirect, content-type, and size limits.

Telegram still stores messages on its own servers. Google and any fetched website receive the corresponding requests. This bot cannot make Telegram fully offline.

## Setup on Windows

### 1. Create the Telegram bot

1. Open BotFather in Telegram and send `/newbot`.
2. Choose a name and username, then save the bot token.
3. Send `/setinline` to BotFather and enable inline mode for the bot.
4. Bot commands are also registered automatically when the bot starts.

### 2. Create Google Custom Search credentials

1. Create a programmable search engine and choose to search the entire web if you want general Google results.
2. Copy its search engine ID (CX).
3. In Google Cloud, enable the Custom Search / Programmable Search API and create an API key.
4. Check the API quota and billing requirements for your account.

### 3. Configure and run

From PowerShell in the repository folder:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
notepad .env
```

Fill in `.env` locally:

```dotenv
TELEGRAM_BOT_TOKEN=your_botfather_token
GOOGLE_CSE_API_KEY=your_google_api_key
GOOGLE_CSE_ID=your_search_engine_id
SEARCH_RESULT_COUNT=5
CACHE_TTL_SECONDS=1800
HTTP_TIMEOUT_SECONDS=15
```

Then start the bot:

```powershell
.venv\Scripts\python.exe -m googlie_bot
```

The `.env` file is ignored by Git. Do not commit or paste its values.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Required | BotFather token. |
| `GOOGLE_CSE_API_KEY` | Required | Google Custom Search API key. |
| `GOOGLE_CSE_ID` | Required | Programmable search engine ID. |
| `SEARCH_RESULT_COUNT` | `5` | Results per search, from 1 to 10. |
| `CACHE_TTL_SECONDS` | `1800` | Lifetime of temporary in-memory data. |
| `HTTP_TIMEOUT_SECONDS` | `15` | Timeout for search and page requests. |

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
```

Tests use mocked Google, Telegram, and page responses; they do not require real credentials or network access.

## Limitations

- Your PC must stay online for Google searches and page fetching.
- Google Custom Search quotas apply.
- Some websites block automated readers or require JavaScript; the bot returns extracted HTML/plain text only.
- `/ask` uses snippets rather than an AI-generated answer.
- Inline mode must be enabled with BotFather before it appears in other chats.
