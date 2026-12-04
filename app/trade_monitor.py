"""ESPN-first sports transaction and trade news watcher.

Polls ESPN news feeds and its public news endpoint for trade/signing/roster
signals. News items are leads, not authoritative transaction confirmation.
No ESPN video stream is scraped or rebroadcast. Confirm consequential moves
against official league/team transaction records before changing projections.
"""
from __future__ import annotations
import asyncio
import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse
import httpx
from app.signal import get_shared_client, signal_request
from fastapi import APIRouter, Query

router=APIRouter(prefix="/api/v1/sports/trades",tags=["trade-and-roster-intelligence"])
log=logging.getLogger("lion.trade_monitor")

ESPN_FEEDS={
 "all_sports":"https://www.espn.com/espn/rss/news",
 "NFL":"https://www.espn.com/espn/rss/nfl/news",
 "NBA":"https://www.espn.com/espn/rss/nba/news",
 "MLB":"https://www.espn.com/espn/rss/mlb/news",
 "NHL":"https://www.espn.com/espn/rss/nhl/news",
 "college_football":"https://www.espn.com/espn/rss/ncf/news",
 "college_basketball":"https://www.espn.com/espn/rss/ncb/news",
 "soccer":"https://www.espn.com/espn/rss/soccer/news",
}
ESPN_NOW_API="https://now.core.api.espn.com/v1/sports/news?limit=50"
_REPORTS:dict[str,dict[str,Any]]={}
_LAST_RUN:dict[str,Any]={"status":"NEVER_RUN","started_at":None,"finished_at":None,"feeds_checked":0,"items_seen":0,"trade_signals":0,"errors":[]}
MAX_REPORTS=3000
POLL_SECONDS=180

TRADE_TERMS=re.compile(r"\b(trade[sd]?|trading|traded for|acquir(?:e|es|ed|ing)|deal(?:ed)?|swap(?:ped)?|blockbuster)\b",re.I)
RUMOR_TERMS=re.compile(r"\b(rumou?r|could|might|potential|interested in|linked to|exploring|considering|target(?:ing)?|proposal|talks?)\b",re.I)
CONFIRM_TERMS=re.compile(r"\b(officially|announced|agreed to|finalized|completed|sends? .* to|acquires? .* from|trade is official)\b",re.I)
ROSTER_TERMS=re.compile(r"\b(sign(?:s|ed|ing)?|waiv(?:e|es|ed|ing)|release[ds]?|free agent|re-sign|extension|designat(?:e|es|ed) for assignment|placed on injured list|activated from)\b",re.I)

def _now()->str:return datetime.now(timezone.utc).isoformat()
def _date(value:str|None)->str|None:
 if not value:return None
 try:
  dt=parsedate_to_datetime(value)
  if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
  return dt.astimezone(timezone.utc).isoformat()
 except Exception:return value

def _classify(title:str,summary:str)->tuple[str,str]:
 text=f"{title} {summary}"
 if TRADE_TERMS.search(text):
  if RUMOR_TERMS.search(text):return "TRADE_RUMOR_OR_SPECULATION","NOT_CONFIRMED"
  if CONFIRM_TERMS.search(text):return "TRADE_REPORTED_AS_COMPLETED","REQUIRES_OFFICIAL_CONFIRMATION"
  return "TRADE_NEWS_SIGNAL","REQUIRES_OFFICIAL_CONFIRMATION"
 if ROSTER_TERMS.search(text):return "ROSTER_TRANSACTION_NEWS","REQUIRES_OFFICIAL_CONFIRMATION"
 return "GENERAL_SPORTS_NEWS","NOT_A_TRANSACTION_SIGNAL"

def _xml_items(body:str,feed_name:str,feed_url:str)->list[dict[str,Any]]:
 try:root=ET.fromstring(body)
 except ET.ParseError:return []
 out=[]
 for item in root.findall(".//item"):
  title=(item.findtext("title") or "").strip()
  summary=(item.findtext("description") or "").strip()
  link=(item.findtext("link") or "").strip()
  pub=item.findtext("pubDate")
  if not title:continue
  out.append({"title":title,"summary":re.sub("<[^>]+>"," ",summary),"url":link or feed_url,"published_at":_date(pub),"feed":feed_name,"source":"ESPN RSS"})
 # Atom fallback
 ns={"a":"http://www.w3.org/2005/Atom"}
 if not out:
  for item in root.findall(".//a:entry",ns):
   title=(item.findtext("a:title",default="",namespaces=ns) or "").strip()
   summary=(item.findtext("a:summary",default="",namespaces=ns) or "").strip()
   link_el=item.find("a:link",ns);link=link_el.get("href") if link_el is not None else feed_url
   pub=item.findtext("a:updated",default=None,namespaces=ns)
   if title:out.append({"title":title,"summary":summary,"url":link,"published_at":pub,"feed":feed_name,"source":"ESPN RSS"})
 return out

def _normalize_api(payload:dict[str,Any])->list[dict[str,Any]]:
 out=[]
 items=payload.get("headlines") or payload.get("articles") or payload.get("items") or []
 if isinstance(items,dict):items=items.get("items",[])
 for item in items if isinstance(items,list) else []:
  if not isinstance(item,dict):continue
  title=item.get("headline") or item.get("title") or ""
  summary=item.get("description") or item.get("summary") or item.get("story") or ""
  link=item.get("links",{}).get("web",{}).get("href") if isinstance(item.get("links"),dict) else item.get("link")
  published=item.get("published") or item.get("date")
  if title:out.append({"title":title,"summary":summary,"url":link or "https://www.espn.com/","published_at":published,"feed":"ESPN Now API","source":"ESPN public news API"})
 return out

