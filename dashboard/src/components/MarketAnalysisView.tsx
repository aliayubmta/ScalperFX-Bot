import React, { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { CandleBar, InstrumentProfile, SignalItem } from '../types/trading';

interface MarketDetailResponse {
  symbol: string;
  timeframe: string;
  profile: InstrumentProfile;
  candles: CandleBar[];
  indicators: {
    close: number;
    ema20: number;
    ema50: number;
    ema200: number;
    rsi14: number;
    macd: number;
    macd_signal: number;
    macd_hist: number;
    atr14: number;
    adx14: number;
    bb_upper: number;
    bb_mid: number;
    bb_lower: number;
    rvol: number;
    fib: Record<string, number>;
    candle: { pattern: string; bias: string; strength: number };
  };
  smc: {
    trend: string;
    bos: string;
    choch: string;
    liquidity_sweep: { sweep: string; level: number | null };
    fvgs: { type: string; low: number; high: number }[];
    order_blocks: { type: string; low: number; high: number }[];
  };
  evaluation: SignalItem & {
    indicators: Record<string, number | string>;
    smc: Record<string, number | string>;
  };
}

interface MarketAnalysisViewProps {
  selectedSymbol: string;
  instruments: Record<string, InstrumentProfile>;
  onSelectSymbol: (symbol: string) => void;
  onInstrumentAdded: () => void;
}

const TIMEFRAMES = ['D1', 'H4', 'H1', 'M15', 'M5', 'M1'];

export const MarketAnalysisView: React.FC<MarketAnalysisViewProps> = ({
  selectedSymbol,
  instruments,
  onSelectSymbol,
  onInstrumentAdded,
}) => {
  const [timeframe, setTimeframe] = useState<string>('M5');
  const [detail, setDetail] = useState<MarketDetailResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [newSymbol, setNewSymbol] = useState<string>('');
  const [addingMsg, setAddingMsg] = useState<string>('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetch(`/api/market-detail?symbol=${encodeURIComponent(selectedSymbol)}&timeframe=${encodeURIComponent(timeframe)}`)
      .then((r) => r.json())
      .then((json) => {
        if (active && !json.error) {
          setDetail(json);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedSymbol, timeframe]);

  const handleAddSymbol = async (e: React.FormEvent) => {
    e.preventDefault();
    const sym = newSymbol.trim().toUpperCase();
    if (!sym) return;
    setAddingMsg('');
    const resp = await fetch('/api/instruments', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol: sym }),
    });
    const data = await resp.json();
    if (data.ok) {
      setNewSymbol('');
      setAddingMsg(`Added ${sym}`);
      onInstrumentAdded();
      onSelectSymbol(sym);
    } else {
      setAddingMsg(data.error || 'Failed to add symbol');
    }
  };

  const symbolsList = Object.keys(instruments);
  const candles = detail?.candles || [];

  // Candlestick SVG coordinates
  const svgW = 860;
  const svgH = 310;
  const padL = 16;
  const padR = 72;
  const padT = 18;
  const padB = 22;
  const chartW = svgW - padL - padR;
  const chartH = svgH - padT - padB;

  let minP = 0;
  let maxP = 1;
  if (candles.length > 0) {
    minP = Math.min(...candles.map((c) => c.low));
    maxP = Math.max(...candles.map((c) => c.high));
    const margin = (maxP - minP) * 0.08 || 0.001;
    minP -= margin;
    maxP += margin;
  }
  const priceToY = (p: number) => padT + ((maxP - p) / Math.max(maxP - minP, 1e-9)) * chartH;

  return (
    <div className="space-y-6">
      {/* Symbol & Timeframe Bar */}
      <div className="bg-[#11161D] border border-slate-800 rounded-lg p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {symbolsList.map((sym) => (
            <button
              key={sym}
              type="button"
              onClick={() => onSelectSymbol(sym)}
              className={`px-3 py-1.5 text-xs font-mono font-medium rounded transition-colors whitespace-nowrap ${
                selectedSymbol === sym
                  ? 'bg-sky-600 text-white'
                  : 'bg-[#0B0F14] text-slate-300 border border-slate-800 hover:border-slate-700'
              }`}
            >
              {sym}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center p-0.5 bg-[#0B0F14] border border-slate-800 rounded-md">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                type="button"
                onClick={() => setTimeframe(tf)}
                className={`px-2.5 py-1 text-xs font-mono rounded transition-colors whitespace-nowrap ${
                  timeframe === tf ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {tf}
              </button>
            ))}
          </div>

          <form onSubmit={handleAddSymbol} className="flex items-center gap-1.5">
            <input
              type="text"
              value={newSymbol}
              onChange={(e) => setNewSymbol(e.target.value)}
              placeholder="Add symbol (e.g. EURJPY)"
              className="w-40 px-2.5 py-1.5 text-xs font-mono bg-[#0B0F14] border border-slate-800 rounded text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-sky-500"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 rounded transition-colors whitespace-nowrap"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add</span>
            </button>
            {addingMsg && <span className="text-xs text-sky-400 font-mono">{addingMsg}</span>}
          </form>
        </div>
      </div>

      {loading || !detail ? (
        <div className="bg-[#11161D] border border-slate-800 rounded-lg p-10 text-center text-sm text-slate-400">
          Analyzing multi-timeframe indicators and SMC structure for {selectedSymbol}...
        </div>
      ) : (
        <>
          {/* Candlestick & SMC Overlay Chart + 8-Gate Breakdown */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <div className="xl:col-span-2 bg-[#11161D] border border-slate-800 rounded-lg p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div>
                  <h2 className="font-display text-base font-semibold text-slate-100">
                    {detail.symbol} · {detail.timeframe} Structure &amp; Liquidity Map
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5 font-mono">
                    Trend: {detail.smc.trend} · BOS: {detail.smc.bos} · CHoCH: {detail.smc.choch} · Sweep: {detail.smc.liquidity_sweep.sweep}
                  </p>
                </div>
                <div className="text-xs font-mono text-slate-300 tabular-nums">
                  Close {detail.indicators.close.toFixed(detail.profile.digits)} · ATR {detail.indicators.atr14.toFixed(detail.profile.digits + 1)}
                </div>
              </div>

              <div className="w-full overflow-x-auto">
                <svg viewBox={`0 0 ${svgW} ${svgH}`} className="w-full h-72 bg-[#0B0F14] rounded border border-slate-800/80">
                  {/* Fair Value Gaps */}
                  {detail.smc.fvgs.map((fvg, idx) => {
                    const y1 = priceToY(fvg.high);
                    const y2 = priceToY(fvg.low);
                    const isBull = fvg.type === 'BULLISH_FVG';
                    return (
                      <rect
                        key={`fvg-${idx}`}
                        x={padL}
                        y={Math.min(y1, y2)}
                        width={chartW}
                        height={Math.max(2, Math.abs(y2 - y1))}
                        fill={isBull ? 'rgba(16, 185, 129, 0.10)' : 'rgba(239, 68, 68, 0.10)'}
                      />
                    );
                  })}

                  {/* Order Blocks / Supply & Demand */}
                  {detail.smc.order_blocks.map((ob, idx) => {
                    const y1 = priceToY(ob.high);
                    const y2 = priceToY(ob.low);
                    const isBull = ob.type === 'BULLISH_OB_DEMAND';
                    return (
                      <rect
                        key={`ob-${idx}`}
                        x={padL}
                        y={Math.min(y1, y2)}
                        width={chartW}
                        height={Math.max(3, Math.abs(y2 - y1))}
                        fill={isBull ? 'rgba(56, 189, 248, 0.14)' : 'rgba(245, 158, 11, 0.14)'}
                        stroke={isBull ? 'rgba(56, 189, 248, 0.35)' : 'rgba(245, 158, 11, 0.35)'}
                        strokeWidth="0.7"
                      />
                    );
                  })}

                  {/* Horizontal Price Grid + Right Axis Labels */}
                  {[0.15, 0.5, 0.85].map((q) => {
                    const p = minP + (maxP - minP) * q;
                    const y = priceToY(p);
                    return (
                      <g key={q}>
                        <line x1={padL} y1={y} x2={svgW - padR} y2={y} stroke="#1E293B" strokeDasharray="2 3" />
                        <text x={svgW - padR + 6} y={y + 3} fill="#64748B" fontSize="10" fontFamily="JetBrains Mono">
                          {p.toFixed(detail.profile.digits)}
                        </text>
                      </g>
                    );
                  })}

                  {/* Candlesticks */}
                  {candles.map((c, idx) => {
                    const stepW = chartW / Math.max(candles.length, 1);
                    const cx = padL + idx * stepW + stepW * 0.5;
                    const bodyW = Math.max(2, stepW * 0.62);
                    const isUp = c.close >= c.open;
                    const color = isUp ? '#10B981' : '#EF4444';
                    const yHigh = priceToY(c.high);
                    const yLow = priceToY(c.low);
                    const yOpen = priceToY(c.open);
                    const yClose = priceToY(c.close);
                    return (
                      <g key={c.time + idx}>
                        <line x1={cx} y1={yHigh} x2={cx} y2={yLow} stroke={color} strokeWidth="1" />
                        <rect
                          x={cx - bodyW / 2}
                          y={Math.min(yOpen, yClose)}
                          width={bodyW}
                          height={Math.max(1.5, Math.abs(yClose - yOpen))}
                          fill={color}
                        />
                      </g>
                    );
                  })}

                  {/* Proposed Entry, SL, TP Lines */}
                  {[
                    { label: 'TP', val: detail.evaluation.tp, color: '#10B981' },
                    { label: 'ENTRY', val: detail.evaluation.entry_price, color: '#38BDF8' },
                    { label: 'SL', val: detail.evaluation.sl, color: '#F59E0B' },
                  ].map((lvl) => {
                    if (lvl.val < minP || lvl.val > maxP) return null;
                    const y = priceToY(lvl.val);
                    return (
                      <g key={lvl.label}>
                        <line x1={padL} y1={y} x2={svgW - padR} y2={y} stroke={lvl.color} strokeWidth="1" strokeDasharray="4 3" />
                        <text x={svgW - padR + 6} y={y + 3} fill={lvl.color} fontSize="10" fontFamily="JetBrains Mono">
                          {lvl.label} {lvl.val.toFixed(detail.profile.digits)}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] font-mono text-slate-400">
                <span>Shaded Green/Red: Unmitigated FVGs ({detail.smc.fvgs.length})</span>
                <span>·</span>
                <span>Blue/Amber Boxes: Order Blocks &amp; S/D Zones ({detail.smc.order_blocks.length})</span>
                <span>·</span>
                <span>Closed-Candle Pattern: {detail.indicators.candle.pattern}</span>
              </div>
            </div>

            {/* 8-Gate AI Decision Breakdown */}
            <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="font-display text-base font-semibold text-slate-100">
                    Calibrated AI Selection
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Minimum entry threshold: 85 / 100
                  </p>
                </div>
                <div className="text-right font-mono">
                  <div className={`text-2xl font-semibold tabular-nums ${detail.evaluation.confidence_score >= 85 ? 'text-emerald-400' : 'text-amber-300'}`}>
                    {detail.evaluation.confidence_score.toFixed(1)}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {detail.evaluation.direction} · {detail.evaluation.status}
                  </div>
                </div>
              </div>

              <div className="divide-y divide-slate-800/80 text-xs">
                {Object.entries(detail.evaluation.gates).map(([gateKey, passed]) => (
                  <div key={gateKey} className="py-2 flex items-center justify-between">
                    <span className="text-slate-300 capitalize">{gateKey.replace(/_/g, ' ')}</span>
                    <span className={`font-mono font-semibold ${passed ? 'text-emerald-400' : 'text-red-400'}`}>
                      {passed ? 'PASS' : 'FAIL'}
                    </span>
                  </div>
                ))}
              </div>

              {detail.evaluation.rejection_reasons.length > 0 && (
                <div className="pt-3 border-t border-slate-800 space-y-1">
                  <div className="text-xs font-medium text-slate-300">Rejection Reasons</div>
                  {detail.evaluation.rejection_reasons.map((r, i) => (
                    <div key={i} className="text-xs text-amber-300/90 font-mono">
                      - {r}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Indicator Telemetry & Gold vs FX Instrument Profile */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5">
              <h3 className="font-display text-sm font-semibold text-slate-100 mb-3">
                Closed-Candle Quantitative Telemetry ({detail.timeframe})
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs font-mono tabular-nums">
                <div>
                  <div className="text-slate-500 font-sans">EMA 20 / 50 / 200</div>
                  <div className="mt-1 text-slate-200">
                    {detail.indicators.ema20.toFixed(detail.profile.digits)} / {detail.indicators.ema50.toFixed(detail.profile.digits)}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">RSI (14)</div>
                  <div className="mt-1 text-slate-200">{detail.indicators.rsi14.toFixed(2)}</div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">ADX (14)</div>
                  <div className="mt-1 text-slate-200">{detail.indicators.adx14.toFixed(2)}</div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">MACD Histogram</div>
                  <div className="mt-1 text-slate-200">{detail.indicators.macd_hist.toFixed(detail.profile.digits + 2)}</div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">Relative Volume</div>
                  <div className="mt-1 text-slate-200">{detail.indicators.rvol.toFixed(2)}x</div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">Fib 0.500 / 0.618</div>
                  <div className="mt-1 text-slate-200">
                    {detail.indicators.fib.fib_500.toFixed(detail.profile.digits)} / {detail.indicators.fib.fib_618.toFixed(detail.profile.digits)}
                  </div>
                </div>
              </div>
            </div>

            <div className="bg-[#11161D] border border-slate-800 rounded-lg p-5">
              <h3 className="font-display text-sm font-semibold text-slate-100 mb-3">
                Instrument Profile Specification ({detail.symbol})
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs font-mono tabular-nums">
                <div>
                  <div className="text-slate-500 font-sans">Asset Regime</div>
                  <div className="mt-1 text-slate-200">{detail.profile.volatility_regime}</div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">Max Spread Limit</div>
                  <div className="mt-1 text-slate-200">{detail.profile.max_spread_points} pts</div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">ATR Window</div>
                  <div className="mt-1 text-slate-200">
                    {detail.profile.min_atr} – {detail.profile.max_atr}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">SL / TP Multipliers</div>
                  <div className="mt-1 text-slate-200">
                    {detail.profile.sl_atr_multiplier}x ATR · 1:{detail.profile.tp_rr_ratio} RR
                  </div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">Sizing Dampener</div>
                  <div className="mt-1 text-slate-200">
                    {(detail.profile.position_size_dampener ?? 1.0).toFixed(2)}x
                  </div>
                </div>
                <div>
                  <div className="text-slate-500 font-sans">Max Duration</div>
                  <div className="mt-1 text-slate-200">{detail.profile.max_trade_duration_minutes} min</div>
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
