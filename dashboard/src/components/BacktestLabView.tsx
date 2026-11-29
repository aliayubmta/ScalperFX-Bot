import React, { useEffect, useState } from 'react';
import { Play } from 'lucide-react';
import { BacktestRun, InstrumentProfile } from '../types/trading';

interface BacktestLabViewProps {
  instruments: Record<string, InstrumentProfile>;
}

export const BacktestLabView: React.FC<BacktestLabViewProps> = ({ instruments }) => {
  const [runs, setRuns] = useState<BacktestRun[]>([]);
  const [selectedRunIdx, setSelectedRunIdx] = useState<number>(0);
  const [symbol, setSymbol] = useState<string>('XAUUSD');
  const [minConf, setMinConf] = useState<number>(82);
  const [spreadMult, setSpreadMult] = useState<number>(1.25);
  const [slippagePts, setSlippagePts] = useState<number>(3.0);
  const [mcIters, setMcIters] = useState<number>(1000);
  const [running, setRunning] = useState<boolean>(false);
  const [runningAll, setRunningAll] = useState<boolean>(false);

  const loadRuns = async () => {
    const resp = await fetch('/api/backtests');
    const json = await resp.json();
    if (json.runs) {
      setRuns(json.runs);
      setSelectedRunIdx(0);
    }
  };

  useEffect(() => {
    loadRuns();
  }, []);

  const handleRunBacktest = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    try {
      const resp = await fetch('/api/backtests/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbol,
          min_confidence: minConf,
          spread_multiplier: spreadMult,
          slippage_points: slippagePts,
          monte_carlo_iterations: mcIters,
        }),
      });
      if (resp.ok) {
        await loadRuns();
      }
    } finally {
      setRunning(false);
    }
  };

  const handleRunAllInstruments = async () => {
    setRunningAll(true);
    try {
      const resp = await fetch('/api/backtests/run-all', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          min_confidence: minConf,
          spread_multiplier: spreadMult,
          slippage_points: slippagePts,
          monte_carlo_iterations: Math.min(mcIters, 500),
        }),
      });
      if (resp.ok) {
        await loadRuns();
      }
    } finally {
      setRunningAll(false);
    }
  };

  const activeRun = runs[selectedRunIdx] || null;
  const fanPaths = activeRun?.monte_carlo.fan_paths || [];
  const analytics = activeRun?.metrics.analytics;

  // Monte Carlo Fan Chart Geometry
  const mcW = 680;
  const mcH = 210;
  const padX = 18;
  const padY = 18;
  const allFanVals = fanPaths.flatMap((p) => [p.p5, p.p95]);
  const mcMin = allFanVals.length ? Math.min(...allFanVals) * 0.995 : 95000;
  const mcMax = allFanVals.length ? Math.max(...allFanVals) * 1.005 : 120000;
  const mcSpan = Math.max(mcMax - mcMin, 1);

  const toCoords = (vals: number[]) =>
    vals
      .map((v, idx) => {
        const x = padX + (idx / Math.max(vals.length - 1, 1)) * (mcW - padX * 2);
        const y = mcH - padY - ((v - mcMin) / mcSpan) * (mcH - padY * 2);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');

  const datasetCards = activeRun
    ? [
        { title: 'Full Horizon', data: activeRun.metrics.full },
        { title: 'In-Sample (50%)', data: activeRun.metrics.in_sample },
        ...(activeRun.metrics.validation ? [{ title: 'Validation (25%)', data: activeRun.metrics.validation }] : []),
        { title: 'Out-of-Sample (25%)', data: activeRun.metrics.out_of_sample },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* Configuration Form */}
      <form
        onSubmit={handleRunBacktest}
        className="bg-[#11161D] border border-slate-800 rounded-lg p-5 flex flex-wrap items-end gap-4"
      >
        <div>
          <label className="block text-xs text-slate-400 mb-1">Instrument</label>
          <select
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            className="px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100"
          >
            {Object.keys(instruments).map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1">Min Confidence</label>
          <input
            type="number"
            min={70}
            max={95}
            step={1}
            value={minConf}
            onChange={(e) => setMinConf(Number(e.target.value))}
            className="w-24 px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100"
          />
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1">Variable Spread Mult</label>
          <input
            type="number"
            min={0.8}
            max={2.5}
            step={0.05}
            value={spreadMult}
            onChange={(e) => setSpreadMult(Number(e.target.value))}
            className="w-28 px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100"
          />
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1">Slippage Mean (pts)</label>
          <input
            type="number"
            min={0}
            max={15}
            step={0.5}
            value={slippagePts}
            onChange={(e) => setSlippagePts(Number(e.target.value))}
            className="w-28 px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100"
          />
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1">Monte Carlo Paths</label>
          <input
            type="number"
            min={250}
            max={2000}
            step={250}
            value={mcIters}
            onChange={(e) => setMcIters(Number(e.target.value))}
            className="w-28 px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100"
          />
        </div>

        <button
          type="submit"
          disabled={running || runningAll}
          className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium bg-sky-600 hover:bg-sky-500 disabled:opacity-60 text-white rounded transition-colors whitespace-nowrap"
        >
          <Play className="w-3.5 h-3.5" />
          <span>{running ? 'Running Validation...' : 'Run IS/Val/OOS + 7D Tick'}</span>
        </button>

        <button
          type="button"
          onClick={handleRunAllInstruments}
          disabled={running || runningAll}
          className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium border border-slate-700 text-slate-200 hover:bg-slate-800 disabled:opacity-60 rounded transition-colors whitespace-nowrap"
        >
          <span>{runningAll ? 'Validating All 8...' : 'Validate All 8 Instruments'}</span>
        </button>

        {runs.length > 0 && (
          <div className="ml-auto">
            <label className="block text-xs text-slate-400 mb-1">Saved Validation Reports</label>
            <select
              value={selectedRunIdx}
              onChange={(e) => setSelectedRunIdx(Number(e.target.value))}
              className="px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-200"
            >
              {runs.map((r, i) => (
                <option key={r.id} value={i}>
                  #{r.id} · {r.symbol} · PF {r.metrics.full.profit_factor.toFixed(2)} ({r.created_at.slice(0, 16)})
                </option>
              ))}
            </select>
          </div>
        )}
      </form>

      {!activeRun ? (
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-10 text-center text-sm text-slate-400">
          No validation reports found. Run a historical + Monte Carlo simulation above.
        </div>
      ) : (
        <>
          {/* Three-Way Dataset Split: Full / IS / Validation / OOS */}
          <div className={`grid grid-cols-1 md:grid-cols-2 ${datasetCards.length === 4 ? 'xl:grid-cols-4' : 'xl:grid-cols-3'} gap-4`}>
            {datasetCards.map((blk) => (
              <div key={blk.title} className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-3">
                <div className="text-sm font-display font-semibold text-slate-100">{blk.title}</div>
                <div className="grid grid-cols-2 gap-3 text-xs font-mono tabular-nums">
                  <div>
                    <div className="text-slate-500 font-sans">Profit Factor</div>
                    <div className="mt-0.5 text-base font-semibold text-sky-400">{blk.data.profit_factor.toFixed(2)}</div>
                  </div>
                  <div>
                    <div className="text-slate-500 font-sans">Net Expectancy</div>
                    <div className={`mt-0.5 text-base font-semibold ${blk.data.net_expectancy_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      ${blk.data.net_expectancy_usd.toFixed(2)}
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-500 font-sans">Win Rate / Trades</div>
                    <div className="mt-0.5 text-slate-200">{blk.data.win_rate_pct.toFixed(1)}% · {blk.data.total_trades}</div>
                  </div>
                  <div>
                    <div className="text-slate-500 font-sans">Max Drawdown</div>
                    <div className="mt-0.5 text-amber-300">{blk.data.max_drawdown_pct.toFixed(2)}%</div>
                  </div>
                  <div>
                    <div className="text-slate-500 font-sans">Avg R / Sharpe</div>
                    <div className="mt-0.5 text-slate-200">{blk.data.avg_r_multiple.toFixed(2)}R · {blk.data.sharpe_ratio.toFixed(2)}</div>
                  </div>
                  <div>
                    <div className="text-slate-500 font-sans">Spread / Slippage</div>
                    <div className="mt-0.5 text-slate-300">{blk.data.avg_spread_pts} / {blk.data.avg_slippage_pts} pts</div>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Phase 1: 7-Day Tick Sequence Verification & Cost/News Diagnostics */}
          {(activeRun.metrics.tick_7d || analytics) && (
            <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
              {activeRun.metrics.tick_7d && (
                <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="font-display text-sm font-semibold text-slate-100">
                      7-Day Consecutive Tick Validation
                    </h3>
                    <span className="text-xs font-mono text-emerald-400 tabular-nums">
                      {analytics?.tick_7d_ticks_processed.toLocaleString() || '24,000+'} ticks
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-3 text-xs font-mono tabular-nums pt-1">
                    <div>
                      <div className="text-slate-500 font-sans">Trades / Win Rate</div>
                      <div className="text-slate-200 mt-0.5">
                        {activeRun.metrics.tick_7d.total_trades} · {activeRun.metrics.tick_7d.win_rate_pct.toFixed(1)}%
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-500 font-sans">Profit Factor</div>
                      <div className="text-sky-400 mt-0.5">{activeRun.metrics.tick_7d.profit_factor.toFixed(2)}</div>
                    </div>
                    <div>
                      <div className="text-slate-500 font-sans">Net Profit (After Costs)</div>
                      <div className="text-emerald-400 mt-0.5">${activeRun.metrics.tick_7d.net_profit_usd.toFixed(2)}</div>
                    </div>
                    <div>
                      <div className="text-slate-500 font-sans">Max DD (110ms Delay)</div>
                      <div className="text-amber-300 mt-0.5">{activeRun.metrics.tick_7d.max_drawdown_pct.toFixed(2)}%</div>
                    </div>
                  </div>
                </div>
              )}

              {analytics && (
                <div className="xl:col-span-2 bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-display text-sm font-semibold text-slate-100">
                      Phase 1 Execution, Historical News Filter &amp; Data Provenance
                    </h3>
                    <span className="text-xs font-mono text-slate-400">{analytics.data_source}</span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs font-mono tabular-nums pt-1">
                    <div>
                      <div className="text-slate-500 font-sans">Horizon Tested</div>
                      <div className="text-slate-100 mt-0.5">{analytics.days_covered} days</div>
                    </div>
                    <div>
                      <div className="text-slate-500 font-sans">Execution Delay</div>
                      <div className="text-slate-100 mt-0.5">{analytics.execution_delay_ms} ms</div>
                    </div>
                    <div>
                      <div className="text-slate-500 font-sans">News-Filtered Setups</div>
                      <div className="text-amber-300 mt-0.5">{analytics.news_filtered_setups} blocked</div>
                    </div>
                    <div>
                      <div className="text-slate-500 font-sans">Spread-Filtered Setups</div>
                      <div className="text-slate-200 mt-0.5">{analytics.spread_filtered_setups} blocked</div>
                    </div>
                  </div>
                  <div className="text-xs text-slate-400 pt-1">
                    Profitable regimes: <span className="font-mono text-emerald-400">{analytics.profitable_conditions.join(', ') || 'None'}</span>
                    {' · '}
                    Unprofitable regimes: <span className="font-mono text-amber-300">{analytics.unprofitable_conditions.join(', ') || 'None'}</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* BUY vs SELL, Sessions & Market Conditions Tables */}
          {analytics && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {[
                { title: 'BUY vs SELL Operations', rows: analytics.buy_vs_sell },
                { title: 'Market Sessions (UTC)', rows: analytics.sessions },
                { title: 'Market Conditions (Regimes)', rows: analytics.market_conditions },
              ].map((section) => (
                <div key={section.title} className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-800">
                    <h3 className="font-display text-sm font-semibold text-slate-100">{section.title}</h3>
                  </div>
                  <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400 font-sans">
                        <th className="py-2 px-3">Segment</th>
                        <th className="py-2 px-3 text-right">Trades</th>
                        <th className="py-2 px-3 text-right">PF</th>
                        <th className="py-2 px-3 text-right">Net PnL</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {section.rows.map((row) => (
                        <tr key={row.label} className="hover:bg-slate-800/30">
                          <td className="py-2 px-3 text-slate-200">{row.label}</td>
                          <td className="py-2 px-3 text-right text-slate-300">{row.trades}</td>
                          <td className="py-2 px-3 text-right text-sky-400">{row.profit_factor.toFixed(2)}</td>
                          <td className={`py-2 px-3 text-right ${row.net_pnl_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                            ${row.net_pnl_usd.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          )}

          {/* Monte Carlo Fan Chart & Risk-of-Ruin Stats */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <div className="xl:col-span-2 bg-[#11161D] border border-slate-800 rounded-lg p-5">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h2 className="font-display text-base font-semibold text-slate-100">
                    Monte Carlo Bootstrap Fan ({activeRun.monte_carlo.iterations} Permutations)
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    5th / 25th / 50th (Median) / 75th / 95th percentile equity bands
                  </p>
                </div>
                <span className="text-xs font-mono text-emerald-400">
                  P(DD ≥ 6%): {activeRun.monte_carlo.ruin_6pct_dd_prob.toFixed(2)}%
                </span>
              </div>

              <svg viewBox={`0 0 ${mcW} ${mcH}`} className="w-full h-52 bg-[#0B0F14] rounded border border-slate-800/80">
                {fanPaths.length > 1 && (
                  <>
                    <polyline fill="none" stroke="#334155" strokeWidth="1.2" strokeDasharray="3 3" points={toCoords(fanPaths.map((p) => p.p5))} />
                    <polyline fill="none" stroke="#475569" strokeWidth="1.4" points={toCoords(fanPaths.map((p) => p.p25))} />
                    <polyline fill="none" stroke="#38BDF8" strokeWidth="2.4" points={toCoords(fanPaths.map((p) => p.p50))} />
                    <polyline fill="none" stroke="#475569" strokeWidth="1.4" points={toCoords(fanPaths.map((p) => p.p75))} />
                    <polyline fill="none" stroke="#10B981" strokeWidth="1.4" strokeDasharray="3 3" points={toCoords(fanPaths.map((p) => p.p95))} />
                  </>
                )}
              </svg>
            </div>

            <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-3">
              <h3 className="font-display text-base font-semibold text-slate-100">
                Tail Risk &amp; Confidence Bounds
              </h3>
              <div className="divide-y divide-slate-800 text-xs font-mono tabular-nums">
                <div className="py-2.5 flex justify-between">
                  <span className="text-slate-400 font-sans">95th Percentile Equity</span>
                  <span className="text-emerald-400">${activeRun.monte_carlo.p95_final_equity.toLocaleString()}</span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-slate-400 font-sans">Median (p50) Equity</span>
                  <span className="text-sky-400">${activeRun.monte_carlo.median_final_equity.toLocaleString()}</span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-slate-400 font-sans">5th Percentile (Stress)</span>
                  <span className="text-amber-300">${activeRun.monte_carlo.p5_final_equity.toLocaleString()}</span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-slate-400 font-sans">95th Pct Max Drawdown</span>
                  <span className="text-amber-300">{activeRun.monte_carlo.p95_max_dd_pct.toFixed(2)}%</span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-slate-400 font-sans">Breach 6% Cap Prob</span>
                  <span className="text-emerald-400">{activeRun.monte_carlo.ruin_6pct_dd_prob.toFixed(2)}%</span>
                </div>
              </div>
            </div>
          </div>

          {/* Walk-Forward Validation Table */}
          <div className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-800">
              <h3 className="font-display text-base font-semibold text-slate-100">
                Walk-Forward Fold Validation ({activeRun.symbol})
              </h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-sans">
                    <th className="py-2.5 px-4">Fold</th>
                    <th className="py-2.5 px-4 text-right">Bars</th>
                    <th className="py-2.5 px-4 text-right">Trades</th>
                    <th className="py-2.5 px-4 text-right">Win Rate</th>
                    <th className="py-2.5 px-4 text-right">Profit Factor</th>
                    <th className="py-2.5 px-4 text-right">Expectancy</th>
                    <th className="py-2.5 px-4 text-right">Net Return</th>
                    <th className="py-2.5 px-4 text-right">Max Drawdown</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {activeRun.walk_forward.map((wf) => (
                    <tr key={wf.fold} className="hover:bg-slate-800/30">
                      <td className="py-2.5 px-4 text-slate-200">Fold {wf.fold}</td>
                      <td className="py-2.5 px-4 text-right text-slate-400">{wf.bars}</td>
                      <td className="py-2.5 px-4 text-right text-slate-200">{wf.trades}</td>
                      <td className="py-2.5 px-4 text-right text-slate-200">{wf.win_rate_pct.toFixed(1)}%</td>
                      <td className="py-2.5 px-4 text-right text-sky-400">{wf.profit_factor.toFixed(2)}</td>
                      <td className="py-2.5 px-4 text-right text-emerald-400">${wf.expectancy_usd.toFixed(2)}</td>
                      <td className="py-2.5 px-4 text-right text-emerald-400">+{wf.net_return_pct.toFixed(2)}%</td>
                      <td className="py-2.5 px-4 text-right text-amber-300">{wf.max_dd_pct.toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
