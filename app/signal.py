"""LION connection signal engine: pooled transport, adaptive retry and route telemetry."""
from __future__ import annotations
import asyncio, random, time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any
import httpx

_HISTORY: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=60))
_RETRYABLE = {408,425,429,500,502,503,504}
_SHARED_CLIENT: httpx.AsyncClient | None = None

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _host(url: str) -> str:
    return httpx.URL(url).host or "unknown"

async def open_shared_client() -> None:
    """Create one keep-alive connection pool shared by every BERGAN connector."""
    global _SHARED_CLIENT
    if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
        limits=httpx.Limits(max_connections=80,max_keepalive_connections=30,keepalive_expiry=45.0)
        timeout=httpx.Timeout(12.0,connect=5.0,read=10.0,write=10.0,pool=5.0)
        _SHARED_CLIENT=httpx.AsyncClient(timeout=timeout,limits=limits,follow_redirects=True,
            trust_env=True,headers={"User-Agent":"LION-BERGAN/1.0"})

def get_shared_client() -> httpx.AsyncClient:
    if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
        raise RuntimeError("BERGAN shared HTTP transport has not been initialized")
    return _SHARED_CLIENT

async def close_shared_client() -> None:
    global _SHARED_CLIENT
    if _SHARED_CLIENT is not None:
        await _SHARED_CLIENT.aclose()
        _SHARED_CLIENT=None

async def signal_request(client: httpx.AsyncClient, method: str, url: str, **kwargs):
    """Retry safe idempotent calls and record actual transport/provider outcomes."""
    host=_host(url)
    attempts=3 if method.upper() in {"GET","HEAD","OPTIONS"} else 1
    last_error=None
    for attempt in range(attempts):
        started=time.monotonic()
        try:
            response=await client.request(method,url,**kwargs)
            elapsed=round((time.monotonic()-started)*1000,2)
            ok=200 <= response.status_code < 400
            _HISTORY[host].append({"at":_now(),"ok":ok,"latency_ms":elapsed,
                "status_code":response.status_code,"attempt":attempt+1})
            if response.status_code in _RETRYABLE and attempt < attempts-1:
                retry_after=response.headers.get("retry-after")
                try: delay=min(float(retry_after),3.0) if retry_after else 0.25*(2**attempt)
                except ValueError: delay=0.25*(2**attempt)
                await asyncio.sleep(delay+random.uniform(0.02,0.12))
                continue
            return response
        except (httpx.TimeoutException,httpx.NetworkError,httpx.RemoteProtocolError) as exc:
            elapsed=round((time.monotonic()-started)*1000,2)
            last_error=exc
            _HISTORY[host].append({"at":_now(),"ok":False,"latency_ms":elapsed,
                "error":type(exc).__name__,"attempt":attempt+1})
            if attempt < attempts-1:
                await asyncio.sleep(0.25*(2**attempt)+random.uniform(0.02,0.12))
                continue
            raise
    if last_error: raise last_error
    raise httpx.RequestError("signal engine request failed",request=httpx.Request(method,url))

async def probe(client: httpx.AsyncClient,name: str,url: str,**kwargs) -> dict[str,Any]:
    started=time.monotonic()
    try:
        response=await signal_request(client,"GET",url,**kwargs)
        response.raise_for_status()
        return {"name":name,"host":_host(url),"status":"CONNECTED","http_status":response.status_code,
            "latency_ms":round((time.monotonic()-started)*1000,2)}
    except httpx.HTTPStatusError as exc:
        return {"name":name,"host":_host(url),"status":"HTTP_ERROR","http_status":exc.response.status_code,
            "latency_ms":round((time.monotonic()-started)*1000,2)}
    except httpx.TimeoutException:
        return {"name":name,"host":_host(url),"status":"TIMEOUT",
            "latency_ms":round((time.monotonic()-started)*1000,2)}
    except httpx.HTTPError:
        return {"name":name,"host":_host(url),"status":"NETWORK_ERROR",
            "latency_ms":round((time.monotonic()-started)*1000,2)}

def signal_request_sync(client: httpx.Client, method: str, url: str, **kwargs):
    """Synchronous companion for cron/CLI connectors; writes are never retried."""
    host=_host(url)
    attempts=3 if method.upper() in {"GET","HEAD","OPTIONS"} else 1
    last_error=None
    for attempt in range(attempts):
        started=time.monotonic()
        try:
            response=client.request(method,url,**kwargs)
            elapsed=round((time.monotonic()-started)*1000,2)
            ok=200 <= response.status_code < 400
            _HISTORY[host].append({"at":_now(),"ok":ok,"latency_ms":elapsed,
                "status_code":response.status_code,"attempt":attempt+1,"transport":"sync"})
            if response.status_code in _RETRYABLE and attempt < attempts-1:
                time.sleep(0.25*(2**attempt)+random.uniform(0.02,0.12))
                continue
            return response
        except (httpx.TimeoutException,httpx.NetworkError,httpx.RemoteProtocolError) as exc:
            elapsed=round((time.monotonic()-started)*1000,2)
            last_error=exc
            _HISTORY[host].append({"at":_now(),"ok":False,"latency_ms":elapsed,
                "error":type(exc).__name__,"attempt":attempt+1,"transport":"sync"})
            if attempt < attempts-1:
                time.sleep(0.25*(2**attempt)+random.uniform(0.02,0.12))
                continue
            raise
    if last_error: raise last_error
    raise httpx.RequestError("signal engine request failed",request=httpx.Request(method,url))

def host_metrics() -> list[dict[str,Any]]:
    out=[]
    for host,samples in _HISTORY.items():
        rows=list(samples); successes=sum(1 for row in rows if row["ok"])
        latencies=sorted(row["latency_ms"] for row in rows)
        out.append({"host":host,"samples":len(rows),"success_rate":round(successes/len(rows),3) if rows else None,
            "median_latency_ms":latencies[len(latencies)//2] if latencies else None,
            "last_signal":rows[-1] if rows else None})
    return sorted(out,key=lambda item:item["host"])
