import math
from typing import Any, Dict, List, Optional, Tuple

from configuration.config_loader import get_instruments_config, get_risk_policy
from database import db
from python_engine.notifications.telegram_notifier import send_telegram_alert

# Approximate deposit-currency conversion to USD when live broker tick_value is not yet pushed
_DEPOSIT_CCY_TO_USD = {
    "USD": 1.0,
    "EUR": 1.085,
    "GBP": 1.268,
    "CHF": 1.135,
    "AUD": 0.654,
    "CAD": 0.717,
    "JPY": 0.00656,
}


def calculate_equity_position_size(
    equity: float,
    symbol: str,
    profile: Dict[str, Any],
    entry_price: float,
    stop_loss: float,
    risk_pct: float,
    deposit_currency: str = "USD",
    broker_specs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Capital-adaptive equity-based position sizing for any Exness account balance and deposit currency.
    Uses actual broker tick_size, tick_value, contract_size, and volume min/max/step when available.
    Strictly REJECTS the trade if minimum permitted lot exceeds configured risk limit.
    """
    policy = get_risk_policy()
    max_risk_pct = float(policy["max_risk_per_trade_pct"])
    configured_risk_pct = min(max(risk_pct, 0.01), max_risk_pct)

    if equity <= 0:
        return {"lots": 0.0, "risk_usd": 0.0, "effective_risk_pct": 0.0, "valid": False, "reason": "NON_POSITIVE_EQUITY"}

    is_gold = bool(profile.get("is_gold_profile", False))
    dampener = float(profile.get("position_size_dampener", 1.0)) if is_gold else 1.0

    risk_budget_acct = equity * (configured_risk_pct / 100.0) * dampener
    max_allowed_risk_acct = equity * (max_risk_pct / 100.0)
    sl_distance = abs(entry_price - stop_loss)
    if sl_distance <= 0:
        return {"lots": 0.0, "risk_usd": 0.0, "effective_risk_pct": 0.0, "valid": False, "reason": "INVALID_SL_DISTANCE"}

    digits = int(broker_specs["digits"]) if broker_specs and "digits" in broker_specs else int(profile.get("digits", 5))
    point = 10 ** (-digits)
    pip_size = float(profile.get("pip_size", 0.0001))

    # Stop-level compliance check (Exness broker stop-level restriction)
    stops_level_pts = float(broker_specs.get("stops_level", 0)) if broker_specs else 0.0
    if stops_level_pts > 0 and sl_distance < stops_level_pts * point:
        return {
            "lots": 0.0,
            "risk_usd": 0.0,
            "effective_risk_pct": 0.0,
            "valid": False,
            "reason": f"SL_BELOW_EXNESS_STOPS_LEVEL ({sl_distance / point:.1f} < {stops_level_pts:.1f} pts)",
        }

    # Determine loss per 1.0 lot in account deposit currency
    if broker_specs and broker_specs.get("tick_size", 0) > 0 and broker_specs.get("tick_value", 0) > 0:
        tick_size = float(broker_specs["tick_size"])
        tick_value = float(broker_specs["tick_value"])
        loss_per_one_lot = (sl_distance / tick_size) * tick_value
    else:
        contract_size = float(profile.get("contract_size", 100000))
        sym = symbol.upper()
        if is_gold or sym.endswith("USD"):
            usd_loss_per_lot = sl_distance * contract_size
        elif sym.startswith("USD"):
            usd_loss_per_lot = (sl_distance * contract_size) / max(entry_price, 1e-6)
        else:
            usd_loss_per_lot = sl_distance * contract_size
        usd_per_acct_ccy = _DEPOSIT_CCY_TO_USD.get(deposit_currency.upper(), 1.0)
        loss_per_one_lot = usd_loss_per_lot / max(usd_per_acct_ccy, 1e-6)

    if loss_per_one_lot <= 0:
        return {"lots": 0.0, "risk_usd": 0.0, "effective_risk_pct": 0.0, "valid": False, "reason": "ZERO_LOT_LOSS"}

    lot_step = float(broker_specs["volume_step"]) if broker_specs and "volume_step" in broker_specs else float(profile.get("lot_step", 0.01))
    min_lot = float(broker_specs["volume_min"]) if broker_specs and "volume_min" in broker_specs else float(profile.get("min_lot", 0.01))
    max_lot = float(broker_specs["volume_max"]) if broker_specs and "volume_max" in broker_specs else float(profile.get("max_lot", 50.0))

    raw_lots = risk_budget_acct / loss_per_one_lot

    # Strict check: if even minimum permitted broker lot exceeds hard max_risk_per_trade_pct, REJECT trade
    min_lot_risk_acct = min_lot * loss_per_one_lot
    min_lot_risk_pct = (min_lot_risk_acct / equity) * 100.0
    if raw_lots < min_lot:
        if min_lot_risk_acct > max_allowed_risk_acct:
            return {
                "lots": 0.0,
                "risk_usd": round(min_lot_risk_acct, 2),
                "effective_risk_pct": round(min_lot_risk_pct, 4),
                "valid": False,
                "reason": f"MIN_LOT_EXCEEDS_MAX_RISK ({min_lot_risk_pct:.2f}% > {max_risk_pct:.2f}%)",
            }
        final_lots = round(min_lot, 2)
    else:
        stepped = math.floor(raw_lots / lot_step) * lot_step
        final_lots = round(max(min_lot, min(max_lot, stepped)), 2)

    actual_risk_acct = round(final_lots * loss_per_one_lot, 2)
    actual_risk_pct = round((actual_risk_acct / equity) * 100.0, 4)

    if actual_risk_pct > max_risk_pct:
        return {
            "lots": 0.0,
            "risk_usd": actual_risk_acct,
            "effective_risk_pct": actual_risk_pct,
            "valid": False,
            "reason": f"RISK_EXCEEDS_HARD_CAP ({actual_risk_pct:.2f}% > {max_risk_pct:.2f}%)",
        }

    return {
        "lots": final_lots,
        "risk_usd": actual_risk_acct,
        "effective_risk_pct": actual_risk_pct,
        "sl_pips": round(sl_distance / pip_size, 2),
        "sl_points": round(sl_distance / point, 1),
        "valid": True,
        "reason": "OK",
    }


def get_effective_risk_profile() -> Dict[str, Any]:
    """
    Returns active risk limits based on environment:
    - DEMO: 0.25% risk/trade (0.50% hard cap), 2.00% daily loss, max 3 simultaneous positions.
    - LIVE INITIAL VALIDATION (Phase 5): strictly locks 0.10% risk/trade, 1.00% daily loss, max 2 positions.
    Never automatically increases risk.
    """
    policy = get_risk_policy()
    state = db.get_system_state_map()
    env = state.get("deployment_environment", "DEMO")
    in_initial_live = env == "LIVE_AUTHORIZED" and state.get("live_initial_validation", "true").lower() == "true"

    if in_initial_live:
        return {
            "mode": "LIVE_INITIAL_VALIDATION",
            "risk_per_trade_pct": min(0.10, float(policy.get("live_initial_risk_per_trade_pct", 0.10))),
            "max_risk_per_trade_pct": min(0.15, float(policy.get("max_risk_per_trade_pct", 0.50))),
            "max_daily_loss_pct": min(1.00, float(policy.get("live_initial_max_daily_loss_pct", 1.00))),
            "max_account_drawdown_pct": float(policy["max_account_drawdown_pct"]),
            "max_simultaneous_positions": min(2, int(policy.get("live_initial_max_positions", 2))),
            "auto_increase_risk": False,
        }

    return {
        "mode": env,
        "risk_per_trade_pct": min(float(policy["risk_per_trade_pct"]), float(policy["max_risk_per_trade_pct"])),
        "max_risk_per_trade_pct": float(policy["max_risk_per_trade_pct"]),
        "max_daily_loss_pct": float(policy["max_daily_loss_pct"]),
        "max_account_drawdown_pct": float(policy["max_account_drawdown_pct"]),
        "max_simultaneous_positions": int(policy["max_simultaneous_positions"]),
        "auto_increase_risk": False,
    }


def check_account_risk_gates(symbol: str, profile: Dict[str, Any], proposed_rr: float) -> Tuple[bool, List[str]]:
    """
    Independent risk assessment gate. Cannot be overridden by AI score or dashboard.
    """
    policy = get_risk_policy()
    eff = get_effective_risk_profile()
    reasons: List[str] = []

    state = db.get_system_state_map()
    if state.get("emergency_protection_mode", "false").lower() == "true":
        reasons.append("EMERGENCY_PROTECTION_MODE_ACTIVE_REQUIRES_MANUAL_AUTH")
    if state.get("emergency_halt", "false").lower() == "true":
        reasons.append("EMERGENCY_HALT_ACTIVE")
    if state.get("daily_loss_suspended", "false").lower() == "true":
        reasons.append("DAILY_LOSS_LIMIT_SUSPENSION_ACTIVE")
    if state.get("live_drift_suspended", "false").lower() == "true":
        reasons.append("LIVE_PERFORMANCE_DRIFT_SUSPENDED")

    acct = db.get_account_state()
    if not acct:
        reasons.append("ACCOUNT_STATE_MISSING")
        return False, reasons

    # Daily loss includes floating losses & trading costs (equity vs day_start_equity)
    equity = float(acct["equity"])
    day_start = float(acct["day_start_equity"])
    daily_loss_pct = max(0.0, ((day_start - equity) / max(day_start, 1.0)) * 100.0)
    dd_pct = float(acct["drawdown_pct"])

    if daily_loss_pct >= eff["max_daily_loss_pct"]:
        reasons.append(f"DAILY_LOSS_LIMIT_REACHED ({daily_loss_pct:.2f}% >= {eff['max_daily_loss_pct']}%)")

    if dd_pct >= eff["max_account_drawdown_pct"]:
        reasons.append(f"MAX_DRAWDOWN_LIMIT_REACHED ({dd_pct:.2f}% >= {eff['max_account_drawdown_pct']}%)")

    if proposed_rr < float(policy["min_risk_reward_ratio"]):
        reasons.append(f"RR_BELOW_MINIMUM ({proposed_rr:.2f} < {policy['min_risk_reward_ratio']})")

    open_positions = db.get_open_positions()
    if len(open_positions) >= eff["max_simultaneous_positions"]:
        reasons.append(f"MAX_SIMULTANEOUS_POSITIONS ({len(open_positions)}/{eff['max_simultaneous_positions']})")

    sym_positions = [p for p in open_positions if p["symbol"] == symbol]
    if len(sym_positions) >= int(policy.get("max_positions_per_symbol", 1)):
        reasons.append(f"DUPLICATE_SYMBOL_POSITION_BLOCKED ({symbol})")

    corr_group = profile.get("correlation_group", "")
    instruments = get_instruments_config()["instruments"]
    corr_count = sum(
        1 for p in open_positions if instruments.get(p["symbol"], {}).get("correlation_group") == corr_group
    )
    if corr_count >= int(policy.get("max_correlated_positions_per_group", 2)):
        reasons.append(f"CORRELATED_EXPOSURE_LIMIT ({corr_group}: {corr_count})")

    return len(reasons) == 0, reasons


def check_and_enforce_account_circuit_breakers() -> Dict[str, Any]:
    """
    Enforces separate responses:
    - At Daily Loss Limit (2% Demo / 1% Initial Live, including floating PnL & costs): suspend new entries only.
    - At Max Equity Drawdown (6%): activate Emergency Protection Mode, halt bot, require manual authorization to resume.
    """
    eff = get_effective_risk_profile()
    acct = db.get_account_state()
    if not acct:
        return {"halted": False, "daily_suspended": False}

    equity = float(acct["equity"])
    day_start = float(acct["day_start_equity"])
    daily_loss_pct = max(0.0, ((day_start - equity) / max(day_start, 1.0)) * 100.0)
    dd_pct = float(acct["drawdown_pct"])

    state = db.get_system_state_map()
    already_emergency = state.get("emergency_protection_mode", "false").lower() == "true"
    already_daily_susp = state.get("daily_loss_suspended", "false").lower() == "true"

    if dd_pct >= eff["max_account_drawdown_pct"]:
        if not already_emergency:
            db.set_system_state("emergency_protection_mode", "true")
            db.set_system_state("emergency_halt", "true")
            db.set_system_state("bot_status", "STOPPED")
            msg = f"6% Max Drawdown breached ({dd_pct:.2f}%). Emergency Protection Mode activated; manual authorization required to resume."
            db.add_notification("CRITICAL", "Emergency Protection Mode Activated", msg)
            db.log_decision("CRITICAL", "RISK_GUARD", "ACCOUNT", msg, {"daily_loss_pct": daily_loss_pct, "drawdown_pct": dd_pct})
            send_telegram_alert("Emergency Protection Mode", msg, "CRITICAL")
        return {"halted": True, "daily_suspended": True, "daily_loss_pct": daily_loss_pct, "drawdown_pct": dd_pct}

    if daily_loss_pct >= eff["max_daily_loss_pct"]:
        if not already_daily_susp:
            db.set_system_state("daily_loss_suspended", "true")
            msg = f"{eff['max_daily_loss_pct']:.1f}% Daily Loss limit reached ({daily_loss_pct:.2f}% incl. floating PnL & costs). New entries suspended; open trades remain protected."
            db.add_notification("WARN", "Daily Loss Limit — New Entries Suspended", msg)
            db.log_decision("WARN", "RISK_GUARD", "ACCOUNT", msg, {"daily_loss_pct": daily_loss_pct, "drawdown_pct": dd_pct})
            send_telegram_alert("Daily Loss Limit Reached", msg, "WARN")
        return {"halted": False, "daily_suspended": True, "daily_loss_pct": daily_loss_pct, "drawdown_pct": dd_pct}

    return {"halted": False, "daily_suspended": False, "daily_loss_pct": daily_loss_pct, "drawdown_pct": dd_pct}
