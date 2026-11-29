# Deployment & 24/7 Exness VPS Operations SOP

## 1. Mandatory 9-Point Pre-Flight Live Readiness Gate
**Real-money trading is strictly disabled by default (`deployment_environment = DEMO`, `live_trading_authorized = false`, `InpAuthorizeLiveTrading = false`).**

Before promoting from Exness Demo to Live, verify all 9 checks in `GET /api/live-readiness` or the dashboard Live Deployment Gate modal:
1. **Exness MT5 Connectivity**: Active heartbeat & `/api/mt5/broker-specs` handshake.
2. **Account Specifications**: Verified account type, deposit currency, and leverage.
3. **Symbol Availability**: All enabled instruments confirmed on the connected Exness server.
4. **Independent Risk Engine**: `0.25%` default risk, `0.50%` hard cap, `2%` daily cap, `6%` max DD, no martingale/grid.
5. **Protective Stop-Loss Invariant**: Mandatory SL on every entry + non-widening trailing/BE guard.
6. **Order Execution & Validation**: Out-of-Sample Profit Factor `>= 1.25`, consistent 5-fold Walk-Forward expectancy, and `< 5%` Monte Carlo risk of breaching the 6% drawdown cap.
7. **Economic News Integration**: Live calendar or verified Fail-Safe Operating Mode active.
8. **Emergency Protection Shutdown**: 6% emergency protection lock clear and Close-All armed.
9. **Demo Forward Testing**: Sustained Exness Demo forward testing verifying real broker spreads, slippage, partial closes, and reconciliation.

Submit `AUTHORIZE-LIVE-TRADING` in the dashboard Live Deployment Gate and set `InpAuthorizeLiveTrading = true` only on the intended Exness Live terminal.

## 2. Phase 5 & 6: Controlled Live Start & Continuous Monitoring
- **Initial Live Validation Mode (Automatic on Live Authorization)**:
  - Starts strictly locked at **0.10% risk per trade**, **1.00% max daily loss**, max **2 simultaneous positions**, and **`auto_increase_risk = false`** (never automatically scales up risk).
  - Enforced independently in both Python (`get_effective_risk_profile()`) and MQL5 (`CRiskGuard::Configure()` with `InpLiveInitialValidation = true`).
- **Live-vs-Demo Execution Drift Auto-Suspension**:
  - `execution_telemetry` continuously compares Live spreads, slippage points, execution latency (ms), and order rejection rate against the Demo baseline (`evaluate_live_vs_demo_drift()`).
  - Significant deviations automatically trigger `live_drift_suspended = true`, halt new entries, and dispatch operator notifications / Telegram alerts.
- **Strategy Config Freeze Tracking**:
  - `check_config_integrity()` hashes strategy and risk configuration files; any change during Demo forward testing logs a warning and requires resetting the validation baseline via `POST /api/qa/reset-config-baseline`.
- **Formal Live-Readiness Report**:
  - Generated on demand via `GET /api/qa/formal-report` and written to `documentation/LIVE_READINESS_REPORT.md`. High win rate alone never authorizes live trading.

## 3. 24/7 VPS Deployment & Monitoring
- **Windows VPS (Recommended for Exness MT5 + Engine co-location)**:
  - Install production server & auto-restart watchdog via `vps/windows/Install_VPS_Service.ps1`.
  - Direct launcher & health restart loop: `vps/windows/Start_Exness_VPS.ps1`.
- **Linux Engine Host**:
  - Install `vps/linux/aegisquant.service` under systemd with `Restart=always`.
- **Continuous Health Check & Alerts**:
  - Schedule or run `python3 vps/healthcheck.py` to monitor `/api/health`, MT5 heartbeats, and send Telegram alerts if `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set in `.env`.
- **Database & Audit Backups**:
  - Automated online SQLite snapshots run every 6 hours into `database/backups/` (14-snapshot retention) and can be triggered manually via `POST /api/system/backup` or the News & Risk Guard tab.
  - Structured JSONL audit logs are mirrored continuously to `logs/decisions.jsonl`.

## 3. Production Build & Start
- Build frontend bundle: `npm run build`
- Start production server: `npm run start`
