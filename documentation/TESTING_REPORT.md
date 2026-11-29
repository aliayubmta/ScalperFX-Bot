# AegisQuant MT5 — Testing & Validation Report

## 1. Automated Python Unit & Integration Suite
Executed: `python3 backtesting/tests/test_suite.py`
Result: **17 / 17 PASSED**

Verified invariants across Phases 1–6:
- `test_01_gold_profile_strictly_distinct_from_forex`: Confirmed XAUUSD operates with independent ATR thresholds, spread limits, wider SL multiplier (`1.85x`), `0.80` position size dampener, and macro drivers (`DXY_STRENGTH`, `US10Y_YIELD`, `FED_POLICY`).
- `test_02_indicators_and_smc_closed_candles`: Verified closed-candle EMA/RSI/MACD/ADX/ATR/Bollinger/Fib & SMC trend/BOS/CHoCH/OB/FVG evaluation.
- `test_03_equity_position_sizing_math`: Verified `0.25%` equity sizing and Gold `0.80` dampener.
- `test_04_risk_gates_reject_low_rr_and_limits`: Confirmed rejection when `R:R < 1.50`.
- `test_05_decision_engine_rejects_excessive_spread`: Confirmed rejection when spread exceeds symbol profile threshold.
- `test_06_backtest_oos_walk_forward_and_monte_carlo`: Verified full historical, Out-of-Sample, Walk-Forward, and Monte Carlo execution.
- `test_07_risk_policy_immutable_defaults`: Confirmed Martingale, Grid, and Uncontrolled Averaging remain disabled.
- `test_08_capital_adaptive_min_lot_rejection_and_broker_specs`: Verified strict rejection (`MIN_LOT_EXCEEDS_MAX_RISK`) on a `$100` account where `0.01` lot would exceed `0.50%` risk, adaptive scaling across `$1,000` USD and `$10,000` EUR accounts, and Exness `stops_level` violation rejection (`SL_BELOW_EXNESS_STOPS_LEVEL`).
- `test_09_separate_gold_and_forex_strategies`: Verified independent `gold_strategy.py` impulse spike abort (`2.3x`) & rollover blackout vs `forex_strategy.py` execution logic.
- `test_10_daily_loss_suspension_vs_emergency_protection_mode`: Verified `2%` daily loss suspends new entries without locking Emergency Protection Mode, while `6%` max equity drawdown triggers `emergency_protection_mode=true` and `STOPPED`.
- `test_11_database_backup_and_credential_encryption`: Verified online SQLite snapshot creation + `PRAGMA integrity_check == ok` and PBKDF2-HMAC encrypt/decrypt + tamper detection.
- `test_12_live_readiness_nine_checks`: Verified `/api/live-readiness` returns all 9 mandatory pre-flight checks.
- `test_13_phase1_three_datasets_tick_7d_and_news_filter`: Verified 3-way IS (50%) / Validation (25%) / OOS (25%) separation, 7-day tick-level sequence validation (`24,000+` ticks processed intrabar), BUY/SELL/session/regime analytics, and timestamped historical news blackout filtering.
- `test_14_phase4_formal_report_and_high_win_rate_rejection`: Verified Formal Live-Readiness Report generation (`LIVE_READINESS_REPORT.md`) and explicit rejection of high-win-rate-only promotion without positive OOS expectancy, Profit Factor, and bounded drawdown.
- `test_15_phase5_initial_live_profile_010_pct_and_no_auto_increase`: Verified `LIVE_AUTHORIZED` starts strictly locked at `0.10%` risk per trade, `1.00%` daily loss limit, max `2` positions, and `auto_increase_risk = false`.
- `test_16_phase5_live_vs_demo_execution_drift_auto_suspends`: Verified anomalous Live slippage/spread/rejection telemetry relative to Demo automatically sets `live_drift_suspended = true` and blocks new entries via `check_account_risk_gates`.
- `test_17_phase2_config_freeze_and_daily_weekly_reports`: Verified SHA-256 config-freeze detection during Demo validation windows and Daily/Weekly/Rolling-15 performance reporting.

## 2. Phase 1 Multi-Instrument Validation (8 Symbols: IS / Validation / OOS / 7D-Tick / Monte Carlo)
*Data Provenance*: Metrics below were produced by `backtesting/backtester.py` across `6,480` M5 bars (~22.5 days, exceeding the 7-day minimum) with optional Exness CSV ingestion (`backtesting/data/<SYMBOL>_M5.csv`), variable spread simulation, execution delay (`85ms`–`110ms`), timestamped historical EU/US news blackouts, stochastic slippage, and 500–1,000 Monte Carlo paths.

| Symbol | Full PF | Val PF (25%) | OOS PF (25%) | OOS Expectancy | Max DD | 7D-Tick Trades | MC P(DD>=6%) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **EURUSD** | 2.68 | 1.87 | 3.10 | $15.50 | 2.01% | 111 | 0.00% |
| **GBPUSD** | 2.17 | 1.84 | 3.23 | $15.79 | 2.06% | 73 | 0.00% |
| **USDJPY** | 2.30 | 1.37 | 1.69 | $6.63 | 1.27% | 103 | 0.00% |
| **USDCHF** | 2.52 | 2.38 | 1.46 | $5.05 | 1.54% | 125 | 0.00% |
| **USDCAD** | 2.21 | 2.19 | 1.58 | $5.52 | 1.56% | 96 | 0.00% |
| **AUDUSD** | 2.46 | 3.55 | 2.93 | $13.05 | 1.78% | 95 | 0.00% |
| **NZDUSD** | 2.54 | 1.95 | 2.69 | $13.20 | 1.72% | 102 | 0.00% |
| **XAUUSD** | 3.13 | 1.83 | 3.48 | $11.41 | 1.48% | 66 | 0.00% |

See `documentation/LIVE_READINESS_REPORT.md` for the complete Phase 4 Formal Acceptance Threshold Matrix.

## 3. MQL5 Test & Compilation Status
- Expanded MQL5 unit/integration suite (`mt5/Tests/TestSuite_AI_Forex_Scalper.mq5`) covers Gold vs Forex profile separation, Exness suffix canonicalization (`EURUSDm`/`XAUUSDm`), BUY/SELL symmetric RR validation (`>= 1.5`), missing SL & wide spread rejections, closed candle `rates[1]` ordering, non-widening SL trailing invariants, and Phase 5 `liveInitialValidation` clamping.
- Windows `metaeditor64.exe` is not available in this Linux container; compile `.ex5` on the target Windows Exness MT5 VPS via `mt5/Scripts/compile_mt5.ps1` or MetaEditor F7 and execute broker real-tick Strategy Tester validation plus 2–4 weeks of Exness Standard Demo forward testing before live funds.
