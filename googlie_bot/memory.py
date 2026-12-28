from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from .search import SearchResult


@dataclass(frozen=True)
class RememberedMessage:
    user_id: int
    text: str
    expires_at: float


@dataclass(frozen=True)
class StoredResult:
    result: SearchResult
    owner_id: int
    chat_id: int
    expires_at: float


@dataclass(frozen=True)
class RecentResults:
    owner_id: int
    result_ids: tuple[str, ...]
    expires_at: float


class MemoryStore:
    def __init__(
        self,
        ttl_seconds: int = 1800,
        max_messages: int = 10,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("TTL must be positive")
        if max_messages <= 0:
            raise ValueError("max_messages must be positive")
        self.ttl_seconds = ttl_seconds
        self.max_messages = max_messages
        self._clock = clock
        self._results: OrderedDict[str, StoredResult] = OrderedDict()
        self._recent: OrderedDict[int, RecentResults] = OrderedDict()
        self._messages: OrderedDict[int, list[RememberedMessage]] = OrderedDict()

    def _expiry(self) -> float:
        return self._clock() + self.ttl_seconds

    def _purge(self) -> None:
        now = self._clock()
        self._results = OrderedDict(
            (key, value)
            for key, value in self._results.items()
            if value.expires_at > now
        )
        self._recent = OrderedDict(
            (key, value)
            for key, value in self._recent.items()
            if value.expires_at > now
        )
        self._messages = OrderedDict(
            (key, [message for message in messages if message.expires_at > now])
            for key, messages in self._messages.items()
        )
        self._messages = OrderedDict(
            (key, messages) for key, messages in self._messages.items() if messages
        )

    def put_result(self, result: SearchResult, owner_id: int, chat_id: int) -> str:
        self._purge()
        result_id = uuid4().hex
        while result_id in self._results:
            result_id = uuid4().hex
        self._results[result_id] = StoredResult(
            result=result,
            owner_id=owner_id,
            chat_id=chat_id,
            expires_at=self._expiry(),
        )
        self._results.move_to_end(result_id)
        while len(self._results) > 500:
            self._results.popitem(last=False)
        return result_id

    def get_result(self, result_id: str, owner_id: int) -> SearchResult | None:
        self._purge()
        stored = self._results.get(result_id)
        if stored is None or stored.owner_id != owner_id:
            return None
        self._results.move_to_end(result_id)
        return stored.result

    def set_recent_results(
        self, chat_id: int, owner_id: int, result_ids: list[str]
    ) -> None:
        self._purge()
        self._recent[chat_id] = RecentResults(
            owner_id=owner_id,
            result_ids=tuple(result_ids),
            expires_at=self._expiry(),
        )
        self._recent.move_to_end(chat_id)
        while len(self._recent) > 100:
            self._recent.popitem(last=False)

    def get_recent_result(
        self, chat_id: int, owner_id: int, number: int
    ) -> SearchResult | None:
        self._purge()
        recent = self._recent.get(chat_id)
        if (
            recent is None
            or recent.owner_id != owner_id
            or not 1 <= number <= len(recent.result_ids)
        ):
            return None
        return self.get_result(recent.result_ids[number - 1], owner_id)

    def remember_message(self, chat_id: int, user_id: int, text: str) -> None:
        self._purge()
        if not text.strip():
            return
        messages = self._messages.get(chat_id, [])
        messages.append(
            RememberedMessage(
                user_id=user_id,
                text=text[:2000],
                expires_at=self._expiry(),
            )
        )
        self._messages[chat_id] = messages[-self.max_messages :]
        self._messages.move_to_end(chat_id)
        while len(self._messages) > 100:
            self._messages.popitem(last=False)

    def recent_messages(self, chat_id: int) -> list[RememberedMessage]:
        self._purge()
        return list(self._messages.get(chat_id, []))

    def clear_chat(self, chat_id: int, user_id: int) -> None:
        self._purge()
        self._recent.pop(chat_id, None)
        self._messages.pop(chat_id, None)
        self._results = OrderedDict(
            (key, value)
            for key, value in self._results.items()
            if not (value.chat_id == chat_id and value.owner_id == user_id)
        )

    def clear(self) -> None:
        self._results.clear()
        self._recent.clear()
        self._messages.clear()
