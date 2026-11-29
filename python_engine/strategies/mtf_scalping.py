import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from configuration.config_loader import get_instruments_config, get_risk_policy
from database import db
from python_engine.ai_models.confidence_scorer import evaluate_symbol
from python_engine.market_analysis.market_data import market_store
from python_engine.risk_engine.risk_manager import (
    check_account_risk_gates,
    check_and_enforce_account_circuit_breakers,
)


def scan_all_symbols_and_persist(auto_execute: bool = True) -> List[Dict[str, Any]]:
    cfg = get_instruments_config()
    state = db.get_system_state_map()
    bot_status = state.get("bot_status", "RUNNING")
    op_mode = state.get("operation_mode", "AUTOMATIC")
    emergency_halt = state.get("emergency_halt", "false").lower() == "true"

    results: List[Dict[str, Any]] = []
    conn = db.get_connection()
    try:
        for sym, profile in cfg["instruments"].items():
            if not profile.get("enabled", True):
                continue
            eval_res = evaluate_symbol(sym, profile)
            results.append(eval_res)

            conn.execute(
                """
                INSERT INTO signals (
                    symbol, asset_class, direction, confidence_score, status,
                    entry_price, sl, tp, risk_reward, lot_size, spread_points,
                    atr_value, mtf_bias_json, gates_json, rejection_reasons_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eval_res["symbol"],
                    eval_res["asset_class"],
                    eval_res["direction"],
                    eval_res["confidence_score"],
                    eval_res["status"],
                    eval_res["entry_price"],
                    eval_res["sl"],
                    eval_res["tp"],
                    eval_res["risk_reward"],
                    eval_res["lot_size"],
                    eval_res["spread_points"],
                    eval_res["atr_value"],
                    json.dumps(eval_res["mtf_bias"]),
                    json.dumps(eval_res["gates"]),
                    json.dumps(eval_res["rejection_reasons"]),
                    eval_res["created_at"],
                ),
            )

        conn.execute("DELETE FROM signals WHERE id NOT IN (SELECT id FROM signals ORDER BY id DESC LIMIT 300)")
        conn.commit()
    finally:
        conn.close()

    if auto_execute and bot_status == "RUNNING" and op_mode == "AUTOMATIC" and not emergency_halt:
        for res in sorted(results, key=lambda x: x["confidence_score"], reverse=True):
            if res["status"] == "VALID_ENTRY":
                execute_signal_in_sim(res, cfg["instruments"][res["symbol"]])

    db.set_system_state("last_scan_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return results


def execute_signal_in_sim(signal: Dict[str, Any], profile: Dict[str, Any]) -> Optional[int]:
    state = db.get_system_state_map()
    env = state.get("deployment_environment", "DEMO")
    ok, reasons = check_account_risk_gates(signal["symbol"], profile, signal["risk_reward"])
    if not ok:
        db.record_execution_telemetry(
            environment=env,
            symbol=signal["symbol"],
            direction=signal["direction"],
            expected_price=signal["entry_price"],
            fill_price=0.0,
            spread_points=signal["spread_points"],
            slippage_points=0.0,
            execution_ms=0.0,
            rejected=True,
            reject_reason="; ".join(reasons),
        )
        db.log_decision("WARN", "EXECUTION_BLOCKED", signal["symbol"], "Independent risk gate blocked execution.", {"reasons": reasons})
        return None

    policy = get_risk_policy()
    conn = db.get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO positions (
                symbol, asset_class, direction, lots, open_price, current_price,
                sl, tp, initial_sl, atr_at_entry, breakeven_done, partial_closed,
                confidence_score, unrealized_pnl, opened_at, magic_number, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, 0.0, ?, ?, 'DEMO_SIM')
            """,
            (
                signal["symbol"],
                signal["asset_class"],
                signal["direction"],
                signal["lot_size"],
                signal["entry_price"],
                signal["entry_price"],
                signal["sl"],
                signal["tp"],
                signal["sl"],
                signal["atr_value"],
                signal["confidence_score"],
                datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                int(policy.get("mt5_magic_number", 20261128)),
            ),
        )
        ticket = int(cur.lastrowid)
        conn.commit()
    finally:
        conn.close()

    db.record_execution_telemetry(
        environment=env,
        symbol=signal["symbol"],
        direction=signal["direction"],
        expected_price=signal["entry_price"],
        fill_price=signal["entry_price"],
        spread_points=signal["spread_points"],
        slippage_points=1.5,
        execution_ms=72.0,
        commission_usd=0.0,
        rejected=False,
    )
    db.log_decision(
        "INFO",
        "TRADE_OPENED",
        signal["symbol"],
        f"Opened {signal['direction']} {signal['lot_size']} lots @ {signal['entry_price']} (Score {signal['confidence_score']}/100)",
        {"ticket": ticket, "sl": signal["sl"], "tp": signal["tp"], "rr": signal["risk_reward"]},
    )
    return ticket


