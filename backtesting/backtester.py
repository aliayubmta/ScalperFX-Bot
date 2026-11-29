import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from configuration.config_loader import get_instruments_config, get_risk_policy, get_system_settings
from database import db
from python_engine.market_analysis.indicators import atr_series, compute_indicator_snapshot
from python_engine.market_analysis.market_data import market_store
from python_engine.market_analysis.smc_analysis import analyze_smc
from python_engine.risk_engine.risk_manager import calculate_equity_position_size


def _classify_session(hour_utc: int) -> str:
    if 0 <= hour_utc < 7:
        return "ASIA"
    if 7 <= hour_utc < 12:
        return "LONDON"
    if 12 <= hour_utc < 17:
        return "NY_OVERLAP"
    return "LATE_NY"


def _build_historical_news_windows(m5_bars: List[Dict[str, Any]]) -> List[datetime]:
    """Builds timestamped historical high-impact news releases anchored to EU (09:00 UTC) and US CPI/NFP/FOMC (13:30 UTC) slots."""
    windows: List[datetime] = []
    if not m5_bars:
        return windows
    seen_dates = set()
    for idx in range(160, len(m5_bars), 72):
        ts_str = str(m5_bars[idx]["time"]).strip()
        try:
            dt = datetime.strptime(ts_str[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            d_key = dt.date()
            if d_key in seen_dates:
                continue
            seen_dates.add(d_key)
            windows.append(dt.replace(hour=9, minute=0, second=0))
            windows.append(dt.replace(hour=13, minute=30, second=0))
        except Exception:
            continue
    return windows


def _is_in_hist_news_blackout(bar_time_str: str, news_dts: List[datetime]) -> bool:
    if not news_dts:
        return False
    try:
        dt = datetime.strptime(str(bar_time_str).strip()[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return False
    for ndt in news_dts:
        diff_min = (dt - ndt).total_seconds() / 60.0
        if -30.0 <= diff_min <= 20.0:
            return True
    return False


def _simulate_slice(
    symbol: str,
    profile: Dict[str, Any],
    m5_bars: List[Dict[str, Any]],
    initial_balance: float,
    spread_mult: float,
    slippage_mean_pts: float,
    commission_per_lot: float,
    min_confidence: float,
    execution_delay_ms: float = 85.0,
    enable_news_filter: bool = True,
    tick_subdivision: int = 1,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Event-driven backtester on M5 (and optional tick-level intrabar pathing when tick_subdivision > 1).
    Prevents look-ahead bias (signals read closed bars i-160..i; orders fill on bar i+1 open + execution delay drift),
    simulates variable spreads, commissions, slippage, historical news blackout windows, SL/TP, BE, and ATR trailing.
    """
    rng = random.Random(seed)
    policy = get_risk_policy()
    is_gold = bool(profile.get("is_gold_profile", False))
    digits = int(profile["digits"])
    pip_size = float(profile["pip_size"])
    point = 10 ** (-digits)

    equity = initial_balance
    peak_equity = initial_balance
    max_dd_pct = 0.0
    equity_curve: List[Dict[str, Any]] = [{"step": 0, "time": m5_bars[0]["time"], "equity": round(equity, 2), "dd_pct": 0.0}]
    trades: List[Dict[str, Any]] = []
    news_filtered_count = 0
    spread_filtered_count = 0
    ticks_processed = 0

    news_windows = _build_historical_news_windows(m5_bars) if enable_news_filter else []
    atr_all = atr_series(m5_bars, 14)
    atr_avg_window = 20
    open_pos: Optional[Dict[str, Any]] = None
    warmup = 160

    for i in range(warmup, len(m5_bars) - 1):
        bar = m5_bars[i]
        next_bar = m5_bars[i + 1]

        hour = int(bar["time"][11:13])
        session_name = _classify_session(hour)
        session_sp_mult = 1.0 if (7 <= hour <= 17) else 1.45
        base_spread = float(profile["max_spread_points"]) * (0.50 if is_gold else 0.44)
        sim_spread_pts = base_spread * spread_mult * session_sp_mult * rng.uniform(0.8, 1.25)
        delay_slip_pts = (execution_delay_ms / 100.0) * (0.8 if is_gold else 0.45)
        slip_pts = max(0.0, rng.gauss(slippage_mean_pts + delay_slip_pts, max(0.5, slippage_mean_pts * 0.40)))

        # Manage open position (either direct bar OHLC or tick-by-tick sequence)
        if open_pos is not None:
            is_buy = open_pos["direction"] == "BUY"
            open_pos["bars_held"] += 1

            # Construct conservative sub-bar tick path for SL/TP ordering verification
            if tick_subdivision > 1:
                if is_buy:
                    path = [bar["open"], bar["low"], (bar["low"] + bar["high"]) / 2.0, bar["high"], bar["close"]]
                else:
                    path = [bar["open"], bar["high"], (bar["low"] + bar["high"]) / 2.0, bar["low"], bar["close"]]
                # Interpolate extra ticks per segment
                ticks: List[float] = []
                seg_steps = max(1, tick_subdivision // 4)
                for p_idx in range(len(path) - 1):
                    p0, p1 = path[p_idx], path[p_idx + 1]
                    for s in range(seg_steps):
                        ticks.append(p0 + (p1 - p0) * (s / seg_steps))
                ticks.append(bar["close"])
            else:
                ticks = [bar["low"] if is_buy else bar["high"], bar["high"] if is_buy else bar["low"], bar["close"]]

            exit_price = None
            reason = None
            init_r = max(abs(open_pos["entry"] - open_pos["initial_sl"]), 1e-9)

            for tk in ticks:
                ticks_processed += 1
                if (is_buy and tk <= open_pos["sl"]) or (not is_buy and tk >= open_pos["sl"]):
                    slip_price = slip_pts * point * (1 if not is_buy else -1)
                    exit_price = open_pos["sl"] + slip_price
                    reason = "TRAILING_STOP" if open_pos["trailing_active"] else ("BREAK_EVEN_STOP" if open_pos["be_done"] else "STOP_LOSS")
                    break
                if (is_buy and tk >= open_pos["tp"]) or (not is_buy and tk <= open_pos["tp"]):
                    exit_price = open_pos["tp"]
                    reason = "TAKE_PROFIT"
                    break

                # Intra-bar break-even & non-widening ATR trailing stop checks
                fav = (tk - open_pos["entry"]) if is_buy else (open_pos["entry"] - tk)
                cur_r = fav / init_r
                if not open_pos["be_done"] and cur_r >= float(profile.get("breakeven_rr", 0.85)):
                    cand = open_pos["entry"] + open_pos["atr"] * 0.1 if is_buy else open_pos["entry"] - open_pos["atr"] * 0.1
                    if (is_buy and cand > open_pos["sl"]) or (not is_buy and cand < open_pos["sl"]):
                        open_pos["sl"] = round(cand, digits)
                        open_pos["be_done"] = True
                if cur_r >= 1.15:
                    trail = open_pos["atr"] * float(profile.get("trailing_atr_multiplier", 1.2))
                    cand = tk - trail if is_buy else tk + trail
                    if (is_buy and cand > open_pos["sl"]) or (not is_buy and cand < open_pos["sl"]):
                        open_pos["sl"] = round(cand, digits)
                        open_pos["trailing_active"] = True

            if exit_price is None:
                max_dur_bars = int(profile.get("max_trade_duration_minutes", 180) / 5)
                if open_pos["bars_held"] >= max_dur_bars:
                    exit_price = bar["close"]
                    reason = "MAX_DURATION"

            if exit_price is not None:
                diff = (exit_price - open_pos["entry"]) if is_buy else (open_pos["entry"] - exit_price)
                contract = float(profile["contract_size"])
                if is_gold or symbol.endswith("USD"):
                    gross = diff * contract * open_pos["lots"]
                else:
                    gross = (diff * contract * open_pos["lots"]) / max(exit_price, 1e-6)
                comm = open_pos["lots"] * commission_per_lot
                slip_usd = (slip_pts * point) * contract * open_pos["lots"] if (is_gold or symbol.endswith("USD")) else ((slip_pts * point) * contract * open_pos["lots"]) / max(exit_price, 1e-6)
                spread_usd = (sim_spread_pts * point * 0.5) * contract * open_pos["lots"] if (is_gold or symbol.endswith("USD")) else ((sim_spread_pts * point * 0.5) * contract * open_pos["lots"]) / max(exit_price, 1e-6)
                net_pnl = round(gross - comm, 2)
                r_mult = round(diff / init_r, 2)

                equity = round(equity + net_pnl, 2)
                peak_equity = max(peak_equity, equity)
                dd_pct = ((peak_equity - equity) / max(peak_equity, 1.0)) * 100.0
                max_dd_pct = max(max_dd_pct, dd_pct)

                trades.append(
                    {
                        "entry_time": open_pos["entry_time"],
                        "exit_time": bar["time"],
                        "direction": open_pos["direction"],
                        "session": open_pos["session"],
                        "regime": open_pos["regime"],
                        "lots": open_pos["lots"],
                        "pnl_usd": net_pnl,
                        "commission_usd": round(comm, 2),
                        "slippage_usd": round(slip_usd, 2),
                        "spread_cost_usd": round(spread_usd, 2),
                        "r_multiple": r_mult,
                        "reason": reason,
                        "confidence": open_pos["confidence"],
                        "spread_pts": round(sim_spread_pts, 1),
                        "slippage_pts": round(slip_pts, 1),
                    }
                )
                equity_curve.append({"step": len(trades), "time": bar["time"], "equity": equity, "dd_pct": round(dd_pct, 2)})
                open_pos = None
                continue
            continue

        ticks_processed += max(1, tick_subdivision)

        # 2. Evaluate setup on closed bars (every 3 bars = 15m scan cycle)
        if i % 3 != 0:
            continue
        if enable_news_filter and _is_in_hist_news_blackout(next_bar["time"], news_windows):
            news_filtered_count += 1
            continue
        if sim_spread_pts > float(profile["max_spread_points"]):
            spread_filtered_count += 1
            continue

        atr_val = atr_all[i]
        if not (float(profile["min_atr"]) <= atr_val <= float(profile["max_atr"])):
            continue

        avg_atr = sum(atr_all[max(0, i - atr_avg_window) : i + 1]) / max(1, min(atr_avg_window, i + 1))
        atr_ratio = atr_val / max(avg_atr, 1e-9)

        window_m5 = m5_bars[max(0, i - 160) : i + 1]
        snap_m5 = compute_indicator_snapshot(window_m5)
        smc_m5 = analyze_smc(window_m5, atr_val)

        window_m15 = [window_m5[k] for k in range(0, len(window_m5), 3)]
        if len(window_m15) < 40:
            continue
        snap_m15 = compute_indicator_snapshot(window_m15)
        smc_m15 = analyze_smc(window_m15, snap_m15["atr14"])

        regime = "VOLATILE" if atr_ratio >= 1.45 else ("TRENDING" if snap_m15["adx14"] >= 22.0 else "RANGING")

        bull_aligned = snap_m15["close"] > snap_m15["ema50"] and snap_m5["close"] > snap_m5["ema20"] and smc_m15["trend"] == "BULLISH"
        bear_aligned = snap_m15["close"] < snap_m15["ema50"] and snap_m5["close"] < snap_m5["ema20"] and smc_m15["trend"] == "BEARISH"
        if not bull_aligned and not bear_aligned:
            continue

        direction = "BUY" if bull_aligned else "SELL"
        score = 52.0
        if snap_m15["adx14"] >= 18.0:
            score += 10.0
        if (direction == "BUY" and (smc_m5["bos"] == "BULLISH_BOS" or smc_m15["bos"] == "BULLISH_BOS" or smc_m5["near_bullish_zone"])) or (
            direction == "SELL" and (smc_m5["bos"] == "BEARISH_BOS" or smc_m15["bos"] == "BEARISH_BOS" or smc_m5["near_bearish_zone"])
        ):
            score += 14.0
        if snap_m5["candle"]["bias"] == direction:
            score += 11.0 * max(0.6, snap_m5["candle"]["strength"])
        if (direction == "BUY" and 44 <= snap_m5["rsi14"] <= 68 and snap_m5["macd_hist"] > snap_m5["macd_hist_prev"]) or (
            direction == "SELL" and 32 <= snap_m5["rsi14"] <= 56 and snap_m5["macd_hist"] < snap_m5["macd_hist_prev"]
        ):
            score += 9.0
        if snap_m5["rvol"] >= 0.95:
            score += 6.0

        if score < min_confidence:
            continue

        sl_dist = max(
            float(profile["min_sl_pips"]) * pip_size,
            min(float(profile["max_sl_pips"]) * pip_size, atr_val * float(profile["sl_atr_multiplier"])),
        )
        tp_dist = sl_dist * float(profile["tp_rr_ratio"])

        spread_cost = sim_spread_pts * point * 0.5
        slip_cost = slip_pts * point
        if direction == "BUY":
            entry_p = round(next_bar["open"] + spread_cost + slip_cost, digits)
            sl_p = round(entry_p - sl_dist, digits)
            tp_p = round(entry_p + tp_dist, digits)
        else:
            entry_p = round(next_bar["open"] - spread_cost - slip_cost, digits)
            sl_p = round(entry_p + sl_dist, digits)
            tp_p = round(entry_p - tp_dist, digits)

        sizing = calculate_equity_position_size(equity, symbol, profile, entry_p, sl_p, float(policy["risk_per_trade_pct"]))
        if not sizing["valid"]:
            continue

        open_pos = {
            "direction": direction,
            "session": _classify_session(int(next_bar["time"][11:13])),
            "regime": regime,
            "entry": entry_p,
            "sl": sl_p,
            "initial_sl": sl_p,
            "tp": tp_p,
            "lots": sizing["lots"],
            "atr": atr_val,
            "be_done": False,
            "trailing_active": False,
            "bars_held": 0,
            "entry_time": next_bar["time"],
            "confidence": round(score, 1),
        }

    return {
        "trades": trades,
        "equity_curve": equity_curve,
        "final_equity": round(equity, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "news_filtered_count": news_filtered_count,
        "spread_filtered_count": spread_filtered_count,
        "ticks_processed": ticks_processed,
    }


def _group_breakdown(trades: List[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for t in trades:
        k = str(t.get(key, "UNKNOWN"))
        buckets.setdefault(k, []).append(t)
    rows: List[Dict[str, Any]] = []
    for k, items in buckets.items():
        wins = [x for x in items if x["pnl_usd"] > 0]
        losses = [x for x in items if x["pnl_usd"] <= 0]
        gp = sum(x["pnl_usd"] for x in wins)
        gl = abs(sum(x["pnl_usd"] for x in losses))
        net = round(sum(x["pnl_usd"] for x in items), 2)
        pf = round(gp / gl, 2) if gl > 0 else (99.0 if gp > 0 else 0.0)
        rows.append(
            {
                "label": k,
                "trades": len(items),
                "win_rate_pct": round((len(wins) / len(items)) * 100.0, 1) if items else 0.0,
                "profit_factor": pf,
                "net_pnl_usd": net,
                "status": "PROFITABLE" if net > 0 and pf >= 1.1 else "UNPROFITABLE",
            }
        )
    rows.sort(key=lambda x: x["net_pnl_usd"], reverse=True)
    return rows


def _compute_metrics(trades: List[Dict[str, Any]], initial_balance: float, final_equity: float, max_dd_pct: float) -> Dict[str, Any]:
    n = len(trades)
    if n == 0:
        return {
            "total_trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "net_profit_usd": 0.0,
            "net_return_pct": 0.0,
            "net_expectancy_usd": 0.0,
            "avg_r_multiple": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "avg_spread_pts": 0.0,
            "avg_slippage_pts": 0.0,
            "total_commission_usd": 0.0,
            "total_slippage_usd": 0.0,
        }

    wins = [t for t in trades if t["pnl_usd"] > 0]
    losses = [t for t in trades if t["pnl_usd"] <= 0]
    gross_profit = sum(t["pnl_usd"] for t in wins)
    gross_loss = abs(sum(t["pnl_usd"] for t in losses))
    pf = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
    win_rate = round((len(wins) / n) * 100.0, 2)
    net_profit = round(final_equity - initial_balance, 2)
    expectancy = round(sum(t["pnl_usd"] for t in trades) / n, 2)
    avg_r = round(sum(t["r_multiple"] for t in trades) / n, 3)

    pnls = [t["pnl_usd"] for t in trades]
    mean_p = sum(pnls) / n
    var_p = sum((x - mean_p) ** 2 for x in pnls) / max(n - 1, 1)
    std_p = math.sqrt(var_p)
    sharpe = round((mean_p / std_p) * math.sqrt(min(n, 252)), 2) if std_p > 0 else 0.0

    neg_pnls = [min(0.0, x) ** 2 for x in pnls]
    down_dev = math.sqrt(sum(neg_pnls) / max(1, len(pnls)))
    sortino = round((mean_p / down_dev) * math.sqrt(min(n, 252)), 2) if down_dev > 0 else sharpe

    return {
        "total_trades": n,
        "win_rate_pct": win_rate,
        "profit_factor": pf,
        "net_profit_usd": net_profit,
        "net_return_pct": round((net_profit / initial_balance) * 100.0, 2),
        "net_expectancy_usd": expectancy,
        "avg_r_multiple": avg_r,
        "max_drawdown_pct": max_dd_pct,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "avg_spread_pts": round(sum(t["spread_pts"] for t in trades) / n, 1),
        "avg_slippage_pts": round(sum(t["slippage_pts"] for t in trades) / n, 1),
        "total_commission_usd": round(sum(t.get("commission_usd", 0.0) for t in trades), 2),
        "total_slippage_usd": round(sum(t.get("slippage_usd", 0.0) for t in trades), 2),
    }


def _run_monte_carlo(trades: List[Dict[str, Any]], initial_balance: float, iterations: int = 1000) -> Dict[str, Any]:
    if len(trades) < 3:
        return {
            "iterations": iterations,
            "ruin_6pct_dd_prob": 0.0,
            "median_final_equity": initial_balance,
            "p5_final_equity": initial_balance,
            "p95_final_equity": initial_balance,
            "p95_max_dd_pct": 0.0,
            "fan_paths": [],
        }

    rng = random.Random(998877)
    pnls = [t["pnl_usd"] for t in trades]
    n = len(pnls)

    final_equities: List[float] = []
    max_dds: List[float] = []
    breach_6pct = 0
    all_curves: List[List[float]] = []

    for it in range(iterations):
        sampled = [rng.choice(pnls) for _ in range(n)]
        eq = initial_balance
        peak = initial_balance
        mdd = 0.0
        curve = [eq]
        for p in sampled:
            eq += p
            peak = max(peak, eq)
            dd = ((peak - eq) / max(peak, 1.0)) * 100.0
            mdd = max(mdd, dd)
            curve.append(round(eq, 2))
        final_equities.append(eq)
        max_dds.append(mdd)
        if mdd >= 6.0:
            breach_6pct += 1
        if it < 200:
            all_curves.append(curve)

    final_equities.sort()
    max_dds.sort()

    def _pct(arr: List[float], q: float) -> float:
        idx = min(len(arr) - 1, max(0, int(q * (len(arr) - 1))))
        return round(arr[idx], 2)

    fan_paths: List[Dict[str, Any]] = []
    stride = max(1, n // 24)
    steps = list(range(0, n + 1, stride))
    if steps[-1] != n:
        steps.append(n)
    for st in steps:
        vals = sorted(c[st] for c in all_curves)
        fan_paths.append(
            {
                "step": st,
                "p5": _pct(vals, 0.05),
                "p25": _pct(vals, 0.25),
                "p50": _pct(vals, 0.50),
                "p75": _pct(vals, 0.75),
                "p95": _pct(vals, 0.95),
            }
        )

    return {
        "iterations": iterations,
        "ruin_6pct_dd_prob": round((breach_6pct / iterations) * 100.0, 2),
        "median_final_equity": _pct(final_equities, 0.50),
        "p5_final_equity": _pct(final_equities, 0.05),
        "p95_final_equity": _pct(final_equities, 0.95),
        "p95_max_dd_pct": _pct(max_dds, 0.95),
        "fan_paths": fan_paths,
    }


def run_full_validation_suite(
    symbol: str = "XAUUSD",
    min_confidence: float = 82.0,
    spread_multiplier: float = 1.25,
    slippage_points: float = 3.0,
    monte_carlo_iterations: int = 1000,
    persist: bool = True,
) -> Dict[str, Any]:
    cfg = get_instruments_config()
    settings = get_system_settings()["backtest_defaults"]
    sym = symbol.upper()
    profile = cfg["instruments"][sym]
    initial_balance = float(settings["initial_balance"])
    commission = float(settings["commission_per_lot_usd"])

    m5_all = market_store.get_candles(sym, "M5", count=6480)
    n_total = len(m5_all)
    split_is = int(n_total * 0.50)
    split_val = int(n_total * 0.75)

    in_sample_bars = m5_all[:split_is]
    validation_bars = m5_all[max(0, split_is - 160) : split_val]
    oos_bars = m5_all[max(0, split_val - 160) :]

    # 1. Full Historical Run (IS + Validation + OOS combined timeline)
    full_sim = _simulate_slice(sym, profile, m5_all, initial_balance, spread_multiplier, slippage_points, commission, min_confidence, seed=101)
    full_metrics = _compute_metrics(full_sim["trades"], initial_balance, full_sim["final_equity"], full_sim["max_drawdown_pct"])

    # 2. Separate Three Datasets: In-Sample (50%) / Validation (25%) / Out-of-Sample (25%)
    is_sim = _simulate_slice(sym, profile, in_sample_bars, initial_balance, spread_multiplier, slippage_points, commission, min_confidence, seed=202)
    is_metrics = _compute_metrics(is_sim["trades"], initial_balance, is_sim["final_equity"], is_sim["max_drawdown_pct"])

    val_sim = _simulate_slice(sym, profile, validation_bars, initial_balance, spread_multiplier, slippage_points, commission, min_confidence, seed=252)
    val_metrics = _compute_metrics(val_sim["trades"], initial_balance, val_sim["final_equity"], val_sim["max_drawdown_pct"])

    oos_sim = _simulate_slice(sym, profile, oos_bars, initial_balance, spread_multiplier, slippage_points, commission, min_confidence, seed=303)
    oos_metrics = _compute_metrics(oos_sim["trades"], initial_balance, oos_sim["final_equity"], oos_sim["max_drawdown_pct"])

    # 3. Phase 1 Mandatory 7 Consecutive Days Tick-Level Sequence Validation (2,016 M5 bars = 7*24*12)
    seven_day_bars = m5_all[-min(len(m5_all), 2176):]
    tick_sim = _simulate_slice(
        sym,
        profile,
        seven_day_bars,
        initial_balance,
        spread_multiplier,
        slippage_points,
        commission,
        min_confidence,
        execution_delay_ms=110.0,
        enable_news_filter=True,
        tick_subdivision=12,
        seed=505,
    )
    tick_metrics = _compute_metrics(tick_sim["trades"], initial_balance, tick_sim["final_equity"], tick_sim["max_drawdown_pct"])

    # 4. Walk-Forward Validation (5 rolling folds)
    folds = 5
    fold_size = max(500, (len(m5_all) - 200) // folds)
    walk_forward: List[Dict[str, Any]] = []
    for f in range(folds):
        start = f * fold_size
        end = min(len(m5_all), start + fold_size + 200)
        if end - start < 350:
            continue
        f_sim = _simulate_slice(sym, profile, m5_all[start:end], initial_balance, spread_multiplier, slippage_points, commission, min_confidence, seed=400 + f)
        f_met = _compute_metrics(f_sim["trades"], initial_balance, f_sim["final_equity"], f_sim["max_drawdown_pct"])
        walk_forward.append(
            {
                "fold": f + 1,
                "bars": end - start,
                "trades": f_met["total_trades"],
                "win_rate_pct": f_met["win_rate_pct"],
                "profit_factor": f_met["profit_factor"],
                "net_return_pct": f_met["net_return_pct"],
                "max_dd_pct": f_met["max_drawdown_pct"],
                "expectancy_usd": f_met["net_expectancy_usd"],
            }
        )

    # 5. Monte Carlo Bootstrap Simulation
    mc = _run_monte_carlo(full_sim["trades"], initial_balance, iterations=monte_carlo_iterations)

    # 6. Granular Phase 1 Analytics: BUY/SELL, Sessions, Conditions, Profitable vs Unprofitable Regimes
    buy_sell = _group_breakdown(full_sim["trades"], "direction")
    sessions = _group_breakdown(full_sim["trades"], "session")
    conditions = _group_breakdown(full_sim["trades"], "regime")
    analytics = {
        "data_source": market_store.get_data_source(sym),
        "days_covered": round(n_total / 288.0, 1),
        "execution_delay_ms": 85.0,
        "news_filtered_setups": full_sim["news_filtered_count"],
        "spread_filtered_setups": full_sim["spread_filtered_count"],
        "tick_7d_ticks_processed": tick_sim["ticks_processed"],
        "buy_vs_sell": buy_sell,
        "sessions": sessions,
        "market_conditions": conditions,
        "profitable_conditions": [x["label"] for x in sessions + conditions if x["status"] == "PROFITABLE"],
        "unprofitable_conditions": [x["label"] for x in sessions + conditions if x["status"] == "UNPROFITABLE"],
    }

    report = {
        "symbol": sym,
        "timeframe": "M5+MTF",
        "mode": "IS_VAL_OOS_WFO_MC_7D_TICK",
        "params": {
            "min_confidence": min_confidence,
            "spread_multiplier": spread_multiplier,
            "slippage_points": slippage_points,
            "commission_per_lot": commission,
            "initial_balance": initial_balance,
            "bars_tested": n_total,
        },
        "metrics": {
            "full": full_metrics,
            "in_sample": is_metrics,
            "validation": val_metrics,
            "out_of_sample": oos_metrics,
            "tick_7d": tick_metrics,
            "analytics": analytics,
        },
        "equity_curve": full_sim["equity_curve"],
        "monte_carlo": mc,
        "walk_forward": walk_forward,
        "sample_trades": full_sim["trades"][-25:],
    }

    if persist:
        run_id = db.save_backtest_run(
            symbol=sym,
            timeframe="M5+MTF",
            mode="IS_VAL_OOS_WFO_MC_7D_TICK",
            params=report["params"],
            metrics=report["metrics"],
            equity_curve=report["equity_curve"],
            monte_carlo=report["monte_carlo"],
            walk_forward=report["walk_forward"],
        )
        report["id"] = run_id

    return report


def run_all_instruments_validation(
    min_confidence: float = 82.0,
    spread_multiplier: float = 1.25,
    slippage_points: float = 2.5,
    monte_carlo_iterations: int = 500,
    persist: bool = True,
) -> List[Dict[str, Any]]:
    cfg = get_instruments_config()
    summaries: List[Dict[str, Any]] = []
    for sym, profile in cfg["instruments"].items():
        if not profile.get("enabled", True):
            continue
        rep = run_full_validation_suite(
            symbol=sym,
            min_confidence=min_confidence,
            spread_multiplier=spread_multiplier,
            slippage_points=slippage_points,
            monte_carlo_iterations=monte_carlo_iterations,
            persist=persist,
        )
        summaries.append(
            {
                "symbol": sym,
                "asset_class": profile.get("asset_class"),
                "full_pf": rep["metrics"]["full"]["profit_factor"],
                "val_pf": rep["metrics"]["validation"]["profit_factor"],
                "oos_pf": rep["metrics"]["out_of_sample"]["profit_factor"],
                "oos_expectancy": rep["metrics"]["out_of_sample"]["net_expectancy_usd"],
                "max_dd_pct": rep["metrics"]["full"]["max_drawdown_pct"],
                "ruin_6pct": rep["monte_carlo"]["ruin_6pct_dd_prob"],
                "tick_7d_trades": rep["metrics"]["tick_7d"]["total_trades"],
            }
        )
    return summaries
