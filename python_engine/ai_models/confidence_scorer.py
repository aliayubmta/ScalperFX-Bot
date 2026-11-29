from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from configuration.config_loader import get_risk_policy
from database import db
from python_engine.market_analysis.indicators import compute_indicator_snapshot
from python_engine.market_analysis.market_data import market_store
from python_engine.market_analysis.smc_analysis import analyze_smc
from python_engine.news_analysis.news_intelligence import evaluate_news_risk_for_symbol
from python_engine.risk_engine.risk_manager import (
    calculate_equity_position_size,
    check_account_risk_gates,
    get_effective_risk_profile,
)
from python_engine.strategies.forex_strategy import evaluate_forex_microstructure
from python_engine.strategies.gold_strategy import evaluate_gold_microstructure


def _is_within_session(session_windows: List[str], now_utc: datetime) -> bool:
    if not session_windows:
        return True
    cur_min = now_utc.hour * 60 + now_utc.minute
    for w in session_windows:
        try:
            start_s, end_s = w.split("-")
            sh, sm = map(int, start_s.split(":"))
            eh, em = map(int, end_s.split(":"))
            if (sh * 60 + sm) <= cur_min <= (eh * 60 + em):
                return True
        except Exception:
            continue
    return False


def _timeframe_bias(snap: Dict[str, Any], smc: Dict[str, Any]) -> str:
    ema_bull = snap["close"] > snap["ema20"] > snap["ema50"]
    ema_bear = snap["close"] < snap["ema20"] < snap["ema50"]
    if ema_bull and smc["trend"] == "BULLISH":
        return "BULLISH"
    if ema_bear and smc["trend"] == "BEARISH":
        return "BEARISH"
    if snap["close"] > snap["ema50"] and smc["trend"] != "BEARISH":
        return "BULLISH"
    if snap["close"] < snap["ema50"] and smc["trend"] != "BULLISH":
        return "BEARISH"
    return "NEUTRAL"


