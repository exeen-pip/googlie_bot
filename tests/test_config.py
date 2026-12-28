import pytest

from googlie_bot.config import ConfigError, Settings


VALID_ENV = {"TELEGRAM_BOT_TOKEN": "telegram-token"}


def test_from_env_reads_and_validates_settings():
    settings = Settings.from_env(
        {
            **VALID_ENV,
            "GOOGLE_CSE_API_KEY": "google-key",
            "GOOGLE_CSE_ID": "google-cx",
            "GOOGLE_DAILY_LIMIT": "80",
            "SEARCH_RESULT_COUNT": "7",
            "CACHE_TTL_SECONDS": "600",
            "HTTP_TIMEOUT_SECONDS": "20",
        }
    )

    assert settings.telegram_token == "telegram-token"
    assert settings.google_api_key == "google-key"
    assert settings.google_cse_id == "google-cx"
    assert settings.google_daily_limit == 80
    assert settings.search_count == 7
    assert settings.cache_ttl_seconds == 600
    assert settings.http_timeout_seconds == 20


def test_from_env_allows_google_credentials_to_be_absent():
    settings = Settings.from_env(VALID_ENV)

    assert settings.google_api_key == ""
    assert settings.google_cse_id == ""
    assert settings.google_daily_limit == 90


def test_from_env_reports_missing_telegram_token():
    with pytest.raises(ConfigError, match="TELEGRAM_BOT_TOKEN"):
        Settings.from_env({})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GOOGLE_DAILY_LIMIT", "-1"),
        ("GOOGLE_DAILY_LIMIT", "101"),
        ("GOOGLE_DAILY_LIMIT", "not-a-number"),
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
