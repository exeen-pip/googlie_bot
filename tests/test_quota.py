import json

from googlie_bot.quota import QuotaCounter


def test_quota_counter_enforces_limit_and_resets_daily(tmp_path):
    path = tmp_path / "quota.json"
    today = ["2026-01-01"]
    counter = QuotaCounter(path, 2, lambda: today[0])

    assert counter.consume() is True
    assert QuotaCounter(path, 2, lambda: today[0]).consume() is True
    assert QuotaCounter(path, 2, lambda: today[0]).consume() is False
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "date": "2026-01-01",
        "count": 2,
    }

    today[0] = "2026-01-02"
    assert counter.consume() is True


def test_quota_counter_fails_closed_for_invalid_file(tmp_path):
    path = tmp_path / "quota.json"
    path.write_text("not-json", encoding="utf-8")

    assert QuotaCounter(path, 1).consume() is False


def test_zero_quota_disables_google_consumption(tmp_path):
    counter = QuotaCounter(tmp_path / "quota.json", 0)

    assert counter.consume() is False
