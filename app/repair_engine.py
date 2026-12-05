"""Proposal-first repair orchestration primitives for LION.

This module deliberately does not execute shell commands, mutate repositories,
change secrets, deploy services, or bypass authorization. It records evidence
and produces a reviewable repair plan for an isolated workbench.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from hashlib import sha256
import json
from typing import Any, Iterable


class RepairState(str, Enum):
    OBSERVED = "OBSERVED"
    NEEDS_REPRODUCTION = "NEEDS_REPRODUCTION"
    READY_FOR_PLAN = "READY_FOR_PLAN"
    BLOCKED = "BLOCKED"
    PROPOSED = "PROPOSED"
    VALIDATION_REQUIRED = "VALIDATION_REQUIRED"
    INDEPENDENT_REVIEW_REQUIRED = "INDEPENDENT_REVIEW_REQUIRED"
    APPROVED_FOR_STAGING = "APPROVED_FOR_STAGING"
    ROLLBACK_REQUIRED = "ROLLBACK_REQUIRED"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class Evidence:
    source: str
    observed_at: str
    summary: str
    artifact_hash: str | None = None
    correlation_id: str | None = None

    def is_well_formed(self) -> bool:
        if not self.source.strip() or not self.summary.strip():
            return False
        try:
            stamp = datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        except ValueError:
            return False
        return stamp.tzinfo is not None


@dataclass(frozen=True)
class FailureReport:
    incident_id: str
    component: str
    symptom: str
    expected_behavior: str
    observed_behavior: str
    evidence: tuple[Evidence, ...] = ()
    known_good_revision: str | None = None
    reproduction_steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class RepairCandidate:
    title: str
    rationale: str
    affected_paths: tuple[str, ...]
    proposed_changes: tuple[str, ...]
    regression_tests: tuple[str, ...]
    risk: RiskLevel = RiskLevel.MEDIUM
    touches_authentication: bool = False
    touches_secrets: bool = False
    touches_data_migrations: bool = False
    bypasses_access_controls: bool = False


@dataclass
class RepairPlan:
    incident_id: str
    state: RepairState
    blockers: list[str] = field(default_factory=list)
    evidence_digest: str = ""
    candidate: RepairCandidate | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["state"] = self.state.value
        if self.candidate:
            payload["candidate"]["risk"] = self.candidate.risk.value
        return payload


class RepairCoordinator:
    """Build deterministic, auditable plans; never mutate production."""

    FORBIDDEN_PATHS = (".env", ".github/workflows/", "secrets", "credentials")

    @staticmethod
    def _digest(evidence: Iterable[Evidence]) -> str:
        rows = [
            {
                "source": item.source,
                "observed_at": item.observed_at,
                "summary": item.summary,
                "artifact_hash": item.artifact_hash,
                "correlation_id": item.correlation_id,
            }
            for item in evidence
        ]
        canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"))
        return sha256(canonical.encode("utf-8")).hexdigest()

    def assess(
        self, report: FailureReport, candidate: RepairCandidate | None = None
    ) -> RepairPlan:
        blockers: list[str] = []
        if not report.incident_id.strip():
            blockers.append("Incident ID is required.")
        if not report.component.strip():
            blockers.append("Component identity is required.")
        if not report.expected_behavior.strip() or not report.observed_behavior.strip():
            blockers.append("Expected and observed behavior must both be recorded.")
        if not report.evidence:
            blockers.append("At least one timestamped evidence item is required.")
        elif any(not item.is_well_formed() for item in report.evidence):
            blockers.append("Evidence contains missing fields or invalid/timezone-naive timestamps.")
        if not report.reproduction_steps:
            blockers.append("Reproduction steps are required before patch planning.")

        if candidate:
            if not candidate.affected_paths:
                blockers.append("Candidate must identify affected paths.")
            if not candidate.proposed_changes:
                blockers.append("Candidate must describe the proposed changes.")
            if not candidate.regression_tests:
                blockers.append("Candidate must include regression tests.")
            if candidate.touches_authentication:
                blockers.append("Authentication changes require a dedicated security review.")
            if candidate.touches_secrets:
                blockers.append("Secret handling changes require a dedicated security review.")
            if candidate.touches_data_migrations:
                blockers.append("Data migrations require a separately reviewed migration plan.")
            if candidate.bypasses_access_controls:
                blockers.append("Access-control bypasses are prohibited.")
            if any(
                path.lower().startswith(self.FORBIDDEN_PATHS)
                for path in candidate.affected_paths
            ):
                blockers.append("Candidate touches a protected path and requires manual security review.")

        if blockers:
            state = RepairState.BLOCKED
        elif candidate:
            state = RepairState.VALIDATION_REQUIRED
        else:
            state = RepairState.READY_FOR_PLAN

        return RepairPlan(
            incident_id=report.incident_id,
            state=state,
            blockers=blockers,
            evidence_digest=self._digest(report.evidence),
            candidate=candidate,
        )

    @staticmethod
    def record_validation(
        plan: RepairPlan,
        *,
        tests_passed: bool,
        test_evidence_id: str | None,
        independent_reviewer: str | None,
        eib_approved: bool = False,
    ) -> RepairPlan:
        """Record validation; staging requires an explicit independent EIB approval."""
        if plan.state != RepairState.VALIDATION_REQUIRED:
            plan.blockers.append("Plan is not awaiting validation.")
            plan.state = RepairState.BLOCKED
        elif not tests_passed or not test_evidence_id or not test_evidence_id.strip():
            plan.blockers.append("Passing tests and a traceable test evidence ID are required.")
            plan.state = RepairState.BLOCKED
        elif not independent_reviewer or not independent_reviewer.strip():
            plan.blockers.append("An independent reviewer is required.")
            plan.state = RepairState.INDEPENDENT_REVIEW_REQUIRED
        elif not eib_approved:
            plan.blockers.append("Explicit EIB approval is required before staging.")
            plan.state = RepairState.INDEPENDENT_REVIEW_REQUIRED
        else:
            plan.state = RepairState.APPROVED_FOR_STAGING
        return plan
