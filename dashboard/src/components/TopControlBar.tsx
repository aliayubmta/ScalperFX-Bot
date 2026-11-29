import React from 'react';
import { OctagonAlert, Pause, Play, PlugZap, RefreshCw, Square } from 'lucide-react';
import { Mt5AccountProfile, SystemState } from '../types/trading';
import { NavTab } from './SidebarNav';

interface TopControlBarProps {
  activeTab: NavTab;
  systemState: SystemState;
  activeMt5Account?: Mt5AccountProfile | null;
  busyAction: string | null;
  onBotCommand: (command: string, extra?: Record<string, string>) => void;
  onConfirmCloseAll: () => void;
  onOpenConnectMt5: () => void;
}

const TAB_TITLES: Record<NavTab, string> = {
  overview: 'Operations Desk / Overview',
  analysis: 'Analysis / Multi-Timeframe & SMC',
  backtest: 'Validation / Backtest & Monte Carlo',
  news_risk: 'Protection / News & Risk Guard',
  history: 'Audit / Execution Ledger',
  deliverables: 'System / MT5 Source & Docs',
};

export const TopControlBar: React.FC<TopControlBarProps> = ({
  activeTab,
  systemState,
  activeMt5Account,
  busyAction,
  onBotCommand,
  onConfirmCloseAll,
  onOpenConnectMt5,
}) => {
  const status = systemState.bot_status;
  const opMode = systemState.operation_mode;

  return (
    <header className="border-b border-slate-800 bg-[#0E131A] px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
      <div className="flex items-center gap-3 min-w-0">
        <span className="text-sm font-medium text-slate-200 whitespace-nowrap truncate">
          {TAB_TITLES[activeTab]}
        </span>
        <span className="text-slate-600" aria-hidden="true">/</span>
        <span
          className={`text-xs font-mono font-medium whitespace-nowrap ${
            systemState.emergency_halt
              ? 'text-red-400'
              : status === 'RUNNING'
                ? 'text-emerald-400'
                : status === 'PAUSED'
                  ? 'text-amber-400'
                  : 'text-slate-400'
          }`}
        >
          {systemState.emergency_halt ? 'HALTED' : status}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 shrink-0">
        <button
          type="button"
          onClick={onOpenConnectMt5}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 ${
            systemState.mt5_connected
              ? 'border-emerald-700/70 bg-emerald-950/40 text-emerald-200 hover:bg-emerald-900/50'
              : 'border-sky-600/80 bg-sky-950/50 text-sky-200 hover:bg-sky-900/60'
          }`}
        >
          <PlugZap className="w-3.5 h-3.5" />
          <span>
            {activeMt5Account
              ? `Exness: ${activeMt5Account.mt5_login}`
              : 'Connect Exness MT5'}
          </span>
        </button>

        {/* Operation Mode Selector */}
        <div className="flex items-center p-0.5 bg-[#0B0F14] border border-slate-800 rounded-md">
          <button
            type="button"
            disabled={busyAction !== null}
            onClick={() => onBotCommand('SET_MODE', { mode: 'AUTOMATIC' })}
            className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
              opMode === 'AUTOMATIC'
                ? 'bg-slate-800 text-slate-100'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Automatic
          </button>
          <button
            type="button"
            disabled={busyAction !== null}
            onClick={() => onBotCommand('SET_MODE', { mode: 'MANUAL' })}
            className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
              opMode === 'MANUAL'
                ? 'bg-slate-800 text-slate-100'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Manual
          </button>
        </div>

        {/* Bot Lifecycle Controls */}
        <button
          type="button"
          disabled={busyAction !== null}
          onClick={() => onBotCommand('START')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 ${
            status === 'RUNNING' && !systemState.emergency_halt
              ? 'bg-emerald-600/20 border-emerald-600/50 text-emerald-300'
              : 'bg-sky-600 border-sky-500 text-white hover:bg-sky-500'
          }`}
        >
          <Play className="w-3.5 h-3.5" />
          <span>Start Bot</span>
        </button>

        <button
          type="button"
          disabled={busyAction !== null}
          onClick={() => onBotCommand('PAUSE')}
          className={`inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 ${
            status === 'PAUSED'
              ? 'bg-amber-600/20 border-amber-500/50 text-amber-300'
              : 'border-slate-700 text-slate-300 hover:bg-slate-800'
          }`}
        >
          <Pause className="w-3.5 h-3.5" />
          <span>Pause Bot</span>
        </button>

        <button
          type="button"
          disabled={busyAction !== null}
          onClick={() => onBotCommand('STOP')}
          className={`inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 ${
            status === 'STOPPED'
              ? 'bg-slate-800 border-slate-600 text-slate-200'
              : 'border-slate-700 text-slate-300 hover:bg-slate-800'
          }`}
        >
          <Square className="w-3.5 h-3.5" />
          <span>Stop Bot</span>
        </button>

        <button
          type="button"
          disabled={busyAction !== null}
          onClick={() => onBotCommand('SCAN_NOW')}
          className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-md border border-slate-700 text-slate-300 hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busyAction === 'SCAN_NOW' ? 'animate-spin' : ''}`} />
          <span>Scan Markets</span>
        </button>

        <button
          type="button"
          disabled={busyAction !== null}
          onClick={onConfirmCloseAll}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border border-red-800 bg-red-950/60 text-red-200 hover:bg-red-900/70 transition-colors whitespace-nowrap shrink-0"
        >
          <OctagonAlert className="w-3.5 h-3.5" />
          <span>Close All Trades</span>
        </button>
      </div>
    </header>
  );
};
