import pytest

from googlie_bot.config import ConfigError, Settings


VALID_ENV = {
    "TELEGRAM_BOT_TOKEN": "telegram-token",
    "GOOGLE_CSE_API_KEY": "google-key",
    "GOOGLE_CSE_ID": "google-cx",
}


def test_from_env_reads_and_validates_settings():
    settings = Settings.from_env(
        {
            **VALID_ENV,
            "SEARCH_RESULT_COUNT": "7",
            "CACHE_TTL_SECONDS": "600",
            "HTTP_TIMEOUT_SECONDS": "20",
        }
    )

    assert settings.telegram_token == "telegram-token"
    assert settings.search_count == 7
    assert settings.cache_ttl_seconds == 600
    assert settings.http_timeout_seconds == 20


def test_from_env_reports_missing_variables():
    with pytest.raises(ConfigError, match="GOOGLE_CSE_ID"):
        Settings.from_env(
            {
                "TELEGRAM_BOT_TOKEN": "telegram-token",
                "GOOGLE_CSE_API_KEY": "google-key",
            }
        )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SEARCH_RESULT_COUNT", "0"),
        ("SEARCH_RESULT_COUNT", "11"),
        ("CACHE_TTL_SECONDS", "59"),
        ("HTTP_TIMEOUT_SECONDS", "0"),
        ("HTTP_TIMEOUT_SECONDS", "not-a-number"),
    ],
)
def test_from_env_rejects_invalid_numeric_settings(name, value):
    with pytest.raises(ConfigError):
        Settings.from_env({**VALID_ENV, name: value})
