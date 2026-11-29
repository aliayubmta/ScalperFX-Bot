import React, { useState } from 'react';
import { DashboardPayload } from '../types/trading';

interface ExecutionHistoryViewProps {
  data: DashboardPayload;
}

export const ExecutionHistoryView: React.FC<ExecutionHistoryViewProps> = ({ data }) => {
  const [symbolFilter, setSymbolFilter] = useState<string>('ALL');
  const { trades, performance, decision_logs } = data;

  const filteredTrades =
    symbolFilter === 'ALL' ? trades : trades.filter((t) => t.symbol === symbolFilter);

  return (
    <div className="space-y-6">
      {/* Strategy & Asset Class Summary */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-4">
          <div className="text-xs text-slate-400">Overall Win Rate</div>
          <div className="mt-1.5 text-xl font-mono font-semibold text-slate-100 tabular-nums">
            {performance.overall.win_rate_pct.toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            {performance.overall.total_trades} closed trades
          </div>
        </div>

        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-4">
          <div className="text-xs text-slate-400">Overall Profit Factor</div>
          <div className="mt-1.5 text-xl font-mono font-semibold text-sky-400 tabular-nums">
            {performance.overall.profit_factor.toFixed(2)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Avg {performance.overall.avg_r_multiple.toFixed(2)}R · ${performance.overall.expectancy_usd.toFixed(2)}/trade
          </div>
        </div>

        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-4">
          <div className="text-xs text-slate-400">XAUUSD (Gold) Performance</div>
          <div className={`mt-1.5 text-xl font-mono font-semibold tabular-nums ${performance.xauusd.net_pnl_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
            {performance.xauusd.net_pnl_usd >= 0 ? '+' : '-'}${Math.abs(performance.xauusd.net_pnl_usd).toFixed(2)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Win {performance.xauusd.win_rate_pct.toFixed(1)}% · PF {performance.xauusd.profit_factor.toFixed(2)}
          </div>
        </div>

        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-4">
          <div className="text-xs text-slate-400">Forex Majors Performance</div>
          <div className={`mt-1.5 text-xl font-mono font-semibold tabular-nums ${performance.forex_aggregate.net_pnl_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
            {performance.forex_aggregate.net_pnl_usd >= 0 ? '+' : '-'}${Math.abs(performance.forex_aggregate.net_pnl_usd).toFixed(2)}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono">
            Win {performance.forex_aggregate.win_rate_pct.toFixed(1)}% · PF {performance.forex_aggregate.profit_factor.toFixed(2)}
          </div>
        </div>
      </section>

      {/* Performance Per Pair */}
      <section className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h2 className="font-display text-base font-semibold text-slate-100">
            Performance Per Currency Pair &amp; XAUUSD
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-sans">
                <th className="py-2.5 px-4">Symbol</th>
                <th className="py-2.5 px-4">Asset Class</th>
                <th className="py-2.5 px-4 text-right">Trades</th>
                <th className="py-2.5 px-4 text-right">Win Rate</th>
                <th className="py-2.5 px-4 text-right">Profit Factor</th>
                <th className="py-2.5 px-4 text-right">Avg R</th>
                <th className="py-2.5 px-4 text-right">Net PnL</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {performance.per_pair.map((p) => (
                <tr key={p.symbol} className="hover:bg-slate-800/30">
                  <td className="py-2.5 px-4 font-semibold text-slate-100">{p.symbol}</td>
                  <td className="py-2.5 px-4 font-sans text-slate-400">{p.asset_class}</td>
                  <td className="py-2.5 px-4 text-right text-slate-200">{p.trades}</td>
                  <td className="py-2.5 px-4 text-right text-slate-200">{p.win_rate_pct.toFixed(1)}%</td>
                  <td className="py-2.5 px-4 text-right text-sky-400">{p.profit_factor.toFixed(2)}</td>
                  <td className="py-2.5 px-4 text-right text-slate-200">{p.avg_r.toFixed(2)}R</td>
                  <td className={`py-2.5 px-4 text-right font-semibold ${p.net_pnl_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {p.net_pnl_usd >= 0 ? '+' : '-'}${Math.abs(p.net_pnl_usd).toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Trading History Ledger */}
      <section className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-base font-semibold text-slate-100">
            Closed Trading History
          </h2>
          <div className="flex flex-wrap items-center gap-1.5">
            {['ALL', ...Object.keys(data.instruments)].map((sym) => (
              <button
                key={sym}
                type="button"
                onClick={() => setSymbolFilter(sym)}
                className={`px-2.5 py-1 text-xs font-mono rounded transition-colors ${
                  symbolFilter === sym
                    ? 'bg-sky-600 text-white'
                    : 'bg-[#0B0F14] text-slate-400 border border-slate-800 hover:text-slate-200'
                }`}
              >
                {sym}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-sans">
                <th className="py-2.5 px-4">Closed UTC</th>
                <th className="py-2.5 px-4">Ticket</th>
                <th className="py-2.5 px-4">Symbol</th>
                <th className="py-2.5 px-4">Side</th>
                <th className="py-2.5 px-4 text-right">Lots</th>
                <th className="py-2.5 px-4 text-right">Score</th>
                <th className="py-2.5 px-4 text-right">Slippage</th>
                <th className="py-2.5 px-4 text-right">R-Mult</th>
                <th className="py-2.5 px-4">Close Reason</th>
                <th className="py-2.5 px-4 text-right">Net PnL</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filteredTrades.map((tr) => (
                <tr key={tr.id} className="hover:bg-slate-800/30">
                  <td className="py-2.5 px-4 text-slate-400">{tr.closed_at.replace('T', ' ').slice(0, 16)}</td>
                  <td className="py-2.5 px-4 text-slate-400">#{tr.ticket}</td>
                  <td className="py-2.5 px-4 font-semibold text-slate-100">{tr.symbol}</td>
                  <td className={`py-2.5 px-4 font-semibold ${tr.direction === 'BUY' ? 'text-emerald-400' : 'text-red-400'}`}>
                    {tr.direction}
                  </td>
                  <td className="py-2.5 px-4 text-right text-slate-200">{tr.lots.toFixed(2)}</td>
                  <td className="py-2.5 px-4 text-right text-slate-300">{tr.confidence_score.toFixed(1)}</td>
                  <td className="py-2.5 px-4 text-right text-slate-400">{tr.slippage_points.toFixed(1)} pts</td>
                  <td className={`py-2.5 px-4 text-right ${tr.r_multiple >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {tr.r_multiple >= 0 ? '+' : ''}{tr.r_multiple.toFixed(2)}R
                  </td>
                  <td className="py-2.5 px-4 font-sans text-slate-300">{tr.close_reason}</td>
                  <td className={`py-2.5 px-4 text-right font-semibold ${tr.pnl_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {tr.pnl_usd >= 0 ? '+' : '-'}${Math.abs(tr.pnl_usd).toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Decision Audit Logs */}
      <section className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h2 className="font-display text-base font-semibold text-slate-100">
            Decision &amp; Execution Audit Log
          </h2>
        </div>
        <div className="max-h-72 overflow-y-auto divide-y divide-slate-800/70 text-xs font-mono">
          {decision_logs.map((log) => (
            <div key={log.id} className="px-5 py-2.5 flex flex-wrap items-baseline gap-3">
              <span className="text-slate-500">{log.timestamp.replace('T', ' ').slice(0, 19)}</span>
              <span
                className={`font-semibold ${
                  log.level === 'CRITICAL'
                    ? 'text-red-400'
                    : log.level === 'WARN'
                      ? 'text-amber-400'
                      : 'text-sky-400'
                }`}
              >
                {log.level}
              </span>
              <span className="text-slate-300">{log.category}</span>
              <span className="text-slate-400">{log.symbol}</span>
              <span className="font-sans text-slate-200">{log.message}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
