import React, { useEffect, useState } from 'react';
import { Database, RefreshCw } from 'lucide-react';
import { DashboardPayload, FormalQaReport } from '../types/trading';

interface NewsAndRiskViewProps {
  data: DashboardPayload;
  onRefreshNews: () => Promise<void>;
  onCreateBackup: () => Promise<void>;
  onOpenResumeModal: () => void;
  onClearDriftLock: () => Promise<void>;
  onResetConfigBaseline: () => Promise<void>;
}

export const NewsAndRiskView: React.FC<NewsAndRiskViewProps> = ({
  data,
  onRefreshNews,
  onCreateBackup,
  onOpenResumeModal,
  onClearDriftLock,
  onResetConfigBaseline,
}) => {
  const [refreshing, setRefreshing] = useState(false);
  const [backingUp, setBackingUp] = useState(false);
  const [qaReport, setQaReport] = useState<FormalQaReport | null>(null);
  const [loadingQa, setLoadingQa] = useState(false);
  const { news_events, risk_policy, system_state, account, broker_info, backups, effective_risk, config_freeze, live_vs_demo_drift } = data;

  const loadFormalReport = async () => {
    setLoadingQa(true);
    try {
      const resp = await fetch('/api/qa/formal-report');
      if (resp.ok) {
        const json: FormalQaReport = await resp.json();
        setQaReport(json);
      }
    } finally {
      setLoadingQa(false);
    }
  };

  useEffect(() => {
    loadFormalReport();
  }, []);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefreshNews();
    } finally {
      setRefreshing(false);
    }
  };

  const handleBackup = async () => {
    setBackingUp(true);
    try {
      await onCreateBackup();
    } finally {
      setBackingUp(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Independent Risk Guardrails & Safe Operating Mode */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="font-display text-base font-semibold text-slate-100">
                Independent Capital Protection Layer
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Enforced independently by MQL5 RiskGuard and Python risk gates; never overridden by AI score or UI
              </p>
            </div>
            {system_state.emergency_protection_mode && (
              <button
                type="button"
                onClick={onOpenResumeModal}
                className="px-3 py-1.5 text-xs font-medium bg-red-600 hover:bg-red-500 text-white rounded transition-colors whitespace-nowrap shrink-0"
              >
                Authorize Resume
              </button>
            )}
          </div>

          <div className="divide-y divide-slate-800 text-xs font-mono tabular-nums">
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Active Risk Mode</span>
              <span className={effective_risk?.mode === 'LIVE_INITIAL_VALIDATION' ? 'text-amber-300 font-semibold' : 'text-sky-400'}>
                {effective_risk?.mode || system_state.deployment_environment}
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Effective Risk / Trade (Auto-Increase Disabled)</span>
              <span className="text-slate-100">
                {(effective_risk?.risk_per_trade_pct ?? risk_policy.risk_per_trade_pct).toFixed(2)}% / {(effective_risk?.max_risk_per_trade_pct ?? risk_policy.max_risk_per_trade_pct).toFixed(2)}% cap
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Effective Daily Loss Cap (incl. Floating &amp; Costs)</span>
              <span className={system_state.daily_loss_suspended ? 'text-amber-400 font-semibold' : 'text-emerald-400'}>
                {system_state.daily_loss_suspended
                  ? 'SUSPENDED (NEW ENTRIES HALTED)'
                  : `CLEAR (CAP ${(effective_risk?.max_daily_loss_pct ?? risk_policy.max_daily_loss_pct).toFixed(2)}%)`}
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Emergency Protection Mode (6% Max DD)</span>
              <span className={system_state.emergency_protection_mode ? 'text-red-400 font-semibold' : 'text-emerald-400'}>
                {system_state.emergency_protection_mode
                  ? `LOCKED (${account.drawdown_pct.toFixed(2)}% DD)`
                  : `CLEAR (CUR ${account.drawdown_pct.toFixed(2)}% / ${risk_policy.max_account_drawdown_pct}%)`}
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Minimum Risk / Reward &amp; Max Positions</span>
              <span className="text-emerald-400">
                1 : {risk_policy.min_risk_reward_ratio} · {effective_risk?.max_simultaneous_positions ?? risk_policy.max_simultaneous_positions} max pos
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Martingale / Grid / Auto-Increase Risk</span>
              <span className="text-emerald-400">
                {!risk_policy.martingale_enabled && !risk_policy.grid_recovery_enabled ? 'STRICTLY DISABLED' : 'ENABLED'}
              </span>
            </div>
          </div>
        </div>

        {/* Phase 5 Live vs Demo Execution Drift & Config Freeze */}
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="font-display text-base font-semibold text-slate-100">
                Live-vs-Demo Drift Guard &amp; Config Freeze
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Auto-suspends live entries on execution degradation; tracks strategy fingerprint during validation
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {system_state.live_drift_suspended && (
                <button
                  type="button"
                  onClick={onClearDriftLock}
                  className="px-3 py-1.5 text-xs font-medium bg-amber-600 hover:bg-amber-500 text-white rounded transition-colors whitespace-nowrap"
                >
                  Clear Drift Lock
                </button>
              )}
              <button
                type="button"
                onClick={onResetConfigBaseline}
                className="px-3 py-1.5 text-xs font-medium border border-slate-700 text-slate-200 hover:bg-slate-800 rounded transition-colors whitespace-nowrap"
              >
                Reset Freeze Hash
              </button>
            </div>
          </div>

          <div className="divide-y divide-slate-800 text-xs font-mono tabular-nums">
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Strategy Config Integrity</span>
              <span className={config_freeze?.frozen ? 'text-emerald-400' : 'text-amber-400 font-semibold'}>
                {config_freeze?.frozen ? `FROZEN (${config_freeze.hash})` : `MODIFIED (${config_freeze?.hash || '—'})`}
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Demo Baseline Telemetry</span>
              <span className="text-slate-200">
                {live_vs_demo_drift?.demo_baseline.orders ?? 0} orders · {live_vs_demo_drift?.demo_baseline.avg_slippage_points ?? 0} pts slip · {live_vs_demo_drift?.demo_baseline.avg_execution_ms ?? 0} ms
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Live Execution Telemetry</span>
              <span className="text-slate-200">
                {live_vs_demo_drift?.live_actual.orders ?? 0} orders · {live_vs_demo_drift?.live_actual.avg_slippage_points ?? 0} pts slip · {live_vs_demo_drift?.live_actual.rejection_rate_pct ?? 0}% rej
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Execution Drift Status</span>
              <span className={live_vs_demo_drift?.drift_suspended ? 'text-red-400 font-semibold' : 'text-emerald-400'}>
                {live_vs_demo_drift?.drift_suspended
                  ? `SUSPENDED (${live_vs_demo_drift.anomalies.join(', ')})`
                  : 'WITHIN DEMO TOLERANCE'}
              </span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">News API Operating State</span>
              <span className={system_state.news_safe_mode ? 'text-amber-400 font-semibold' : 'text-emerald-400'}>
                {system_state.news_safe_mode ? 'SAFE OPERATING MODE (FALLBACK)' : 'LIVE CALENDAR CONNECTED'}
              </span>
            </div>
            <div className="py-2.5 flex justify-between items-center">
              <span className="text-slate-400 font-sans">Telegram Channel &amp; News Feed</span>
              <div className="flex items-center gap-3">
                <span className={system_state.telegram_configured ? 'text-emerald-400' : 'text-slate-400'}>
                  {system_state.telegram_configured ? 'TG ENV SET' : 'TG UNSET'}
                </span>
                <button
                  type="button"
                  onClick={handleRefresh}
                  disabled={refreshing}
                  className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-sans border border-slate-700 text-slate-200 hover:bg-slate-800 rounded"
                >
                  <RefreshCw className={`w-3 h-3 ${refreshing ? 'animate-spin' : ''}`} />
                  <span>Sync News</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Phase 4 Formal Live-Readiness Report & Acceptance Matrix */}
      <div className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="font-display text-base font-semibold text-slate-100">
              Phase 4 Formal Live-Readiness Report &amp; Acceptance Thresholds
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              High win rate alone never authorizes live trading; all OOS expectancy, Profit Factor, Drawdown &amp; Demo rules must pass
            </p>
          </div>
          <div className="flex items-center gap-3">
            {qaReport && (
              <span className={`text-xs font-mono font-semibold ${qaReport.approved ? 'text-emerald-400' : 'text-amber-400'}`}>
                {qaReport.verdict}
              </span>
            )}
            <button
              type="button"
              onClick={loadFormalReport}
              disabled={loadingQa}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-700 text-slate-200 hover:bg-slate-800 rounded transition-colors whitespace-nowrap"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingQa ? 'animate-spin' : ''}`} />
              <span>{loadingQa ? 'Generating...' : 'Regenerate QA Report'}</span>
            </button>
          </div>
        </div>

        {qaReport && (
          <div className="divide-y divide-slate-800">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-medium">
                    <th className="py-2.5 px-4">Acceptance Criterion</th>
                    <th className="py-2.5 px-4">Threshold</th>
                    <th className="py-2.5 px-4">Measured Actual</th>
                    <th className="py-2.5 px-4 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 tabular-nums">
                  {qaReport.criteria_matrix.map((row) => (
                    <tr key={row.criterion} className="hover:bg-slate-800/30">
                      <td className="py-2.5 px-4 text-slate-200 font-medium">{row.criterion}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-400">{row.threshold}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-200">{row.actual}</td>
                      <td className={`py-2.5 px-4 text-right font-mono font-semibold ${row.passed ? 'text-emerald-400' : 'text-red-400'}`}>
                        {row.passed ? 'PASS' : 'FAIL'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Multi-Instrument Validation Matrix */}
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-sans">
                    <th className="py-2.5 px-4">Instrument</th>
                    <th className="py-2.5 px-4 text-right">Net PnL</th>
                    <th className="py-2.5 px-4 text-right">Val PF</th>
                    <th className="py-2.5 px-4 text-right">OOS PF</th>
                    <th className="py-2.5 px-4 text-right">OOS Exp</th>
                    <th className="py-2.5 px-4 text-right">OOS Sharpe</th>
                    <th className="py-2.5 px-4 text-right">Max DD</th>
                    <th className="py-2.5 px-4 text-right">MC P(6%DD)</th>
                    <th className="py-2.5 px-4 text-right">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {qaReport.instrument_matrix.map((m) => (
                    <tr key={m.symbol} className="hover:bg-slate-800/30">
                      <td className="py-2 px-4 font-semibold text-slate-100">{m.symbol}</td>
                      <td className={`py-2 px-4 text-right ${(m.net_profit_usd ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                        {m.tested ? `$${(m.net_profit_usd ?? 0).toFixed(2)}` : '—'}
                      </td>
                      <td className="py-2 px-4 text-right text-slate-200">{m.tested ? m.validation_pf?.toFixed(2) : '—'}</td>
                      <td className="py-2 px-4 text-right text-sky-400">{m.tested ? m.oos_pf?.toFixed(2) : '—'}</td>
                      <td className="py-2 px-4 text-right text-slate-200">{m.tested ? `$${m.oos_expectancy_usd?.toFixed(2)}` : '—'}</td>
                      <td className="py-2 px-4 text-right text-slate-300">{m.tested ? m.oos_sharpe?.toFixed(2) : '—'}</td>
                      <td className="py-2 px-4 text-right text-amber-300">{m.tested ? `${m.max_dd_pct?.toFixed(2)}%` : '—'}</td>
                      <td className="py-2 px-4 text-right text-slate-300">{m.tested ? `${m.mc_6pct_ruin_prob?.toFixed(2)}%` : '—'}</td>
                      <td className={`py-2 px-4 text-right font-semibold ${m.passed ? 'text-emerald-400' : 'text-amber-400'}`}>
                        {m.tested ? (m.passed ? 'PASS' : 'REVIEW') : 'UNTESTED'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Exness Broker Contract Specs & VPS SQLite Backups */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-4">
          <div>
            <h2 className="font-display text-base font-semibold text-slate-100">
              Exness MT5 Broker &amp; Account Integration
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Auto-detected broker server, Standard account contract specs, deposit currency, and suffix normalization
            </p>
          </div>

          <div className="divide-y divide-slate-800 text-xs font-mono tabular-nums">
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Broker / Server</span>
              <span className="text-slate-100">{broker_info.broker} · {broker_info.server}</span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Account Type / Mode</span>
              <span className="text-slate-100">{broker_info.account_type} · {broker_info.trade_mode}</span>
            </div>
            <div className="py-2.5 flex justify-between">
              <span className="text-slate-400 font-sans">Deposit Currency / Leverage</span>
              <span className="text-slate-100">{broker_info.deposit_currency} · 1:{broker_info.leverage}</span>
            </div>
            <div className="py-2.5 flex justify-between gap-4">
              <span className="text-slate-400 font-sans shrink-0">Verified Symbols ({broker_info.available_symbols.length})</span>
              <span className="text-slate-300 text-right truncate" title={broker_info.available_symbols.join(' · ')}>
                {broker_info.available_symbols.join(' · ')}
              </span>
            </div>
          </div>
        </div>

        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="font-display text-base font-semibold text-slate-100">
                VPS Online SQLite Backups
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Automated 6-hour online SQLite snapshots with 14-file rotation in database/backups/
              </p>
            </div>
            <button
              type="button"
              onClick={handleBackup}
              disabled={backingUp}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-700 text-slate-200 hover:bg-slate-800 rounded transition-colors whitespace-nowrap shrink-0"
            >
              <Database className="w-3.5 h-3.5" />
              <span>{backingUp ? 'Backing Up...' : 'Create DB Backup'}</span>
            </button>
          </div>

          {backups.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-400">
              No backup snapshots created yet. Click Create DB Backup to generate an immediate snapshot.
            </div>
          ) : (
            <div className="divide-y divide-slate-800 text-xs font-mono tabular-nums">
              {backups.map((b) => (
                <div key={b.file} className="py-2 flex items-center justify-between">
                  <span className="text-slate-200">{b.file}</span>
                  <span className="text-slate-400">{(Number(b.size_bytes) / 1024).toFixed(1)} KB</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Phase 6 Daily & Weekly Strategy Performance Reports */}
      {qaReport && (qaReport.daily_reports.length > 0 || qaReport.weekly_reports.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {[
            { title: 'Daily Performance Reports', rows: qaReport.daily_reports.slice(0, 7) },
            { title: 'Weekly Strategy Reports', rows: qaReport.weekly_reports.slice(0, 6) },
          ].map((blk) => (
            <div key={blk.title} className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
              <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
                <h3 className="font-display text-sm font-semibold text-slate-100">{blk.title}</h3>
                <span className={`text-xs font-mono ${qaReport.strategy_degradation.degradation_detected ? 'text-amber-400' : 'text-emerald-400'}`}>
                  Rolling 15 PF: {qaReport.strategy_degradation.profit_factor.toFixed(2)}
                </span>
              </div>
              <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-sans">
                    <th className="py-2 px-4">Period</th>
                    <th className="py-2 px-4 text-right">Trades</th>
                    <th className="py-2 px-4 text-right">PF</th>
                    <th className="py-2 px-4 text-right">Net PnL</th>
                    <th className="py-2 px-4 text-right">Avg R</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {blk.rows.map((r) => (
                    <tr key={r.period} className="hover:bg-slate-800/30">
                      <td className="py-2 px-4 text-slate-200">{r.period}</td>
                      <td className="py-2 px-4 text-right text-slate-300">{r.trades}</td>
                      <td className="py-2 px-4 text-right text-sky-400">{r.profit_factor.toFixed(2)}</td>
                      <td className={`py-2 px-4 text-right ${r.net_pnl_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                        ${r.net_pnl_usd.toFixed(2)}
                      </td>
                      <td className="py-2 px-4 text-right text-slate-300">{r.avg_r.toFixed(2)}R</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {/* Economic Calendar Table */}
      <div className="bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h3 className="font-display text-base font-semibold text-slate-100">
            Economic Calendar &amp; Blackout Alerts
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-medium">
                <th className="py-2.5 px-4">UTC Time</th>
                <th className="py-2.5 px-4">Currency</th>
                <th className="py-2.5 px-4">Impact</th>
                <th className="py-2.5 px-4">Event</th>
                <th className="py-2.5 px-4">Gold Driver</th>
                <th className="py-2.5 px-4 text-right">Forecast / Prev</th>
                <th className="py-2.5 px-4 text-right">Blackout</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 tabular-nums">
              {news_events.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-800/30">
                  <td className="py-2.5 px-4 font-mono text-slate-300">{ev.event_time_utc.replace('T', ' ').slice(0, 16)}</td>
                  <td className="py-2.5 px-4 font-mono font-semibold text-slate-100">{ev.currency}</td>
                  <td
                    className={`py-2.5 px-4 font-mono font-semibold ${
                      ev.impact === 'HIGH'
                        ? 'text-red-400'
                        : ev.impact === 'MEDIUM'
                          ? 'text-amber-400'
                          : 'text-slate-400'
                    }`}
                  >
                    {ev.impact}
                  </td>
                  <td className="py-2.5 px-4 text-slate-200">{ev.title}</td>
                  <td className="py-2.5 px-4 font-mono text-slate-400">{ev.gold_driver_tag}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-300">
                    {ev.forecast || '—'} / {ev.previous || '—'}
                  </td>
                  <td className={`py-2.5 px-4 text-right font-mono font-semibold ${ev.blackout_active ? 'text-red-400' : 'text-emerald-400'}`}>
                    {ev.blackout_active ? 'ACTIVE' : 'CLEAR'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
