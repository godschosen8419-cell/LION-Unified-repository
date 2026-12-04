from datetime import datetime, timezone

from app.intelligence_pipeline import _source_evidence
from app.sports_engines import ComparativeAnalysisInput


def test_client_supplied_source_verified_flag_cannot_bypass_eib():
    payload = ComparativeAnalysisInput(
        sport="nfl",
        event_id="evt-1",
        context={
            "source_name": "claimed-provider",
            "source_url": "https://site.api.espn.com/scoreboard",
            "source_observed_at": datetime.now(timezone.utc).isoformat(),
            "source_verified": True,
        },
    )
    evidence = _source_evidence(payload)
    assert evidence["source_verified"] is False
    assert evidence["eib_status"] == "REJECTED"
    assert evidence["complete"] is False
