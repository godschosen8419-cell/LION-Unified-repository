"""Render cron runner: trigger BERGAN's public sports-feed ingestion."""
import json
import os
import sys
from pathlib import Path
import httpx
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.signal import signal_request_sync

BASE_URL = os.getenv("BERGAN_BASE_URL", "https://lion-bergan-integration.onrender.com").rstrip("/")
TOKEN = os.getenv("BERGAN_INGEST_TOKEN", "")

def main() -> int:
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    try:
        with httpx.Client(timeout=httpx.Timeout(180.0, connect=15.0), headers=headers) as client:
            response = signal_request_sync(client, "POST", f"{BASE_URL}/api/v1/broadcasts/ingest/run", params={"max_events": 200})
            response.raise_for_status()
            payload = response.json()
            print(json.dumps({
                "status": payload.get("status"),
                "retrieved_at": payload.get("retrieved_at"),
                "events_seen": payload.get("events_seen"),
                "reports_written": payload.get("reports_written"),
                "live_events": payload.get("live_events"),
                "provider_errors": payload.get("provider_errors"),
            }, sort_keys=True))
            return 0
    except Exception as exc:
        print(json.dumps({"status": "INGESTION_FAILED", "error": str(exc)}))
        return 1

if __name__ == "__main__":
    sys.exit(main())
