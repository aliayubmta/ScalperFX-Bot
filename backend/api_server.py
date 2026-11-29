import hmac
import json
import os
import signal
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database import db
from database.backup import create_database_backup, list_backups
from backtesting.backtester import run_all_instruments_validation, run_full_validation_suite
from configuration.config_loader import (
    add_or_update_instrument,
    get_instruments_config,
    get_risk_policy,
    get_system_settings,
)
from python_engine.ai_models.confidence_scorer import evaluate_symbol
from python_engine.broker.mt5_connector import (
    EXNESS_SERVERS,
    activate_mt5_account_profile,
    connect_mt5_account_profile,
    hash_bridge_token,
    is_native_windows_mt5_available,
    rotate_mt5_account_token,
)
from python_engine.notifications.telegram_notifier import is_telegram_configured, send_telegram_alert
from python_engine.reporting.qa_reports import (
    check_config_integrity,
    evaluate_live_vs_demo_drift,
    generate_formal_live_readiness_report,
)
from python_engine.risk_engine.risk_manager import get_effective_risk_profile
from python_engine.strategies.mtf_scalping import (
    close_position_in_db,
    execute_signal_in_sim,
    manage_open_positions,
    scan_all_symbols_and_persist,
)
from python_engine.market_analysis.indicators import compute_indicator_snapshot
from python_engine.market_analysis.market_data import market_store
from python_engine.news_analysis.news_intelligence import refresh_economic_news
from database.seed import ensure_seeded
from python_engine.market_analysis.smc_analysis import analyze_smc

_STOP_EVENT = threading.Event()


def _evaluate_live_readiness() -> Dict[str, Any]:
    state = db.get_system_state_map()
    acct = db.get_account_state()
    broker_info = market_store.get_broker_info()
    policy = get_risk_policy()
    runs = db.get_backtest_runs(2)
    trades = db.get_recent_trades(50)
    news_events = db.get_news_events()
    instruments = get_instruments_config()["instruments"]

    avail = set(broker_info.get("available_symbols", []))
    enabled_syms = [s for s, p in instruments.items() if p.get("enabled", True)]
    symbols_ok = all(s in avail for s in enabled_syms) if avail else False

    checks = [
        {
            "id": "broker_connectivity",
            "label": "Exness MT5 Connectivity",
            "passed": state.get("mt5_connected", "false") == "true",
            "detail": f"Server: {broker_info.get('server')} ({'Connected' if state.get('mt5_connected') == 'true' else 'Awaiting live EA heartbeat'})",
        },
        {
            "id": "account_specs",
            "label": "Account Specifications",
            "passed": bool(acct and acct.get("currency") and acct.get("leverage")),
            "detail": f"Type: {broker_info.get('account_type')} · {acct.get('currency', 'USD')} · 1:{acct.get('leverage', 100)}" if acct else "Missing account state",
        },
        {
            "id": "symbol_availability",
            "label": "Symbol Availability",
            "passed": symbols_ok,
            "detail": f"{len(enabled_syms)} enabled instruments verified against broker symbols",
        },
        {
            "id": "risk_engine",
            "label": "Independent Risk Engine",
            "passed": policy.get("max_risk_per_trade_pct", 0) <= 0.50 and policy.get("max_account_drawdown_pct", 0) <= 6.0 and not policy.get("martingale_enabled", True),
            "detail": f"Risk {policy.get('risk_per_trade_pct')}% (cap {policy.get('max_risk_per_trade_pct')}%), Daily {policy.get('max_daily_loss_pct')}%, Max DD {policy.get('max_account_drawdown_pct')}%",
        },
        {
            "id": "stop_loss_functionality",
            "label": "Protective Stop-Loss Invariant",
            "passed": bool(policy.get("require_stop_loss_always", True) and policy.get("never_widen_stop_loss", True)),
            "detail": "Mandatory SL on entry + strict non-widening trailing/BE guard active",
        },
        {
            "id": "order_execution",
            "label": "Order Execution & Validation",
            "passed": len(runs) > 0,
            "detail": f"{len(runs)} historical/OOS/Monte Carlo validation runs recorded",
        },
        {
            "id": "news_feed",
            "label": "Economic News Integration",
            "passed": len(news_events) > 0,
            "detail": f"{len(news_events)} events loaded ({state.get('news_feed_status', 'READY')})",
        },
        {
            "id": "emergency_shutdown",
            "label": "Emergency Protection Shutdown",
            "passed": state.get("emergency_protection_mode", "false") != "true",
            "detail": "6% emergency protection lock clear and Close-All endpoint armed",
        },
        {
            "id": "demo_forward_testing",
            "label": "Demo Forward Testing",
            "passed": len(trades) >= 10,
            "detail": f"{len(trades)} demo trades recorded in ledger",
        },
    ]
    return {
        "all_passed": all(c["passed"] for c in checks),
        "passed_count": sum(1 for c in checks if c["passed"]),
        "total_count": len(checks),
        "checks": checks,
    }


