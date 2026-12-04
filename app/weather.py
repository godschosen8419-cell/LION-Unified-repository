"""BERGAN multi-provider weather ensemble. Provider failures are explicit."""
import asyncio
import os
from datetime import datetime, timezone
from typing import Any
import httpx
from app.signal import signal_request
from fastapi import APIRouter, Query

router = APIRouter(prefix="/api/v1/weather", tags=["weather"])
TIMEOUT = httpx.Timeout(12.0, connect=5.0)
UA = "LIONUnifiedChat/1.0 (https://github.com/godschosen8419-cell/LION-Unified-repository)"

def now() -> str:
    return datetime.now(timezone.utc).isoformat()

def failed(provider: str, status: str, detail: str | None = None) -> dict[str, Any]:
    out = {"provider": provider, "status": status, "is_live": False,
           "retrieved_at": now(), "current": None, "forecast": []}
    if detail:
        out["detail"] = detail
    return out

async def open_meteo(client: httpx.AsyncClient, lat: float, lon: float):
    try:
        r = await signal_request(client, "GET", "https://api.open-meteo.com/v1/forecast", params={
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
            "hourly": "temperature_2m,precipitation_probability,precipitation,wind_speed_10m",
            "forecast_days": 3, "timezone": "auto"})
        r.raise_for_status()
        d = r.json()
        c, h = d.get("current") or {}, d.get("hourly") or {}
        ts = h.get("time") or []
        forecast = [{"time": ts[i], "temperature": (h.get("temperature_2m") or [None]*len(ts))[i],
                     "precipitation_probability": (h.get("precipitation_probability") or [None]*len(ts))[i],
                     "precipitation": (h.get("precipitation") or [None]*len(ts))[i],
                     "wind_speed": (h.get("wind_speed_10m") or [None]*len(ts))[i]}
                    for i in range(min(24, len(ts)))]
        return {"provider":"open_meteo","status":"CONNECTED","is_live":True,"retrieved_at":now(),
                "valid_time":c.get("time"),"current":{"temperature":c.get("temperature_2m"),
                "humidity":c.get("relative_humidity_2m"),"precipitation":c.get("precipitation"),
                "wind_speed":c.get("wind_speed_10m"),"weather_code":c.get("weather_code")},
                "forecast":forecast,"attribution":"Weather data by Open-Meteo.com"}
    except httpx.TimeoutException:
        return failed("open_meteo","TIMEOUT")
    except (httpx.HTTPError,ValueError,KeyError,IndexError):
        return failed("open_meteo","UPSTREAM_ERROR")

async def noaa(client: httpx.AsyncClient, lat: float, lon: float):
    headers = {"User-Agent":UA,"Accept":"application/geo+json"}
    try:
        p = await signal_request(client, "GET", f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}",headers=headers)
        p.raise_for_status()
        url = (p.json().get("properties") or {}).get("forecastHourly")
        if not url:
            return failed("noaa_nws","INVALID_PROVIDER_PAYLOAD")
        r = await signal_request(client, "GET", url,headers=headers)
        r.raise_for_status()
        periods = (r.json().get("properties") or {}).get("periods") or []
        if not periods:
            return failed("noaa_nws","NO_FORECAST_DATA")
        def item(x):
            return {"time":x.get("startTime"),"temperature":x.get("temperature"),
                    "temperature_unit":x.get("temperatureUnit"),
                    "precipitation_probability":(x.get("probabilityOfPrecipitation") or {}).get("value"),
                    "wind_speed":x.get("windSpeed"),"short_forecast":x.get("shortForecast")}
        f = [item(x) for x in periods[:24]]
        return {"provider":"noaa_nws","status":"CONNECTED","is_live":True,"retrieved_at":now(),
                "valid_time":f[0]["time"],"current":{k:v for k,v in f[0].items() if k!="time"},
                "forecast":f,"attribution":"NOAA National Weather Service"}
    except httpx.TimeoutException:
        return failed("noaa_nws","TIMEOUT")
    except (httpx.HTTPError,ValueError,KeyError,IndexError):
        return failed("noaa_nws","UPSTREAM_ERROR")

