from collections.abc import Callable
from datetime import date
import json
from pathlib import Path
from threading import Lock


class QuotaCounter:
    def __init__(
        self,
        path: Path,
        limit: int,
        today: Callable[[], str] | None = None,
    ) -> None:
        if not 0 <= limit <= 100:
            raise ValueError("Quota limit must be between 0 and 100")
        self.path = path
        self.limit = limit
        self._today = today or (lambda: date.today().isoformat())
        self._lock = Lock()

    def consume(self) -> bool:
        with self._lock:
            today = self._today()
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                data = {}
            except (OSError, ValueError, TypeError):
                return False
            if not isinstance(data, dict):
                return False

            if data.get("date") == today:
                try:
                    count = int(data.get("count", 0))
                except (TypeError, ValueError):
                    return False
            else:
                count = 0
            if count < 0 or count >= self.limit:
                return False

            temporary = self.path.with_name(self.path.name + ".tmp")
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temporary.write_text(
                    json.dumps({"date": today, "count": count + 1}),
                    encoding="utf-8",
                )
                temporary.replace(self.path)
            except OSError:
                return False
            return True
