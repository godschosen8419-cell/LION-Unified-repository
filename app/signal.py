"""LION connection signal engine: adaptive retry, endpoint telemetry and failover."""
from __future__ import annotations
import asyncio
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any
import httpx

_HISTORY: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=40))
_RETRYABLE = {408, 425, 429, 500, 502, 503, 504}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _host(url: str) -> str:
    return httpx.URL(url).host or "unknown"

async def signal_request(client: httpx.AsyncClient, method: str, url: str, **kwargs):
    """Retry transient network/upstream failures; record signal quality per host."""
    host = _host(url)
    attempts = 3 if method.upper() in {"GET", "HEAD", "OPTIONS"} else 1
    last_error = None
    for attempt in range(attempts):
        started = time.monotonic()
        try:
            response = await client.request(method, url, **kwargs)
            elapsed = round((time.monotonic() - started) * 1000, 2)
            ok = response.status_code not in _RETRYABLE
            _HISTORY[host].append({"at": _now(), "ok": ok, "latency_ms": elapsed,
                                   "status_code": response.status_code})
            if response.status_code in _RETRYABLE and attempt < attempts - 1:
                await asyncio.sleep(0.25 * (2 ** attempt))
                continue
            return response
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            elapsed = round((time.monotonic() - started) * 1000, 2)
            last_error = exc
            _HISTORY[host].append({"at": _now(), "ok": False, "latency_ms": elapsed,
                                   "error": type(exc).__name__})
            if attempt < attempts - 1:
                await asyncio.sleep(0.25 * (2 ** attempt))
                continue
            raise
    if last_error:
        raise last_error
    raise httpx.RequestError("signal engine request failed", request=httpx.Request(method, url))

async def probe(client: httpx.AsyncClient, name: str, url: str, **kwargs) -> dict[str, Any]:
    started = time.monotonic()
    try:
        response = await signal_request(client, "GET", url, **kwargs)
        response.raise_for_status()
        return {"name": name, "host": _host(url), "status": "CONNECTED",
                "http_status": response.status_code,
                "latency_ms": round((time.monotonic()-started)*1000,2)}
    except httpx.HTTPStatusError as exc:
        return {"name": name, "host": _host(url), "status": "HTTP_ERROR",
                "http_status": exc.response.status_code,
                "latency_ms": round((time.monotonic()-started)*1000,2)}
    except httpx.TimeoutException:
        return {"name": name, "host": _host(url), "status": "TIMEOUT",
                "latency_ms": round((time.monotonic()-started)*1000,2)}
    except httpx.HTTPError:
        return {"name": name, "host": _host(url), "status": "NETWORK_ERROR",
                "latency_ms": round((time.monotonic()-started)*1000,2)}

def host_metrics() -> list[dict[str, Any]]:
    out = []
    for host, samples in _HISTORY.items():
        rows = list(samples)
        successes = sum(1 for row in rows if row["ok"])
        latencies = sorted(row["latency_ms"] for row in rows)
        out.append({"host":host,"samples":len(rows),
            "success_rate":round(successes/len(rows),3) if rows else None,
            "median_latency_ms":latencies[len(latencies)//2] if latencies else None,
            "last_signal":rows[-1] if rows else None})
    return sorted(out,key=lambda x:x["host"])