async def met_norway(client: httpx.AsyncClient, lat: float, lon: float):
    try:
        r = await signal_request(client, "GET", "https://api.met.no/weatherapi/locationforecast/2.0/compact",
            params={"lat":f"{lat:.4f}","lon":f"{lon:.4f}"},
            headers={"User-Agent":UA,"Accept":"application/json"})
        r.raise_for_status()
        series = (r.json().get("properties") or {}).get("timeseries") or []
        if not series:
            return failed("met_norway","NO_FORECAST_DATA")
        points = []
        for x in series[:24]:
            data = x.get("data") or {}
            details = ((data.get("instant") or {}).get("details") or {})
            precip = ((data.get("next_1_hours") or {}).get("details") or {})
            points.append({"time":x.get("time"),"temperature":details.get("air_temperature"),
                "humidity":details.get("relative_humidity"),"wind_speed":details.get("wind_speed"),
                "precipitation":precip.get("precipitation_amount")})
        return {"provider":"met_norway","status":"CONNECTED","is_live":True,"retrieved_at":now(),
                "valid_time":points[0]["time"],"current":{k:v for k,v in points[0].items() if k!="time"},
                "forecast":points,"attribution":"MET Norway"}
    except httpx.TimeoutException:
        return failed("met_norway","TIMEOUT")
    except (httpx.HTTPError,ValueError,KeyError,IndexError):
        return failed("met_norway","UPSTREAM_ERROR")

async def weather_company(client: httpx.AsyncClient, lat: float, lon: float):
    key = os.getenv("WEATHER_API_KEY","").strip()
    if not key:
        return failed("weather_company","MISSING_CREDENTIALS")
    params = {"geocode":f"{lat},{lon}","language":"en-US","units":"e","format":"json","apiKey":key}
    try:
        c,f = await asyncio.gather(
            signal_request(client, "GET", "https://api.weather.com/v3/wx/observations/current",params=params),
            signal_request(client, "GET", "https://api.weather.com/v3/wx/forecast/daily/5day",params=params))
        c.raise_for_status(); f.raise_for_status()
        current,daily = c.json(),f.json()
        days = daily.get("dayOfWeek") or []
        forecast = [{"day":days[i],"temperature_max":(daily.get("calendarDayTemperatureMax") or [None]*len(days))[i],
                     "temperature_min":(daily.get("calendarDayTemperatureMin") or [None]*len(days))[i],
                     "narrative":(daily.get("narrative") or [None]*len(days))[i]}
                    for i in range(min(5,len(days)))]
        return {"provider":"weather_company","status":"CONNECTED","is_live":True,"retrieved_at":now(),
                "valid_time":current.get("validTimeLocal"),"current":{"temperature":current.get("temperature"),
                "humidity":current.get("relativeHumidity"),"wind_speed":current.get("windSpeed"),
                "weather_phrase":current.get("wxPhraseLong")},"forecast":forecast,
                "attribution":"The Weather Company"}
    except httpx.TimeoutException:
        return failed("weather_company","TIMEOUT")
    except httpx.HTTPStatusError as e:
        return failed("weather_company","INVALID_CREDENTIALS" if e.response.status_code in (401,403)
                      else "UPSTREAM_ERROR",f"http_{e.response.status_code}")
    except (httpx.HTTPError,ValueError,KeyError,IndexError):
        return failed("weather_company","UPSTREAM_ERROR")

@router.get("/ensemble")
async def ensemble(latitude: float=Query(...,ge=-90,le=90),
                   longitude: float=Query(...,ge=-180,le=180)):
    async with httpx.AsyncClient(timeout=TIMEOUT,follow_redirects=True) as client:
        results = await asyncio.gather(weather_company(client,latitude,longitude),
            noaa(client,latitude,longitude),open_meteo(client,latitude,longitude),
            met_norway(client,latitude,longitude))
    live = [x for x in results if x["is_live"]]
    temps = [x["current"].get("temperature") for x in live
             if isinstance((x.get("current") or {}).get("temperature"),(int,float))]
    comparison = {"temperature_sources":len(temps),"temperature_min":min(temps) if temps else None,
        "temperature_max":max(temps) if temps else None,
        "temperature_spread":round(max(temps)-min(temps),1) if len(temps)>1 else None,
        "note":"Spread is a disagreement indicator, not an accuracy score."}
    return {"status":"CONNECTED" if live else "DEGRADED","retrieved_at":now(),
        "location":{"latitude":latitude,"longitude":longitude},"provider_count":len(results),
        "connected_count":len(live),"is_live":bool(live),"comparison":comparison,"providers":results,
        "accuracy_policy":"Do not rank model accuracy until forecasts are scored against time-matched observations over a documented history."}
