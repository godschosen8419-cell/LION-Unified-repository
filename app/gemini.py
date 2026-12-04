"""Server-side Gemini API adapter for BERGAN.

The API key is read only from the GEMINI_API_KEY environment variable.
Never pass provider credentials from clients or return them in responses.
"""
import os
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/gemini", tags=["gemini"])

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=20000)
    model: str = Field(default="gemini-flash-latest", min_length=1, max_length=100)

@router.get("/health")
def gemini_health() -> dict[str, Any]:
    configured = bool(os.getenv("GEMINI_API_KEY", "").strip())
    return {
        "provider": "google_gemini",
        "status": "CONFIGURED" if configured else "MISSING_CREDENTIALS",
        "credential_configured": configured,
    }

@router.post("/generate")
async def generate(request: GenerateRequest) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="Gemini is not configured on this backend.")

    model = request.model
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        client = get_shared_client()
        response = await signal_request(
            client, "POST", url,
            timeout=httpx.Timeout(35.0, connect=8.0),
            headers={"Content-Type": "application/json", "X-goog-api-key": api_key},
            json={"contents": [{"parts": [{"text": request.prompt}]}]},
        )
        if response.status_code in (400, 401, 403):
            raise HTTPException(status_code=502, detail="Gemini rejected the request or backend credential.")
        if response.status_code == 429:
            raise HTTPException(status_code=429, detail="Gemini rate limit reached.")
        if response.status_code >= 500:
            raise HTTPException(status_code=502, detail="Gemini is temporarily unavailable.")
        response.raise_for_status()
        payload = response.json()
        candidates = payload.get("candidates") or []
        parts = (((candidates[0] if candidates else {}).get("content") or {}).get("parts") or [])
        answer = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        if not answer:
            raise HTTPException(status_code=502, detail="Gemini returned no text candidate.")
        return {"status": "CONNECTED", "provider": "google_gemini", "model": model, "text": answer}
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Gemini request timed out.")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="Gemini request failed.")
