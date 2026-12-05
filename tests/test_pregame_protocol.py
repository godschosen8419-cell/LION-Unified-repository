from datetime import datetime

import pytest
from fastapi import HTTPException

from app import internal_labs as labs


def _payload():
    return labs.PregameSessionCreate(
        event_id="NFL-2025-WK01-TEST",
        sport="Football",
        league="NFL",
        home_team="Home",
        away_team="Away",
        scheduled_start_at=datetime.fromisoformat("2025-09-07T20:00:00+00:00"),
        snapshot_captured_at=datetime.fromisoformat("2025-09-07T18:00:00+00:00"),
        decision_cutoff_at=datetime.fromisoformat("2025-09-07T19:55:00+00:00"),
        pregame_evidence_manifest=[{
            "source": "historical_team_statistics",
            "available_at": "2025-09-07T17:00:00+00:00",
            "description": "Statistics available before the snapshot",
        }],
        snapshot_sha256="a" * 64,
        model_version="test-model-1",
        target_game_footage_exposed=False,
        outcome_blindness_confirmed=True,
    )


def test_pregame_prediction_is_locked_before_outcome_reveal():
    labs._PREGAME_SESSIONS.clear()
    created = labs.create_pregame_session(_payload())
    session_id = created["session_id"]

    locked = labs.lock_pregame_prediction(
        session_id,
        labs.PregamePrediction(
            selection="Home",
            rationale="Pregame efficiency and matchup metrics favor Home.",
            probability=0.64,
            model_version="test-model-1",
            decision_recorded_at=datetime.fromisoformat("2025-09-07T19:56:00+00:00"),
            input_manifest_sha256="a" * 64,
        ),
    )
    assert locked["outcome_visible"] is False
    assert locked["status"] == "PREDICTION_LOCKED_AWAITING_EVALUATOR"

    prediction_view = labs.get_pregame_session(session_id)
    assert "outcome" not in prediction_view
    assert prediction_view["outcome_available_to_agents_before_lock"] is False

    with pytest.raises(HTTPException) as exc:
        labs.lock_pregame_prediction(
            session_id,
            labs.PregamePrediction(
                selection="Away",
                rationale="Attempt to overwrite locked pick.",
                probability=0.5,
                model_version="test-model-1",
                decision_recorded_at=datetime.fromisoformat("2025-09-07T19:56:00+00:00"),
                input_manifest_sha256="a" * 64,
            ),
        )
    assert exc.value.status_code == 409

    result = labs.reveal_pregame_outcome(
        session_id,
        labs.PregameOutcomeReveal(
            winning_side="Home",
            final_home_score=24,
            final_away_score=17,
            outcome_source="https://example.com/final",
            outcome_observed_at=datetime.fromisoformat("2025-09-07T23:00:00+00:00"),
        ),
    )
    assert result["evaluation"]["correct"] is True


def test_pregame_session_rejects_evidence_published_after_snapshot():
    labs._PREGAME_SESSIONS.clear()
    payload = _payload()
    payload.pregame_evidence_manifest[0]["available_at"] = "2025-09-07T18:01:00+00:00"
    with pytest.raises(HTTPException) as exc:
        labs.create_pregame_session(payload)
    assert exc.value.status_code == 422


def test_pregame_session_rejects_target_game_footage():
    labs._PREGAME_SESSIONS.clear()
    payload = _payload()
    payload.target_game_footage_exposed = True
    with pytest.raises(HTTPException) as exc:
        labs.create_pregame_session(payload)
    assert exc.value.status_code == 403
