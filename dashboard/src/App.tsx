import React, { useCallback, useEffect, useState } from 'react';
import { BacktestLabView } from './components/BacktestLabView';
import { ConnectExnessModal } from './components/ConnectExnessModal';
import { ExecutionHistoryView } from './components/ExecutionHistoryView';
import { MarketAnalysisView } from './components/MarketAnalysisView';
import { NewsAndRiskView } from './components/NewsAndRiskView';
import { OverviewView } from './components/OverviewView';
import { NavTab, SidebarNav } from './components/SidebarNav';
import { SystemDeliverablesView } from './components/SystemDeliverablesView';
import { TopControlBar } from './components/TopControlBar';
import { DashboardPayload } from './types/trading';

export default function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('overview');
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedSymbol, setSelectedSymbol] = useState<string>('XAUUSD');
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Modals
  const [showCloseAllModal, setShowCloseAllModal] = useState<boolean>(false);
  const [showAuthModal, setShowAuthModal] = useState<boolean>(false);
  const [authPhrase, setAuthPhrase] = useState<string>('');
  const [overrideMt5Offline, setOverrideMt5Offline] = useState<boolean>(false);
  const [authError, setAuthError] = useState<string>('');
  const [showResumeModal, setShowResumeModal] = useState<boolean>(false);
  const [resumePhrase, setResumePhrase] = useState<string>('');
  const [resumeError, setResumeError] = useState<string>('');
  const [showConnectMt5Modal, setShowConnectMt5Modal] = useState<boolean>(false);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  };

  const fetchDashboard = useCallback(async () => {
    try {
      const resp = await fetch('/api/dashboard');
      if (!resp.ok) {
        throw new Error(`API ${resp.status}`);
      }
      const json: DashboardPayload = await resp.json();
      setData(json);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach Python trading engine');
    }
  }, []);

  useEffect(() => {
    fetchDashboard();
    const timer = setInterval(fetchDashboard, 5000);
    return () => clearInterval(timer);
  }, [fetchDashboard]);

  const handleBotCommand = async (command: string, extra?: Record<string, string>) => {
    setBusyAction(command);
    try {
      const resp = await fetch('/api/bot/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command, ...(extra || {}) }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        showToast(json.error || `Command ${command} failed`);
      } else {
        showToast(`Command ${command} executed`);
      }
      await fetchDashboard();
    } finally {
      setBusyAction(null);
    }
  };

  const handleClosePosition = async (ticket: number) => {
    setBusyAction(`CLOSE_${ticket}`);
    try {
      const resp = await fetch('/api/positions/close', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket }),
      });
      if (resp.ok) showToast(`Position #${ticket} closed`);
      await fetchDashboard();
    } finally {
      setBusyAction(null);
    }
  };

  const handleExecuteManualSignal = async (symbol: string) => {
    setBusyAction(`EXEC_${symbol}`);
    try {
      const resp = await fetch('/api/signals/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        showToast(json.error || `Execution blocked for ${symbol}`);
      } else {
        showToast(`Opened #${json.ticket} on ${symbol}`);
      }
      await fetchDashboard();
    } finally {
      setBusyAction(null);
    }
  };

  const handleRefreshNews = async () => {
    const resp = await fetch('/api/news/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const json = await resp.json();
    showToast(`News refresh: ${json.status}`);
    await fetchDashboard();
  };

  const handleCreateBackup = async () => {
    const resp = await fetch('/api/system/backup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const json = await resp.json();
    if (resp.ok) {
      showToast(`Backup created: ${json.backup_file}`);
    } else {
      showToast(json.error || 'Backup creation failed');
    }
    await fetchDashboard();
  };

  const handleClearDriftLock = async () => {
    await handleBotCommand('CLEAR_DRIFT_LOCK');
  };

  const handleResetConfigBaseline = async () => {
    const resp = await fetch('/api/qa/reset-config-baseline', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const json = await resp.json();
    if (resp.ok) {
      showToast(`Config freeze baseline reset (${json.hash})`);
    }
    await fetchDashboard();
  };

  const handleConfirmCloseAll = async () => {
    setShowCloseAllModal(false);
    await handleBotCommand('CLOSE_ALL');
  };

  const handleLiveAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError('');
    if (data?.system_state.deployment_environment === 'LIVE_AUTHORIZED') {
      await handleBotCommand('REVERT_DEMO');
      setShowAuthModal(false);
      return;
    }
    const resp = await fetch('/api/bot/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        command: 'AUTHORIZE_LIVE',
        confirmation_phrase: authPhrase,
        override_mt5_offline: overrideMt5Offline,
      }),
    });
    const json = await resp.json();
    if (!resp.ok) {
      setAuthError(json.error || 'Authorization rejected');
      return;
    }
    setAuthPhrase('');
    setOverrideMt5Offline(false);
    setShowAuthModal(false);
    showToast('Live trading gate authorized');
    await fetchDashboard();
  };

  const handleResumeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setResumeError('');
    const resp = await fetch('/api/bot/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        command: 'AUTHORIZE_RESUME',
        confirmation_phrase: resumePhrase,
      }),
    });
    const json = await resp.json();
    if (!resp.ok) {
      setResumeError(json.error || 'Resume authorization rejected');
      return;
    }
    setResumePhrase('');
    setShowResumeModal(false);
    showToast('Emergency Protection Mode cleared; restart bot when ready');
    await fetchDashboard();
  };

  if (!data) {
    return (
      <div className="min-h-screen bg-[#0B0F14] text-slate-200 flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-[#11161D] border border-slate-800 rounded-lg p-6 text-center space-y-2">
          <div className="font-display text-lg font-semibold">AegisQuant MT5 Operations Console</div>
          <div className="text-xs text-slate-400">
            {error ? `Engine connection error: ${error}` : 'Connecting to Python Quantitative Engine & SQLite store...'}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0B0F14] text-slate-100 flex flex-col lg:flex-row">
      <SidebarNav
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        systemState={data.system_state}
        brokerInfo={data.broker_info}
        activeMt5Account={data.active_mt5_account}
        onOpenAuthModal={() => setShowAuthModal(true)}
        onOpenConnectMt5={() => setShowConnectMt5Modal(true)}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        <TopControlBar
          activeTab={activeTab}
          systemState={data.system_state}
          activeMt5Account={data.active_mt5_account}
          busyAction={busyAction}
          onBotCommand={handleBotCommand}
          onConfirmCloseAll={() => setShowCloseAllModal(true)}
          onOpenConnectMt5={() => setShowConnectMt5Modal(true)}
        />

        <main className="flex-1 p-6 max-w-[1600px] w-full mx-auto">
          {data.system_state.emergency_protection_mode && (
            <div className="mb-4 px-4 py-3 bg-red-950/40 border border-red-800 rounded-lg flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs text-red-200">
                <span className="font-semibold">Emergency Protection Mode Active (6% Drawdown Limit):</span> Automated trading is locked until an operator authorizes recovery.
              </div>
              <button
                type="button"
                onClick={() => setShowResumeModal(true)}
                className="px-3 py-1.5 text-xs font-medium bg-red-600 hover:bg-red-500 text-white rounded whitespace-nowrap shrink-0"
              >
                Authorize Resume
              </button>
            </div>
          )}

          {!data.system_state.emergency_protection_mode && data.system_state.daily_loss_suspended && (
            <div className="mb-4 px-4 py-3 bg-amber-950/30 border border-amber-700/70 rounded-lg text-xs text-amber-200">
              <span className="font-semibold">Daily Loss Limit Active ({data.effective_risk?.max_daily_loss_pct ?? 2}% Cap):</span> New trade entries are suspended for today while existing open positions remain protected.
            </div>
          )}

          {data.system_state.live_drift_suspended && (
            <div className="mb-4 px-4 py-3 bg-red-950/40 border border-red-800 rounded-lg flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs text-red-200">
                <span className="font-semibold">Live-vs-Demo Execution Drift Guard Triggered:</span>{' '}
                {data.live_vs_demo_drift?.anomalies.join(', ') || 'Execution costs exceeded Demo baseline.'} New entries suspended.
              </div>
              <button
                type="button"
                onClick={handleClearDriftLock}
                className="px-3 py-1.5 text-xs font-medium bg-amber-600 hover:bg-amber-500 text-white rounded whitespace-nowrap shrink-0"
              >
                Clear Drift Lock
              </button>
            </div>
          )}

          {data.config_freeze?.modified_during_test && (
            <div className="mb-4 px-4 py-3 bg-amber-950/30 border border-amber-700/70 rounded-lg flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs text-amber-200">
                <span className="font-semibold">Strategy Configuration Modified During Validation:</span>{' '}
                Hash changed ({data.config_freeze.baseline_hash} to {data.config_freeze.hash}). Restart Demo validation period before Live promotion.
              </div>
              <button
                type="button"
                onClick={handleResetConfigBaseline}
                className="px-3 py-1.5 text-xs font-medium border border-amber-600 text-amber-200 hover:bg-amber-900/40 rounded whitespace-nowrap shrink-0"
              >
                Restart Validation Window
              </button>
            </div>
          )}

          {toast && (
            <div className="mb-4 px-4 py-2.5 bg-[#11161D] border border-sky-700/60 rounded text-xs font-mono text-sky-200">
              {toast}
            </div>
          )}

          {activeTab === 'overview' && (
            <OverviewView
              data={data}
              onInspectSymbol={(sym) => {
                setSelectedSymbol(sym);
                setActiveTab('analysis');
              }}
              onClosePosition={handleClosePosition}
              onExecuteManualSignal={handleExecuteManualSignal}
            />
          )}

          {activeTab === 'analysis' && (
            <MarketAnalysisView
              selectedSymbol={selectedSymbol}
              instruments={data.instruments}
              onSelectSymbol={setSelectedSymbol}
              onInstrumentAdded={fetchDashboard}
            />
          )}

          {activeTab === 'backtest' && <BacktestLabView instruments={data.instruments} />}

          {activeTab === 'news_risk' && (
            <NewsAndRiskView
              data={data}
              onRefreshNews={handleRefreshNews}
              onCreateBackup={handleCreateBackup}
              onOpenResumeModal={() => setShowResumeModal(true)}
              onClearDriftLock={handleClearDriftLock}
              onResetConfigBaseline={handleResetConfigBaseline}
            />
          )}

          {activeTab === 'history' && <ExecutionHistoryView data={data} />}

          {activeTab === 'deliverables' && (
            <SystemDeliverablesView
              systemState={data.system_state}
              onOpenAuthModal={() => setShowAuthModal(true)}
            />
          )}
        </main>
      </div>

      {/* Emergency Close All Confirmation Modal */}
      {showCloseAllModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="max-w-md w-full bg-[#11161D] border border-red-800 rounded-lg p-6 space-y-4">
            <h3 className="font-display text-lg font-semibold text-red-300">
              Confirm Emergency Close-All
            </h3>
            <p className="text-xs text-slate-300 leading-relaxed">
              This will immediately market-close all open positions ({data.positions.length} active), activate the emergency halt flag, and switch the bot to STOPPED.
            </p>
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowCloseAllModal(false)}
                className="px-4 py-2 text-xs font-medium border border-slate-700 text-slate-300 hover:bg-slate-800 rounded"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmCloseAll}
                className="px-4 py-2 text-xs font-medium bg-red-600 hover:bg-red-500 text-white rounded"
              >
                Close All &amp; Halt Bot
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Emergency Protection Manual Resume Modal */}
      {showResumeModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form
            onSubmit={handleResumeSubmit}
            className="max-w-md w-full bg-[#11161D] border border-red-800 rounded-lg p-6 space-y-4"
          >
            <h3 className="font-display text-lg font-semibold text-red-300">
              Manual Resume After 6% Drawdown Protection
            </h3>
            <p className="text-xs text-slate-300 leading-relaxed">
              Inspect closed trades and current broker equity before clearing Emergency Protection Mode. Type <span className="font-mono text-amber-300">AUTHORIZE-RESUME</span> to unlock restarts.
            </p>
            <input
              type="text"
              value={resumePhrase}
              onChange={(e) => setResumePhrase(e.target.value)}
              placeholder="AUTHORIZE-RESUME"
              className="w-full px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
            />
            {resumeError && <div className="text-xs text-red-400 font-mono">{resumeError}</div>}
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => {
                  setShowResumeModal(false);
                  setResumeError('');
                }}
                className="px-4 py-2 text-xs font-medium border border-slate-700 text-slate-300 hover:bg-slate-800 rounded"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 text-xs font-medium bg-red-600 hover:bg-red-500 text-white rounded"
              >
                Clear Protection Lock
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Demo / Live Authorization Gate Modal with 9-Point Pre-Flight Checklist */}
      {showAuthModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form
            onSubmit={handleLiveAuthSubmit}
            className="max-w-xl w-full bg-[#11161D] border border-slate-700 rounded-lg p-6 space-y-4 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between gap-4">
              <h3 className="font-display text-lg font-semibold text-slate-100">
                {data.system_state.deployment_environment === 'LIVE_AUTHORIZED'
                  ? 'Revert to Demo Safety Lock'
                  : 'Live Deployment Authorization Gate'}
              </h3>
              {data.system_state.deployment_environment !== 'LIVE_AUTHORIZED' && (
                <span className="text-xs font-mono tabular-nums text-slate-400">
                  {data.live_readiness.passed_count} / {data.live_readiness.total_count} checks ready
                </span>
              )}
            </div>

            {data.system_state.deployment_environment === 'LIVE_AUTHORIZED' ? (
              <p className="text-xs text-slate-300 leading-relaxed">
                Revert environment status back to DEMO and re-lock live-money authorization.
              </p>
            ) : (
              <>
                <div className="border border-slate-800 rounded divide-y divide-slate-800 text-xs">
                  {data.live_readiness.checks.map((chk) => (
                    <div key={chk.id} className="px-3 py-2 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="font-medium text-slate-200">{chk.label}</div>
                        <div className="text-[11px] text-slate-400 mt-0.5">{chk.detail}</div>
                      </div>
                      <span
                        className={`font-mono font-semibold shrink-0 ${
                          chk.passed ? 'text-emerald-400' : 'text-amber-400'
                        }`}
                      >
                        {chk.passed ? 'PASS' : 'PENDING'}
                      </span>
                    </div>
                  ))}
                </div>

                {!data.system_state.mt5_connected && (
                  <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={overrideMt5Offline}
                      onChange={(e) => setOverrideMt5Offline(e.target.checked)}
                      className="mt-0.5 accent-sky-500"
                    />
                    <span>
                      Pre-authorize live gate before attaching Windows MT5 Expert Advisor (EA still checks <span className="font-mono">InpAuthorizeLiveTrading</span> independently).
                    </span>
                  </label>
                )}

                <div className="px-3 py-2.5 bg-[#0B0F14] border border-slate-800 rounded text-xs text-slate-300 leading-relaxed">
                  Phase 5 Live Initial Validation Guard: Live mode automatically starts at <span className="font-mono text-emerald-400">0.10%</span> risk per trade, <span className="font-mono text-emerald-400">1.00%</span> daily loss limit, max <span className="font-mono text-emerald-400">2</span> positions, and <span className="font-mono text-slate-200">auto_increase_risk = false</span>. Continuous Live-vs-Demo execution monitoring suspends trading on abnormal slippage or rejections.
                </div>

                <p className="text-xs text-slate-300 leading-relaxed">
                  Type <span className="font-mono text-amber-300">AUTHORIZE-LIVE-TRADING</span> below to unlock the live authorization flag.
                </p>
                <input
                  type="text"
                  value={authPhrase}
                  onChange={(e) => setAuthPhrase(e.target.value)}
                  placeholder="AUTHORIZE-LIVE-TRADING"
                  className="w-full px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                />
                {authError && <div className="text-xs text-red-400 font-mono">{authError}</div>}
              </>
            )}

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => {
                  setShowAuthModal(false);
                  setAuthError('');
                }}
                className="px-4 py-2 text-xs font-medium border border-slate-700 text-slate-300 hover:bg-slate-800 rounded"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 text-xs font-medium bg-sky-600 hover:bg-sky-500 text-white rounded"
              >
                {data.system_state.deployment_environment === 'LIVE_AUTHORIZED'
                  ? 'Revert to Demo'
                  : 'Verify & Authorize'}
              </button>
            </div>
          </form>
        </div>
      )}

      <ConnectExnessModal
        open={showConnectMt5Modal}
        accounts={data.mt5_accounts || []}
        activeAccount={data.active_mt5_account}
        nativeMt5Available={Boolean(data.native_mt5_available)}
        masterKeyConfigured={Boolean(data.master_key_configured)}
        exnessServers={data.exness_servers || []}
        onClose={() => setShowConnectMt5Modal(false)}
        onUpdated={async (msg) => {
          showToast(msg);
          await fetchDashboard();
        }}
      />
    </div>
  );
}
