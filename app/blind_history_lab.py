"""Opt-in blind prediction ledger for historical game replay."""
from __future__ import annotations
import os, sqlite3, json, uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/blind-lab", tags=["blind-history-lab"])

class GameIn(BaseModel):
    event_id: str
    sport: str
    league: str
    scheduled_at: str
    prediction_cutoff: str
    source_refs: list[str] = Field(default_factory=list)

class PickIn(BaseModel):
    agent_id: str
    model_version: str
    selected_side: str
    rationale: str
    probability: float | None = Field(default=None, ge=0, le=1)
    evidence_refs: list[str] = Field(default_factory=list)

class OutcomeIn(BaseModel):
    winning_side: str
    source_ref: str
    observed_at: str

def _db():
    path = os.getenv("LION_BLIND_LAB_DB", "/var/data/lion_blind_lab.sqlite3")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS games (game_id TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, sport TEXT NOT NULL, league TEXT NOT NULL, scheduled_at TEXT NOT NULL, prediction_cutoff TEXT NOT NULL, source_refs TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS picks (pick_id TEXT PRIMARY KEY, game_id TEXT NOT NULL REFERENCES games(game_id), agent_id TEXT NOT NULL, model_version TEXT NOT NULL, selected_side TEXT NOT NULL, rationale TEXT NOT NULL, probability REAL, evidence_refs TEXT NOT NULL, locked_at TEXT NOT NULL, UNIQUE(game_id, agent_id, model_version));
    CREATE TABLE IF NOT EXISTS outcomes (game_id TEXT PRIMARY KEY REFERENCES games(game_id), winning_side TEXT NOT NULL, source_ref TEXT NOT NULL, observed_at TEXT NOT NULL, revealed_at TEXT NOT NULL);
    """)
    return con

def _guard(authorization: str | None):
    if os.getenv("LION_BLIND_LAB_ENABLED", "").lower() != "true":
        raise HTTPException(503, "Blind lab is disabled; set LION_BLIND_LAB_ENABLED=true after configuring durable storage.")
    token = os.getenv("LION_BLIND_LAB_TOKEN", "")
    if not token or authorization != "Bearer " + token:
        raise HTTPException(401, "Valid blind-lab bearer token required.")

@router.get("/status")
def status():
    enabled = os.getenv("LION_BLIND_LAB_ENABLED", "").lower() == "true"
    return {"enabled": enabled, "storage_path_configured": bool(os.getenv("LION_BLIND_LAB_DB")), "default_storage": "/var/data/lion_blind_lab.sqlite3", "mode": "simulated_only", "prediction_locking": "append_only", "outcome_reveal_requires_locked_pick": True}

@router.post("/games")
def register_game(body: GameIn, authorization: str | None = Header(default=None)):
    _guard(authorization)
    game_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    with _db() as con:
        try:
            con.execute("INSERT INTO games VALUES (?,?,?,?,?,?,?,?)", (game_id, body.event_id, body.sport, body.league, body.scheduled_at, body.prediction_cutoff, json.dumps(body.source_refs), now))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Event already registered; original game record is immutable.")
    return {"game_id": game_id, "state": "AWAITING_LOCKED_PICKS", "created_at": now}

@router.post("/games/{game_id}/picks")
def lock_pick(game_id: str, body: PickIn, authorization: str | None = Header(default=None)):
    _guard(authorization)
    if not body.selected_side.strip():
        raise HTTPException(422, "A selected side is required; record a directional pick.")
    now = datetime.now(timezone.utc).isoformat()
    with _db() as con:
        if not con.execute("SELECT 1 FROM games WHERE game_id=?", (game_id,)).fetchone():
            raise HTTPException(404, "Game not found.")
        if con.execute("SELECT 1 FROM outcomes WHERE game_id=?", (game_id,)).fetchone():
            raise HTTPException(409, "Outcome already revealed; no late picks allowed.")
        try:
            con.execute("INSERT INTO picks VALUES (?,?,?,?,?,?,?,?,?)", (str(uuid.uuid4()), game_id, body.agent_id, body.model_version, body.selected_side, body.rationale, body.probability, json.dumps(body.evidence_refs), now))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Pick already locked for this agent and model version; edits are prohibited.")
    return {"game_id": game_id, "state": "PICK_LOCKED", "agent_id": body.agent_id, "model_version": body.model_version, "selected_side": body.selected_side, "locked_at": now}

@router.post("/games/{game_id}/reveal-outcome")
def reveal_outcome(game_id: str, body: OutcomeIn, authorization: str | None = Header(default=None)):
    _guard(authorization)
    now = datetime.now(timezone.utc).isoformat()
    with _db() as con:
        if not con.execute("SELECT 1 FROM games WHERE game_id=?", (game_id,)).fetchone():
            raise HTTPException(404, "Game not found.")
        if not con.execute("SELECT 1 FROM picks WHERE game_id=?", (game_id,)).fetchone():
            raise HTTPException(409, "Cannot reveal outcome before at least one pick is locked.")
        try:
            con.execute("INSERT INTO outcomes VALUES (?,?,?,?,?)", (game_id, body.winning_side, body.source_ref, body.observed_at, now))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Outcome is immutable and has already been revealed.")
    return {"game_id": game_id, "state": "OUTCOME_REVEALED_AFTER_LOCK", "winning_side": body.winning_side, "revealed_at": now}

@router.get("/games/{game_id}")
def game_record(game_id: str, authorization: str | None = Header(default=None)):
    _guard(authorization)
    with _db() as con:
        game = con.execute("SELECT * FROM games WHERE game_id=?", (game_id,)).fetchone()
        if not game: raise HTTPException(404, "Game not found.")
        picks = con.execute("SELECT * FROM picks WHERE game_id=? ORDER BY locked_at", (game_id,)).fetchall()
        outcome = con.execute("SELECT * FROM outcomes WHERE game_id=?", (game_id,)).fetchone()
    return {"game": dict(game), "locked_picks": [dict(p) for p in picks], "outcome": dict(outcome) if outcome else None}
