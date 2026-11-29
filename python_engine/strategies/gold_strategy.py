from typing import Any, Dict


def evaluate_gold_microstructure(
    profile: Dict[str, Any],
    atr_m5: float,
    atr_avg20: float,
    spread_points: float,
    session_ok: bool,
    in_rollover_blackout: bool,
) -> Dict[str, Any]:
    """
    Specialized Gold (XAUUSD) Execution Profile.
    Enforces independent ATR thresholds, abnormal impulse spike abort (2.3x),
    Exness Gold spread caps, rollover blackout avoidance, and wider ATR SL/TP geometry.
    """
    min_atr = float(profile["min_atr"])
    max_atr = float(profile["max_atr"])
    spike_ratio = atr_m5 / max(atr_avg20, 1e-9)
    max_spike = float(profile.get("spike_atr_abort_ratio", 2.3))

    vol_ok = (min_atr <= atr_m5 <= max_atr) and (spike_ratio <= max_spike)
    max_spread = float(profile["max_spread_points"])
    spread_ok = spread_points <= max_spread
    effective_session_ok = session_ok and (not in_rollover_blackout)

    micro_score = 0.0
    if vol_ok:
        micro_score += 8.0
    if spread_ok:
        headroom = 1.0 - (spread_points / max(max_spread, 1.0))
        micro_score += 4.0 + 3.0 * max(0.0, headroom)
    micro_score += 5.0 if effective_session_ok else 1.0

    pip_size = float(profile["pip_size"])
    sl_dist = max(
        float(profile["min_sl_pips"]) * pip_size,
        min(float(profile["max_sl_pips"]) * pip_size, atr_m5 * float(profile["sl_atr_multiplier"])),
    )
    tp_dist = sl_dist * float(profile["tp_rr_ratio"])

    return {
        "strategy_profile": "GOLD_XAUUSD",
        "volatility_ok": vol_ok,
        "spread_ok": spread_ok,
        "session_ok": effective_session_ok,
        "micro_score": micro_score,
        "sl_distance": sl_dist,
        "tp_distance": tp_dist,
        "atr_spike_ratio": round(spike_ratio, 2),
    }
