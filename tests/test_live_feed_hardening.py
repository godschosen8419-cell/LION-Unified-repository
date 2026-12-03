from types import SimpleNamespace

import pytest

from app import broadcasts
from app import routes


def test_event_record_ignores_malformed_nested_espn_values() -> None:
    record = broadcasts._event_record(
        {
            "id": "event-1",
            "name": "Malformed payload should not crash",
            "competitions": ["unexpected-string", None],
            "status": "unexpected-string",
            "links": "unexpected-string",
        },
        "nfl",
        "football",
    )
    assert record["event_id"] == "event-1"
    assert record["home_team"] is None
    assert record["away_team"] is None
    assert record["broadcasts"] == []
    assert record["event_url"] is None


def test_event_record_normalizes_valid_competitors_and_broadcasts() -> None:
    record = broadcasts._event_record(
        {
            "id": "event-2",
            "competitions": [{
                "competitors": [
                    {"homeAway": "home", "team": {"displayName": "Home Team"}, "score": "21"},
                    {"homeAway": "away", "team": {"displayName": "Away Team"}, "score": "14"},
                    "bad-competitor",
                ],
                "broadcasts": [
                    {"names": ["CBS"], "market": {"url": "https://example.com/watch"}},
                    "bad-broadcast",
                ],
            }],
            "status": {"type": {"name": "In Progress", "state": "in"}},
            "links": [{"rel": ["summary"], "href": "https://example.com/event"}],
        },
        "nfl",
        "football",
    )
    assert record["home_team"] == "Home Team"
    assert record["away_team"] == "Away Team"
    assert record["home_score"] == 21.0
    assert record["away_score"] == 14.0
    assert record["broadcasts"][0]["watch_url"] == "https://example.com/watch"
    assert record["event_url"] == "https://example.com/event"


@pytest.mark.asyncio
async def test_market_events_fetches_each_requested_sport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ODDS_API_KEY", "test-key")
    requested_urls: list[str] = []

    class FakeResponse:
        status_code = 200
        headers = {"x-requests-remaining": "99"}

        def json(self) -> list[dict]:
            return [{"id": "game", "bookmakers": []}]

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def get(self, url: str, **kwargs):
            requested_urls.append(url)
            return FakeResponse()

    monkeypatch.setattr(routes.httpx, "AsyncClient", FakeClient)
    result = await routes.market_events(
        sport="americanfootball_nfl",
        sports="americanfootball_nfl,basketball_nba,icehockey_nhl",
        regions="us",
        markets="h2h,spreads,totals",
    )
    assert result["status"] == "CONNECTED"
    assert result["is_live"] is True
    assert result["sports"] == [
        "americanfootball_nfl",
        "basketball_nba",
        "icehockey_nhl",
    ]
    assert len(requested_urls) == 3
    assert len(result["events"]) == 3
    assert {event["sport_key"] for event in result["events"]} == set(result["sports"])
