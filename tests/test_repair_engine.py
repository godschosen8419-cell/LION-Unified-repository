from datetime import datetime, timezone

from app.repair_engine import (
    Evidence, FailureReport, RepairCandidate, RepairCoordinator,
    RepairState, RiskLevel,
)


def report():
    return FailureReport(
        incident_id="INC-001",
        component="odds_connector",
        symptom="provider timeout",
        expected_behavior="bounded retry and explicit degraded state",
        observed_behavior="request failed without usable status",
        evidence=(Evidence(
            source="test-log",
            observed_at=datetime.now(timezone.utc).isoformat(),
            summary="reproduced timeout",
            artifact_hash="abc123",
        ),),
        known_good_revision="deadbeef",
        reproduction_steps=("mock provider timeout", "call connector", "assert degraded status"),
    )


def candidate(**overrides):
    values = dict(
        title="Handle provider timeout",
        rationale="Return a typed degraded result after bounded retries",
        affected_paths=("app/connectors/odds.py",),
        proposed_changes=("Add timeout classification",),
        regression_tests=("test_provider_timeout_is_degraded",),
        risk=RiskLevel.MEDIUM,
    )
    values.update(overrides)
    return RepairCandidate(**values)


def test_complete_candidate_requires_validation():
    plan = RepairCoordinator().assess(report(), candidate())
    assert plan.state == RepairState.VALIDATION_REQUIRED
    assert plan.evidence_digest


def test_missing_evidence_blocks_plan():
    r = report()
    r = FailureReport(**{**r.__dict__, "evidence": ()})
    plan = RepairCoordinator().assess(r, candidate())
    assert plan.state == RepairState.BLOCKED
    assert any("evidence" in item.lower() for item in plan.blockers)


def test_access_control_bypass_is_rejected():
    plan = RepairCoordinator().assess(
        report(), candidate(bypasses_access_controls=True)
    )
    assert plan.state == RepairState.BLOCKED
    assert any("prohibited" in item.lower() for item in plan.blockers)


def test_authentication_change_requires_security_review():
    plan = RepairCoordinator().assess(
        report(), candidate(touches_authentication=True)
    )
    assert plan.state == RepairState.BLOCKED


def test_passing_tests_without_independent_reviewer_does_not_promote():
    plan = RepairCoordinator().assess(report(), candidate())
    result = RepairCoordinator.record_validation(
        plan, tests_passed=True, test_evidence_id="CI-123",
        independent_reviewer=None, eib_approved=False
    )
    assert result.state == RepairState.INDEPENDENT_REVIEW_REQUIRED


def test_failed_validation_blocks_plan():
    plan = RepairCoordinator().assess(report(), candidate())
    result = RepairCoordinator.record_validation(
        plan, tests_passed=False, test_evidence_id=None,
        independent_reviewer="EIB", eib_approved=False
    )
    assert result.state == RepairState.BLOCKED

def test_reviewer_without_eib_approval_cannot_stage():
    plan = RepairCoordinator().assess(report(), candidate())
    result = RepairCoordinator.record_validation(
        plan, tests_passed=True, test_evidence_id="CI-456",
        independent_reviewer="independent-reviewer", eib_approved=False
    )
    assert result.state == RepairState.INDEPENDENT_REVIEW_REQUIRED


def test_explicit_eib_approval_allows_staging_only():
    plan = RepairCoordinator().assess(report(), candidate())
    result = RepairCoordinator.record_validation(
        plan, tests_passed=True, test_evidence_id="CI-789",
        independent_reviewer="EIB", eib_approved=True
    )
    assert result.state == RepairState.APPROVED_FOR_STAGING
