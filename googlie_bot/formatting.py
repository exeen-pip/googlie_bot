import re
from collections.abc import Sequence

from .pages import Page
from .search import SearchResult


URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)


def without_urls(text: str) -> str:
    return URL_PATTERN.sub("", text)


def shorten(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def snippet_answer(results: Sequence[SearchResult], max_results: int = 3) -> str:
    if not results:
        return "No Google results found."
    lines = [f"Top {results[0].source} snippets:"]
    for result in results[:max_results]:
        text = without_urls(result.snippet or result.title)
        lines.append(f"• {shorten(text, 500)}")
    return "\n".join(lines)


def search_results_text(results: Sequence[SearchResult]) -> str:
    if not results:
        return "No Google results found."
    lines = [f"{results[0].source} results — use the Read buttons:"]
    for index, result in enumerate(results, 1):
        title = shorten(without_urls(result.title), 120) or f"Result {index}"
        snippet = shorten(without_urls(result.snippet), 220)
        lines.append(f"{index}. {title}")
        if snippet:
            lines.append(snippet)
    return "\n".join(lines)


def chunk_text(text: str, limit: int = 3500, max_chunks: int = 3) -> list[str]:
    if limit < 100 or max_chunks < 1:
        raise ValueError("Invalid chunk settings")
    chunks = []
    remaining = text.strip()
    while remaining and len(chunks) < max_chunks:
        if len(remaining) <= limit:
            chunks.append(remaining)
            remaining = ""
            break
        cut = remaining.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = remaining.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].lstrip()

    if remaining and chunks:
        notice = "\n\n[Additional text omitted]"
        chunks[-1] = chunks[-1][: limit - len(notice)].rstrip() + notice
    return chunks or ["[No readable text]"]


def page_messages(page: Page) -> list[str]:
    title = shorten(without_urls(page.title), 120) or "Web page"
    header = f"Page: {title}"
    if page.truncated:
        header += " (truncated)"
    return chunk_text(f"{header}\n\n{without_urls(page.text)}")
