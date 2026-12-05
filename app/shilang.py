"""SHI-LANG v1 message contract and validation endpoint.

The pipeline's former envelope was traceable JSON but lacked message type,
recipient routing, correlation, expiry, schema identity and acknowledgement
semantics. This module defines those fields without enabling autonomous
execution or trusting an incoming agent message.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator

router = APIRouter(prefix="/api/v1/shilang", tags=["shi-lang"])
PROTOCOL_VERSION = "1.1.0"
AGENTS = {"BERGAN", "LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER", "BAI", "AIOE", "AIDRA", "EIB", "SHI-LANG", "OUTPUT"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    protocol: Literal["SHI-LANG"] = "SHI-LANG"
    protocol_version: Literal["1.1.0"] = PROTOCOL_VERSION
    schema_uri: str = "urn:lion:shi-lang:envelope:1.1.0"
    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str = Field(min_length=1, max_length=128)
    trace_id: str = Field(min_length=1, max_length=128)
    sender: str = Field(min_length=2, max_length=64)
    recipient: str = Field(min_length=2, max_length=64)
    message_type: Literal["TASK", "OBSERVATION", "FINDING", "CHALLENGE", "DECISION", "ACK", "ERROR"]
    created_at: str
    expires_at: str | None = None
    content_type: Literal["application/json"] = "application/json"
    payload_sha256: str | None = None
    payload: dict[str, Any]

    @field_validator("created_at", "expires_at")
    @classmethod
    def timezone_required(cls, value: str | None) -> str | None:
        if value is not None:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("timestamps must include a timezone")
        return value

    @field_validator("sender", "recipient")
    @classmethod
    def known_agent(cls, value: str) -> str:
        if value not in AGENTS:
            raise ValueError("unknown agent identity")
        return value


def _canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


@router.get("/schema")
def schema_status() -> dict[str, Any]:
    return {
        "protocol": "SHI-LANG",
        "version": PROTOCOL_VERSION,
        "status": "VALIDATION_ACTIVE",
        "required_controls": ["message_id", "correlation_id", "trace_id", "sender", "recipient",
                              "message_type", "timezone-aware created_at", "payload_sha256"],
        "message_types": ["TASK", "OBSERVATION", "FINDING", "CHALLENGE", "DECISION", "ACK", "ERROR"],
        "known_agents": sorted(AGENTS),
        "autonomous_execution": False,
        "note": "Schema validity is not evidence validity or authorization. EIB remains the release gate.",
    }


@router.post("/validate")
def validate_message(message: AgentEnvelope) -> dict[str, Any]:
    digest = _canonical_hash(message.payload)
    supplied = message.payload_sha256
    return {
        "status": "VALID" if supplied == digest else ("PAYLOAD_HASH_REQUIRED" if supplied is None else "PAYLOAD_HASH_MISMATCH"),
        "protocol": message.protocol,
        "protocol_version": message.protocol_version,
        "message_id": message.message_id,
        "correlation_id": message.correlation_id,
        "trace_id": message.trace_id,
        "sender": message.sender,
        "recipient": message.recipient,
        "message_type": message.message_type,
        "computed_payload_sha256": digest,
        "hash_supplied": supplied is not None,
        "ack_required": message.message_type in {"TASK", "OBSERVATION"},
        "execution_authorized": False,
        "eib_required_for_trusted_data": True,
    }