def _calc_pnl_usd(symbol: str, profile: Dict[str, Any], direction: str, open_p: float, close_p: float, lots: float) -> float:
    is_gold = bool(profile.get("is_gold_profile", False))
    contract_size = float(profile.get("contract_size", 100000))
    diff = (close_p - open_p) if direction == "BUY" else (open_p - close_p)
    if is_gold or symbol.upper().endswith("USD"):
        return diff * contract_size * lots
    return (diff * contract_size * lots) / max(close_p, 1e-6)


def close_position_in_db(pos: Dict[str, Any], close_price: float, close_reason: str, profile: Dict[str, Any]) -> None:
    pip_size = float(profile.get("pip_size", 0.0001))
    diff = (close_price - pos["open_price"]) if pos["direction"] == "BUY" else (pos["open_price"] - close_price)
    pnl_pips = round(diff / pip_size, 2)
    commission = round(pos["lots"] * 7.0, 2)
    pnl_usd = round(_calc_pnl_usd(pos["symbol"], profile, pos["direction"], pos["open_price"], close_price, pos["lots"]) - commission, 2)

    init_risk = abs(pos["open_price"] - pos["initial_sl"])
    r_mult = round(diff / init_risk, 2) if init_risk > 0 else 0.0

    opened_dt = datetime.strptime(pos["opened_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    now_dt = datetime.now(timezone.utc)
    duration_min = round((now_dt - opened_dt).total_seconds() / 60.0, 1)

    conn = db.get_connection()
    try:
        conn.execute(
            """
            INSERT INTO trades (
                ticket, symbol, asset_class, direction, lots, open_price, close_price,
                sl, tp, pnl_usd, pnl_pips, r_multiple, commission_usd, slippage_points,
                confidence_score, strategy_tag, close_reason, opened_at, closed_at, duration_minutes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pos["ticket"],
                pos["symbol"],
                pos["asset_class"],
                pos["direction"],
                pos["lots"],
                pos["open_price"],
                close_price,
                pos["sl"],
                pos["tp"],
                pnl_usd,
                pnl_pips,
                r_mult,
                commission,
                1.5,
                pos["confidence_score"],
                "MTF_SMC_SCALP",
                close_reason,
                pos["opened_at"],
                now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                duration_min,
            ),
        )
        conn.execute("DELETE FROM positions WHERE ticket = ?", (pos["ticket"],))
        conn.commit()
    finally:
        conn.close()

    acct = db.get_account_state()
    if acct:
        new_bal = round(float(acct["balance"]) + pnl_usd, 2)
        acct["balance"] = new_bal
        acct["daily_pnl"] = round(float(acct["daily_pnl"]) + pnl_usd, 2)
        acct["weekly_pnl"] = round(float(acct["weekly_pnl"]) + pnl_usd, 2)
        acct["monthly_pnl"] = round(float(acct["monthly_pnl"]) + pnl_usd, 2)
        db.upsert_account_state(acct)

    db.log_decision(
        "INFO",
        "TRADE_CLOSED",
        pos["symbol"],
        f"Closed #{pos['ticket']} ({close_reason}) PnL: ${pnl_usd:+.2f} ({r_mult:+.2f}R)",
        {"ticket": pos["ticket"], "pnl_usd": pnl_usd, "r_multiple": r_mult},
    )


def manage_open_positions() -> None:
    cfg = get_instruments_config()
    positions = db.get_open_positions()
    now_dt = datetime.now(timezone.utc)
    total_unrealized = 0.0
    total_margin = 0.0

    for pos in positions:
        sym = pos["symbol"]
        profile = cfg["instruments"].get(sym)
        if not profile:
            continue
        digits = int(profile["digits"])
        cur_price = market_store.get_current_price(sym)
        is_buy = pos["direction"] == "BUY"

        if (is_buy and cur_price <= pos["sl"]) or (not is_buy and cur_price >= pos["sl"]):
            close_position_in_db(pos, pos["sl"], "STOP_LOSS", profile)
            continue
        if (is_buy and cur_price >= pos["tp"]) or (not is_buy and cur_price <= pos["tp"]):
            close_position_in_db(pos, pos["tp"], "TAKE_PROFIT", profile)
            continue

        opened_dt = datetime.strptime(pos["opened_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        elapsed_min = (now_dt - opened_dt).total_seconds() / 60.0
        if elapsed_min >= float(profile.get("max_trade_duration_minutes", 180)):
            close_position_in_db(pos, cur_price, "MAX_DURATION_EXIT", profile)
            continue

        init_risk = max(abs(pos["open_price"] - pos["initial_sl"]), 1e-9)
        fav_move = (cur_price - pos["open_price"]) if is_buy else (pos["open_price"] - cur_price)
        current_r = fav_move / init_risk

        new_sl = pos["sl"]
        be_done = pos["breakeven_done"]
        partial_done = pos["partial_closed"]
        lots = pos["lots"]

        if be_done == 0 and current_r >= float(profile.get("breakeven_rr", 0.85)):
            lock_offset = pos["atr_at_entry"] * 0.12
            candidate_be = round(pos["open_price"] + lock_offset, digits) if is_buy else round(pos["open_price"] - lock_offset, digits)
            if (is_buy and candidate_be > new_sl) or (not is_buy and candidate_be < new_sl):
                new_sl = candidate_be
                be_done = 1
                db.log_decision("INFO", "BREAKEVEN_SET", sym, f"Moved #{pos['ticket']} SL to break-even+ @ {new_sl}")

        if partial_done == 0 and current_r >= float(profile.get("partial_close_rr", 1.0)) and lots >= float(profile.get("min_lot", 0.01)) * 2:
            close_lots = round(lots * float(profile.get("partial_close_pct", 0.5)), 2)
            rem_lots = round(lots - close_lots, 2)
            if close_lots >= float(profile.get("min_lot", 0.01)) and rem_lots >= float(profile.get("min_lot", 0.01)):
                realized = round(_calc_pnl_usd(sym, profile, pos["direction"], pos["open_price"], cur_price, close_lots) - close_lots * 3.5, 2)
                lots = rem_lots
                partial_done = 1
                acct = db.get_account_state()
                if acct:
                    acct["balance"] = round(float(acct["balance"]) + realized, 2)
                    acct["daily_pnl"] = round(float(acct["daily_pnl"]) + realized, 2)
                    acct["weekly_pnl"] = round(float(acct["weekly_pnl"]) + realized, 2)
                    acct["monthly_pnl"] = round(float(acct["monthly_pnl"]) + realized, 2)
                    db.upsert_account_state(acct)
                db.log_decision("INFO", "PARTIAL_CLOSE", sym, f"Partial close {close_lots} lots on #{pos['ticket']}, locked ${realized:+.2f}")

        if current_r >= 1.1:
            trail_dist = pos["atr_at_entry"] * float(profile.get("trailing_atr_multiplier", 1.2))
            candidate_trail = round(cur_price - trail_dist, digits) if is_buy else round(cur_price + trail_dist, digits)
            if (is_buy and candidate_trail > new_sl) or (not is_buy and candidate_trail < new_sl):
                new_sl = candidate_trail

        unrealized = round(_calc_pnl_usd(sym, profile, pos["direction"], pos["open_price"], cur_price, lots), 2)
        total_unrealized += unrealized
        total_margin += (lots * float(profile.get("contract_size", 100000)) * cur_price) / 100.0

        conn = db.get_connection()
        try:
            conn.execute(
                """
                UPDATE positions
                SET current_price = ?, sl = ?, lots = ?, breakeven_done = ?, partial_closed = ?, unrealized_pnl = ?
                WHERE ticket = ?
                """,
                (cur_price, new_sl, lots, be_done, partial_done, unrealized, pos["ticket"]),
            )
            conn.commit()
        finally:
            conn.close()

    acct = db.get_account_state()
    if acct:
        equity = round(float(acct["balance"]) + total_unrealized, 2)
        peak = max(float(acct["peak_equity"]), equity)
        dd_pct = round(max(0.0, ((peak - equity) / max(peak, 1.0)) * 100.0), 2)
        acct["equity"] = equity
        acct["peak_equity"] = peak
        acct["drawdown_pct"] = dd_pct
        acct["margin_used"] = round(total_margin, 2)
        acct["free_margin"] = round(max(0.0, equity - total_margin), 2)
        db.upsert_account_state(acct)
        check_and_enforce_account_circuit_breakers()
