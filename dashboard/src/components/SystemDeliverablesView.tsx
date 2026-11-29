import React, { useEffect, useState } from 'react';
import { Copy, Download, Check } from 'lucide-react';
import { SystemState } from '../types/trading';

interface DeliverableFile {
  path: string;
  name: string;
  size_bytes: number;
  content: string;
}

interface SystemDeliverablesViewProps {
  systemState: SystemState;
  onOpenAuthModal: () => void;
}

export const SystemDeliverablesView: React.FC<SystemDeliverablesViewProps> = ({
  systemState,
  onOpenAuthModal,
}) => {
  const [files, setFiles] = useState<DeliverableFile[]>([]);
  const [selectedPath, setSelectedPath] = useState<string>('mt5/Experts/AI_Forex_Scalper.mq5');
  const [copied, setCopied] = useState<boolean>(false);

  useEffect(() => {
    fetch('/api/deliverables')
      .then((r) => r.json())
      .then((json) => {
        if (json.files) {
          setFiles(json.files);
          if (json.files.length > 0) setSelectedPath(json.files[0].path);
        }
      });
  }, []);

  const currentFile = files.find((f) => f.path === selectedPath) || files[0] || null;

  const handleCopy = async () => {
    if (!currentFile) return;
    await navigator.clipboard.writeText(currentFile.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownload = () => {
    if (!currentFile) return;
    const blob = new Blob([currentFile.content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = currentFile.name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      {/* Deployment & Compilation Advisory */}
      <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="font-display text-base font-semibold text-slate-100">
            MT5 Expert Advisor Source, Tests &amp; Deployment Artifacts
          </h2>
          <p className="text-xs text-slate-400 mt-1 max-w-3xl">
            Inspect or download MQL5 source files (.mq5 / .mqh), MQL5 unit tests, PowerShell MetaEditor compiler script (.ps1 to build .ex5 on Windows MT5), configuration JSONs, and architecture/testing reports.
          </p>
        </div>

        <button
          type="button"
          onClick={onOpenAuthModal}
          className="px-4 py-2 text-xs font-medium rounded border border-slate-700 text-slate-200 hover:bg-slate-800 transition-colors whitespace-nowrap"
        >
          {systemState.deployment_environment === 'LIVE_AUTHORIZED'
            ? 'Live Gate: AUTHORIZED (Click to Lock)'
            : 'Demo Mode Active (Configure Live Gate)'}
        </button>
      </div>

      {/* File Browser + Code Viewer */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-3 space-y-1 max-h-[600px] overflow-y-auto">
          {files.map((f) => (
            <button
              key={f.path}
              type="button"
              onClick={() => setSelectedPath(f.path)}
              className={`w-full text-left px-3 py-2 rounded text-xs font-mono transition-colors ${
                currentFile?.path === f.path
                  ? 'bg-sky-600/20 text-sky-300 border border-sky-700/50'
                  : 'text-slate-300 hover:bg-slate-800/60'
              }`}
            >
              <div className="truncate font-medium">{f.name}</div>
              <div className="text-[11px] text-slate-500 truncate">
                {f.path} · {(f.size_bytes / 1024).toFixed(1)} KB
              </div>
            </button>
          ))}
        </div>

        <div className="lg:col-span-3 bg-[#11161D] border border-slate-800 rounded-lg overflow-hidden flex flex-col">
          <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between gap-4">
            <span className="font-mono text-xs text-slate-200 truncate">
              {currentFile ? currentFile.path : 'Loading...'}
            </span>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-700 text-slate-200 hover:bg-slate-800 rounded transition-colors"
              >
                {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copied ? 'Copied' : 'Copy'}</span>
              </button>
              <button
                type="button"
                onClick={handleDownload}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-sky-600 hover:bg-sky-500 text-white rounded transition-colors"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download</span>
              </button>
            </div>
          </div>

          <pre className="p-4 text-xs font-mono text-slate-300 bg-[#0B0F14] overflow-auto max-h-[540px] leading-relaxed">
            {currentFile ? currentFile.content : ''}
          </pre>
        </div>
      </div>
    </div>
  );
};
