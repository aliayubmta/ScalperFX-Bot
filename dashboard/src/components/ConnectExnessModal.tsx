import React, { useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  Eye,
  EyeOff,
  KeyRound,
  PlugZap,
  RefreshCw,
  Trash2,
  UserCheck,
  X,
} from 'lucide-react';
import { Mt5AccountProfile } from '../types/trading';

interface ConnectExnessModalProps {
  open: boolean;
  accounts: Mt5AccountProfile[];
  activeAccount?: Mt5AccountProfile | null;
  nativeMt5Available: boolean;
  masterKeyConfigured: boolean;
  exnessServers: string[];
  onClose: () => void;
  onUpdated: (toastMessage: string) => Promise<void> | void;
}

interface IssuedCredentials {
  account: Mt5AccountProfile;
  bridge_token: string;
  preset_filename: string;
  preset_content: string;
  message: string;
  connected: boolean;
}

const DEFAULT_SERVERS = [
  'Exness-MT5Trial',
  'Exness-MT5Trial2',
  'Exness-MT5Trial3',
  'Exness-MT5Trial4',
  'Exness-MT5Trial5',
  'Exness-MT5Trial6',
  'Exness-MT5Trial7',
  'Exness-MT5Trial8',
  'Exness-MT5Trial9',
  'Exness-MT5Trial10',
  'Exness-MT5Trial11',
  'Exness-MT5Trial12',
  'Exness-MT5Real',
  'Exness-MT5Real2',
  'Exness-MT5Real3',
  'Exness-MT5Real4',
  'Exness-MT5Real5',
  'Exness-MT5Real6',
  'Exness-MT5Real7',
  'Exness-MT5Real8',
  'Exness-MT5Real9',
  'Exness-MT5Real10',
];

