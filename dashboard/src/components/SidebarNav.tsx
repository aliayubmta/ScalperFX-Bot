import React from 'react';
import {
  Activity,
  BarChart3,
  BookOpenCheck,
  CandlestickChart,
  FolderCode,
  PlugZap,
  ShieldAlert,
} from 'lucide-react';
import { BrokerInfo, Mt5AccountProfile, SystemState } from '../types/trading';

export type NavTab =
  | 'overview'
  | 'analysis'
  | 'backtest'
  | 'news_risk'
  | 'history'
  | 'deliverables';

interface SidebarNavProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  systemState: SystemState;
  brokerInfo: BrokerInfo;
  activeMt5Account?: Mt5AccountProfile | null;
  onOpenAuthModal: () => void;
  onOpenConnectMt5: () => void;
}

const NAV_ITEMS: { id: NavTab; label: string; icon: React.FC<{ className?: string }> }[] = [
  { id: 'overview', label: 'Operations Desk', icon: Activity },
  { id: 'analysis', label: 'MTF & SMC Analysis', icon: CandlestickChart },
  { id: 'backtest', label: 'Validation Lab', icon: BarChart3 },
  { id: 'news_risk', label: 'News & Risk Guard', icon: ShieldAlert },
  { id: 'history', label: 'Execution Ledger', icon: BookOpenCheck },
  { id: 'deliverables', label: 'MT5 Source & Docs', icon: FolderCode },
];

export const SidebarNav: React.FC<SidebarNavProps> = ({
  activeTab,
  onSelectTab,
  systemState,
  brokerInfo,
  activeMt5Account,
  onOpenAuthModal,
  onOpenConnectMt5,
}) => {
  const isLive = systemState.deployment_environment === 'LIVE_AUTHORIZED';

  return (
    <aside className="w-full lg:w-60 shrink-0 border-b lg:border-b-0 lg:border-r border-slate-800 bg-[#0E131A] flex flex-col justify-between">
      <div>
        <div className="px-5 py-5 border-b border-slate-800">
          <div className="font-display text-lg font-semibold tracking-tight text-slate-100 whitespace-nowrap">
            AegisQuant MT5
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Exness Forex &amp; Gold Desk
          </div>
        </div>

        <nav className="p-3 space-y-1" aria-label="Primary sections">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 text-sm font-medium rounded-md transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-slate-800/90 text-slate-100'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-sky-400' : 'text-slate-500'}`} />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="p-4 border-t border-slate-800 space-y-3 text-xs">
        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-slate-400">
            <span>Environment</span>
            <span className={`font-mono font-medium ${isLive ? 'text-amber-400' : 'text-emerald-400'}`}>
              {isLive ? 'LIVE AUTHORIZED' : 'DEMO ACCOUNT'}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400 gap-2">
            <span className="shrink-0">Exness Profile</span>
            <span className="font-mono text-slate-200 truncate" title={`${brokerInfo.server} · ${brokerInfo.account_type}`}>
              {brokerInfo.account_type} · {brokerInfo.deposit_currency}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400">
            <span>MT5 Bridge</span>
            <span className={`font-mono ${systemState.mt5_connected ? 'text-emerald-400' : 'text-slate-300'}`}>
              {systemState.mt5_connected ? 'MT5 LIVE' : 'SIM STREAM'}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400">
            <span>News Feed</span>
            <span className={`font-mono ${systemState.news_safe_mode ? 'text-amber-400' : 'text-emerald-400'}`}>
              {systemState.news_safe_mode ? 'SAFE MODE' : 'ACTIVE'}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400">
            <span>Telegram Alerts</span>
            <span className={`font-mono ${systemState.telegram_configured ? 'text-emerald-400' : 'text-slate-400'}`}>
              {systemState.telegram_configured ? 'ARMED (ENV)' : 'UNSET'}
            </span>
          </div>
          {(systemState.daily_loss_suspended || systemState.emergency_protection_mode) && (
            <div className="flex items-center justify-between text-slate-400">
              <span>Risk Lock</span>
              <span className={`font-mono font-semibold ${systemState.emergency_protection_mode ? 'text-red-400' : 'text-amber-400'}`}>
                {systemState.emergency_protection_mode ? '6% PROTECT' : '2% DAILY CAP'}
              </span>
            </div>
          )}
        </div>

        <div className="space-y-2 pt-1">
          <button
            type="button"
            onClick={onOpenConnectMt5}
            className="w-full py-2 px-3 text-xs font-medium rounded-md bg-sky-600 hover:bg-sky-500 text-white transition-colors whitespace-nowrap flex items-center justify-center gap-1.5"
          >
            <PlugZap className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">
              {activeMt5Account ? `Exness: ${activeMt5Account.label}` : 'Connect Exness MT5'}
            </span>
          </button>
          <button
            type="button"
            onClick={onOpenAuthModal}
            className="w-full py-2 px-3 text-xs font-medium rounded-md border border-slate-700 text-slate-200 hover:bg-slate-800 transition-colors whitespace-nowrap"
          >
            {isLive ? 'Revert to Demo Lock' : 'Live Deployment Gate'}
          </button>
        </div>
      </div>
    </aside>
  );
};
