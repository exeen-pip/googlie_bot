from googlie_bot.memory import MemoryStore
from googlie_bot.search import SearchResult


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def make_result(title: str) -> SearchResult:
    return SearchResult(title=title, snippet="snippet", url="https://example.com")


def test_results_are_owner_checked_and_expire():
    clock = Clock()
    store = MemoryStore(ttl_seconds=60, clock=clock)
    result_id = store.put_result(make_result("One"), owner_id=1, chat_id=10)

    assert store.get_result(result_id, 1).title == "One"
    assert store.get_result(result_id, 2) is None

    store.set_recent_results(10, 1, [result_id])
    assert store.get_recent_result(10, 1, 1).title == "One"
    assert store.get_recent_result(10, 1, 2) is None

    clock.now = 61
    assert store.get_result(result_id, 1) is None
    assert store.get_recent_result(10, 1, 1) is None


def test_recent_messages_are_bounded_and_cleared():
    store = MemoryStore(max_messages=2)
    for text in ("one", "two", "three"):
        store.remember_message(10, 1, text)

    assert [message.text for message in store.recent_messages(10)] == [
        "two",
        "three",
    ]

    store.clear_chat(10, 1)
    assert store.recent_messages(10) == []