export const ConnectExnessModal: React.FC<ConnectExnessModalProps> = ({
  open,
  accounts,
  nativeMt5Available,
  masterKeyConfigured,
  exnessServers,
  onClose,
  onUpdated,
}) => {
  const serverOptions = exnessServers.length > 0 ? exnessServers : DEFAULT_SERVERS;

  const [label, setLabel] = useState<string>('');
  const [mt5Login, setMt5Login] = useState<string>('');
  const [server, setServer] = useState<string>(serverOptions[0]);
  const [customServer, setCustomServer] = useState<boolean>(false);
  const [accountType, setAccountType] = useState<'Standard' | 'Pro' | 'Raw' | 'Zero'>('Standard');
  const [environment, setEnvironment] = useState<'DEMO' | 'LIVE'>('DEMO');
  const [connectionMode, setConnectionMode] = useState<'EA_BRIDGE' | 'WINDOWS_DIRECT'>('EA_BRIDGE');
  const [password, setPassword] = useState<string>('');
  const [showPassword, setShowPassword] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>('');
  const [issued, setIssued] = useState<IssuedCredentials | null>(null);
  const [revealToken, setRevealToken] = useState<boolean>(false);
  const [copiedToken, setCopiedToken] = useState<boolean>(false);

  useEffect(() => {
    if (!open) {
      setErrorMsg('');
      setPassword('');
      setShowPassword(false);
    }
  }, [open]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setSubmitting(true);
    try {
      const resp = await fetch('/api/mt5/accounts/connect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          label: label.trim(),
          mt5_login: mt5Login.trim(),
          server: server.trim(),
          account_type: accountType,
          environment,
          connection_mode: connectionMode,
          password,
        }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        setErrorMsg(json.error || 'Unable to register Exness MT5 account.');
        return;
      }
      setPassword('');
      setIssued({
        account: json.account,
        bridge_token: json.bridge_token,
        preset_filename: json.preset_filename,
        preset_content: json.preset_content,
        message: json.message,
        connected: Boolean(json.connected),
      });
      setRevealToken(false);
      await onUpdated(
        json.connected
          ? `Connected Exness MT5 account ${json.account.mt5_login}`
          : `Saved Exness profile '${json.account.label}' — load .set preset in MT5`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Network error connecting Exness account');
    } finally {
      setSubmitting(false);
    }
  };

  const handleActivate = async (acc: Mt5AccountProfile) => {
    setBusyId(acc.id);
    setErrorMsg('');
    try {
      const resp = await fetch('/api/mt5/accounts/activate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account_id: acc.id }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        setErrorMsg(json.error || 'Failed to switch active account.');
        return;
      }
      await onUpdated(json.message || `Switched to ${acc.label}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleRotateToken = async (acc: Mt5AccountProfile) => {
    setBusyId(acc.id);
    setErrorMsg('');
    try {
      const resp = await fetch('/api/mt5/accounts/rotate-token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account_id: acc.id }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        setErrorMsg(json.error || 'Failed to rotate bridge token.');
        return;
      }
      setIssued({
        account: json.account,
        bridge_token: json.bridge_token,
        preset_filename: json.preset_filename,
        preset_content: json.preset_content,
        message: `Generated a new unique bridge token for ${acc.label}. Load the updated .set preset into MetaTrader 5.`,
        connected: false,
      });
      setRevealToken(false);
      await onUpdated(`Rotated bridge token for ${acc.label}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (acc: Mt5AccountProfile) => {
    setBusyId(acc.id);
    setErrorMsg('');
    try {
      const resp = await fetch('/api/mt5/accounts/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account_id: acc.id }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        setErrorMsg(json.error || 'Failed to remove account.');
        return;
      }
      if (issued?.account.id === acc.id) {
        setIssued(null);
      }
      await onUpdated(`Removed Exness profile '${acc.label}'`);
    } finally {
      setBusyId(null);
    }
  };

  const handleDownloadPreset = () => {
    if (!issued) return;
    const blob = new Blob([issued.preset_content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = issued.preset_filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleCopyToken = async () => {
    if (!issued) return;
    try {
      await navigator.clipboard.writeText(issued.bridge_token);
      setCopiedToken(true);
      setTimeout(() => setCopiedToken(false), 2000);
    } catch {
      setRevealToken(true);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
      <div className="max-w-4xl w-full bg-[#11161D] border border-slate-700 rounded-lg shadow-2xl max-h-[92vh] overflow-y-auto">
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5 min-w-0">
            <PlugZap className="w-4 h-4 text-sky-400 shrink-0" />
            <div className="min-w-0">
              <h3 className="font-display text-base font-semibold text-slate-100 truncate">
                Connect Exness MT5 Account
              </h3>
              <p className="text-xs text-slate-400">
                Multi-user Exness credential manager — connect your Demo or Live MT5 account or switch active trader profiles
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Column: Credential Form */}
          <form onSubmit={handleSubmit} className="lg:col-span-7 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">
                  Trader / Profile Name
                </label>
                <input
                  type="text"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="e.g. Alex Standard Demo"
                  maxLength={48}
                  className="w-full px-3 py-2 text-xs bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">
                  Exness MT5 Login ID <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  required
                  inputMode="numeric"
                  value={mt5Login}
                  onChange={(e) => setMt5Login(e.target.value.replace(/[^\d]/g, ''))}
                  placeholder="e.g. 123456789"
                  className="w-full px-3 py-2 text-xs font-mono tabular-nums bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              <div className="sm:col-span-2">
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-[11px] font-medium text-slate-300">
                    Exness Trading Server <span className="text-red-400">*</span>
                  </label>
                  <button
                    type="button"
                    onClick={() => setCustomServer((v) => !v)}
                    className="text-[11px] text-sky-400 hover:text-sky-300"
                  >
                    {customServer ? 'Use server list' : 'Type custom server'}
                  </button>
                </div>
                {customServer ? (
                  <input
                    type="text"
                    required
                    value={server}
                    onChange={(e) => setServer(e.target.value)}
                    placeholder="Exness-MT5Trial8"
                    className="w-full px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                  />
                ) : (
                  <select
                    value={serverOptions.includes(server) ? server : serverOptions[0]}
                    onChange={(e) => setServer(e.target.value)}
                    className="w-full px-3 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                  >
                    {serverOptions.map((srv) => (
                      <option key={srv} value={srv}>
                        {srv}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">
                  Account Type
                </label>
                <select
                  value={accountType}
                  onChange={(e) => setAccountType(e.target.value as 'Standard' | 'Pro' | 'Raw' | 'Zero')}
                  className="w-full px-3 py-2 text-xs bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                >
                  <option value="Standard">Standard</option>
                  <option value="Pro">Pro</option>
                  <option value="Raw">Raw</option>
                  <option value="Zero">Zero</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">
                  Account Environment
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {(['DEMO', 'LIVE'] as const).map((env) => (
                    <button
                      key={env}
                      type="button"
                      onClick={() => setEnvironment(env)}
                      className={`py-2 text-xs font-mono font-medium rounded border transition-colors ${
                        environment === env
                          ? env === 'LIVE'
                            ? 'bg-amber-950/50 border-amber-600 text-amber-300'
                            : 'bg-sky-950/60 border-sky-500 text-sky-200'
                          : 'bg-[#0B0F14] border-slate-800 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {env}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">
                  Connection Mode
                </label>
                <select
                  value={connectionMode}
                  onChange={(e) => setConnectionMode(e.target.value as 'EA_BRIDGE' | 'WINDOWS_DIRECT')}
                  className="w-full px-3 py-2 text-xs bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                >
                  <option value="EA_BRIDGE">MT5 EA Bridge (Any PC / VPS)</option>
                  <option value="WINDOWS_DIRECT">Direct Windows Terminal Login</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1">
                MT5 Trading Password{' '}
                <span className="text-slate-500 font-normal">
                  {connectionMode === 'WINDOWS_DIRECT' ? '(Required for direct terminal auth)' : '(Optional when using EA Bridge)'}
                </span>
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required={connectionMode === 'WINDOWS_DIRECT'}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Encrypted server-side; never displayed again"
                  className="w-full pl-3 pr-10 py-2 text-xs font-mono bg-[#0B0F14] border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-sky-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                >
                  {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">
                Your MT5 password is write-only encrypted on the backend and never exposed in logs or API responses.
                {!masterKeyConfigured && ' Set AEGIS_MASTER_KEY in server secrets for persistent password decryption across restarts.'}
              </p>
            </div>

            {connectionMode === 'WINDOWS_DIRECT' && !nativeMt5Available && (
              <div className="px-3 py-2.5 bg-amber-950/30 border border-amber-800/70 rounded text-[11px] text-amber-200 leading-relaxed">
                This server is running on Linux, where MetaTrader 5 native desktop terminal login is unavailable. Submitting will still save your profile and generate a one-click <span className="font-mono">.set</span> Bridge Preset so your Windows/Mac Exness MT5 terminal can connect immediately.
              </div>
            )}

            {environment === 'LIVE' && (
              <div className="px-3 py-2.5 bg-amber-950/30 border border-amber-800/70 rounded text-[11px] text-amber-200 leading-relaxed">
                Live accounts still require unlocking the Live Deployment Gate before real-money orders execute (starting in 0.10% Initial Validation Mode).
              </div>
            )}

            {errorMsg && (
              <div className="px-3 py-2 bg-red-950/40 border border-red-800 rounded text-xs font-mono text-red-300">
                {errorMsg}
              </div>
            )}

            <div className="flex items-center justify-end gap-3 pt-1">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 text-xs font-medium border border-slate-700 text-slate-300 hover:bg-slate-800 rounded"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white rounded"
              >
                <PlugZap className="w-3.5 h-3.5" />
                <span>{submitting ? 'Connecting...' : 'Connect Exness Account'}</span>
              </button>
            </div>

            {/* One-Time Bridge Token & .set Preset Card */}
            {issued && (
              <div className="mt-4 p-4 bg-[#0B0F14] border border-emerald-800/70 rounded-lg space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-semibold text-emerald-300">
                    <KeyRound className="w-4 h-4 shrink-0" />
                    <span>
                      Connection Ready: {issued.account.label} ({issued.account.mt5_login})
                    </span>
                  </div>
                  <span className="text-[11px] font-mono text-slate-400">
                    {issued.account.server}
                  </span>
                </div>

                <p className="text-xs text-slate-300 leading-relaxed">{issued.message}</p>

                <div className="space-y-1.5">
                  <div className="text-[11px] text-slate-400">
                    Unique Per-User EA Bridge Token (shown once — save or download preset):
                  </div>
                  <div className="flex items-center gap-2">
                    <code className="flex-1 px-2.5 py-1.5 bg-[#11161D] border border-slate-800 rounded text-[11px] font-mono text-sky-300 overflow-x-auto">
                      {revealToken ? issued.bridge_token : `${issued.bridge_token.slice(0, 12)}••••••••••••••••••••`}
                    </code>
                    <button
                      type="button"
                      onClick={() => setRevealToken((v) => !v)}
                      className="px-2.5 py-1.5 text-[11px] border border-slate-700 text-slate-300 hover:bg-slate-800 rounded"
                    >
                      {revealToken ? 'Hide' : 'Reveal'}
                    </button>
                    <button
                      type="button"
                      onClick={handleCopyToken}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] border border-slate-700 text-slate-200 hover:bg-slate-800 rounded"
                    >
                      {copiedToken ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                      <span>{copiedToken ? 'Copied' : 'Copy'}</span>
                    </button>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <ol className="text-[11px] text-slate-400 space-y-0.5 list-decimal list-inside">
                    <li>Attach <span className="font-mono text-slate-300">AI_Forex_Scalper.mq5</span> in Exness MT5</li>
                    <li>Load the downloaded <span className="font-mono text-slate-300">.set</span> preset in EA Inputs</li>
                    <li>Enable Algo Trading &amp; allow Bridge URL in MT5 WebRequest</li>
                  </ol>
                  <button
                    type="button"
                    onClick={handleDownloadPreset}
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-emerald-700 hover:bg-emerald-600 text-white rounded shrink-0"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Download {issued.preset_filename}</span>
                  </button>
                </div>
              </div>
            )}
          </form>

          {/* Right Column: Multi-User Saved Accounts */}
          <div className="lg:col-span-5 border-t lg:border-t-0 lg:border-l border-slate-800 pt-5 lg:pt-0 lg:pl-6 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Registered Exness Accounts ({accounts.length})
              </h4>
            </div>

            {accounts.length === 0 ? (
              <div className="p-4 bg-[#0B0F14] border border-slate-800 rounded text-xs text-slate-400 leading-relaxed">
                No trader accounts connected yet. Enter your Exness MT5 Login and Server on the left to connect and generate your personal EA bridge credentials.
              </div>
            ) : (
              <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
                {accounts.map((acc) => (
                  <div
                    key={acc.id}
                    className={`p-3 rounded border text-xs space-y-2 ${
                      acc.is_active
                        ? 'bg-[#0B0F14] border-sky-700/80'
                        : 'bg-[#0B0F14] border-slate-800'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-medium text-slate-100 truncate">
                          {acc.label}
                        </div>
                        <div className="text-[11px] font-mono text-slate-400 tabular-nums mt-0.5">
                          Login {acc.mt5_login} · {acc.server}
                        </div>
                      </div>
                      <span
                        className={`text-[11px] font-mono font-semibold shrink-0 ${
                          acc.status === 'CONNECTED'
                            ? 'text-emerald-400'
                            : acc.status === 'ERROR' || acc.status === 'WINDOWS_HOST_REQUIRED'
                              ? 'text-amber-400'
                              : 'text-sky-400'
                        }`}
                      >
                        {acc.is_active ? `ACTIVE · ${acc.status}` : acc.status}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400 font-mono">
                      <span>{acc.account_type}</span>
                      <span>{acc.environment}</span>
                      <span>Token: {acc.bridge_token_hint}</span>
                    </div>

                    {acc.last_error && (
                      <div className="text-[11px] text-amber-300/90 leading-snug">
                        {acc.last_error}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {!acc.is_active && (
                        <button
                          type="button"
                          disabled={busyId === acc.id}
                          onClick={() => handleActivate(acc)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-medium bg-sky-700 hover:bg-sky-600 text-white rounded"
                        >
                          <UserCheck className="w-3 h-3" />
                          <span>Switch Active</span>
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={busyId === acc.id}
                        onClick={() => handleRotateToken(acc)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-medium border border-slate-700 text-slate-300 hover:bg-slate-800 rounded"
                      >
                        <RefreshCw className="w-3 h-3" />
                        <span>New .set Token</span>
                      </button>
                      <button
                        type="button"
                        disabled={busyId === acc.id}
                        onClick={() => handleDelete(acc)}
                        className="inline-flex items-center gap-1 px-2 py-1 text-[11px] border border-red-900/70 text-red-300 hover:bg-red-950/50 rounded ml-auto"
                        aria-label={`Remove ${acc.label}`}
                      >
                        <Trash2 className="w-3 h-3" />
                        <span>Remove</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
