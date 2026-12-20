from pathlib import Path

import pytest
import requests

from pipeline import config, trending
from pipeline.trending import parse_trending, trending_url

FIXTURE = Path(__file__).parent / "fixtures" / "trending_weekly.html"


def test_parses_real_rows():
    rows = parse_trending(FIXTURE.read_text(encoding="utf-8"))
    assert [r["repo"] for r in rows] == [
        "cloudflare/security-audit-skill", "morluto/rea", "example/no-description"]
    first = rows[0]
    assert first == {
        "rank": 1,
        "repo": "cloudflare/security-audit-skill",
        "description": "A coding-agent skill for multi-phase security audits with "
                       "independently verified, machine-readable findings",
        "language": "JavaScript",
        "stars_total": 43755,
        "forks": 2730,
        "stars_period": 11223,
    }
    assert rows[1]["stars_total"] == 377278
    assert rows[1]["stars_period"] == 88243


def test_missing_fields_and_old_fork_link():
    row = parse_trending(FIXTURE.read_text(encoding="utf-8"))[2]
    assert row["description"] is None
    assert row["language"] is None
    assert row["forks"] == 9
    assert row["stars_period"] == 1


def test_empty_page():
    assert parse_trending("<html><body></body></html>") == []


def test_urls():
    assert trending_url() == "https://github.com/trending?since=weekly"
    assert trending_url("c%23", "daily") == "https://github.com/trending/c%23?since=daily"


class FakeResponse:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


class FakeSession:
    """Returns (or raises) the queued outcomes in order."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def get(self, url, timeout):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr(config, "RETRY_DELAY", 0)
    monkeypatch.setattr(trending.time, "sleep", lambda s: None)


def test_fetch_retries_gateway_timeout(no_wait):
    session = FakeSession(FakeResponse(504), FakeResponse(502), FakeResponse(200, "ok"))
    assert trending.fetch_trending(session) == "ok"
    assert session.calls == 3


def test_fetch_retries_dropped_connection(no_wait):
    session = FakeSession(requests.ConnectionError("reset"), FakeResponse(200, "ok"))
    assert trending.fetch_trending(session) == "ok"


def test_fetch_gives_up_after_all_attempts(no_wait, monkeypatch):
    monkeypatch.setattr(config, "FETCH_ATTEMPTS", 3)
    session = FakeSession(*[FakeResponse(504)] * 3)
    with pytest.raises(requests.HTTPError):
        trending.fetch_trending(session)
    assert session.calls == 3


def test_fetch_does_not_retry_client_errors(no_wait):
    session = FakeSession(FakeResponse(404))
    with pytest.raises(requests.HTTPError):
        trending.fetch_trending(session)
    assert session.calls == 1
