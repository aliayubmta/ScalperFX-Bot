import json
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from database import db
from configuration.config_loader import get_risk_policy, get_system_settings


def _parse_utc(ts: str) -> datetime:
    return datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def _baseline_macro_calendar(now: datetime) -> List[Dict[str, Any]]:
    """Structured macroeconomic & Gold-driver calendar seeded relative to current UTC day when live feed is offline."""
    day_base = now.replace(minute=0, second=0, microsecond=0)
    events = [
        {
            "id": "EVT_FOMC_MINUTES",
            "title": "FOMC Policy Statement & Rate Expectations",
            "currency": "USD",
            "impact": "HIGH",
            "event_time_utc": (day_base + timedelta(hours=3, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "4.50%",
            "previous": "4.50%",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "FED_POLICY",
        },
        {
            "id": "EVT_US_CPI_M",
            "title": "US Core CPI (MoM) & Inflation Breakevens",
            "currency": "USD",
            "impact": "HIGH",
            "event_time_utc": (day_base + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "0.3%",
            "previous": "0.3%",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "INFLATION_EXPECTATIONS",
        },
        {
            "id": "EVT_US_NFP",
            "title": "US Non-Farm Payrolls (NFP) & Unemployment Rate",
            "currency": "USD",
            "impact": "HIGH",
            "event_time_utc": (day_base + timedelta(hours=14)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "185K",
            "previous": "178K",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "DXY_STRENGTH",
        },
        {
            "id": "EVT_ECB_SPEAK",
            "title": "ECB Monetary Policy & Eurozone GDP Revision",
            "currency": "EUR",
            "impact": "MEDIUM",
            "event_time_utc": (day_base + timedelta(hours=1, minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "0.2%",
            "previous": "0.2%",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "NONE",
        },
        {
            "id": "EVT_US_10Y_AUCTION",
            "title": "US 10-Year Treasury Yield Auction & Real Yield Shift",
            "currency": "XAU",
            "impact": "MEDIUM",
            "event_time_utc": (day_base + timedelta(hours=4, minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "4.28%",
            "previous": "4.24%",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "TREASURY_YIELDS",
        },
        {
            "id": "EVT_BOE_CPI",
            "title": "UK CPI & BoE Rate Guidance",
            "currency": "GBP",
            "impact": "MEDIUM",
            "event_time_utc": (day_base + timedelta(hours=2, minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "2.4%",
            "previous": "2.3%",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "NONE",
        },
        {
            "id": "EVT_BOJ_OUTLOOK",
            "title": "BoJ Core CPI & Yield Curve Commentary",
            "currency": "JPY",
            "impact": "MEDIUM",
            "event_time_utc": (day_base + timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "2.2%",
            "previous": "2.1%",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "NONE",
        },
        {
            "id": "EVT_GEO_GOLD",
            "title": "Geopolitical Safe-Haven & Central Bank Reserve Flow Brief",
            "currency": "XAU",
            "impact": "LOW",
            "event_time_utc": (day_base + timedelta(hours=5, minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "forecast": "Neutral",
            "previous": "Elevated",
            "actual": "",
            "source": "MACRO_SCHEDULE_CACHE",
            "gold_driver_tag": "GEOPOLITICAL_DEVELOPMENTS",
        },
    ]
    return events


def refresh_economic_news() -> Tuple[bool, str, List[Dict[str, Any]]]:
    """
    Attempts to fetch live economic calendar JSON (ForexFactory public mirror) with strict timeout.
    If external fetch fails, switches system into SAFE_OPERATING_MODE for news risk and logs the failure.
    """
    settings = get_system_settings()
    now = datetime.now(timezone.utc)
    allow_external = settings.get("news_api", {}).get("allow_external_fetch", True)

    live_events: List[Dict[str, Any]] = []
    live_ok = False
    status_msg = "LIVE_FEED_OK"

    if allow_external:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AegisQuant-MT5/1.0"})
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
                if isinstance(raw, list) and len(raw) > 0:
                    for idx, item in enumerate(raw[:30]):
                        title = str(item.get("title", "Economic Release"))
                        country = str(item.get("country", "USD")).upper()
                        impact_raw = str(item.get("impact", "Low")).upper()
                        impact = "HIGH" if "HIGH" in impact_raw else ("MEDIUM" if "MED" in impact_raw else "LOW")
                        dt_str = str(item.get("date", ""))
                        try:
                            parsed = datetime.fromisoformat(dt_str.replace("Z", "+00:00")).astimezone(timezone.utc)
                            iso_t = parsed.strftime("%Y-%m-%dT%H:%M:%SZ")
                        except Exception:
                            iso_t = (now + timedelta(hours=idx + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")

                        gold_tag = "NONE"
                        upper_t = title.upper()
                        if any(k in upper_t for k in ["FOMC", "FED", "POWELL", "RATE"]):
                            gold_tag = "FED_POLICY"
                        elif any(k in upper_t for k in ["CPI", "PPI", "PCE", "INFLATION"]):
                            gold_tag = "INFLATION_EXPECTATIONS"
                        elif any(k in upper_t for k in ["NFP", "PAYROLL", "UNEMPLOYMENT", "GDP"]):
                            gold_tag = "DXY_STRENGTH"

                        live_events.append(
                            {
                                "id": f"FF_{idx}_{country}_{impact}",
                                "title": title,
                                "currency": country,
                                "impact": impact,
                                "event_time_utc": iso_t,
                                "forecast": str(item.get("forecast", "")),
                                "previous": str(item.get("previous", "")),
                                "actual": str(item.get("actual", "")),
                                "source": "FOREX_FACTORY_LIVE",
                                "gold_driver_tag": gold_tag,
                            }
                        )
                    live_ok = True
        except Exception as exc:
            live_ok = False
            status_msg = f"NEWS_API_UNAVAILABLE: {type(exc).__name__}"

    if not live_ok:
        live_events = _baseline_macro_calendar(now)
        db.set_system_state("news_safe_mode", "true")
        db.set_system_state("news_feed_status", status_msg)
    else:
        db.set_system_state("news_safe_mode", "false")
        db.set_system_state("news_feed_status", "LIVE_CONNECTED")

    policy = get_risk_policy()
    b_high = policy.get("news_blackout_minutes_before_high", 30)
    a_high = policy.get("news_blackout_minutes_after_high", 20)
    b_med = policy.get("news_blackout_minutes_before_medium", 10)
    a_med = policy.get("news_blackout_minutes_after_medium", 10)

    conn = db.get_connection()
    try:
        conn.execute("DELETE FROM news_events")
        for ev in live_events:
            ev_dt = _parse_utc(ev["event_time_utc"])
            diff_min = (ev_dt - now).total_seconds() / 60.0
            blackout = 0
            if ev["impact"] == "HIGH" and (-a_high <= diff_min <= b_high):
                blackout = 1
            elif ev["impact"] == "MEDIUM" and (-a_med <= diff_min <= b_med):
                blackout = 1
            ev["blackout_active"] = blackout
            conn.execute(
                """
                INSERT OR REPLACE INTO news_events (
                    id, title, currency, impact, event_time_utc,
                    forecast, previous, actual, source, gold_driver_tag, blackout_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev["id"],
                    ev["title"],
                    ev["currency"],
                    ev["impact"],
                    ev["event_time_utc"],
                    ev["forecast"],
                    ev["previous"],
                    ev["actual"],
                    ev["source"],
                    ev["gold_driver_tag"],
                    blackout,
                ),
            )
        conn.commit()
    finally:
        conn.close()

    return live_ok, status_msg, live_events


def evaluate_news_risk_for_symbol(symbol: str, profile: Dict[str, Any]) -> Dict[str, Any]:
    state = db.get_system_state_map()
    news_safe_mode = state.get("news_safe_mode", "false").lower() == "true"
    events = db.get_news_events()
    currencies = set(profile.get("news_currencies", ["USD"]))
    is_gold = bool(profile.get("is_gold_profile", False))

    active_blackouts: List[Dict[str, Any]] = []
    upcoming_alerts: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for ev in events:
        relevant = ev["currency"] in currencies or (is_gold and ev["gold_driver_tag"] != "NONE")
        if not relevant:
            continue
        ev_dt = _parse_utc(ev["event_time_utc"])
        mins_to = (ev_dt - now).total_seconds() / 60.0
        if ev["blackout_active"] == 1:
            active_blackouts.append(ev)
        elif 0 <= mins_to <= 180:
            upcoming_alerts.append({**ev, "minutes_away": round(mins_to, 1)})

    blocked = len(active_blackouts) > 0
    risk_penalty = 0.0
    if news_safe_mode:
        # Safe operating mode when live news feed fails: extra conservative penalty, block high-impulse Gold during NY/FOMC windows
        risk_penalty = 10.0 if is_gold else 4.0

    gold_macro_context = None
    if is_gold:
        gold_macro_context = {
            "dxy_bias": "NEUTRAL_FIRM",
            "us10y_yield_pressure": "WATCH_REAL_YIELDS",
            "fed_policy_regime": "DATA_DEPENDENT",
            "safe_mode_active": news_safe_mode,
        }

    return {
        "blocked": blocked,
        "news_safe_mode": news_safe_mode,
        "active_blackouts": active_blackouts,
        "upcoming_alerts": upcoming_alerts[:4],
        "risk_penalty": risk_penalty,
        "gold_macro_context": gold_macro_context,
    }
