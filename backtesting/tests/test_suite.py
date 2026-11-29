import sqlite3
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.api_server import _evaluate_live_readiness
from backtesting.backtester import _simulate_slice, run_full_validation_suite
from configuration.config_loader import get_instruments_config, get_risk_policy
from database import db
from database.backup import create_database_backup
from database.seed import ensure_seeded
from python_engine.ai_models.confidence_scorer import evaluate_symbol
from python_engine.market_analysis.indicators import compute_indicator_snapshot
from python_engine.market_analysis.market_data import market_store
from python_engine.market_analysis.smc_analysis import analyze_smc
from python_engine.reporting.qa_reports import (
    check_config_integrity,
    evaluate_live_vs_demo_drift,
    generate_daily_and_weekly_reports,
    generate_formal_live_readiness_report,
)
from python_engine.risk_engine.risk_manager import (
    calculate_equity_position_size,
    check_account_risk_gates,
    check_and_enforce_account_circuit_breakers,
    get_effective_risk_profile,
)
from python_engine.security.credentials import decrypt_secret, encrypt_secret
from python_engine.strategies.forex_strategy import evaluate_forex_microstructure
from python_engine.strategies.gold_strategy import evaluate_gold_microstructure


class TestAegisQuantSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        ensure_seeded()
        cls.instruments = get_instruments_config()["instruments"]
        cls.policy = get_risk_policy()

    def test_01_gold_profile_strictly_distinct_from_forex(self) -> None:
        xau = self.instruments["XAUUSD"]
        eur = self.instruments["EURUSD"]
        self.assertTrue(xau.get("is_gold_profile"))
        self.assertFalse(eur.get("is_gold_profile", False))
        self.assertGreater(xau["sl_atr_multiplier"], eur["sl_atr_multiplier"])
        self.assertGreater(xau["max_spread_points"], eur["max_spread_points"])
        self.assertLess(xau["position_size_dampener"], 1.0)
        self.assertIn("DXY_STRENGTH", xau["macro_drivers"])

    def test_02_indicators_and_smc_closed_candles(self) -> None:
        bars = market_store.get_candles("EURUSD", "M5", count=180)
        closed = bars[:-1]
        snap = compute_indicator_snapshot(closed)
        self.assertIn("ema20", snap)
        self.assertIn("rsi14", snap)
        self.assertIn("adx14", snap)
        self.assertGreater(snap["atr14"], 0.0)
        smc = analyze_smc(closed, snap["atr14"])
        self.assertIn(smc["trend"], ("BULLISH", "BEARISH", "RANGING"))

    def test_03_equity_position_sizing_math(self) -> None:
        eur = self.instruments["EURUSD"]
        xau = self.instruments["XAUUSD"]
        fx_size = calculate_equity_position_size(100000.0, "EURUSD", eur, 1.08500, 1.08400, 0.25)
        gold_size = calculate_equity_position_size(100000.0, "XAUUSD", xau, 2670.00, 2665.00, 0.25)
        self.assertTrue(fx_size["valid"])
        self.assertTrue(gold_size["valid"])
        self.assertLessEqual(fx_size["risk_usd"], 260.0)
        self.assertLessEqual(gold_size["risk_usd"], 210.0)

    def test_04_risk_gates_reject_low_rr_and_limits(self) -> None:
        eur = self.instruments["EURUSD"]
        ok, reasons = check_account_risk_gates("EURUSD", eur, 1.10)
        self.assertFalse(ok)
        self.assertTrue(any("RR_BELOW_MINIMUM" in r for r in reasons))

    def test_05_decision_engine_rejects_excessive_spread(self) -> None:
        eur = self.instruments["EURUSD"]
        res = evaluate_symbol("EURUSD", eur, spread_override=95.0)
        self.assertFalse(res["gates"]["spread_assessment"])
        self.assertNotEqual(res["status"], "VALID_ENTRY")

    def test_06_backtest_oos_walk_forward_and_monte_carlo(self) -> None:
        report = run_full_validation_suite(
            symbol="XAUUSD",
            min_confidence=80.0,
            spread_multiplier=1.25,
            slippage_points=3.0,
            monte_carlo_iterations=250,
            persist=False,
        )
        self.assertIn("full", report["metrics"])
        self.assertIn("in_sample", report["metrics"])
        self.assertIn("out_of_sample", report["metrics"])
        self.assertGreaterEqual(len(report["walk_forward"]), 3)
        self.assertEqual(report["monte_carlo"]["iterations"], 250)
        self.assertGreater(len(report["equity_curve"]), 1)

    def test_07_risk_policy_immutable_defaults(self) -> None:
        self.assertEqual(self.policy["risk_per_trade_pct"], 0.25)
        self.assertEqual(self.policy["max_risk_per_trade_pct"], 0.50)
        self.assertEqual(self.policy["max_daily_loss_pct"], 2.00)
        self.assertEqual(self.policy["max_account_drawdown_pct"], 6.00)
        self.assertEqual(self.policy["min_risk_reward_ratio"], 1.50)
        self.assertFalse(self.policy["martingale_enabled"])
        self.assertFalse(self.policy["grid_recovery_enabled"])
        self.assertFalse(self.policy["uncontrolled_averaging_enabled"])

    def test_08_capital_adaptive_min_lot_rejection_and_broker_specs(self) -> None:
        eur = self.instruments["EURUSD"]
        # $100 account with 20 pip SL -> 0.01 lot risks $2.00 = 2.0% > 0.50% hard cap -> strict REJECT
        small_rej = calculate_equity_position_size(100.0, "EURUSD", eur, 1.08500, 1.08300, 0.25, deposit_currency="USD")
        self.assertFalse(small_rej["valid"])
        self.assertIn("MIN_LOT_EXCEEDS_MAX_RISK", small_rej["reason"])

        # $1,000 account with 4 pip SL -> 0.01 lot risks $0.40 = 0.04% <= 0.50% -> allowed
        small_ok = calculate_equity_position_size(1000.0, "EURUSD", eur, 1.08500, 1.08460, 0.25, deposit_currency="USD")
        self.assertTrue(small_ok["valid"])
        self.assertGreaterEqual(small_ok["lots"], 0.01)

        # $10,000 EUR deposit account scales above 0.01 lot accurately
        eur_acct = calculate_equity_position_size(10000.0, "EURUSD", eur, 1.08500, 1.08400, 0.25, deposit_currency="EUR")
        self.assertTrue(eur_acct["valid"])
        self.assertGreaterEqual(eur_acct["lots"], 0.02)

        # Exness stops_level rejection when SL distance < broker stops_level
        stop_rej = calculate_equity_position_size(
            10000.0,
            "EURUSD",
            eur,
            1.08500,
            1.08450,
            0.25,
            broker_specs={"digits": 5, "stops_level": 120, "tick_size": 0.00001, "tick_value": 1.0, "volume_min": 0.01, "volume_max": 200.0, "volume_step": 0.01},
        )
        self.assertFalse(stop_rej["valid"])
        self.assertIn("SL_BELOW_EXNESS_STOPS_LEVEL", stop_rej["reason"])

    def test_09_separate_gold_and_forex_strategies(self) -> None:
        xau = self.instruments["XAUUSD"]
        eur = self.instruments["EURUSD"]

        gold_spike = evaluate_gold_microstructure(xau, atr_m5=5.0, atr_avg20=1.5, spread_points=20.0, session_ok=True, in_rollover_blackout=False)
        self.assertEqual(gold_spike["strategy_profile"], "GOLD_XAUUSD")
        self.assertFalse(gold_spike["volatility_ok"])

        gold_rollover = evaluate_gold_microstructure(xau, atr_m5=2.0, atr_avg20=1.8, spread_points=20.0, session_ok=True, in_rollover_blackout=True)
        self.assertFalse(gold_rollover["session_ok"])

        fx_ok = evaluate_forex_microstructure("EURUSD", eur, atr_m5=0.0008, atr_avg20=0.0007, spread_points=11.0, session_ok=True)
        self.assertEqual(fx_ok["strategy_profile"], "FOREX_MAJOR")
        self.assertTrue(fx_ok["volatility_ok"])
        self.assertTrue(fx_ok["spread_ok"])

    def test_10_daily_loss_suspension_vs_emergency_protection_mode(self) -> None:
        orig_acct = db.get_account_state()
        orig_state = db.get_system_state_map()
        try:
            # 1) Breach 2% daily loss (2.4% floating + realized loss), drawdown 2.4% < 6%
            acct_daily = dict(orig_acct)
            acct_daily["day_start_equity"] = 10000.0
            acct_daily["equity"] = 9760.0
            acct_daily["drawdown_pct"] = 2.4
            db.upsert_account_state(acct_daily)
            db.set_system_state("daily_loss_suspended", "false")
            db.set_system_state("emergency_protection_mode", "false")

            res_daily = check_and_enforce_account_circuit_breakers()
            self.assertTrue(res_daily["daily_suspended"])
            self.assertFalse(res_daily["halted"])
            state_after_daily = db.get_system_state_map()
            self.assertEqual(state_after_daily.get("daily_loss_suspended"), "true")
            self.assertEqual(state_after_daily.get("emergency_protection_mode"), "false")

            # 2) Breach 6% max drawdown -> activates Emergency Protection Mode + STOPPED
            acct_dd = dict(orig_acct)
            acct_dd["day_start_equity"] = 10000.0
            acct_dd["equity"] = 9350.0
            acct_dd["drawdown_pct"] = 6.5
            db.upsert_account_state(acct_dd)

            res_dd = check_and_enforce_account_circuit_breakers()
            self.assertTrue(res_dd["halted"])
            state_after_dd = db.get_system_state_map()
            self.assertEqual(state_after_dd.get("emergency_protection_mode"), "true")
            self.assertEqual(state_after_dd.get("bot_status"), "STOPPED")
        finally:
            if orig_acct:
                db.upsert_account_state(orig_acct)
            for key in ("daily_loss_suspended", "emergency_protection_mode", "emergency_halt", "bot_status"):
                db.set_system_state(key, orig_state.get(key, "false" if key != "bot_status" else "RUNNING"))

    def test_11_database_backup_and_credential_encryption(self) -> None:
        meta = create_database_backup(14)
        backup_path = ROOT_DIR / "database" / "backups" / meta["backup_file"]
        self.assertTrue(backup_path.exists())
        conn = sqlite3.connect(str(backup_path))
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            self.assertEqual(row[0], "ok")
        finally:
            conn.close()

        secret = "exness-bot-token-12345"
        token = encrypt_secret(secret)
        self.assertNotIn(secret, token)
        self.assertEqual(decrypt_secret(token), secret)
        tampered = ("A" if token[0] != "A" else "B") + token[1:]
        self.assertIsNone(decrypt_secret(tampered))

    def test_12_live_readiness_nine_checks(self) -> None:
        report = _evaluate_live_readiness()
        self.assertEqual(report["total_count"], 9)
        ids = {c["id"] for c in report["checks"]}
        expected = {
            "broker_connectivity",
            "account_specs",
            "symbol_availability",
            "risk_engine",
            "stop_loss_functionality",
            "order_execution",
            "news_feed",
            "emergency_shutdown",
            "demo_forward_testing",
        }
        self.assertEqual(ids, expected)

    def test_13_phase1_three_datasets_tick_7d_and_news_filter(self) -> None:
        report = run_full_validation_suite(
            symbol="EURUSD",
            min_confidence=82.0,
            spread_multiplier=1.25,
            slippage_points=2.5,
            monte_carlo_iterations=250,
            persist=False,
        )
        metrics = report["metrics"]
        self.assertIn("validation", metrics)
        self.assertIn("tick_7d", metrics)
        self.assertIn("analytics", metrics)
        analytics = metrics["analytics"]
        self.assertGreater(analytics["tick_7d_ticks_processed"], 10000)
        self.assertGreaterEqual(analytics["days_covered"], 20.0)
        self.assertGreater(len(analytics["buy_vs_sell"]), 0)
        self.assertGreater(len(analytics["sessions"]), 0)
        self.assertGreater(len(analytics["market_conditions"]), 0)

        # Verify historical news blackout filter blocks setups when enabled vs disabled
        bars = market_store.get_candles("XAUUSD", "M5", count=6480)
        prof = self.instruments["XAUUSD"]
        sim_news_on = _simulate_slice("XAUUSD", prof, bars, 100000.0, 1.25, 3.0, 7.0, 80.0, enable_news_filter=True, seed=101)
        sim_news_off = _simulate_slice("XAUUSD", prof, bars, 100000.0, 1.25, 3.0, 7.0, 80.0, enable_news_filter=False, seed=101)
        self.assertGreater(sim_news_on["news_filtered_count"], 0)
        self.assertEqual(sim_news_off["news_filtered_count"], 0)

    def test_14_phase4_formal_report_and_high_win_rate_rejection(self) -> None:
        report = generate_formal_live_readiness_report(persist_markdown=False)
        self.assertIn("verdict", report)
        self.assertIn("criteria_matrix", report)
        self.assertIn("instrument_matrix", report)
        self.assertTrue(report["live_initial_safeguards"]["high_win_rate_alone_insufficient"])
        self.assertFalse(report["live_initial_safeguards"]["auto_increase_risk"])

        # High win rate alone must never qualify if Profit Factor / Expectancy are negative
        criteria_names = [c["criterion"] for c in report["criteria_matrix"]]
        self.assertTrue(any("High Win Rate Alone Blocked" in name for name in criteria_names))
        self.assertFalse(any("Win Rate >" in name for name in criteria_names))

    def test_15_phase5_initial_live_profile_010_pct_and_no_auto_increase(self) -> None:
        orig_state = db.get_system_state_map()
        try:
            db.set_system_state("deployment_environment", "LIVE_AUTHORIZED")
            db.set_system_state("live_initial_validation", "true")
            eff = get_effective_risk_profile()
            self.assertEqual(eff["mode"], "LIVE_INITIAL_VALIDATION")
            self.assertEqual(eff["risk_per_trade_pct"], 0.10)
            self.assertEqual(eff["max_daily_loss_pct"], 1.00)
            self.assertEqual(eff["max_simultaneous_positions"], 2)
            self.assertFalse(eff["auto_increase_risk"])
        finally:
            db.set_system_state("deployment_environment", orig_state.get("deployment_environment", "DEMO"))
            db.set_system_state("live_initial_validation", orig_state.get("live_initial_validation", "true"))

    def test_16_phase5_live_vs_demo_execution_drift_auto_suspends(self) -> None:
        orig_state = db.get_system_state_map()
        conn = db.get_connection()
        try:
            db.set_system_state("deployment_environment", "LIVE_AUTHORIZED")
            db.set_system_state("live_drift_suspended", "false")
            # Ensure DEMO baseline exists
            for i in range(4):
                db.record_execution_telemetry("DEMO", "EURUSD", "BUY", 1.085, 1.08502, 10.0, 2.0, 90.0, 0.7, False, "")
            # Inject anomalous LIVE slippage & rejections (> 2.5x demo & > 20% rej)
            for i in range(4):
                db.record_execution_telemetry("LIVE_AUTHORIZED", "EURUSD", "BUY", 1.085, 1.08525, 35.0, 22.0, 820.0, 0.7, i == 0, "REQUOTE" if i == 0 else "")

            drift = evaluate_live_vs_demo_drift()
            self.assertTrue(drift["drift_suspended"])
            self.assertGreater(len(drift["anomalies"]), 0)
            state_now = db.get_system_state_map()
            self.assertEqual(state_now.get("live_drift_suspended"), "true")

            ok, reasons = check_account_risk_gates("EURUSD", self.instruments["EURUSD"], 2.0)
            self.assertFalse(ok)
            self.assertIn("LIVE_PERFORMANCE_DRIFT_SUSPENDED", reasons)
        finally:
            conn.execute("DELETE FROM execution_telemetry WHERE environment = 'LIVE_AUTHORIZED'")
            conn.commit()
            conn.close()
            db.set_system_state("deployment_environment", orig_state.get("deployment_environment", "DEMO"))
            db.set_system_state("live_drift_suspended", orig_state.get("live_drift_suspended", "false"))

    def test_17_phase2_config_freeze_and_daily_weekly_reports(self) -> None:
        orig_state = db.get_system_state_map()
        try:
            freeze = check_config_integrity(reset_baseline=True)
            self.assertTrue(freeze["frozen"])
            self.assertFalse(freeze["modified_during_test"])
            self.assertEqual(len(freeze["hash"]), 16)

            # Simulate altered baseline hash to trigger config modification detection
            db.set_system_state("validated_config_hash", "0000000000000000")
            drift_chk = check_config_integrity(reset_baseline=False)
            self.assertFalse(drift_chk["frozen"])
            self.assertTrue(drift_chk["modified_during_test"])

            reports = generate_daily_and_weekly_reports()
            self.assertIn("daily_reports", reports)
            self.assertIn("weekly_reports", reports)
            self.assertIn("rolling_15_trades", reports)
        finally:
            db.set_system_state("validated_config_hash", orig_state.get("validated_config_hash", ""))
            db.set_system_state("config_modified_warning", orig_state.get("config_modified_warning", "false"))
            check_config_integrity(reset_baseline=True)

    def test_18_exness_account_profile_env_and_bridge_security(self) -> None:
        import os
        from backend.api_server import APIHandler
        from configuration.config_loader import get_exness_account_profile, get_system_settings

        orig = os.environ.get("EXNESS_ACCOUNT_PROFILE")
        try:
            for val, expected in [("Standard", "Standard"), ("pro", "Pro"), ("RAW", "Raw"), ("Zero", "Zero"), ("invalid", "Standard")]:
                os.environ["EXNESS_ACCOUNT_PROFILE"] = val
                self.assertEqual(get_exness_account_profile("Standard"), expected)
            os.environ["EXNESS_ACCOUNT_PROFILE"] = "Pro"
            self.assertEqual(get_system_settings()["account_type"], "Pro")
        finally:
            if orig is None:
                os.environ.pop("EXNESS_ACCOUNT_PROFILE", None)
            else:
                os.environ["EXNESS_ACCOUNT_PROFILE"] = orig

        sanitized = APIHandler._sanitize_no_passwords(
            {"symbol": "EURUSD", "password": "secret", "trading_password": "secret", "slippage_points": 1.2}
        )
        self.assertNotIn("password", sanitized)
        self.assertNotIn("trading_password", sanitized)
        self.assertEqual(sanitized["symbol"], "EURUSD")

    def test_19_multi_user_exness_mt5_accounts_and_security(self) -> None:
        from python_engine.broker.mt5_connector import (
            activate_mt5_account_profile,
            connect_mt5_account_profile,
            hash_bridge_token,
            rotate_mt5_account_token,
        )

        created_ids = []
        try:
            res_a, err_a = connect_mt5_account_profile(
                {
                    "label": "QA Trader Alpha",
                    "mt5_login": "99001122",
                    "server": "Exness-MT5Trial8",
                    "account_type": "Standard",
                    "environment": "DEMO",
                    "connection_mode": "EA_BRIDGE",
                    "password": "QaSecretPassword!1",
                },
                bridge_base_url="https://example.test",
            )
            self.assertIsNone(err_a)
            self.assertIsNotNone(res_a)
            acc_a = res_a["account"]
            created_ids.append(acc_a["id"])
            token_a = res_a["bridge_token"]
            self.assertIn("InpPythonBridgeUrl=https://example.test", res_a["preset_content"])
            self.assertIn(f"InpBridgeToken={token_a}", res_a["preset_content"])
            self.assertNotIn("encrypted_password", acc_a)
            self.assertNotIn("bridge_token_hash", acc_a)
            self.assertTrue(acc_a["has_password"])
            self.assertTrue(acc_a["is_active"])

            # Ensure stored password is encrypted and decryptable, not plaintext
            enc_pw = db.get_mt5_account_encrypted_password(acc_a["id"])
            self.assertNotIn("QaSecretPassword!1", enc_pw)

            # Register second user account -> becomes active
            res_b, err_b = connect_mt5_account_profile(
                {
                    "label": "QA Trader Beta",
                    "mt5_login": "99003344",
                    "server": "Exness-MT5Real2",
                    "account_type": "Pro",
                    "environment": "LIVE",
                    "connection_mode": "EA_BRIDGE",
                }
            )
            self.assertIsNone(err_b)
            acc_b = res_b["account"]
            created_ids.append(acc_b["id"])
            self.assertTrue(acc_b["is_active"])

            # Verify token lookup matches Trader A cleanly
            matched_a = db.find_mt5_account_by_bridge_token_hash(hash_bridge_token(token_a))
            self.assertIsNotNone(matched_a)
            self.assertEqual(matched_a["mt5_login"], "99001122")
            self.assertIsNone(db.find_mt5_account_by_bridge_token_hash(hash_bridge_token("invalid-token")))

            # Switch active back to Trader A
            sw, sw_err = activate_mt5_account_profile(acc_a["id"])
            self.assertIsNone(sw_err)
            self.assertTrue(sw["account"]["is_active"])
            self.assertEqual(market_store.get_broker_info()["server"], "Exness-MT5Trial8")

            # Rotate token for Trader A -> old token rejected, new token accepted
            rot, rot_err = rotate_mt5_account_token(acc_a["id"])
            self.assertIsNone(rot_err)
            self.assertIsNone(db.find_mt5_account_by_bridge_token_hash(hash_bridge_token(token_a)))
            self.assertIsNotNone(db.find_mt5_account_by_bridge_token_hash(hash_bridge_token(rot["bridge_token"])))

            # Verify list_mt5_accounts never leaks password/hash
            for row in db.list_mt5_accounts():
                self.assertNotIn("encrypted_password", row)
                self.assertNotIn("bridge_token_hash", row)
        finally:
            for cid in created_ids:
                db.delete_mt5_account(cid)

    def test_20_multi_user_mt5_validation_rejects_bad_inputs(self) -> None:
        from python_engine.broker.mt5_connector import connect_mt5_account_profile

        bad_login, err1 = connect_mt5_account_profile(
            {
                "label": "Bad Login",
                "mt5_login": "abc123;DROP",
                "server": "Exness-MT5Trial8",
                "account_type": "Standard",
                "environment": "DEMO",
            }
        )
        self.assertIsNone(bad_login)
        self.assertIn("digits", err1)

        bad_server, err2 = connect_mt5_account_profile(
            {
                "label": "Bad Server",
                "mt5_login": "12345678",
                "server": "Exness Trial; rm -rf",
                "account_type": "Standard",
                "environment": "DEMO",
            }
        )
        self.assertIsNone(bad_server)
        self.assertIn("invalid characters", err2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

