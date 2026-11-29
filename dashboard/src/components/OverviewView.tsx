import React from 'react';
import { ArrowDownRight, ArrowUpRight, PlayCircle, X } from 'lucide-react';
import { DashboardPayload, SignalItem } from '../types/trading';

interface OverviewViewProps {
  data: DashboardPayload;
  onInspectSymbol: (symbol: string) => void;
  onClosePosition: (ticket: number) => void;
  onExecuteManualSignal: (symbol: string) => void;
}

const fmtUsd = (val: number, signed = false): string => {
  const abs = Math.abs(val).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (signed) {
    return val >= 0 ? `+$${abs}` : `-$${abs}`;
  }
  return `$${abs}`;
};

export const OverviewView: React.FC<OverviewViewProps> = ({
  data,
  onInspectSymbol,
  onClosePosition,
  onExecuteManualSignal,
}) => {
  const { account, positions, signals, equity_history, performance, system_state, news_events } = data;
  const activeBlackouts = news_events.filter((e) => e.blackout_active === 1);

  // SVG Equity Curve geometry
  const eqValues = equity_history.length > 1 ? equity_history.map((e) => e.equity) : [account.balance, account.equity];
  const minEq = Math.min(...eqValues) * 0.999;
  const maxEq = Math.max(...eqValues) * 1.001;
  const span = Math.max(maxEq - minEq, 1);
  const w = 680;
  const h = 190;
  const padX = 12;
  const padY = 16;

  const polylinePts = eqValues
    .map((val, idx) => {
      const x = padX + (idx / Math.max(eqValues.length - 1, 1)) * (w - padX * 2);
      const y = h - padY - ((val - minEq) / span) * (h - padY * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  return (
    <div className="space-y-6">
      {/* KPI Strip: Account Balance, Equity, Daily/Weekly/Monthly PnL, Drawdown */}
      <section className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        <div className="p-4 bg-[#11161D] border border-slate-800 rounded-lg">
          <div className="text-xs text-slate-400">Account Balance</div>
          <div className="mt-1.5 text-xl font-mono font-semibold text-slate-100 tabular-nums">
            {fmtUsd(account.balance)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            {account.currency} · 1:{account.leverage}
          </div>
        </div>

        <div className="p-4 bg-[#11161D] border border-slate-800 rounded-lg">
          <div className="text-xs text-slate-400">Live Equity</div>
          <div className="mt-1.5 text-xl font-mono font-semibold text-slate-100 tabular-nums">
            {fmtUsd(account.equity)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Free Margin {fmtUsd(account.free_margin)}
          </div>
        </div>

        <div className="p-4 bg-[#11161D] border border-slate-800 rounded-lg">
          <div className="text-xs text-slate-400">Daily Profit</div>
          <div
            className={`mt-1.5 text-xl font-mono font-semibold tabular-nums ${
              account.daily_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'
            }`}
          >
            {fmtUsd(account.daily_pnl, true)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Max Daily Loss 2.00%
          </div>
        </div>

        <div className="p-4 bg-[#11161D] border border-slate-800 rounded-lg">
          <div className="text-xs text-slate-400">Weekly Profit</div>
          <div
            className={`mt-1.5 text-xl font-mono font-semibold tabular-nums ${
              account.weekly_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'
            }`}
          >
            {fmtUsd(account.weekly_pnl, true)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Monthly {fmtUsd(account.monthly_pnl, true)}
          </div>
        </div>

        <div className="p-4 bg-[#11161D] border border-slate-800 rounded-lg">
          <div className="text-xs text-slate-400">Current Drawdown</div>
          <div
            className={`mt-1.5 text-xl font-mono font-semibold tabular-nums ${
              account.drawdown_pct >= 4.0
                ? 'text-red-400'
                : account.drawdown_pct >= 2.0
                  ? 'text-amber-400'
                  : 'text-slate-100'
            }`}
          >
            {account.drawdown_pct.toFixed(2)}%
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Hard Cap 6.00%
          </div>
        </div>

        <div className="p-4 bg-[#11161D] border border-slate-800 rounded-lg">
          <div className="text-xs text-slate-400">Strategy Profit Factor</div>
          <div className="mt-1.5 text-xl font-mono font-semibold text-sky-400 tabular-nums">
            {performance.overall.profit_factor.toFixed(2)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Win {performance.overall.win_rate_pct.toFixed(1)}% · {performance.overall.total_trades} trades
          </div>
        </div>
      </section>

      {/* Main Split: Equity Curve + System Health / XAUUSD vs FX Split */}
      <section className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 bg-[#11161D] border border-slate-800 rounded-lg p-5">
          <div className="flex items-center justify-between gap-4 mb-4">
            <div>
              <h2 className="font-display text-base font-semibold text-slate-100">
                Realized Account Equity Trajectory
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Closed-trade progression with independent 0.25% equity sizing
              </p>
            </div>
            <div className="text-right font-mono text-xs text-slate-400 tabular-nums">
              Peak {fmtUsd(account.peak_equity)} · Expectancy {fmtUsd(performance.overall.expectancy_usd, true)}/trade
            </div>
          </div>

          <div className="w-full overflow-hidden">
            <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-48">
              <line x1={padX} y1={padY} x2={w - padX} y2={padY} stroke="#1E293B" strokeDasharray="3 3" />
              <line x1={padX} y1={h / 2} x2={w - padX} y2={h / 2} stroke="#1E293B" strokeDasharray="3 3" />
              <line x1={padX} y1={h - padY} x2={w - padX} y2={h - padY} stroke="#1E293B" strokeDasharray="3 3" />
              <polyline
                fill="none"
                stroke="#38BDF8"
                strokeWidth="2.2"
                strokeLinejoin="round"
                points={polylinePts}
              />
            </svg>
          </div>
        </div>

        {/* Gold vs Forex Performance & Health Summary */}
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 flex flex-col justify-between space-y-5">
          <div>
            <h2 className="font-display text-base font-semibold text-slate-100">
              Asset Class Split &amp; System Health
            </h2>
            <div className="mt-4 divide-y divide-slate-800/80 text-sm">
              <div className="py-2.5 flex items-center justify-between">
                <span className="text-slate-300 font-medium">XAUUSD (Gold Profile)</span>
                <span className="font-mono text-xs tabular-nums text-slate-200">
                  {fmtUsd(performance.xauusd.net_pnl_usd, true)} · PF {performance.xauusd.profit_factor.toFixed(2)}
                </span>
              </div>
              <div className="py-2.5 flex items-center justify-between">
                <span className="text-slate-300 font-medium">Forex Majors Aggregate</span>
                <span className="font-mono text-xs tabular-nums text-slate-200">
                  {fmtUsd(performance.forex_aggregate.net_pnl_usd, true)} · PF {performance.forex_aggregate.profit_factor.toFixed(2)}
                </span>
              </div>
              <div className="py-2.5 flex items-center justify-between">
                <span className="text-slate-400">Open Positions Cap</span>
                <span className="font-mono text-xs tabular-nums text-slate-200">
                  {positions.length} / {data.risk_policy.max_simultaneous_positions} active
                </span>
              </div>
              <div className="py-2.5 flex items-center justify-between">
                <span className="text-slate-400">News Blackouts</span>
                <span className={`font-mono text-xs ${activeBlackouts.length > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
                  {activeBlackouts.length > 0 ? `${activeBlackouts.length} ACTIVE` : 'CLEAR'}
                </span>
              </div>
              <div className="py-2.5 flex items-center justify-between">
                <span className="text-slate-400">Last Market Scan</span>
                <span className="font-mono text-xs text-slate-300 tabular-nums">
                  {system_state.last_scan_utc ? system_state.last_scan_utc.slice(11, 19) + ' UTC' : 'Pending'}
                </span>
              </div>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-800 text-xs text-slate-400 flex items-center justify-between">
            <span>Entry Threshold</span>
            <span className="font-mono text-slate-200">
              {data.risk_policy.min_confidence_score}/100 · Min RR 1:{data.risk_policy.min_risk_reward_ratio}
            </span>
          </div>
        </div>
      </section>

      {/* Open Positions */}
      <section className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="font-display text-base font-semibold text-slate-100">Open Positions</h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Protected by automatic stop-loss, break-even lock, partial close, and ATR trailing
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400 tabular-nums">
            {positions.length} / {data.risk_policy.max_simultaneous_positions} slots
          </span>
        </div>

        {positions.length === 0 ? (
          <div className="px-5 py-8 text-center text-sm text-slate-400">
            No open positions. The AI engine rejects setups scoring below 85/100 or failing any mandatory risk gate.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 font-medium">
                  <th className="py-2.5 px-4">Ticket</th>
                  <th className="py-2.5 px-4">Symbol</th>
                  <th className="py-2.5 px-4">Side</th>
                  <th className="py-2.5 px-4 text-right">Lots</th>
                  <th className="py-2.5 px-4 text-right">Entry</th>
                  <th className="py-2.5 px-4 text-right">Current</th>
                  <th className="py-2.5 px-4 text-right">Stop Loss</th>
                  <th className="py-2.5 px-4 text-right">Take Profit</th>
                  <th className="py-2.5 px-4">Protection</th>
                  <th className="py-2.5 px-4 text-right">Floating PnL</th>
                  <th className="py-2.5 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono tabular-nums">
                {positions.map((pos) => (
                  <tr key={pos.ticket} className="hover:bg-slate-800/30">
                    <td className="py-2.5 px-4 text-slate-400">#{pos.ticket}</td>
                    <td className="py-2.5 px-4 font-semibold text-slate-100">{pos.symbol}</td>
                    <td className={`py-2.5 px-4 font-semibold ${pos.direction === 'BUY' ? 'text-emerald-400' : 'text-red-400'}`}>
                      {pos.direction}
                    </td>
                    <td className="py-2.5 px-4 text-right text-slate-200">{pos.lots.toFixed(2)}</td>
                    <td className="py-2.5 px-4 text-right text-slate-300">{pos.open_price}</td>
                    <td className="py-2.5 px-4 text-right text-slate-200">{pos.current_price}</td>
                    <td className="py-2.5 px-4 text-right text-amber-300">{pos.sl}</td>
                    <td className="py-2.5 px-4 text-right text-emerald-300">{pos.tp}</td>
                    <td className="py-2.5 px-4 font-sans text-slate-300">
                      {[pos.breakeven_done ? 'BE' : null, pos.partial_closed ? 'Partial' : null, 'SL Active']
                        .filter(Boolean)
                        .join(' · ')}
                    </td>
                    <td
                      className={`py-2.5 px-4 text-right font-semibold ${
                        pos.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'
                      }`}
                    >
                      {fmtUsd(pos.unrealized_pnl, true)}
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => onClosePosition(pos.ticket)}
                        className="inline-flex items-center gap-1 px-2 py-1 text-xs font-sans text-slate-300 hover:text-red-300 border border-slate-700 hover:border-red-700 rounded transition-colors whitespace-nowrap"
                      >
                        <X className="w-3 h-3" />
                        <span>Close</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Multi-Instrument Scanner Matrix */}
      <section className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-base font-semibold text-slate-100">
              Active Signals &amp; Market Direction Matrix
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Closed-candle multi-timeframe alignment, calibrated confidence score (85+ required), and execution parameters
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400">
            Mode: {system_state.operation_mode}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-medium">
                <th className="py-2.5 px-4">Instrument</th>
                <th className="py-2.5 px-4">Bias</th>
                <th className="py-2.5 px-4">D1 / H4 / H1 / M15 / M5</th>
                <th className="py-2.5 px-4 text-right">Score</th>
                <th className="py-2.5 px-4 text-right">Entry</th>
                <th className="py-2.5 px-4 text-right">SL</th>
                <th className="py-2.5 px-4 text-right">TP</th>
                <th className="py-2.5 px-4 text-right">Spread</th>
                <th className="py-2.5 px-4 text-right">ATR (M5)</th>
                <th className="py-2.5 px-4">Gate Status</th>
                <th className="py-2.5 px-4 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 tabular-nums">
              {signals.map((sig: SignalItem) => {
                const isBuy = sig.direction === 'BUY';
                const statusColor =
                  sig.status === 'VALID_ENTRY'
                    ? 'text-emerald-400'
                    : sig.status === 'BLACKOUT'
                      ? 'text-amber-400'
                      : 'text-slate-400';

                return (
                  <tr key={sig.symbol} className="hover:bg-slate-800/30">
                    <td className="py-2.5 px-4">
                      <div className="font-mono font-semibold text-slate-100">{sig.symbol}</div>
                      <div className="text-[11px] text-slate-500">
                        {sig.symbol === 'XAUUSD' ? 'Gold Profile' : 'FX Major'}
                      </div>
                    </td>
                    <td className="py-2.5 px-4">
                      <span className={`inline-flex items-center gap-1 font-mono font-semibold ${isBuy ? 'text-emerald-400' : 'text-red-400'}`}>
                        {isBuy ? <ArrowUpRight className="w-3.5 h-3.5" /> : <ArrowDownRight className="w-3.5 h-3.5" />}
                        {sig.direction}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[11px]">
                      {['D1', 'H4', 'H1', 'M15', 'M5'].map((tf, i) => {
                        const b = sig.mtf_bias?.[tf] || 'NEUTRAL';
                        const ch = b === 'BULLISH' ? '▲' : b === 'BEARISH' ? '▼' : '•';
                        const col = b === 'BULLISH' ? 'text-emerald-400' : b === 'BEARISH' ? 'text-red-400' : 'text-slate-500';
                        return (
                          <span key={tf} className={col}>
                            {i > 0 ? ' / ' : ''}
                            {tf}:{ch}
                          </span>
                        );
                      })}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono font-semibold">
                      <span className={sig.confidence_score >= 85 ? 'text-emerald-400' : sig.confidence_score >= 70 ? 'text-amber-300' : 'text-slate-400'}>
                        {sig.confidence_score.toFixed(1)}
                      </span>
                      <span className="text-slate-600">/100</span>
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-slate-200">{sig.entry_price}</td>
                    <td className="py-2.5 px-4 text-right font-mono text-amber-300">{sig.sl}</td>
                    <td className="py-2.5 px-4 text-right font-mono text-emerald-300">{sig.tp}</td>
                    <td className="py-2.5 px-4 text-right font-mono text-slate-300">{sig.spread_points.toFixed(1)} pts</td>
                    <td className="py-2.5 px-4 text-right font-mono text-slate-300">{sig.atr_value}</td>
                    <td className="py-2.5 px-4">
                      <div className={`font-mono font-medium ${statusColor}`}>{sig.status}</div>
                      {sig.rejection_reasons?.length > 0 && (
                        <div className="text-[11px] text-slate-500 max-w-[220px] truncate" title={sig.rejection_reasons.join('; ')}>
                          {sig.rejection_reasons[0]}
                        </div>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        {system_state.operation_mode === 'MANUAL' && sig.status === 'VALID_ENTRY' && (
                          <button
                            type="button"
                            onClick={() => onExecuteManualSignal(sig.symbol)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-emerald-600 hover:bg-emerald-500 text-white rounded transition-colors"
                          >
                            <PlayCircle className="w-3 h-3" />
                            <span>Execute</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => onInspectSymbol(sig.symbol)}
                          className="px-2.5 py-1 text-xs font-medium border border-slate-700 text-slate-200 hover:bg-slate-800 rounded transition-colors"
                        >
                          Inspect
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
