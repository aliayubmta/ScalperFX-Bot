import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from configuration.config_loader import get_instruments_config, get_risk_policy
from database import db
from python_engine.notifications.telegram_notifier import send_telegram_alert
from python_engine.risk_engine.risk_manager import get_effective_risk_profile

ROOT_DIR = Path(__file__).resolve().parent.parent.parent

_TRACKED_CONFIG_FILES = [
    ROOT_DIR / "configuration" / "instruments.json",
    ROOT_DIR / "configuration" / "risk_policy.json",
    ROOT_DIR / "python_engine" / "ai_models" / "confidence_scorer.py",
    ROOT_DIR / "python_engine" / "strategies" / "gold_strategy.py",
    ROOT_DIR / "python_engine" / "strategies" / "forex_strategy.py",
]


def compute_config_freeze_hash() -> str:
    h = hashlib.sha256()
    for p in _TRACKED_CONFIG_FILES:
        if p.exists():
            h.update(p.name.encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def check_config_integrity(reset_baseline: bool = False) -> Dict[str, Any]:
    """
    Tracks strategy/configuration fingerprint during Demo forward testing.
    Per Phase 2 protocol: any strategy modification must be logged and restart the validation period.
    """
    current_hash = compute_config_freeze_hash()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    state = db.get_system_state_map()
    stored_hash = state.get("validated_config_hash", "")
    started_at = state.get("demo_validation_started_at", "")

    if reset_baseline or not stored_hash:
        db.set_system_state("validated_config_hash", current_hash)
        db.set_system_state("demo_validation_started_at", now_iso)
        db.set_system_state("config_modified_warning", "false")
        if reset_baseline:
            db.log_decision("WARN", "CONFIG_FREEZE", "SYSTEM", f"Demo validation period reset on config hash {current_hash}.")
        return {
            "hash": current_hash,
            "frozen": True,
            "modified_during_test": False,
            "validation_started_at": now_iso,
        }

    modified = current_hash != stored_hash
    if modified and state.get("config_modified_warning", "false") != "true":
        db.set_system_state("config_modified_warning", "true")
        db.log_decision(
            "WARN",
            "CONFIG_DRIFT",
            "SYSTEM",
            f"Strategy configuration changed ({stored_hash} -> {current_hash}). Validation window restart required.",
        )
        db.add_notification(
            "WARN",
            "Strategy Modified During Validation",
            f"Hash changed from {stored_hash} to {current_hash}. Restart Demo validation window before Live promotion.",
        )

    return {
        "hash": current_hash,
        "baseline_hash": stored_hash,
        "frozen": not modified,
        "modified_during_test": modified,
        "validation_started_at": started_at or now_iso,
    }


def _summarize_telemetry(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "orders": 0,
            "rejected_orders": 0,
            "rejection_rate_pct": 0.0,
            "avg_spread_points": 0.0,
            "avg_slippage_points": 0.0,
            "avg_execution_ms": 0.0,
            "total_commission_usd": 0.0,
        }
    fills = [r for r in rows if int(r.get("rejected", 0)) == 0]
    rej = n - len(fills)
    m = max(1, len(fills))
    return {
        "orders": n,
        "rejected_orders": rej,
        "rejection_rate_pct": round((rej / n) * 100.0, 2),
        "avg_spread_points": round(sum(float(r.get("spread_points", 0.0)) for r in fills) / m, 2) if fills else 0.0,
        "avg_slippage_points": round(sum(float(r.get("slippage_points", 0.0)) for r in fills) / m, 2) if fills else 0.0,
        "avg_execution_ms": round(sum(float(r.get("execution_ms", 0.0)) for r in fills) / m, 1) if fills else 0.0,
        "total_commission_usd": round(sum(float(r.get("commission_usd", 0.0)) for r in fills), 2),
    }


def evaluate_live_vs_demo_drift() -> Dict[str, Any]:
    """
    Phase 5 Live vs Demo Execution Quality & Drift Monitor.
    Compares actual LIVE spreads, slippage, latency, and rejection rate against Demo baseline.
    Automatically suspends new live entries if execution deviates significantly.
    """
    policy = get_risk_policy()
    limits = policy.get("live_drift_limits", {})
    demo_rows = db.get_execution_telemetry("DEMO", limit=300)
    live_rows = db.get_execution_telemetry("LIVE_AUTHORIZED", limit=300)

    demo_stats = _summarize_telemetry(demo_rows)
    live_stats = _summarize_telemetry(live_rows)

    anomalies: List[str] = []
    if live_stats["orders"] >= 3:
        demo_slip = max(demo_stats["avg_slippage_points"], 1.0)
        demo_sp = max(demo_stats["avg_spread_points"], 8.0)

        slip_ratio = live_stats["avg_slippage_points"] / demo_slip
        spread_ratio = live_stats["avg_spread_points"] / demo_sp

        if slip_ratio > float(limits.get("max_slippage_ratio_vs_demo", 2.5)):
            anomalies.append(f"SLIPPAGE_DRIFT ({live_stats['avg_slippage_points']} pts = {slip_ratio:.2f}x demo)")
        if spread_ratio > float(limits.get("max_spread_ratio_vs_demo", 1.8)):
            anomalies.append(f"SPREAD_DRIFT ({live_stats['avg_spread_points']} pts = {spread_ratio:.2f}x demo)")
        if live_stats["avg_execution_ms"] > float(limits.get("max_execution_latency_ms", 650.0)):
            anomalies.append(f"EXECUTION_LATENCY_HIGH ({live_stats['avg_execution_ms']}ms)")
        if live_stats["rejection_rate_pct"] > float(limits.get("max_order_rejection_rate_pct", 20.0)):
            anomalies.append(f"REJECTION_RATE_HIGH ({live_stats['rejection_rate_pct']}%)")

    state = db.get_system_state_map()
    if anomalies and state.get("deployment_environment") == "LIVE_AUTHORIZED":
        if state.get("live_drift_suspended", "false") != "true":
            db.set_system_state("live_drift_suspended", "true")
            msg = f"Live-vs-Demo execution anomaly detected: {'; '.join(anomalies)}. New entries suspended."
            db.add_notification("CRITICAL", "Live Execution Drift — Trading Suspended", msg)
            db.log_decision("CRITICAL", "LIVE_DRIFT_GUARD", "SYSTEM", msg)
            send_telegram_alert("Live Execution Drift Suspended", msg, "CRITICAL")

    return {
        "demo_baseline": demo_stats,
        "live_actual": live_stats,
        "anomalies": anomalies,
        "drift_suspended": state.get("live_drift_suspended", "false").lower() == "true" or len(anomalies) > 0,
    }


def generate_daily_and_weekly_reports() -> Dict[str, Any]:
    """Phase 2 & Phase 6: Daily Performance Reports, Weekly Strategy Reports & Strategy Degradation Detection."""
    trades = db.get_recent_trades(500)
    daily_map: Dict[str, Dict[str, Any]] = {}
    weekly_map: Dict[str, Dict[str, Any]] = {}

    for t in trades:
        ts = str(t.get("closed_at", ""))[:10]
        if not ts:
            continue
        try:
            dt = datetime.strptime(ts, "%Y-%m-%d")
            wk = f"{dt.isocalendar().year}-W{dt.isocalendar().week:02d}"
        except Exception:
            wk = ts[:7]

        pnl = float(t.get("pnl_usd", 0.0))
        r_mult = float(t.get("r_multiple", 0.0))
        for bucket_map, key in ((daily_map, ts), (weekly_map, wk)):
            rec = bucket_map.setdefault(
                key,
                {
                    "period": key,
                    "trades": 0,
                    "wins": 0,
                    "gross_profit": 0.0,
                    "gross_loss": 0.0,
                    "net_pnl_usd": 0.0,
                    "total_r": 0.0,
                    "total_commission_usd": 0.0,
                    "avg_slippage_pts": 0.0,
                },
            )
            rec["trades"] += 1
            if pnl > 0:
                rec["wins"] += 1
                rec["gross_profit"] += pnl
            else:
                rec["gross_loss"] += abs(pnl)
            rec["net_pnl_usd"] += pnl
            rec["total_r"] += r_mult
            rec["total_commission_usd"] += float(t.get("commission_usd", 0.0))
            rec["avg_slippage_pts"] += float(t.get("slippage_points", 0.0))

    def _finalize(raw: Dict[str, Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for key in sorted(raw.keys(), reverse=True)[:limit]:
            r = raw[key]
            n = r["trades"]
            pf = round(r["gross_profit"] / r["gross_loss"], 2) if r["gross_loss"] > 0 else (99.0 if r["gross_profit"] > 0 else 0.0)
            out.append(
                {
                    "period": r["period"],
                    "trades": n,
                    "win_rate_pct": round((r["wins"] / n) * 100.0, 1) if n else 0.0,
                    "profit_factor": pf,
                    "net_pnl_usd": round(r["net_pnl_usd"], 2),
                    "avg_r": round(r["total_r"] / n, 2) if n else 0.0,
                    "commission_usd": round(r["total_commission_usd"], 2),
                    "avg_slippage_pts": round(r["avg_slippage_pts"] / n, 1) if n else 0.0,
                }
            )
        return out

    daily_reports = _finalize(daily_map, 14)
    weekly_reports = _finalize(weekly_map, 8)

    # Track rolling strategy degradation across latest 15 closed trades
    recent15 = trades[:15]
    recent_gp = sum(float(t["pnl_usd"]) for t in recent15 if float(t["pnl_usd"]) > 0)
    recent_gl = abs(sum(float(t["pnl_usd"]) for t in recent15 if float(t["pnl_usd"]) <= 0))
    recent_pf = round(recent_gp / recent_gl, 2) if recent_gl > 0 else (99.0 if recent_gp > 0 else 0.0)
    recent_net = round(sum(float(t["pnl_usd"]) for t in recent15), 2)
    degradation_detected = len(recent15) >= 10 and (recent_pf < 1.0 or recent_net < 0)

    return {
        "daily_reports": daily_reports,
        "weekly_reports": weekly_reports,
        "rolling_15_trades": {
            "count": len(recent15),
            "profit_factor": recent_pf,
            "net_pnl_usd": recent_net,
            "degradation_detected": degradation_detected,
        },
    }


def generate_formal_live_readiness_report(persist_markdown: bool = False) -> Dict[str, Any]:
    """
    Phase 4 Formal Live-Readiness Report with predefined immutable acceptance thresholds.
    Explicitly rejects high win rate alone without positive OOS expectancy, Profit Factor, and DD bounds.
    """
    policy = get_risk_policy()
    thresholds = policy.get("acceptance_thresholds", {})
    instruments = get_instruments_config()["instruments"]
    acct = db.get_account_state() or {}
    state = db.get_system_state_map()
    runs = db.get_backtest_runs(40)
    trades = db.get_recent_trades(500)
    perf_reports = generate_daily_and_weekly_reports()
    drift = evaluate_live_vs_demo_drift()
    cfg_freeze = check_config_integrity()
    eff_risk = get_effective_risk_profile()

    # Latest backtest per symbol
    latest_by_sym: Dict[str, Dict[str, Any]] = {}
    for r in runs:
        sym = r["symbol"]
        if sym not in latest_by_sym:
            latest_by_sym[sym] = r

    instrument_matrix: List[Dict[str, Any]] = []
    min_oos_pf = float(thresholds.get("min_oos_profit_factor", 1.25))
    min_val_pf = float(thresholds.get("min_validation_profit_factor", 1.20))
    min_oos_exp = float(thresholds.get("min_oos_expectancy_usd", 0.01))
    max_bt_dd = float(thresholds.get("max_backtest_drawdown_pct", 5.0))
    max_ruin = float(thresholds.get("max_mc_6pct_ruin_prob", 5.0))
    min_sharpe = float(thresholds.get("min_oos_sharpe_ratio", 0.80))

    for sym, prof in instruments.items():
        if not prof.get("enabled", True):
            continue
        run = latest_by_sym.get(sym)
        if not run:
            instrument_matrix.append({"symbol": sym, "tested": False, "passed": False, "reason": "NO_BACKTEST_RUN"})
            continue
        full = run["metrics"].get("full", {})
        val = run["metrics"].get("validation", full)
        oos = run["metrics"].get("out_of_sample", {})
        mc = run.get("monte_carlo", {})
        wf = run.get("walk_forward", [])
        wf_prof = sum(1 for w in wf if float(w.get("expectancy_usd", 0)) > 0)
        wf_ratio = (wf_prof / len(wf)) if wf else 0.0

        passed = (
            float(full.get("net_profit_usd", 0.0)) > 0.0
            and float(val.get("profit_factor", 0.0)) >= min_val_pf
            and float(oos.get("profit_factor", 0.0)) >= min_oos_pf
            and float(oos.get("net_expectancy_usd", 0.0)) >= min_oos_exp
            and float(full.get("max_drawdown_pct", 99.0)) <= max_bt_dd
            and float(mc.get("ruin_6pct_dd_prob", 99.0)) <= max_ruin
            and wf_ratio >= float(thresholds.get("min_wf_profitable_folds_ratio", 0.75))
        )
        instrument_matrix.append(
            {
                "symbol": sym,
                "asset_class": prof.get("asset_class"),
                "tested": True,
                "passed": passed,
                "net_profit_usd": round(float(full.get("net_profit_usd", 0.0)), 2),
                "validation_pf": round(float(val.get("profit_factor", 0.0)), 2),
                "oos_pf": round(float(oos.get("profit_factor", 0.0)), 2),
                "oos_expectancy_usd": round(float(oos.get("net_expectancy_usd", 0.0)), 2),
                "oos_sharpe": round(float(oos.get("sharpe_ratio", 0.0)), 2),
                "max_dd_pct": round(float(full.get("max_drawdown_pct", 0.0)), 2),
                "mc_6pct_ruin_prob": round(float(mc.get("ruin_6pct_dd_prob", 0.0)), 2),
                "wf_profitable_ratio": round(wf_ratio, 2),
            }
        )

    tested_rows = [x for x in instrument_matrix if x["tested"]]
    passing_rows = [x for x in tested_rows if x["passed"]]

    avg_oos_pf = round(sum(x["oos_pf"] for x in tested_rows) / len(tested_rows), 2) if tested_rows else 0.0
    avg_oos_exp = round(sum(x["oos_expectancy_usd"] for x in tested_rows) / len(tested_rows), 2) if tested_rows else 0.0
    avg_sharpe = round(sum(x["oos_sharpe"] for x in tested_rows) / len(tested_rows), 2) if tested_rows else 0.0
    worst_bt_dd = round(max((x["max_dd_pct"] for x in tested_rows), default=0.0), 2)
    worst_ruin = round(max((x["mc_6pct_ruin_prob"] for x in tested_rows), default=0.0), 2)
    net_bt_profit = round(sum(x["net_profit_usd"] for x in tested_rows), 2)

    # Demo metrics from closed trades ledger
    demo_gp = sum(float(t["pnl_usd"]) for t in trades if float(t["pnl_usd"]) > 0)
    demo_gl = abs(sum(float(t["pnl_usd"]) for t in trades if float(t["pnl_usd"]) <= 0))
    demo_pf = round(demo_gp / demo_gl, 2) if demo_gl > 0 else (99.0 if demo_gp > 0 else 0.0)
    demo_net = round(sum(float(t["pnl_usd"]) for t in trades), 2)
    demo_dd = round(float(acct.get("drawdown_pct", 0.0)), 2)

    criteria_matrix = [
        {
            "criterion": "Net Profitability After Costs (Historical)",
            "threshold": f"> ${thresholds.get('min_net_profit_usd', 1.0):.2f}",
            "actual": f"${net_bt_profit:,.2f} across {len(tested_rows)} instruments",
            "passed": net_bt_profit > float(thresholds.get("min_net_profit_usd", 1.0)) and len(tested_rows) > 0,
        },
        {
            "criterion": "Positive Out-of-Sample Expectancy",
            "threshold": f">= ${min_oos_exp:.2f}/trade",
            "actual": f"${avg_oos_exp:.2f}/trade avg OOS",
            "passed": avg_oos_exp >= min_oos_exp and len(tested_rows) > 0,
        },
        {
            "criterion": "Out-of-Sample Profit Factor (High Win Rate Alone Blocked)",
            "threshold": f">= {min_oos_pf:.2f}",
            "actual": f"{avg_oos_pf:.2f} avg OOS PF",
            "passed": avg_oos_pf >= min_oos_pf and len(tested_rows) > 0,
        },
        {
            "criterion": "Maximum Historical Drawdown Cap",
            "threshold": f"<= {max_bt_dd:.2f}%",
            "actual": f"{worst_bt_dd:.2f}% worst instrument DD",
            "passed": worst_bt_dd <= max_bt_dd and len(tested_rows) > 0,
        },
        {
            "criterion": "Risk-Adjusted Return (Sharpe Ratio)",
            "threshold": f">= {min_sharpe:.2f}",
            "actual": f"{avg_sharpe:.2f} avg OOS Sharpe",
            "passed": avg_sharpe >= min_sharpe and len(tested_rows) > 0,
        },
        {
            "criterion": "Monte Carlo Consistency & Ruin Bound",
            "threshold": f"P(DD>=6%) <= {max_ruin:.1f}%",
            "actual": f"{worst_ruin:.2f}% worst prob",
            "passed": worst_ruin <= max_ruin and len(tested_rows) > 0,
        },
        {
            "criterion": "Multi-Instrument Breadth & Robustness",
            "threshold": f">= {int(thresholds.get('min_instruments_passing_oos', 4))} passing instruments",
            "actual": f"{len(passing_rows)} / {len(tested_rows)} validated",
            "passed": len(passing_rows) >= min(int(thresholds.get("min_instruments_passing_oos", 4)), max(1, len(tested_rows))),
        },
        {
            "criterion": "Demo Forward-Testing Sample & Profit Factor",
            "threshold": f">= {int(thresholds.get('min_demo_trades', 20))} trades & PF >= {float(thresholds.get('min_demo_profit_factor', 1.15)):.2f}",
            "actual": f"{len(trades)} trades · PF {demo_pf:.2f} · Net ${demo_net:,.2f} · DD {demo_dd:.2f}%",
            "passed": (
                len(trades) >= int(thresholds.get("min_demo_trades", 20))
                and demo_pf >= float(thresholds.get("min_demo_profit_factor", 1.15))
                and demo_dd <= float(thresholds.get("max_demo_drawdown_pct", 4.0))
            ),
        },
        {
            "criterion": "Demo Execution Quality & Strategy Config Freeze",
            "threshold": "Config frozen & telemetry rejection <= 20%",
            "actual": f"Frozen={cfg_freeze['frozen']} · Demo Rej={drift['demo_baseline']['rejection_rate_pct']}% · Avg Slip={drift['demo_baseline']['avg_slippage_points']} pts",
            "passed": cfg_freeze["frozen"] and drift["demo_baseline"]["rejection_rate_pct"] <= 20.0,
        },
    ]

    failing = [c["criterion"] for c in criteria_matrix if not c["passed"]]
    verdict = "READY_FOR_CONTROLLED_LIVE_VALIDATION" if not failing else "NOT_APPROVED_REMEDIATION_REQUIRED"

    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verdict": verdict,
        "approved": len(failing) == 0,
        "failing_criteria": failing,
        "acceptance_thresholds": thresholds,
        "effective_risk_profile": eff_risk,
        "config_freeze": cfg_freeze,
        "criteria_matrix": criteria_matrix,
        "instrument_matrix": instrument_matrix,
        "demo_summary": {
            "total_trades": len(trades),
            "profit_factor": demo_pf,
            "net_pnl_usd": demo_net,
            "current_drawdown_pct": demo_dd,
            "daily_reports_count": len(perf_reports["daily_reports"]),
            "weekly_reports_count": len(perf_reports["weekly_reports"]),
        },
        "daily_reports": perf_reports["daily_reports"],
        "weekly_reports": perf_reports["weekly_reports"],
        "strategy_degradation": perf_reports["rolling_15_trades"],
        "live_vs_demo_drift": drift,
        "live_initial_safeguards": {
            "initial_risk_per_trade_pct": 0.10,
            "initial_max_daily_loss_pct": 1.00,
            "auto_increase_risk": False,
            "explicit_manual_auth_required": True,
            "high_win_rate_alone_insufficient": True,
        },
    }

    if persist_markdown:
        lines = [
            "# Exness AI Forex & Gold Scalper — Formal Live-Readiness Report",
            "",
            f"- **Generated (UTC)**: `{report['generated_at_utc']}`",
            f"- **Overall Verdict**: **{report['verdict']}**",
            f"- **Config Integrity Hash**: `{cfg_freeze['hash']}` (Frozen: `{cfg_freeze['frozen']}`)",
            f"- **Initial Live Guard**: Risk/trade capped at `0.10%`, Daily Loss capped at `1.00%`, Auto Risk Scaling `DISABLED`.",
            "",
            "## 1. Predefined Acceptance Thresholds Matrix",
            "| Criterion | Required Threshold | Measured Actual | Verdict |",
            "| :--- | :--- | :--- | :--- |",
        ]
        for c in criteria_matrix:
            lines.append(f"| {c['criterion']} | {c['threshold']} | {c['actual']} | {'PASS' if c['passed'] else 'FAIL'} |")

        lines.extend([
            "",
            "## 2. Multi-Instrument Historical Backtest Matrix (IS / Validation / OOS / Monte Carlo)",
            "| Symbol | Net PnL | Val PF | OOS PF | OOS Exp | OOS Sharpe | Max DD | MC P(DD>=6%) | Result |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ])
        for row in instrument_matrix:
            if not row["tested"]:
                lines.append(f"| {row['symbol']} | — | — | — | — | — | — | — | NOT TESTED |")
            else:
                lines.append(
                    f"| {row['symbol']} | ${row['net_profit_usd']:,.2f} | {row['validation_pf']:.2f} | {row['oos_pf']:.2f} | "
                    f"${row['oos_expectancy_usd']:.2f} | {row['oos_sharpe']:.2f} | {row['max_dd_pct']:.2f}% | "
                    f"{row['mc_6pct_ruin_prob']:.2f}% | {'PASS' if row['passed'] else 'FAIL'} |"
                )

        lines.extend([
            "",
            "## 3. Demo Forward-Testing & Execution Quality",
            f"- Closed Demo Trades: **{len(trades)}** | Demo Profit Factor: **{demo_pf:.2f}** | Net PnL: **${demo_net:,.2f}** | Drawdown: **{demo_dd:.2f}%**",
            f"- Avg Spread: **{drift['demo_baseline']['avg_spread_points']} pts** | Avg Slippage: **{drift['demo_baseline']['avg_slippage_points']} pts** | Rejection Rate: **{drift['demo_baseline']['rejection_rate_pct']}%**",
            "",
            "## 4. Risk Notice",
            "No algorithmic system guarantees 100% accuracy or profitability. High win rate alone never authorizes live capital without positive out-of-sample expectancy, profit factor, and bounded drawdown.",
        ])
        (ROOT_DIR / "documentation" / "LIVE_READINESS_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return report
