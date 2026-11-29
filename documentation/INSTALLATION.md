# Installation & Setup Guide

## 1. Prerequisites
- **Exness MetaTrader 5** (Windows 64-bit terminal + MetaEditor 5 on target trading host/VPS)
- **Node.js 20+** and **npm**
- **Python 3.11+** (uses Python standard library only)

## 2. Environment Secrets & Optional Integrations
Create `.env` (never commit secrets or store tokens in source code):
- `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` — optional Telegram Bot API alerts for trade executions, daily loss suspension, and 6% emergency protection events.
- `AEGIS_MASTER_KEY` — optional secret passphrase for `python_engine/security/credentials.py` encrypted credential vault.

## 3. Backend, Engine & Dashboard Setup
1. Install Node dependencies:
   ```bash
   npm install
   ```
2. Start the unified Operations Server (`backend/gateway.ts` + `python_engine/main.py` + `database/trading_system.db` + `dashboard/`):
   ```bash
   npm run dev
   ```
3. Open `http://localhost:3000` in your browser.
4. Run the verification test suite:
   ```bash
   python3 backtesting/tests/test_suite.py
   ```

## 4. Exness MetaTrader 5 Expert Advisor Compilation & Setup
1. Copy the `mt5/` files into your MT5 Data Folder (`File -> Open Data Folder -> MQL5/`):
   - `mt5/Experts/AI_Forex_Scalper.mq5` -> `MQL5/Experts/AegisQuant/`
   - `mt5/Include/*.mqh` -> `MQL5/Include/` (`ExnessBroker.mqh`, `RiskManager.mqh`, `TradeExecutor.mqh`, `PositionManager.mqh`, `ConfigProfiles.mqh`, `TechnicalIndicators.mqh`)
   - `mt5/Tests/TestSuite_AI_Forex_Scalper.mq5` -> `MQL5/Scripts/AegisQuant/`
2. Compile `.ex5` on Windows using MetaEditor 5 (`F7`) or PowerShell (note: MetaQuotes `.ex5` compilation requires Windows MetaEditor 5 and is not available natively in Linux containers):
   ```powershell
   .\mt5\Scripts\compile_mt5.ps1 -MetaEditorPath "C:\Program Files\MetaTrader 5\metaeditor64.exe"
   ```
3. In Exness MT5 `Tools -> Options -> Expert Advisors`, enable **Allow algorithmic trading** and **Allow WebRequest for listed URL**, adding `http://127.0.0.1:3000`.
4. Attach `AI_Forex_Scalper.ex5` to an `EURUSD` or `XAUUSD` `M5` chart on an **Exness Standard Demo Account** with `InpAuthorizeLiveTrading = false`. `ExnessBroker.mqh` will automatically detect your Exness server, account currency, contract specs, and symbol suffixes (`m`/`c`/`.s`) and push them to `/api/mt5/broker-specs`.
