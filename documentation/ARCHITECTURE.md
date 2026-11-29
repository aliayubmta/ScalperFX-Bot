# AegisQuant MT5 (AI-FOREX-ROBOT) — Exness System Architecture

## 1. Project Organization

```
AI-FOREX-ROBOT/
├── mt5/
│   ├── Experts/AI_Forex_Scalper.mq5
│   ├── Include/
│   │   ├── ExnessBroker.mqh        # Exness server/account/suffix auto-detection
│   │   ├── RiskManager.mqh         # Equity sizing, min-lot rejection & drawdown locks
│   │   ├── TradeExecutor.mqh       # Retries, filling modes & Exness spread/stops checks
│   │   ├── PositionManager.mqh     # Break-even, partial close, ATR trail, time stop
│   │   ├── ConfigProfiles.mqh      # Separate Forex Major vs XAUUSD Gold profiles
│   │   └── TechnicalIndicators.mqh # Closed-candle MQL5 technicals
│   ├── Tests/TestSuite_AI_Forex_Scalper.mq5
│   └── Scripts/compile_mt5.ps1
├── python_engine/
│   ├── market_analysis/            # Closed-candle indicators, SMC & Exness broker specs
│   ├── strategies/                 # Separate forex_strategy.py, gold_strategy.py & MTF loop
│   ├── ai_models/                  # Calibrated 0-100 confidence scorer (85+ gate)
│   ├── news_analysis/              # Economic calendar & XAUUSD macro intelligence
│   ├── risk_engine/                # Capital-adaptive equity sizing & circuit breakers
│   ├── notifications/              # Env-configured Telegram Bot API alerts
│   ├── security/                   # PBKDF2-HMAC encrypted credential vault helper
│   └── main.py
├── backend/                        # Express gateway & Python HTTP API server
├── dashboard/                      # Responsive React/Tailwind operations console
├── database/                       # SQLite persistence & automated online backups
├── backtesting/                    # OOS, Walk-Forward, Monte Carlo & 12-test suite
├── vps/                            # 24/7 Windows Task Scheduler, systemd & healthcheck
├── logs/                           # Structured JSONL decision & execution audit logs
├── configuration/                  # Instrument profiles, risk policy & Exness settings
└── documentation/                  # Architecture, installation, testing & deployment
```

## 2. Authority & Fail-Safe Boundaries

1. **MQL5 & Exness Broker Authority**: `AI_Forex_Scalper.mq5`, `ExnessBroker.mqh`, and `RiskManager.mqh` automatically detect the Exness server, account type, deposit currency, symbol suffixes (`m`, `c`, `.s`), tick value/size, stops level, and `OrderCalcMargin` before placing orders via `TradeExecutor.mqh`.
2. **Capital-Adaptive Sizing & Strict Rejection**: Position lots scale automatically with current account equity across any supported balance or deposit currency. If even the minimum permitted broker lot (`0.01`) exceeds `max_risk_per_trade_pct` (`0.50%`), the trade is strictly rejected.
3. **Gold (`XAUUSD`) Isolation**: Dedicated ATR bounds (`$0.85–$6.50`), abnormal spike abort (`2.3x`), wider SL multiplier (`1.85x`), rollover blackout (`20:45–22:15 UTC`), and `0.80` position size dampener executed separately via `gold_strategy.py`.
4. **Tiered Circuit Breakers**:
   - **2.0% Daily Loss Limit** (including floating losses and trading costs): suspends new entries while keeping existing open positions protected.
   - **6.0% Max Equity Drawdown**: activates Emergency Protection Mode, halts the bot (`STOPPED`), sends Telegram alerts, and requires explicit operator authorization (`AUTHORIZE-RESUME`) before resuming.
5. **Closed-Candle Integrity & Degraded Safe Mode**: All indicator and SMC calculations operate on closed candles (`bars[:-1]` in Python; `shift = 1` in MQL5). If the news API or Python engine becomes unreachable, the system enters safe operating mode automatically.
