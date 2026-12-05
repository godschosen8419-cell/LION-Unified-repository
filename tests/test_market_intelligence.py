from app.market_intelligence import MarketMovementRequest, MarketObservation, analyze_market_movement


def test_market_movement_analysis_does_not_require_odds():
    payload = MarketMovementRequest(
        sport="football",
        event_id="test-game",
        observations=[
            MarketObservation(
                source_name="Source A",
                source_url="https://example.com/market",
                observed_at="2026-12-05T10:00:00Z",
                market_type="spread",
                selection="Home",
                value=-3.0,
                unit="spread_points",
            ),
            MarketObservation(
                source_name="Source A",
                source_url="https://example.com/market",
                observed_at="2026-12-05T11:00:00Z",
                market_type="spread",
                selection="Home",
                value=-3.5,
                unit="spread_points",
            ),
            MarketObservation(
                source_name="Source B",
                source_url="https://example.org/lines",
                observed_at="2026-12-05T11:00:00Z",
                market_type="spread",
                selection="Home",
                value=-3.0,
                unit="spread_points",
            ),
        ],
        lion_probability=0.61,
        lion_model_version="test-model",
    )
    result = analyze_market_movement(payload)
    assert result["status"] == "MARKET_MOVEMENT_ANALYZED_NOT_A_PICK"
    assert result["market_benchmark"]["odds_or_price_required"] is False
    assert result["movement_analysis"]["source_movement_count"] == 2
    assert result["movement_analysis"]["cross_source_consensus"][0]["source_count"] == 2
    assert result["movement_analysis"]["cross_source_consensus"][0]["median_movement"] == -0.25


def test_probability_comparison_is_only_used_when_explicitly_supplied():
    payload = MarketMovementRequest(
        sport="basketball",
        event_id="test-game-2",
        observations=[
            MarketObservation(
                source_name="Source A",
                source_url="https://example.com/market",
                observed_at="2026-12-05T10:00:00Z",
                market_type="win_probability",
                selection="Home",
                value=0.58,
                unit="implied_probability",
                reference_probability=0.58,
            )
        ],
        lion_probability=0.62,
    )
    result = analyze_market_movement(payload)
    assert result["market_benchmark"]["lion_minus_market_probability"] == 0.04
    assert result["market_benchmark"]["probability_comparison_status"] == "COMPARISON_AVAILABLE"
