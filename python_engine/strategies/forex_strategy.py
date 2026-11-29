from typing import Any, Dict


def evaluate_forex_microstructure(
    symbol: str,
    profile: Dict[str, Any],
    atr_m5: float,
    atr_avg20: float,
    spread_points: float,
    session_ok: bool,
) -> Dict[str, Any]:
    """
    Specialized Forex Major Execution Profile (EURUSD, GBPUSD, USDJPY, USDCHF, USDCAD, AUDUSD, NZDUSD).
    Enforces tight FX spread ceilings, normalized pip volatility bounds, and London/NY/Asia session windows.
    """
    min_atr = float(profile["min_atr"])
    max_atr = float(profile["max_atr"])
    vol_ok = min_atr <= atr_m5 <= max_atr

    max_spread = float(profile["max_spread_points"])
    spread_ok = spread_points <= max_spread

    micro_score = 0.0
    if vol_ok:
        micro_score += 8.0
    if spread_ok:
        headroom = 1.0 - (spread_points / max(max_spread, 1.0))
        micro_score += 4.0 + 3.0 * max(0.0, headroom)
    micro_score += 5.0 if session_ok else 1.5

    pip_size = float(profile["pip_size"])
    sl_dist = max(
        float(profile["min_sl_pips"]) * pip_size,
        min(float(profile["max_sl_pips"]) * pip_size, atr_m5 * float(profile["sl_atr_multiplier"])),
    )
    tp_dist = sl_dist * float(profile["tp_rr_ratio"])

    return {
        "strategy_profile": "FOREX_MAJOR",
        "volatility_ok": vol_ok,
        "spread_ok": spread_ok,
        "micro_score": micro_score,
        "sl_distance": sl_dist,
        "tp_distance": tp_dist,
        "atr_spike_ratio": round(atr_m5 / max(atr_avg20, 1e-9), 2),
    }
