from typing import Any, Dict, List, Tuple


def find_swings(candles: List[Dict[str, Any]], left: int = 3, right: int = 3) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    swing_highs: List[Dict[str, Any]] = []
    swing_lows: List[Dict[str, Any]] = []
    n = len(candles)
    if n < left + right + 1:
        return swing_highs, swing_lows

    for i in range(left, n - right):
        h = candles[i]["high"]
        l = candles[i]["low"]
        is_high = all(h >= candles[j]["high"] for j in range(i - left, i + right + 1) if j != i)
        is_low = all(l <= candles[j]["low"] for j in range(i - left, i + right + 1) if j != i)
        if is_high:
            swing_highs.append({"index": i, "price": h, "time": candles[i]["time"]})
        if is_low:
            swing_lows.append({"index": i, "price": l, "time": candles[i]["time"]})
    return swing_highs, swing_lows


def detect_structure_bos_choch(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    swing_highs, swing_lows = find_swings(candles, left=3, right=2)
    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return {
            "trend": "RANGING",
            "bos": "NONE",
            "choch": "NONE",
            "swing_highs": swing_highs[-4:],
            "swing_lows": swing_lows[-4:],
        }

    last_close = candles[-1]["close"]
    prev_sh = swing_highs[-2]["price"]
    last_sh = swing_highs[-1]["price"]
    prev_sl = swing_lows[-2]["price"]
    last_sl = swing_lows[-1]["price"]

    hh = last_sh > prev_sh
    hl = last_sl > prev_sl
    lh = last_sh < prev_sh
    ll = last_sl < prev_sl

    trend = "RANGING"
    if hh and hl:
        trend = "BULLISH"
    elif lh and ll:
        trend = "BEARISH"
    elif last_close > last_sh:
        trend = "BULLISH"
    elif last_close < last_sl:
        trend = "BEARISH"

    bos = "NONE"
    choch = "NONE"

    if trend == "BULLISH" and last_close > last_sh:
        bos = "BULLISH_BOS"
    elif trend == "BEARISH" and last_close < last_sl:
        bos = "BEARISH_BOS"

    # Change of character: prior lower high broken upward OR prior higher low broken downward
    if lh and last_close > last_sh:
        choch = "BULLISH_CHOCH"
    elif hl and last_close < last_sl:
        choch = "BEARISH_CHOCH"

    return {
        "trend": trend,
        "bos": bos,
        "choch": choch,
        "last_swing_high": last_sh,
        "last_swing_low": last_sl,
        "swing_highs": swing_highs[-5:],
        "swing_lows": swing_lows[-5:],
    }


def detect_liquidity_sweeps(candles: List[Dict[str, Any]], swing_highs: List[Dict[str, Any]], swing_lows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if len(candles) < 5 or not swing_highs or not swing_lows:
        return {"sweep": "NONE", "level": None, "bars_ago": None}

    recent = candles[-5:]
    ref_high = swing_highs[-1]["price"]
    ref_low = swing_lows[-1]["price"]

    for offset, c in enumerate(reversed(recent)):
        # Bearish sweep: wick pierces above recent swing high, closes back below
        if c["high"] > ref_high and c["close"] < ref_high:
            return {"sweep": "BEARISH_SWEEP", "level": ref_high, "bars_ago": offset}
        # Bullish sweep: wick pierces below recent swing low, closes back above
        if c["low"] < ref_low and c["close"] > ref_low:
            return {"sweep": "BULLISH_SWEEP", "level": ref_low, "bars_ago": offset}

    return {"sweep": "NONE", "level": None, "bars_ago": None}


def detect_fvgs(candles: List[Dict[str, Any]], lookback: int = 40) -> List[Dict[str, Any]]:
    fvgs: List[Dict[str, Any]] = []
    start = max(2, len(candles) - lookback)
    current_price = candles[-1]["close"]

    for i in range(start, len(candles)):
        c0 = candles[i - 2]
        c2 = candles[i]
        # Bullish FVG: gap between c0.high and c2.low
        if c2["low"] > c0["high"]:
            low_bound = c0["high"]
            high_bound = c2["low"]
            mitigated = any(candles[j]["low"] <= low_bound for j in range(i + 1, len(candles)))
            if not mitigated:
                fvgs.append(
                    {
                        "type": "BULLISH_FVG",
                        "low": low_bound,
                        "high": high_bound,
                        "index": i,
                        "time": c2["time"],
                        "distance_pct": abs(current_price - high_bound) / max(current_price, 1e-9) * 100.0,
                    }
                )
        # Bearish FVG: gap between c2.high and c0.low
        elif c2["high"] < c0["low"]:
            low_bound = c2["high"]
            high_bound = c0["low"]
            mitigated = any(candles[j]["high"] >= high_bound for j in range(i + 1, len(candles)))
            if not mitigated:
                fvgs.append(
                    {
                        "type": "BEARISH_FVG",
                        "low": low_bound,
                        "high": high_bound,
                        "index": i,
                        "time": c2["time"],
                        "distance_pct": abs(current_price - low_bound) / max(current_price, 1e-9) * 100.0,
                    }
                )
    return fvgs[-6:]


def detect_order_blocks_and_sd(candles: List[Dict[str, Any]], atr: float) -> List[Dict[str, Any]]:
    zones: List[Dict[str, Any]] = []
    start = max(2, len(candles) - 45)
    min_impulse = max(atr * 1.35, 1e-9)

    for i in range(start, len(candles) - 2):
        c = candles[i]
        c_next = candles[i + 1]
        c_next2 = candles[i + 2]
        body = abs(c["close"] - c["open"])
        impulse_up = c_next["close"] - c_next["open"]
        impulse_dn = c_next["open"] - c_next["close"]

        # Bullish OB / Demand Zone: last bearish candle before strong bullish displacement
        if c["close"] < c["open"] and impulse_up > min_impulse and c_next2["close"] > c["high"]:
            zones.append(
                {
                    "type": "BULLISH_OB_DEMAND",
                    "low": c["low"],
                    "high": max(c["open"], c["close"]),
                    "index": i,
                    "time": c["time"],
                    "body": body,
                }
            )
        # Bearish OB / Supply Zone: last bullish candle before strong bearish displacement
        elif c["close"] > c["open"] and impulse_dn > min_impulse and c_next2["close"] < c["low"]:
            zones.append(
                {
                    "type": "BEARISH_OB_SUPPLY",
                    "low": min(c["open"], c["close"]),
                    "high": c["high"],
                    "index": i,
                    "time": c["time"],
                    "body": body,
                }
            )
    return zones[-6:]


def analyze_smc(closed_candles: List[Dict[str, Any]], atr: float) -> Dict[str, Any]:
    structure = detect_structure_bos_choch(closed_candles)
    sweep = detect_liquidity_sweeps(closed_candles, structure["swing_highs"], structure["swing_lows"])
    fvgs = detect_fvgs(closed_candles)
    obs = detect_order_blocks_and_sd(closed_candles, atr)

    last_close = closed_candles[-1]["close"]
    near_bull_zone = any(z["low"] - atr * 0.4 <= last_close <= z["high"] + atr * 0.4 for z in obs if z["type"] == "BULLISH_OB_DEMAND") or any(
        f["low"] - atr * 0.3 <= last_close <= f["high"] + atr * 0.3 for f in fvgs if f["type"] == "BULLISH_FVG"
    )
    near_bear_zone = any(z["low"] - atr * 0.4 <= last_close <= z["high"] + atr * 0.4 for z in obs if z["type"] == "BEARISH_OB_SUPPLY") or any(
        f["low"] - atr * 0.3 <= last_close <= f["high"] + atr * 0.3 for f in fvgs if f["type"] == "BEARISH_FVG"
    )

    return {
        "trend": structure["trend"],
        "bos": structure["bos"],
        "choch": structure["choch"],
        "last_swing_high": structure.get("last_swing_high"),
        "last_swing_low": structure.get("last_swing_low"),
        "swing_highs": structure["swing_highs"],
        "swing_lows": structure["swing_lows"],
        "liquidity_sweep": sweep,
        "fvgs": fvgs,
        "order_blocks": obs,
        "near_bullish_zone": near_bull_zone,
        "near_bearish_zone": near_bear_zone,
    }