def evaluate_symbol(
    symbol: str,
    profile: Dict[str, Any],
    candles_override: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    spread_override: Optional[float] = None,
    now_override: Optional[datetime] = None,
    equity_override: Optional[float] = None,
    skip_account_gates: bool = False,
) -> Dict[str, Any]:
    """
    Calibrated 0-100 AI decision engine across D1, H4, H1, M15, M5, M1 using strictly CLOSED
    candles for indicators/structure and live candle close for execution-time price validation.
    """
    policy = get_risk_policy()
    now_utc = now_override or datetime.now(timezone.utc)
    is_gold = bool(profile.get("is_gold_profile", False))
    digits = int(profile["digits"])
    pip_size = float(profile["pip_size"])
    point = 10 ** (-digits)

    def _get_tf(tf: str, count: int) -> List[Dict[str, Any]]:
        if candles_override and tf in candles_override:
            return candles_override[tf][-count:]
        return market_store.get_candles(symbol, tf, count=count)

    def _closed(bars: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return bars[:-1] if len(bars) > 55 else bars

    d1_bars = _closed(_get_tf("D1", 120))
    h4_bars = _closed(_get_tf("H4", 150))
    h1_bars = _closed(_get_tf("H1", 200))
    m15_bars = _closed(_get_tf("M15", 220))
    m5_raw = _get_tf("M5", 240)
    m5_bars = _closed(m5_raw)
    m1_raw = _get_tf("M1", 180)
    m1_bars = _closed(m1_raw)

    live_price = m1_raw[-1]["close"] if m1_raw else (m5_raw[-1]["close"] if m5_raw else 1.0)
    spread_points = float(spread_override if spread_override is not None else market_store.get_spread_points(symbol))

    d1_snap = compute_indicator_snapshot(d1_bars)
    h4_snap = compute_indicator_snapshot(h4_bars)
    h1_snap = compute_indicator_snapshot(h1_bars)
    m15_snap = compute_indicator_snapshot(m15_bars)
    m5_snap = compute_indicator_snapshot(m5_bars)
    m1_snap = compute_indicator_snapshot(m1_bars)

    d1_smc = analyze_smc(d1_bars, d1_snap["atr14"])
    h4_smc = analyze_smc(h4_bars, h4_snap["atr14"])
    h1_smc = analyze_smc(h1_bars, h1_snap["atr14"])
    m15_smc = analyze_smc(m15_bars, m15_snap["atr14"])
    m5_smc = analyze_smc(m5_bars, m5_snap["atr14"])

    mtf_bias = {
        "D1": _timeframe_bias(d1_snap, d1_smc),
        "H4": _timeframe_bias(h4_snap, h4_smc),
        "H1": _timeframe_bias(h1_snap, h1_smc),
        "M15": _timeframe_bias(m15_snap, m15_smc),
        "M5": _timeframe_bias(m5_snap, m5_smc),
        "M1": "BULLISH" if m1_snap["close"] > m1_snap["ema20"] else "BEARISH",
    }

    bull_votes = sum(1 for tf in ["D1", "H4", "H1", "M15", "M5"] if mtf_bias[tf] == "BULLISH")
    bear_votes = sum(1 for tf in ["D1", "H4", "H1", "M15", "M5"] if mtf_bias[tf] == "BEARISH")
    direction = "BUY" if bull_votes >= bear_votes else "SELL"

    # 1. HTF Trend Alignment (D1 + H4, max 25 pts)
    trend_score = 0.0
    if direction == "BUY":
        if mtf_bias["D1"] == "BULLISH":
            trend_score += 11.0
        if mtf_bias["H4"] == "BULLISH":
            trend_score += 10.0
        if h4_snap["adx14"] >= 20.0 and h4_snap["plus_di"] > h4_snap["minus_di"]:
            trend_score += 4.0
    else:
        if mtf_bias["D1"] == "BEARISH":
            trend_score += 11.0
        if mtf_bias["H4"] == "BEARISH":
            trend_score += 10.0
        if h4_snap["adx14"] >= 20.0 and h4_snap["minus_di"] > h4_snap["plus_di"]:
            trend_score += 4.0

    # 2. Intraday Structure & Liquidity / SMC (H1 + M15, max 28 pts)
    structure_score = 0.0
    if (direction == "BUY" and mtf_bias["H1"] == "BULLISH") or (direction == "SELL" and mtf_bias["H1"] == "BEARISH"):
        structure_score += 8.0
    if (direction == "BUY" and mtf_bias["M15"] == "BULLISH") or (direction == "SELL" and mtf_bias["M15"] == "BEARISH"):
        structure_score += 6.0
    if (direction == "BUY" and (m15_smc["bos"] == "BULLISH_BOS" or m15_smc["choch"] == "BULLISH_CHOCH" or h1_smc["bos"] == "BULLISH_BOS")) or (
        direction == "SELL" and (m15_smc["bos"] == "BEARISH_BOS" or m15_smc["choch"] == "BEARISH_CHOCH" or h1_smc["bos"] == "BEARISH_BOS")
    ):
        structure_score += 6.0
    if (direction == "BUY" and (m15_smc["near_bullish_zone"] or m5_smc["near_bullish_zone"] or m15_smc["liquidity_sweep"]["sweep"] == "BULLISH_SWEEP")) or (
        direction == "SELL" and (m15_smc["near_bearish_zone"] or m5_smc["near_bearish_zone"] or m15_smc["liquidity_sweep"]["sweep"] == "BEARISH_SWEEP")
    ):
        structure_score += 8.0

    # 3. Entry Trigger & Momentum (M5 + M1 closed candles + Fib + RVOL, max 27 pts)
    entry_score = 0.0
    m5_candle_bias = m5_snap["candle"]["bias"]
    m1_candle_bias = m1_snap["candle"]["bias"]
    if m5_candle_bias == direction:
        entry_score += 8.0 * max(0.6, m5_snap["candle"]["strength"])
    if m1_candle_bias == direction:
        entry_score += 6.0 * max(0.6, m1_snap["candle"]["strength"])
    if direction == "BUY":
        if 44.0 <= m5_snap["rsi14"] <= 68.0 and m5_snap["macd_hist"] > m5_snap["macd_hist_prev"]:
            entry_score += 7.0
        elif 40.0 <= m5_snap["rsi14"] <= 72.0:
            entry_score += 3.5
    else:
        if 32.0 <= m5_snap["rsi14"] <= 56.0 and m5_snap["macd_hist"] < m5_snap["macd_hist_prev"]:
            entry_score += 7.0
        elif 28.0 <= m5_snap["rsi14"] <= 60.0:
            entry_score += 3.5

    if m5_snap["rvol"] >= 1.05:
        entry_score += 4.0
    elif m5_snap["rvol"] >= 0.85:
        entry_score += 2.0

    fib = m15_snap["fib"]
    if fib["fib_618"] <= live_price <= fib["fib_382"] or abs(live_price - fib["fib_500"]) <= m15_snap["atr14"] * 0.8:
        entry_score += 2.0

    # 4. Execution Microstructure via Specialized Gold vs Forex Strategy Modules (max 20 pts)
    atr_m5 = m5_snap["atr14"]
    atr_avg = max(m5_snap["atr_avg20"], 1e-9)
    session_ok = _is_within_session(profile.get("allowed_sessions_utc", []), now_utc)
    if is_gold:
        in_rollover = bool(profile.get("avoid_rollover_utc")) and _is_within_session(profile.get("avoid_rollover_utc", []), now_utc)
        strat_eval = evaluate_gold_microstructure(profile, atr_m5, atr_avg, spread_points, session_ok, in_rollover)
        session_ok = strat_eval["session_ok"]
    else:
        strat_eval = evaluate_forex_microstructure(symbol, profile, atr_m5, atr_avg, spread_points, session_ok)

    vol_ok = strat_eval["volatility_ok"]
    spread_ok = strat_eval["spread_ok"]
    micro_score = strat_eval["micro_score"]
    min_atr = float(profile["min_atr"])
    max_atr = float(profile["max_atr"])
    max_spread = float(profile["max_spread_points"])

    drift_ok = abs(live_price - m5_snap["close"]) <= atr_m5 * 0.95

    news_eval = evaluate_news_risk_for_symbol(symbol, profile)
    raw_score = trend_score + structure_score + entry_score + micro_score - news_eval["risk_penalty"]
    confidence_score = round(max(0.0, min(100.0, raw_score)), 1)

    sl_dist = strat_eval["sl_distance"]
    tp_dist = strat_eval["tp_distance"]

    if direction == "BUY":
        entry_price = round(live_price + (spread_points * point * 0.5), digits)
        sl = round(entry_price - sl_dist, digits)
        tp = round(entry_price + tp_dist, digits)
    else:
        entry_price = round(live_price - (spread_points * point * 0.5), digits)
        sl = round(entry_price + sl_dist, digits)
        tp = round(entry_price - tp_dist, digits)

    actual_rr = round(abs(tp - entry_price) / max(abs(entry_price - sl), 1e-9), 2)

    acct = db.get_account_state()
    equity = equity_override if equity_override is not None else (float(acct["equity"]) if acct else 10000.0)
    deposit_ccy = str(acct.get("currency", "USD")) if acct else "USD"
    broker_spec = market_store.get_symbol_broker_spec(symbol)
    eff_risk = get_effective_risk_profile()
    sizing = calculate_equity_position_size(
        equity=equity,
        symbol=symbol,
        profile=profile,
        entry_price=entry_price,
        stop_loss=sl,
        risk_pct=float(eff_risk["risk_per_trade_pct"]),
        deposit_currency=deposit_ccy,
        broker_specs=broker_spec,
    )

    if skip_account_gates:
        exposure_ok = actual_rr >= float(policy["min_risk_reward_ratio"]) and sizing["valid"]
        exposure_reasons = [] if exposure_ok else [sizing.get("reason", "INVALID_SIZING")]
    else:
        exposure_ok, exposure_reasons = check_account_risk_gates(symbol, profile, actual_rr)
        if not sizing["valid"]:
            exposure_ok = False
            exposure_reasons.append(sizing["reason"])

    gates = {
        "trend_confirmation": trend_score >= 18.0,
        "structure_confirmation": structure_score >= 14.0,
        "entry_trigger_confirmation": entry_score >= 12.0 and drift_ok,
        "volatility_assessment": vol_ok,
        "spread_assessment": spread_ok,
        "news_risk_assessment": not news_eval["blocked"],
        "risk_reward_assessment": actual_rr >= float(policy["min_risk_reward_ratio"]),
        "account_exposure_assessment": exposure_ok,
    }

    rejection_reasons: List[str] = []
    if not gates["trend_confirmation"]:
        rejection_reasons.append(f"HTF trend alignment weak (D1:{mtf_bias['D1']}, H4:{mtf_bias['H4']})")
    if not gates["structure_confirmation"]:
        rejection_reasons.append(f"Intraday structure/SMC confluence insufficient (H1:{mtf_bias['H1']}, M15:{mtf_bias['M15']})")
    if not gates["entry_trigger_confirmation"]:
        rejection_reasons.append(f"M5/M1 trigger or price drift invalid (M5:{m5_snap['candle']['pattern']})")
    if not gates["volatility_assessment"]:
        rejection_reasons.append(f"ATR {atr_m5:.5f} outside [{min_atr}, {max_atr}] volatility regime")
    if not gates["spread_assessment"]:
        rejection_reasons.append(f"Spread {spread_points:.1f} pts > max {max_spread:.1f} pts")
    if not gates["news_risk_assessment"]:
        rejection_reasons.append("High/Medium impact economic news blackout active")
    if not gates["risk_reward_assessment"]:
        rejection_reasons.append(f"R:R {actual_rr:.2f} below minimum {policy['min_risk_reward_ratio']}")
    rejection_reasons.extend(exposure_reasons)

    min_conf = float(policy.get("min_confidence_score", 85))
    all_gates_passed = all(gates.values())
    if confidence_score < min_conf:
        rejection_reasons.append(f"Confidence {confidence_score:.1f} < minimum {min_conf:.0f}/100")

    status = "BLACKOUT" if news_eval["blocked"] else ("VALID_ENTRY" if (all_gates_passed and confidence_score >= min_conf) else "REJECTED")

    return {
        "symbol": symbol,
        "asset_class": profile.get("asset_class", "FOREX_MAJOR"),
        "is_gold_profile": is_gold,
        "direction": direction,
        "confidence_score": confidence_score,
        "min_confidence_score": min_conf,
        "status": status,
        "entry_price": entry_price,
        "sl": sl,
        "tp": tp,
        "risk_reward": actual_rr,
        "lot_size": sizing["lots"],
        "risk_usd": sizing["risk_usd"],
        "spread_points": round(spread_points, 1),
        "atr_value": round(atr_m5, digits + 1),
        "session_active": session_ok,
        "data_source": market_store.get_data_source(symbol),
        "mtf_bias": mtf_bias,
        "indicators": {
            "rsi_m5": round(m5_snap["rsi14"], 1),
            "adx_h4": round(h4_snap["adx14"], 1),
            "macd_hist_m5": round(m5_snap["macd_hist"], digits + 2),
            "rvol_m5": round(m5_snap["rvol"], 2),
            "bb_width_pct": round(m5_snap["bb_width_pct"], 3),
            "candle_pattern_m5": m5_snap["candle"]["pattern"],
        },
        "smc": {
            "h1_bos": h1_smc["bos"],
            "m15_bos": m15_smc["bos"],
            "m15_choch": m15_smc["choch"],
            "sweep": m15_smc["liquidity_sweep"]["sweep"],
            "fvgs_count": len(m15_smc["fvgs"]),
            "obs_count": len(m15_smc["order_blocks"]),
        },
        "news": news_eval,
        "gates": gates,
        "rejection_reasons": rejection_reasons,
        "created_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