def _compute_performance_breakdown(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_pair: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        sym = t["symbol"]
        if sym not in by_pair:
            by_pair[sym] = {
                "symbol": sym,
                "asset_class": t["asset_class"],
                "trades": 0,
                "wins": 0,
                "gross_profit": 0.0,
                "gross_loss": 0.0,
                "net_pnl": 0.0,
                "total_r": 0.0,
            }
        rec = by_pair[sym]
        pnl = float(t["pnl_usd"])
        rec["trades"] += 1
        if pnl > 0:
            rec["wins"] += 1
            rec["gross_profit"] += pnl
        else:
            rec["gross_loss"] += abs(pnl)
        rec["net_pnl"] += pnl
        rec["total_r"] += float(t["r_multiple"])

    pair_list = []
    for sym, rec in by_pair.items():
        n = rec["trades"]
        pf = round(rec["gross_profit"] / rec["gross_loss"], 2) if rec["gross_loss"] > 0 else (99.0 if rec["gross_profit"] > 0 else 0.0)
        pair_list.append(
            {
                "symbol": sym,
                "asset_class": rec["asset_class"],
                "trades": n,
                "win_rate_pct": round((rec["wins"] / n) * 100.0, 1) if n else 0.0,
                "profit_factor": pf,
                "net_pnl_usd": round(rec["net_pnl"], 2),
                "avg_r": round(rec["total_r"] / n, 2) if n else 0.0,
            }
        )
    pair_list.sort(key=lambda x: x["net_pnl_usd"], reverse=True)

    total_n = len(trades)
    total_wins = sum(1 for t in trades if float(t["pnl_usd"]) > 0)
    gp = sum(float(t["pnl_usd"]) for t in trades if float(t["pnl_usd"]) > 0)
    gl = abs(sum(float(t["pnl_usd"]) for t in trades if float(t["pnl_usd"]) <= 0))
    net = round(sum(float(t["pnl_usd"]) for t in trades), 2)
    avg_r = round(sum(float(t["r_multiple"]) for t in trades) / total_n, 2) if total_n else 0.0

    gold_stats = next((p for p in pair_list if p["symbol"] == "XAUUSD"), None)
    fx_trades = [t for t in trades if t["symbol"] != "XAUUSD"]
    fx_gp = sum(float(t["pnl_usd"]) for t in fx_trades if float(t["pnl_usd"]) > 0)
    fx_gl = abs(sum(float(t["pnl_usd"]) for t in fx_trades if float(t["pnl_usd"]) <= 0))

    return {
        "overall": {
            "total_trades": total_n,
            "win_rate_pct": round((total_wins / total_n) * 100.0, 1) if total_n else 0.0,
            "profit_factor": round(gp / gl, 2) if gl > 0 else (99.0 if gp > 0 else 0.0),
            "net_pnl_usd": net,
            "avg_r_multiple": avg_r,
            "expectancy_usd": round(net / total_n, 2) if total_n else 0.0,
        },
        "xauusd": gold_stats or {
            "symbol": "XAUUSD",
            "trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "net_pnl_usd": 0.0,
            "avg_r": 0.0,
        },
        "forex_aggregate": {
            "trades": len(fx_trades),
            "win_rate_pct": round((sum(1 for t in fx_trades if float(t["pnl_usd"]) > 0) / len(fx_trades)) * 100.0, 1) if fx_trades else 0.0,
            "profit_factor": round(fx_gp / fx_gl, 2) if fx_gl > 0 else 0.0,
            "net_pnl_usd": round(sum(float(t["pnl_usd"]) for t in fx_trades), 2),
        },
        "per_pair": pair_list,
    }


def _autonomous_loop() -> None:
    last_news_refresh = 0.0
    last_backup_ts = 0.0
    tick_counter = 0
    while not _STOP_EVENT.is_set():
        try:
            now_ts = time.time()
            market_store.step_simulation_tick()
            manage_open_positions()

            state = db.get_system_state_map()
            bot_status = state.get("bot_status", "RUNNING")
            emergency = state.get("emergency_halt", "false").lower() == "true" or state.get("emergency_protection_mode", "false").lower() == "true"

            if now_ts - last_news_refresh >= 300.0:
                refresh_economic_news()
                last_news_refresh = now_ts

            if now_ts - last_backup_ts >= 21600.0:
                create_database_backup(14)
                last_backup_ts = now_ts

            # Run full MTF scan every 15 seconds while RUNNING
            if tick_counter % 3 == 0 and bot_status == "RUNNING" and not emergency:
                scan_all_symbols_and_persist(auto_execute=True)

            # Periodically verify config integrity & live-vs-demo execution drift (every 60s)
            if tick_counter % 12 == 0:
                check_config_integrity()
                evaluate_live_vs_demo_drift()

            hb = state.get("mt5_last_heartbeat")
            if hb:
                try:
                    hb_dt = datetime.strptime(hb[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    if (datetime.now(timezone.utc) - hb_dt).total_seconds() > 60:
                        db.set_system_state("mt5_connected", "false")
                except Exception:
                    pass

            tick_counter += 1
        except Exception as exc:
            db.log_decision("ERROR", "ENGINE_LOOP", "SYSTEM", f"Autonomous loop error: {exc}")
        _STOP_EVENT.wait(5.0)


def _list_deliverable_files() -> List[Dict[str, Any]]:
    targets = [
        "mt5/Experts/AI_Forex_Scalper.mq5",
        "mt5/Include/ExnessBroker.mqh",
        "mt5/Include/RiskManager.mqh",
        "mt5/Include/TradeExecutor.mqh",
        "mt5/Include/PositionManager.mqh",
        "mt5/Include/ConfigProfiles.mqh",
        "mt5/Include/TechnicalIndicators.mqh",
        "mt5/Tests/TestSuite_AI_Forex_Scalper.mq5",
        "mt5/Scripts/compile_mt5.ps1",
        "python_engine/main.py",
        "python_engine/reporting/qa_reports.py",
        "python_engine/strategies/gold_strategy.py",
        "python_engine/strategies/forex_strategy.py",
        "vps/windows/Start_Exness_VPS.ps1",
        "vps/windows/Install_VPS_Service.ps1",
        "vps/linux/aegisquant.service",
        "vps/healthcheck.py",
        "configuration/instruments.json",
        "configuration/risk_policy.json",
        "configuration/system_settings.json",
        "documentation/ARCHITECTURE.md",
        "documentation/INSTALLATION.md",
        "documentation/TESTING_REPORT.md",
        "documentation/LIVE_READINESS_REPORT.md",
        "documentation/DEPLOYMENT.md",
    ]
    files = []
    for rel in targets:
        p = ROOT_DIR / rel
        if p.exists():
            files.append(
                {
                    "path": rel,
                    "name": p.name,
                    "size_bytes": p.stat().st_size,
                    "content": p.read_text(encoding="utf-8", errors="replace"),
                }
            )
    return files


class APIHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-MT5-Bridge-Token")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def _resolve_bridge_base_url(self) -> str:
        app_url = (os.environ.get("APP_URL") or "").strip().rstrip("/")
        if app_url and app_url != "MY_APP_URL" and app_url.startswith(("http://", "https://")):
            return app_url
        fwd_host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").strip()
        fwd_proto = (self.headers.get("X-Forwarded-Proto") or "http").strip()
        if fwd_host and not fwd_host.startswith("127.0.0.1:8001"):
            proto = "https" if "https" in fwd_proto else "http"
            return f"{proto}://{fwd_host}"
        return "http://127.0.0.1:3000"

    def _verify_mt5_bridge_auth(self) -> bool:
        self._matched_mt5_account = None
        provided = (self.headers.get("X-MT5-Bridge-Token") or "").strip()
        if provided:
            matched = db.find_mt5_account_by_bridge_token_hash(hash_bridge_token(provided))
            if matched:
                self._matched_mt5_account = matched
                return True
        expected = os.environ.get("MT5_BRIDGE_TOKEN", "").strip()
        if expected:
            if not provided or not hmac.compare_digest(provided, expected):
                self._send_json(401, {"error": "Unauthorized MT5 bridge request"})
                return False
            return True
        if provided:
            self._send_json(401, {"error": "Unknown MT5 bridge token"})
            return False
        return True

    @staticmethod
    def _sanitize_no_passwords(payload: Dict[str, Any]) -> Dict[str, Any]:
        forbidden = {"password", "mt5_password", "trading_password", "investor_password", "secret"}
        return {k: v for k, v in payload.items() if str(k).lower() not in forbidden}

    def do_OPTIONS(self) -> None:
        self._send_json(200, {"ok": True})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            state = db.get_system_state_map()
            self._send_json(
                200,
                {
                    "status": "OK",
                    "python_engine": "ONLINE",
                    "database": "SQLITE_CONNECTED",
                    "bot_status": state.get("bot_status", "RUNNING"),
                    "deployment_environment": state.get("deployment_environment", "DEMO"),
                    "news_safe_mode": state.get("news_safe_mode", "false") == "true",
                    "mt5_connected": state.get("mt5_connected", "false") == "true",
                    "utc_time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
            )
            return

        if path == "/api/dashboard":
            state = db.get_system_state_map()
            account = db.get_account_state()
            positions = db.get_open_positions()
            trades = db.get_recent_trades(200)
            latest_signals = db.get_latest_signals()
            news_events = db.get_news_events()
            logs = db.get_decision_logs(100)
            notifications = db.get_notifications(25)
            instruments = get_instruments_config()
            risk_policy = get_risk_policy()
            perf = _compute_performance_breakdown(trades)

            # Build historical equity curve from closed trades
            eq_points = []
            running = 100000.0
            for idx, tr in enumerate(reversed(trades[-40:])):
                running = round(running + float(tr["pnl_usd"]), 2)
                eq_points.append({"step": idx + 1, "time": tr["closed_at"], "equity": running, "symbol": tr["symbol"]})

            self._send_json(
                200,
                {
                    "system_state": {
                        "bot_status": state.get("bot_status", "RUNNING"),
                        "operation_mode": state.get("operation_mode", "AUTOMATIC"),
                        "deployment_environment": state.get("deployment_environment", "DEMO"),
                        "live_trading_authorized": state.get("live_trading_authorized", "false") == "true",
                        "live_initial_validation": state.get("live_initial_validation", "true") == "true",
                        "live_drift_suspended": state.get("live_drift_suspended", "false") == "true",
                        "emergency_halt": state.get("emergency_halt", "false") == "true",
                        "emergency_protection_mode": state.get("emergency_protection_mode", "false") == "true",
                        "daily_loss_suspended": state.get("daily_loss_suspended", "false") == "true",
                        "news_safe_mode": state.get("news_safe_mode", "false") == "true",
                        "news_feed_status": state.get("news_feed_status", "UNKNOWN"),
                        "mt5_connected": state.get("mt5_connected", "false") == "true",
                        "mt5_last_heartbeat": state.get("mt5_last_heartbeat", ""),
                        "last_scan_utc": state.get("last_scan_utc", ""),
                        "telegram_configured": is_telegram_configured(),
                    },
                    "effective_risk": get_effective_risk_profile(),
                    "config_freeze": check_config_integrity(),
                    "live_vs_demo_drift": evaluate_live_vs_demo_drift(),
                    "broker_info": market_store.get_broker_info(),
                    "backups": list_backups()[:5],
                    "live_readiness": _evaluate_live_readiness(),
                    "account": account,
                    "positions": positions,
                    "signals": latest_signals,
                    "trades": trades[:80],
                    "equity_history": eq_points,
                    "performance": perf,
                    "news_events": news_events,
                    "decision_logs": logs,
                    "notifications": notifications,
                    "instruments": instruments["instruments"],
                    "risk_policy": risk_policy,
                    "mt5_accounts": db.list_mt5_accounts(),
                    "active_mt5_account": db.get_active_mt5_account(),
                    "native_mt5_available": is_native_windows_mt5_available(),
                    "master_key_configured": bool(os.environ.get("AEGIS_MASTER_KEY", "").strip()),
                    "exness_servers": EXNESS_SERVERS,
                },
            )
            return

        if path == "/api/mt5/accounts":
            self._send_json(
                200,
                {
                    "accounts": db.list_mt5_accounts(),
                    "active_account": db.get_active_mt5_account(),
                    "native_mt5_available": is_native_windows_mt5_available(),
                    "master_key_configured": bool(os.environ.get("AEGIS_MASTER_KEY", "").strip()),
                    "exness_servers": EXNESS_SERVERS,
                },
            )
            return

        if path == "/api/market-detail":
            sym = qs.get("symbol", ["XAUUSD"])[0].upper()
            tf = qs.get("timeframe", ["M5"])[0].upper()
            cfg = get_instruments_config()
            profile = cfg["instruments"].get(sym)
            if not profile:
                self._send_json(404, {"error": f"Unknown symbol {sym}"})
                return
            bars = market_store.get_candles(sym, tf, count=120)
            closed_bars = bars[:-1] if len(bars) > 55 else bars
            snap = compute_indicator_snapshot(closed_bars)
            smc = analyze_smc(closed_bars, snap["atr14"])
            evaluation = evaluate_symbol(sym, profile)
            self._send_json(
                200,
                {
                    "symbol": sym,
                    "timeframe": tf,
                    "profile": profile,
                    "candles": bars[-90:],
                    "indicators": snap,
                    "smc": smc,
                    "evaluation": evaluation,
                },
            )
            return

        if path == "/api/backtests":
            runs = db.get_backtest_runs(12)
            self._send_json(200, {"runs": runs})
            return

        if path == "/api/deliverables":
            self._send_json(200, {"files": _list_deliverable_files()})
            return

        if path == "/api/live-readiness":
            self._send_json(200, _evaluate_live_readiness())
            return

        if path == "/api/qa/formal-report":
            report = generate_formal_live_readiness_report(persist_markdown=True)
            self._send_json(200, report)
            return

        if path == "/api/mt5/signal":
            if not self._verify_mt5_bridge_auth():
                return
            sym = qs.get("symbol", ["EURUSD"])[0].upper()
            cfg = get_instruments_config()
            profile = cfg["instruments"].get(sym)
            if not profile:
                self._send_json(404, {"error": f"Symbol {sym} not configured"})
                return
            state = db.get_system_state_map()
            if state.get("bot_status") != "RUNNING" or state.get("emergency_halt", "false") == "true":
                self._send_json(
                    200,
                    {
                        "symbol": sym,
                        "action": "HOLD",
                        "reason": "BOT_NOT_RUNNING_OR_HALTED",
                        "confidence_score": 0.0,
                    },
                )
                return
            ev = evaluate_symbol(sym, profile)
            action = ev["direction"] if ev["status"] == "VALID_ENTRY" and state.get("operation_mode") == "AUTOMATIC" else "HOLD"
            self._send_json(
                200,
                {
                    "symbol": sym,
                    "action": action,
                    "confidence_score": ev["confidence_score"],
                    "status": ev["status"],
                    "entry_price": ev["entry_price"],
                    "sl": ev["sl"],
                    "tp": ev["tp"],
                    "risk_reward": ev["risk_reward"],
                    "suggested_lots": ev["lot_size"],
                    "atr": ev["atr_value"],
                    "max_spread_points": profile["max_spread_points"],
                    "news_blocked": not ev["gates"]["news_risk_assessment"],
                    "gates": ev["gates"],
                    "rejection_reasons": ev["rejection_reasons"],
                },
            )
            return

        self._send_json(404, {"error": "Endpoint not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_body()
        except Exception:
            self._send_json(400, {"error": "Invalid JSON body"})
            return

        if path == "/api/bot/control":
            cmd = str(body.get("command", "")).upper()
            cfg = get_instruments_config()

            if cmd == "START":
                state_now = db.get_system_state_map()
                if state_now.get("emergency_protection_mode", "false").lower() == "true":
                    self._send_json(403, {"error": "Emergency Protection Mode (6% Drawdown) is active. Submit manual AUTHORIZE_RESUME before restarting."})
                    return
                db.set_system_state("emergency_halt", "false")
                db.set_system_state("bot_status", "RUNNING")
                db.log_decision("INFO", "BOT_CONTROL", "ALL", "Bot started via Operations Console.")
                scan_all_symbols_and_persist(auto_execute=False)
                self._send_json(200, {"ok": True, "bot_status": "RUNNING"})
                return

            if cmd == "AUTHORIZE_RESUME":
                phrase = str(body.get("confirmation_phrase", "")).strip()
                if phrase != "AUTHORIZE-RESUME":
                    self._send_json(403, {"error": "Confirmation phrase 'AUTHORIZE-RESUME' required to clear Emergency Protection Mode."})
                    return
                db.set_system_state("emergency_protection_mode", "false")
                db.set_system_state("emergency_halt", "false")
                db.set_system_state("daily_loss_suspended", "false")
                db.log_decision("WARN", "BOT_CONTROL", "SYSTEM", "Emergency Protection Mode manually cleared by operator.")
                send_telegram_alert("Emergency Protection Cleared", "Operator manually authorized resume after drawdown protection.", "WARN")
                self._send_json(200, {"ok": True})
                return

            if cmd == "PAUSE":
                db.set_system_state("bot_status", "PAUSED")
                db.log_decision("INFO", "BOT_CONTROL", "ALL", "Bot paused; existing positions remain protected.")
                self._send_json(200, {"ok": True, "bot_status": "PAUSED"})
                return

            if cmd == "STOP":
                db.set_system_state("bot_status", "STOPPED")
                db.log_decision("WARN", "BOT_CONTROL", "ALL", "Bot stopped; new signal execution halted.")
                self._send_json(200, {"ok": True, "bot_status": "STOPPED"})
                return

            if cmd == "CLOSE_ALL":
                positions = db.get_open_positions()
                closed_cnt = 0
                for pos in positions:
                    prof = cfg["instruments"].get(pos["symbol"])
                    if prof:
                        cur_p = market_store.get_current_price(pos["symbol"])
                        close_position_in_db(pos, cur_p, "EMERGENCY_CLOSE_ALL", prof)
                        closed_cnt += 1
                db.set_system_state("bot_status", "STOPPED")
                db.set_system_state("emergency_halt", "true")
                db.add_notification("CRITICAL", "Emergency Close-All Executed", f"Closed {closed_cnt} positions and disabled automated entries.")
                db.log_decision("CRITICAL", "EMERGENCY_CLOSE_ALL", "ALL", f"Closed {closed_cnt} open positions.")
                send_telegram_alert("Emergency Close-All", f"Closed {closed_cnt} open positions and halted trading.", "CRITICAL")
                self._send_json(200, {"ok": True, "closed": closed_cnt, "bot_status": "STOPPED"})
                return

            if cmd == "SET_MODE":
                mode = str(body.get("mode", "AUTOMATIC")).upper()
                if mode not in ("AUTOMATIC", "MANUAL"):
                    self._send_json(400, {"error": "Mode must be AUTOMATIC or MANUAL"})
                    return
                db.set_system_state("operation_mode", mode)
                db.log_decision("INFO", "MODE_CHANGE", "ALL", f"Operation mode changed to {mode}")
                self._send_json(200, {"ok": True, "operation_mode": mode})
                return

            if cmd == "AUTHORIZE_LIVE":
                phrase = str(body.get("confirmation_phrase", "")).strip()
                if phrase != "AUTHORIZE-LIVE-TRADING":
                    self._send_json(403, {"error": "Explicit authorization phrase 'AUTHORIZE-LIVE-TRADING' required. Live deployment remains locked."})
                    return
                readiness = _evaluate_live_readiness()
                if not readiness["all_passed"] and not bool(body.get("override_mt5_offline", False)):
                    failing = [c["label"] for c in readiness["checks"] if not c["passed"]]
                    self._send_json(400, {"error": f"Pre-flight readiness checks incomplete: {', '.join(failing)}", "readiness": readiness})
                    return
                db.set_system_state("live_trading_authorized", "true")
                db.set_system_state("deployment_environment", "LIVE_AUTHORIZED")
                db.set_system_state("live_initial_validation", "true")
                db.set_system_state("live_drift_suspended", "false")
                db.add_notification(
                    "WARN",
                    "Live Environment Authorized (Initial 0.10% Guard)",
                    "Operator explicitly authorized LIVE gate. Initial Live Validation locked at 0.10% risk/trade and 1.00% daily cap.",
                )
                db.log_decision("WARN", "LIVE_AUTHORIZATION", "SYSTEM", "Live trading unlocked in Initial Validation Mode (0.10% risk, 1.00% daily cap).")
                send_telegram_alert("Live Mode Authorized", "LIVE gate unlocked in Initial 0.10% Validation Mode.", "WARN")
                self._send_json(200, {"ok": True, "deployment_environment": "LIVE_AUTHORIZED", "effective_risk": get_effective_risk_profile()})
                return

            if cmd == "REVERT_DEMO":
                db.set_system_state("live_trading_authorized", "false")
                db.set_system_state("deployment_environment", "DEMO")
                db.set_system_state("live_drift_suspended", "false")
                db.log_decision("INFO", "ENV_CHANGE", "SYSTEM", "Reverted deployment environment to DEMO.")
                self._send_json(200, {"ok": True, "deployment_environment": "DEMO"})
                return

            if cmd == "CLEAR_DRIFT_LOCK":
                db.set_system_state("live_drift_suspended", "false")
                db.log_decision("WARN", "LIVE_DRIFT_GUARD", "SYSTEM", "Operator cleared Live-vs-Demo drift suspension lock.")
                self._send_json(200, {"ok": True, "live_drift_suspended": False})
                return

            if cmd == "SET_LIVE_INITIAL_MODE":
                enabled = bool(body.get("enabled", True))
                db.set_system_state("live_initial_validation", "true" if enabled else "false")
                db.log_decision(
                    "WARN",
                    "RISK_PROFILE_CHANGE",
                    "SYSTEM",
                    f"Operator manually set live_initial_validation={enabled}. Auto-increase remains disabled.",
                )
                self._send_json(200, {"ok": True, "effective_risk": get_effective_risk_profile()})
                return

            if cmd == "SCAN_NOW":
                results = scan_all_symbols_and_persist(auto_execute=False)
                self._send_json(200, {"ok": True, "scanned": len(results)})
                return

            self._send_json(400, {"error": f"Unknown command: {cmd}"})
            return

        if path == "/api/signals/execute":
            sym = str(body.get("symbol", "")).upper()
            cfg = get_instruments_config()
            profile = cfg["instruments"].get(sym)
            if not profile:
                self._send_json(404, {"error": f"Unknown symbol {sym}"})
                return
            ev = evaluate_symbol(sym, profile)
            if ev["status"] != "VALID_ENTRY":
                self._send_json(
                    400,
                    {
                        "error": "Signal rejected by safety/confidence gates and cannot be forced.",
                        "confidence_score": ev["confidence_score"],
                        "rejection_reasons": ev["rejection_reasons"],
                    },
                )
                return
            ticket = execute_signal_in_sim(ev, profile)
            if ticket is None:
                self._send_json(400, {"error": "Independent Risk Guard blocked trade execution."})
                return
            self._send_json(200, {"ok": True, "ticket": ticket, "symbol": sym})
            return

        if path == "/api/positions/close":
            ticket = int(body.get("ticket", 0))
            positions = db.get_open_positions()
            target = next((p for p in positions if p["ticket"] == ticket), None)
            if not target:
                self._send_json(404, {"error": "Position not found"})
                return
            cfg = get_instruments_config()
            prof = cfg["instruments"].get(target["symbol"])
            cur_p = market_store.get_current_price(target["symbol"])
            close_position_in_db(target, cur_p, "MANUAL_CLOSE", prof)
            self._send_json(200, {"ok": True, "ticket": ticket})
            return

        if path == "/api/instruments":
            sym = str(body.get("symbol", "")).strip().upper()
            if not sym:
                self._send_json(400, {"error": "Symbol required"})
                return
            cfg = get_instruments_config()
            if sym in cfg["instruments"] and "enabled" in body and len(body) == 2:
                cfg["instruments"][sym]["enabled"] = bool(body["enabled"])
                updated = add_or_update_instrument(sym, cfg["instruments"][sym])
                self._send_json(200, {"ok": True, "instruments": updated["instruments"]})
                return
            is_jpy = "JPY" in sym
            profile = {
                "asset_class": body.get("asset_class", "FOREX_CUSTOM"),
                "enabled": True,
                "digits": int(body.get("digits", 3 if is_jpy else 5)),
                "pip_size": float(body.get("pip_size", 0.01 if is_jpy else 0.0001)),
                "contract_size": float(body.get("contract_size", 100000)),
                "min_lot": float(body.get("min_lot", 0.01)),
                "max_lot": float(body.get("max_lot", 25.0)),
                "lot_step": float(body.get("lot_step", 0.01)),
                "max_spread_points": float(body.get("max_spread_points", 25)),
                "atr_timeframe": "M5",
                "atr_period": 14,
                "min_atr": float(body.get("min_atr", 0.025 if is_jpy else 0.00025)),
                "max_atr": float(body.get("max_atr", 0.30 if is_jpy else 0.0025)),
                "sl_atr_multiplier": float(body.get("sl_atr_multiplier", 1.5)),
                "min_sl_pips": float(body.get("min_sl_pips", 7.0)),
                "max_sl_pips": float(body.get("max_sl_pips", 25.0)),
                "tp_rr_ratio": float(body.get("tp_rr_ratio", 1.8)),
                "partial_close_rr": 1.0,
                "partial_close_pct": 0.5,
                "breakeven_rr": 0.85,
                "trailing_atr_multiplier": 1.15,
                "max_trade_duration_minutes": 180,
                "allowed_sessions_utc": ["07:00-17:00"],
                "correlation_group": body.get("correlation_group", "CUSTOM_FX"),
                "news_currencies": body.get("news_currencies", [sym[:3], sym[3:6]] if len(sym) >= 6 else ["USD"]),
                "volatility_regime": "CUSTOM_BROKER_SYMBOL",
            }
            updated = add_or_update_instrument(sym, profile)
            db.log_decision("INFO", "CONFIG_UPDATE", sym, f"Added custom broker instrument profile {sym}")
            self._send_json(200, {"ok": True, "instruments": updated["instruments"]})
            return

        if path == "/api/news/refresh":
            live_ok, status_msg, events = refresh_economic_news()
            self._send_json(200, {"ok": True, "live_connected": live_ok, "status": status_msg, "count": len(events)})
            return

        if path == "/api/backtests/run":
            sym = str(body.get("symbol", "XAUUSD")).upper()
            min_conf = float(body.get("min_confidence", 82.0))
            spread_mult = float(body.get("spread_multiplier", 1.25))
            slippage_pts = float(body.get("slippage_points", 3.0))
            mc_iters = min(2000, max(100, int(body.get("monte_carlo_iterations", 1000))))
            report = run_full_validation_suite(
                symbol=sym,
                min_confidence=min_conf,
                spread_multiplier=spread_mult,
                slippage_points=slippage_pts,
                monte_carlo_iterations=mc_iters,
                persist=True,
            )
            self._send_json(200, {"ok": True, "report": report})
            return

        if path == "/api/backtests/run-all":
            min_conf = float(body.get("min_confidence", 82.0))
            spread_mult = float(body.get("spread_multiplier", 1.25))
            slippage_pts = float(body.get("slippage_points", 2.5))
            mc_iters = min(2000, max(100, int(body.get("monte_carlo_iterations", 500))))
            summaries = run_all_instruments_validation(
                min_confidence=min_conf,
                spread_multiplier=spread_mult,
                slippage_points=slippage_pts,
                monte_carlo_iterations=mc_iters,
                persist=True,
            )
            formal = generate_formal_live_readiness_report(persist_markdown=True)
            self._send_json(200, {"ok": True, "summaries": summaries, "formal_report": formal})
            return

        if path == "/api/qa/reset-config-baseline":
            res = check_config_integrity(reset_baseline=True)
            self._send_json(200, {"ok": True, **res})
            return

        if path == "/api/mt5/accounts/connect":
            res, err = connect_mt5_account_profile(body, bridge_base_url=self._resolve_bridge_base_url())
            if err or not res:
                self._send_json(400, {"error": err or "Unable to register Exness MT5 account"})
                return
            self._send_json(200, {"ok": True, **res})
            return

        if path == "/api/mt5/accounts/activate":
            try:
                acc_id = int(body.get("account_id", 0))
            except (TypeError, ValueError):
                acc_id = 0
            if acc_id <= 0:
                self._send_json(400, {"error": "Valid account_id required"})
                return
            res, err = activate_mt5_account_profile(acc_id)
            if err or not res:
                self._send_json(404, {"error": err or "Account not found"})
                return
            self._send_json(200, {"ok": True, **res})
            return

        if path == "/api/mt5/accounts/rotate-token":
            try:
                acc_id = int(body.get("account_id", 0))
            except (TypeError, ValueError):
                acc_id = 0
            if acc_id <= 0:
                self._send_json(400, {"error": "Valid account_id required"})
                return
            res, err = rotate_mt5_account_token(acc_id, bridge_base_url=self._resolve_bridge_base_url())
            if err or not res:
                self._send_json(404, {"error": err or "Account not found"})
                return
            self._send_json(200, {"ok": True, **res})
            return

        if path == "/api/mt5/accounts/delete":
            try:
                acc_id = int(body.get("account_id", 0))
            except (TypeError, ValueError):
                acc_id = 0
            if acc_id <= 0 or not db.delete_mt5_account(acc_id):
                self._send_json(404, {"error": "Account profile not found"})
                return
            next_active = db.get_active_mt5_account()
            if next_active:
                market_store.set_active_broker_profile(
                    server=next_active["server"],
                    account_type=next_active["account_type"],
                    trade_mode=next_active["environment"],
                )
            db.log_decision("INFO", "MT5_ACCOUNT_REMOVED", "BROKER", f"Removed Exness MT5 profile #{acc_id}")
            self._send_json(200, {"ok": True, "accounts": db.list_mt5_accounts()})
            return

        if path.startswith("/api/mt5/") and not self._verify_mt5_bridge_auth():
            return

        if path == "/api/mt5/candles":
            sym = str(body.get("symbol", "")).upper()
            tf = str(body.get("timeframe", "M5")).upper()
            candles = body.get("candles", [])
            spread = body.get("spread_points")
            if not sym or not candles:
                self._send_json(400, {"error": "symbol and candles required"})
                return
            market_store.ingest_mt5_candles(sym, tf, candles, spread)
            self._send_json(200, {"ok": True, "symbol": sym, "timeframe": tf, "ingested": len(candles)})
            return

        if path == "/api/mt5/heartbeat":
            db.set_system_state("mt5_connected", "true")
            db.set_system_state("mt5_last_heartbeat", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            matched_acct = getattr(self, "_matched_mt5_account", None)
            if matched_acct:
                db.update_mt5_account_status(int(matched_acct["id"]), "CONNECTED", "", connected=True)
            if "balance" in body and "equity" in body:
                acct = db.get_account_state() or {}
                bal = float(body["balance"])
                eq = float(body["equity"])
                peak = max(float(acct.get("peak_equity", eq)), eq)
                dd = round(max(0.0, ((peak - eq) / max(peak, 1.0)) * 100.0), 2)
                db.upsert_account_state(
                    {
                        "balance": bal,
                        "equity": eq,
                        "peak_equity": peak,
                        "day_start_equity": float(acct.get("day_start_equity", bal)),
                        "daily_pnl": float(acct.get("daily_pnl", 0.0)),
                        "weekly_pnl": float(acct.get("weekly_pnl", 0.0)),
                        "monthly_pnl": float(acct.get("monthly_pnl", 0.0)),
                        "drawdown_pct": dd,
                        "margin_used": float(body.get("margin_used", 0.0)),
                        "free_margin": float(body.get("free_margin", eq)),
                        "leverage": int(body.get("leverage", 100)),
                        "currency": str(body.get("currency", "USD")),
                    }
                )
            self._send_json(200, {"ok": True, "reconciled": True})
            return

        if path == "/api/mt5/broker-specs":
            info = {
                "broker": str(body.get("broker", "Exness")),
                "server": str(body.get("server", "Exness-MT5")),
                "account_type": str(body.get("account_type", get_system_settings().get("account_type", "Standard"))),
                "trade_mode": str(body.get("trade_mode", "DEMO")),
                "deposit_currency": str(body.get("deposit_currency", "USD")),
                "leverage": int(body.get("leverage", 100)),
            }
            specs = body.get("specs", [])
            info["available_symbols"] = [str(s.get("canonical_symbol") or s.get("symbol", "")).upper() for s in specs]
            market_store.update_broker_specs(info, specs)
            db.set_system_state("mt5_connected", "true")
            db.set_system_state("mt5_last_heartbeat", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            matched_acct = getattr(self, "_matched_mt5_account", None)
            if matched_acct:
                db.update_mt5_account_status(int(matched_acct["id"]), "CONNECTED", "", connected=True)
            db.log_decision("INFO", "EXNESS_SYNC", "BROKER", f"Synced {len(specs)} Exness specs on {info['server']} ({info['account_type']})")
            self._send_json(200, {"ok": True, "synced": len(specs)})
            return

        if path == "/api/system/backup":
            meta = create_database_backup(14)
            db.log_decision("INFO", "DB_BACKUP", "SYSTEM", f"Created SQLite backup {meta['backup_file']}")
            self._send_json(200, {"ok": True, **meta})
            return

        if path == "/api/mt5/execution-report":
            clean_body = self._sanitize_no_passwords(body)
            state = db.get_system_state_map()
            env = str(clean_body.get("environment") or state.get("deployment_environment", "DEMO"))
            sym = str(clean_body.get("symbol", "UNKNOWN")).upper()
            direction = str(clean_body.get("direction", "BUY")).upper()
            expected_price = float(clean_body.get("expected_price", 0.0))
            fill_price = float(clean_body.get("fill_price", 0.0))
            spread_points = float(clean_body.get("spread_points", 0.0))
            slippage_points = float(clean_body.get("slippage_points", 0.0))
            execution_ms = float(clean_body.get("execution_ms", 0.0))
            commission_usd = float(clean_body.get("commission_usd", 0.0))
            rejected = bool(clean_body.get("rejected", False))
            reject_reason = str(clean_body.get("reject_reason", ""))

            db.record_execution_telemetry(
                environment=env,
                symbol=sym,
                direction=direction,
                expected_price=expected_price,
                fill_price=fill_price,
                spread_points=spread_points,
                slippage_points=slippage_points,
                execution_ms=execution_ms,
                commission_usd=commission_usd,
                rejected=rejected,
                reject_reason=reject_reason,
            )
            drift = evaluate_live_vs_demo_drift()
            db.log_decision(
                "WARN" if rejected else "INFO",
                "MT5_EXECUTION",
                sym,
                str(clean_body.get("message", f"MT5 execution report ({env}) slippage={slippage_points}pts latency={execution_ms}ms")),
                clean_body,
            )
            self._send_json(200, {"ok": True, "drift_status": drift})
            return

        self._send_json(404, {"error": "Endpoint not found"})


def main() -> None:
    ensure_seeded()
    port = int(os.environ.get("PYTHON_API_PORT", "8001"))
    server = ThreadingHTTPServer(("127.0.0.1", port), APIHandler)
    worker = threading.Thread(target=_autonomous_loop, daemon=True)
    worker.start()

    def _shutdown(signum: int, frame: Any) -> None:
        _STOP_EVENT.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    print(f"AegisQuant Python AI Engine listening on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