def _store(item:dict[str,Any])->dict[str,Any]|None:
 category,confirmation=_classify(item["title"],item.get("summary",""))
 if category=="GENERAL_SPORTS_NEWS":return None
 key=hashlib.sha256((item.get("url","")+item["title"]).encode()).hexdigest()
 existing=_REPORTS.get(key)
 if existing:
  feeds=set(existing.get("also_seen_in",[]));feeds.add(item.get("feed","ESPN"))
  existing["also_seen_in"]=sorted(feeds)
  return None
 record={
  "signal_id":key,"category":category,"confirmation_status":confirmation,
  "headline":item["title"],"summary":item.get("summary",""),
  "article_url":item.get("url"),"source":"ESPN","source_feed":item.get("feed"),
  "source_published_at":item.get("published_at"),"first_seen_at":_now(),
  "also_seen_in":[item.get("feed","ESPN")],
  "verification_required":"Confirm with official league/team transaction wire before treating as final.",
  "projection_impact_status":"NOT_YET_ASSESSED"
 }
 _REPORTS[key]=record
 if len(_REPORTS)>MAX_REPORTS:
  oldest=next(iter(_REPORTS));_REPORTS.pop(oldest,None)
 return record

async def poll_espn_once()->dict[str,Any]:
 global _LAST_RUN
 started=_now();errors=[];items=[]
 timeout=httpx.Timeout(12.0,connect=5.0)
 headers={"User-Agent":"LION-Sports-Intelligence/1.0 (+trade-news-monitor)"}
 client = get_shared_client()
 async def fetch_feed(name,url):
  try:
   response=await signal_request(client, "GET", url, headers=headers);response.raise_for_status()
   return _xml_items(response.text,name,url),None
  except Exception as exc:return [],f"{name}: {type(exc).__name__}: {str(exc)[:180]}"
 results=await asyncio.gather(*[fetch_feed(n,u) for n,u in ESPN_FEEDS.items()])
 for rows,error in results:
  items.extend(rows)
  if error:errors.append(error)
 try:
  response=await signal_request(client, "GET", ESPN_NOW_API, headers=headers);response.raise_for_status()
  items.extend(_normalize_api(response.json()))
 except Exception as exc:
  errors.append(f"ESPN Now API: {type(exc).__name__}: {str(exc)[:180]}")
 signals=[]
 for item in items:
  record=_store(item)
  if record:signals.append(record)
 _LAST_RUN={"status":"POLL_COMPLETED_WITH_ERRORS" if errors else "POLL_COMPLETED","started_at":started,"finished_at":_now(),"feeds_checked":len(ESPN_FEEDS)+1,"items_seen":len(items),"trade_signals":len(signals),"errors":errors,"poll_interval_seconds":POLL_SECONDS,"storage":"IN_MEMORY_TEMPORARY"}
 return _LAST_RUN

async def periodic_trade_monitor_loop()->None:
 while True:
  try:
   await poll_espn_once()
  except asyncio.CancelledError:raise
  except Exception:
   log.exception("LION ESPN trade monitor poll failed")
   _LAST_RUN.update({"status":"POLL_FAILED","finished_at":_now(),"errors":["Unexpected polling failure; see backend logs."]})
  await asyncio.sleep(POLL_SECONDS)

@router.get("/status")
def trade_monitor_status()->dict[str,Any]:
 return {"monitor":_LAST_RUN,"configured_sources":[{"name":name,"url":url} for name,url in ESPN_FEEDS.items()]+[{"name":"ESPN Now public news endpoint","url":ESPN_NOW_API}],"monitor_loop":"polls every 180 seconds while backend process is awake","reports_retained":len(_REPORTS),"persistent_storage_connected":False,"important":"ESPN headlines are news signals, not authoritative proof of a completed transaction. Official team/league transaction records must confirm consequential moves.","sportscenter_video_monitoring":"Not connected; this service monitors ESPN's public text/news outputs, not live SportsCenter video/audio."}

@router.post("/poll")
async def trigger_trade_poll()->dict[str,Any]:
 result=await poll_espn_once()
 return {"status":result["status"],"poll":result,"latest_signals":list(_REPORTS.values())[-50:]}

@router.get("/latest")
def latest_trade_signals(limit:int=Query(default=50,ge=1,le=200),category:str|None=None)->dict[str,Any]:
 records=list(_REPORTS.values())
 if category:records=[r for r in records if r["category"]==category]
 records.sort(key=lambda r:r.get("first_seen_at") or "",reverse=True)
 return {"count":min(limit,len(records)),"signals":records[:limit],"storage":"IN_MEMORY_TEMPORARY"}

@router.get("/sources")
def trade_sources()->dict[str,Any]:
 return {"priority":"ESPN first","sources":[{"name":"ESPN","purpose":"Trade, signing, roster and breaking-news signals","url":"https://www.espn.com/","status":"configured"},{"name":"ESPN SportsCenter","purpose":"Editorial breaking-news context","status":"video/audio ingestion not connected"},{"name":"Official league/team transaction wires","purpose":"Final confirmation of transaction status","status":"not yet connected"}],"policy":"Rumors remain rumors; never update player/team projections as a confirmed trade until official confirmation is captured."}
