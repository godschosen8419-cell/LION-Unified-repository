import json

import pytest

from app import sportsdataio_history as history


def test_sportsdataio_connector_uses_only_statistics_endpoints():
    for sport, endpoints in history.SPORTS.items():
        assert sport in {"nfl", "nba", "mlb", "nhl"}
        for url in endpoints.values():
            if url:
                assert "/odds/" not in url
                assert "the-odds-api" not in url
    assert history.SPORTS["nfl"]["games_week"].endswith("ScoresBasicFinal/{season}/{week}")
    assert history.SPORTS["nba"]["games_date"].endswith("ScoresBasicFinal/{date}")


def test_historical_stats_are_available_to_authorized_training_feed(tmp_path, monkeypatch):
    monkeypatch.setenv("LION_SPORTS_HISTORY_ENABLED", "true")
    monkeypatch.setenv("LION_SPORTS_HISTORY_TOKEN", "test-token")
    monkeypatch.setenv("SPORTS_DATA_API_KEY", "test-key")
    monkeypatch.setenv("LION_SPORTS_HISTORY_DB", str(tmp_path / "history.sqlite3"))

    saved = history._store(
        "nba",
        "2025-01-01",
        [{"GameID": 123, "HomeTeam": "AAA", "AwayTeam": "BBB", "HomeTeamScore": 101, "AwayTeamScore": 98}],
        [{"GameID": 123, "PlayerID": 7, "Points": 22}],
        [{"GameID": 123, "Team": "AAA", "Points": 101}],
    )
    assert saved == {"events_stored": 1, "events_skipped": 0}

    result = history.training_feed("nba", 10, "Bearer test-token")
    assert result["record_count"] == 1
    record = result["records"][0]
    assert record["event_id"] == "123"
    assert record["player_and_team_stats"]["player_game_stats"][0]["Points"] == 22
    assert record["player_and_team_stats"]["team_game_stats"][0]["Points"] == 101
    assert result["odds_endpoints_called"] is False


def test_historical_feed_requires_explicit_enablement_and_token(monkeypatch):
    monkeypatch.setenv("LION_SPORTS_HISTORY_ENABLED", "false")
    monkeypatch.setenv("LION_SPORTS_HISTORY_TOKEN", "test-token")
    monkeypatch.setenv("SPORTS_DATA_API_KEY", "test-key")
    with pytest.raises(Exception):
        history.training_feed("nba", 10, "Bearer test-token")
