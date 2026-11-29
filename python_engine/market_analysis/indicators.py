import math
from typing import Any, Dict, List, Optional, Tuple


def ema_series(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2.0 / (period + 1)
    result = [values[0]]
    for i in range(1, len(values)):
        result.append(values[i] * k + result[-1] * (1.0 - k))
    return result


def rsi_series(closes: List[float], period: int = 14) -> List[float]:
    n = len(closes)
    if n < period + 1:
        return [50.0] * n
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            gains[i] = diff
        else:
            losses[i] = abs(diff)
    avg_gain = sum(gains[1 : period + 1]) / period
    avg_loss = sum(losses[1 : period + 1]) / period
    rsi = [50.0] * n
    for i in range(period, n):
        if i > period:
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            rsi[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi[i] = 100.0 - (100.0 / (1.0 + rs))
    return rsi


def macd_series(closes: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[List[float], List[float], List[float]]:
    ema_fast = ema_series(closes, fast)
    ema_slow = ema_series(closes, slow)
    macd_line = [f - s for f, s in zip(ema_fast, ema_slow)]
    signal_line = ema_series(macd_line, signal)
    histogram = [m - s for m, s in zip(macd_line, signal_line)]
    return macd_line, signal_line, histogram


def atr_series(candles: List[Dict[str, Any]], period: int = 14) -> List[float]:
    n = len(candles)
    if n == 0:
        return []
    trs = [candles[0]["high"] - candles[0]["low"]]
    for i in range(1, n):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if n <= period:
        avg = sum(trs) / n
        return [avg] * n
    atr = [sum(trs[:period]) / period] * period
    for i in range(period, n):
        atr.append((atr[-1] * (period - 1) + trs[i]) / period)
    return atr


def adx_series(candles: List[Dict[str, Any]], period: int = 14) -> Tuple[List[float], List[float], List[float]]:
    n = len(candles)
    if n < period * 2:
        return [20.0] * n, [20.0] * n, [20.0] * n
    trs, plus_dm, minus_dm = [0.0], [0.0], [0.0]
    for i in range(1, n):
        h, l = candles[i]["high"], candles[i]["low"]
        ph, pl, pc = candles[i - 1]["high"], candles[i - 1]["low"], candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        up_move = h - ph
        down_move = pl - l
        plus_dm.append(up_move if (up_move > down_move and up_move > 0) else 0.0)
        minus_dm.append(down_move if (down_move > up_move and down_move > 0) else 0.0)

    sm_tr = sum(trs[1 : period + 1])
    sm_plus = sum(plus_dm[1 : period + 1])
    sm_minus = sum(minus_dm[1 : period + 1])

    adx = [20.0] * n
    pdi = [20.0] * n
    mdi = [20.0] * n
    dx_list = []

    for i in range(period, n):
        if i > period:
            sm_tr = sm_tr - (sm_tr / period) + trs[i]
            sm_plus = sm_plus - (sm_plus / period) + plus_dm[i]
            sm_minus = sm_minus - (sm_minus / period) + minus_dm[i]
        di_plus = (100.0 * sm_plus / sm_tr) if sm_tr > 0 else 0.0
        di_minus = (100.0 * sm_minus / sm_tr) if sm_tr > 0 else 0.0
        pdi[i] = di_plus
        mdi[i] = di_minus
        denom = di_plus + di_minus
        dx = (100.0 * abs(di_plus - di_minus) / denom) if denom > 0 else 0.0
        dx_list.append(dx)
        if len(dx_list) == period:
            adx[i] = sum(dx_list) / period
        elif len(dx_list) > period:
            adx[i] = (adx[i - 1] * (period - 1) + dx) / period
    return adx, pdi, mdi


def bollinger_bands(closes: List[float], period: int = 20, std_dev: float = 2.0) -> Tuple[List[float], List[float], List[float]]:
    n = len(closes)
    mid, upper, lower = [0.0] * n, [0.0] * n, [0.0] * n
    for i in range(n):
        start = max(0, i - period + 1)
        window = closes[start : i + 1]
        m = sum(window) / len(window)
        var = sum((x - m) ** 2 for x in window) / len(window)
        sd = math.sqrt(var)
        mid[i] = m
        upper[i] = m + std_dev * sd
        lower[i] = m - std_dev * sd
    return upper, mid, lower


def fibonacci_levels(candles: List[Dict[str, Any]], lookback: int = 60) -> Dict[str, float]:
    window = candles[-lookback:] if len(candles) >= lookback else candles
    swing_high = max(c["high"] for c in window)
    swing_low = min(c["low"] for c in window)
    rng = max(swing_high - swing_low, 1e-9)
    return {
        "swing_high": swing_high,
        "swing_low": swing_low,
        "fib_382": swing_high - 0.382 * rng,
        "fib_500": swing_high - 0.500 * rng,
        "fib_618": swing_high - 0.618 * rng,
        "fib_786": swing_high - 0.786 * rng,
    }


def detect_candlestick_confirmation(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Evaluate strictly closed candles (last closed candle = candles[-1] when called on closed slice)."""
    if len(candles) < 3:
        return {"pattern": "NONE", "bias": "NEUTRAL", "strength": 0.0}
    c1 = candles[-2]
    c2 = candles[-1]
    body1 = abs(c1["close"] - c1["open"])
    body2 = abs(c2["close"] - c2["open"])
    range2 = max(c2["high"] - c2["low"], 1e-9)
    upper_wick = c2["high"] - max(c2["open"], c2["close"])
    lower_wick = min(c2["open"], c2["close"]) - c2["low"]

    bullish_engulf = (
        c1["close"] < c1["open"]
        and c2["close"] > c2["open"]
        and c2["open"] <= c1["close"]
        and c2["close"] >= c1["open"]
        and body2 > body1 * 1.05
    )
    bearish_engulf = (
        c1["close"] > c1["open"]
        and c2["close"] < c2["open"]
        and c2["open"] >= c1["close"]
        and c2["close"] <= c1["open"]
        and body2 > body1 * 1.05
    )
    bullish_pin = lower_wick > body2 * 1.8 and lower_wick > range2 * 0.52 and c2["close"] >= c2["open"]
    bearish_pin = upper_wick > body2 * 1.8 and upper_wick > range2 * 0.52 and c2["close"] <= c2["open"]

    if bullish_engulf:
        return {"pattern": "BULLISH_ENGULFING", "bias": "BUY", "strength": 1.0}
    if bearish_engulf:
        return {"pattern": "BEARISH_ENGULFING", "bias": "SELL", "strength": 1.0}
    if bullish_pin:
        return {"pattern": "BULLISH_REJECTION_PIN", "bias": "BUY", "strength": 0.85}
    if bearish_pin:
        return {"pattern": "BEARISH_REJECTION_PIN", "bias": "SELL", "strength": 0.85}
    if c2["close"] > c2["open"] and body2 / range2 > 0.62:
        return {"pattern": "BULLISH_IMPULSE", "bias": "BUY", "strength": 0.65}
    if c2["close"] < c2["open"] and body2 / range2 > 0.62:
        return {"pattern": "BEARISH_IMPULSE", "bias": "SELL", "strength": 0.65}
    return {"pattern": "INDECISION", "bias": "NEUTRAL", "strength": 0.0}


def compute_indicator_snapshot(closed_candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    closes = [c["close"] for c in closed_candles]
    vols = [c["volume"] for c in closed_candles]
    ema20 = ema_series(closes, 20)
    ema50 = ema_series(closes, 50)
    ema200 = ema_series(closes, 200)
    rsi14 = rsi_series(closes, 14)
    macd_line, macd_sig, macd_hist = macd_series(closes)
    atr14 = atr_series(closed_candles, 14)
    adx14, pdi, mdi = adx_series(closed_candles, 14)
    bb_up, bb_mid, bb_low = bollinger_bands(closes, 20, 2.0)
    fib = fibonacci_levels(closed_candles, 60)
    candle_sig = detect_candlestick_confirmation(closed_candles)

    avg_vol = sum(vols[-21:-1]) / max(len(vols[-21:-1]), 1)
    rvol = (vols[-1] / avg_vol) if avg_vol > 0 else 1.0

    last_close = closes[-1]
    bb_width = (bb_up[-1] - bb_low[-1]) / max(bb_mid[-1], 1e-9)

    return {
        "close": last_close,
        "ema20": ema20[-1],
        "ema50": ema50[-1],
        "ema200": ema200[-1],
        "rsi14": rsi14[-1],
        "macd": macd_line[-1],
        "macd_signal": macd_sig[-1],
        "macd_hist": macd_hist[-1],
        "macd_hist_prev": macd_hist[-2] if len(macd_hist) > 1 else 0.0,
        "atr14": atr14[-1],
        "atr_avg20": sum(atr14[-20:]) / max(len(atr14[-20:]), 1),
        "adx14": adx14[-1],
        "plus_di": pdi[-1],
        "minus_di": mdi[-1],
        "bb_upper": bb_up[-1],
        "bb_mid": bb_mid[-1],
        "bb_lower": bb_low[-1],
        "bb_width_pct": bb_width * 100.0,
        "rvol": rvol,
        "fib": fib,
        "candle": candle_sig,
    }
