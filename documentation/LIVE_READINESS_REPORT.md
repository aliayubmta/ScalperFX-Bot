# Exness AI Forex & Gold Scalper — Formal Live-Readiness Report

- **Generated (UTC)**: `2026-11-28T13:51:47Z`
- **Overall Verdict**: **READY_FOR_CONTROLLED_LIVE_VALIDATION**
- **Config Integrity Hash**: `212afc9b9b0ddc9d` (Frozen: `True`)
- **Initial Live Guard**: Risk/trade capped at `0.10%`, Daily Loss capped at `1.00%`, Auto Risk Scaling `DISABLED`.

## 1. Predefined Acceptance Thresholds Matrix
| Criterion | Required Threshold | Measured Actual | Verdict |
| :--- | :--- | :--- | :--- |
| Net Profitability After Costs (Historical) | > $1.00 | $33,303.42 across 8 instruments | PASS |
| Positive Out-of-Sample Expectancy | >= $0.01/trade | $10.77/trade avg OOS | PASS |
| Out-of-Sample Profit Factor (High Win Rate Alone Blocked) | >= 1.25 | 2.52 avg OOS PF | PASS |
| Maximum Historical Drawdown Cap | <= 5.00% | 2.06% worst instrument DD | PASS |
| Risk-Adjusted Return (Sharpe Ratio) | >= 0.80 | 3.26 avg OOS Sharpe | PASS |
| Monte Carlo Consistency & Ruin Bound | P(DD>=6%) <= 5.0% | 0.00% worst prob | PASS |
| Multi-Instrument Breadth & Robustness | >= 4 passing instruments | 8 / 8 validated | PASS |
| Demo Forward-Testing Sample & Profit Factor | >= 20 trades & PF >= 1.15 | 36 trades · PF 1.21 · Net $1,027.64 · DD 0.47% | PASS |
| Demo Execution Quality & Strategy Config Freeze | Config frozen & telemetry rejection <= 20% | Frozen=True · Demo Rej=0.0% · Avg Slip=2.18 pts | PASS |

## 2. Multi-Instrument Historical Backtest Matrix (IS / Validation / OOS / Monte Carlo)
| Symbol | Net PnL | Val PF | OOS PF | OOS Exp | OOS Sharpe | Max DD | MC P(DD>=6%) | Result |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| EURUSD | $4,889.90 | 1.87 | 3.10 | $15.50 | 4.62 | 2.01% | 0.00% | PASS |
| GBPUSD | $3,619.78 | 1.84 | 3.23 | $15.79 | 4.06 | 2.06% | 0.00% | PASS |
| USDJPY | $3,806.99 | 1.37 | 1.69 | $6.63 | 2.09 | 1.27% | 0.00% | PASS |
| USDCHF | $4,867.72 | 2.38 | 1.46 | $5.05 | 1.71 | 1.54% | 0.00% | PASS |
| USDCAD | $3,772.54 | 2.19 | 1.58 | $5.52 | 1.82 | 1.56% | 0.00% | PASS |
| AUDUSD | $4,524.50 | 3.55 | 2.93 | $13.05 | 3.99 | 1.78% | 0.00% | PASS |
| NZDUSD | $4,687.40 | 1.95 | 2.69 | $13.20 | 4.05 | 1.72% | 0.00% | PASS |
| XAUUSD | $3,134.59 | 1.83 | 3.48 | $11.41 | 3.71 | 1.48% | 0.00% | PASS |

## 3. Demo Forward-Testing & Execution Quality
- Closed Demo Trades: **36** | Demo Profit Factor: **1.21** | Net PnL: **$1,027.64** | Drawdown: **0.47%**
- Avg Spread: **11.41 pts** | Avg Slippage: **2.18 pts** | Rejection Rate: **0.0%**

## 4. Risk Notice
No algorithmic system guarantees 100% accuracy or profitability. High win rate alone never authorizes live capital without positive out-of-sample expectancy, profit factor, and bounded drawdown.
