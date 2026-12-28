from dataclasses import dataclass
import os
from collections.abc import Mapping


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    google_api_key: str = ""
    google_cse_id: str = ""
    google_daily_limit: int = 90
    search_count: int = 5
    cache_ttl_seconds: int = 1800
    http_timeout_seconds: float = 15.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        values = os.environ if env is None else env
        if not values.get("TELEGRAM_BOT_TOKEN", "").strip():
            raise ConfigError("Missing required environment variable: TELEGRAM_BOT_TOKEN")

        try:
            google_daily_limit = int(values.get("GOOGLE_DAILY_LIMIT", "90"))
            search_count = int(values.get("SEARCH_RESULT_COUNT", "5"))
            cache_ttl_seconds = int(values.get("CACHE_TTL_SECONDS", "1800"))
            http_timeout_seconds = float(values.get("HTTP_TIMEOUT_SECONDS", "15"))
        except ValueError as exc:
            raise ConfigError("Numeric settings must be valid numbers") from exc

        if not 0 <= google_daily_limit <= 100:
            raise ConfigError("GOOGLE_DAILY_LIMIT must be between 0 and 100")
        if not 1 <= search_count <= 10:
            raise ConfigError("SEARCH_RESULT_COUNT must be between 1 and 10")
        if not 60 <= cache_ttl_seconds <= 86400:
            raise ConfigError("CACHE_TTL_SECONDS must be between 60 and 86400")
        if not 1 <= http_timeout_seconds <= 60:
            raise ConfigError("HTTP_TIMEOUT_SECONDS must be between 1 and 60")

        return cls(
            telegram_token=values["TELEGRAM_BOT_TOKEN"].strip(),
            google_api_key=values.get("GOOGLE_CSE_API_KEY", "").strip(),
            google_cse_id=values.get("GOOGLE_CSE_ID", "").strip(),
            google_daily_limit=google_daily_limit,
            search_count=search_count,
            cache_ttl_seconds=cache_ttl_seconds,
            http_timeout_seconds=http_timeout_seconds,
        )
