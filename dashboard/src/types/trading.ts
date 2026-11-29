export interface SystemState {
  bot_status: 'RUNNING' | 'PAUSED' | 'STOPPED';
  operation_mode: 'AUTOMATIC' | 'MANUAL';
  deployment_environment: 'DEMO' | 'LIVE_AUTHORIZED';
  live_trading_authorized: boolean;
  live_initial_validation?: boolean;
  live_drift_suspended?: boolean;
  emergency_halt: boolean;
  emergency_protection_mode: boolean;
  daily_loss_suspended: boolean;
  news_safe_mode: boolean;
  news_feed_status: string;
  mt5_connected: boolean;
  mt5_last_heartbeat: string;
  last_scan_utc: string;
  telegram_configured: boolean;
}

export interface BrokerInfo {
  broker: string;
  server: string;
  account_type: string;
  trade_mode: string;
  deposit_currency: string;
  leverage: number;
  available_symbols: string[];
}

export interface BackupItem {
  file: string;
  size_bytes: string;
}

export interface LiveReadinessCheck {
  id: string;
  label: string;
  passed: boolean;
  detail: string;
}

export interface LiveReadinessReport {
  all_passed: boolean;
  passed_count: number;
  total_count: number;
  checks: LiveReadinessCheck[];
}

export interface AccountState {
  balance: number;
  equity: number;
  peak_equity: number;
  day_start_equity: number;
  daily_pnl: number;
  weekly_pnl: number;
  monthly_pnl: number;
  drawdown_pct: number;
  margin_used: number;
  free_margin: number;
  leverage: number;
  currency: string;
  updated_at: string;
}

export interface OpenPosition {
  ticket: number;
  symbol: string;
  asset_class: string;
  direction: 'BUY' | 'SELL';
  lots: number;
  open_price: number;
  current_price: number;
  sl: number;
  tp: number;
  initial_sl: number;
  atr_at_entry: number;
  breakeven_done: number;
  partial_closed: number;
  confidence_score: number;
  unrealized_pnl: number;
  opened_at: string;
  magic_number: number;
  source: string;
}

export interface TradeRecord {
  id: number;
  ticket: number;
  symbol: string;
  asset_class: string;
  direction: 'BUY' | 'SELL';
  lots: number;
  open_price: number;
  close_price: number;
  pnl_usd: number;
  pnl_pips: number;
  r_multiple: number;
  commission_usd: number;
  slippage_points: number;
  confidence_score: number;
  strategy_tag: string;
  close_reason: string;
  opened_at: string;
  closed_at: string;
  duration_minutes: number;
}

export interface SignalItem {
  id?: number;
  symbol: string;
  asset_class: string;
  direction: 'BUY' | 'SELL';
  confidence_score: number;
  status: 'VALID_ENTRY' | 'REJECTED' | 'BLACKOUT' | 'EXECUTED';
  entry_price: number;
  sl: number;
  tp: number;
  risk_reward: number;
  lot_size: number;
  spread_points: number;
  atr_value: number;
  mtf_bias: Record<string, string>;
  gates: Record<string, boolean>;
  rejection_reasons: string[];
  created_at: string;
}

export interface NewsEvent {
  id: string;
  title: string;
  currency: string;
  impact: 'HIGH' | 'MEDIUM' | 'LOW';
  event_time_utc: string;
  forecast: string;
  previous: string;
  actual: string;
  source: string;
  gold_driver_tag: string;
  blackout_active: number;
}

export interface PairPerformance {
  symbol: string;
  asset_class: string;
  trades: number;
  win_rate_pct: number;
  profit_factor: number;
  net_pnl_usd: number;
  avg_r: number;
}

export interface DecisionLog {
  id: number;
  timestamp: string;
  level: string;
  category: string;
  symbol: string;
  message: string;
  details: Record<string, unknown>;
}

export interface NotificationItem {
  id: number;
  timestamp: string;
  severity: string;
  title: string;
  message: string;
  acknowledged: number;
}

export interface InstrumentProfile {
  asset_class: string;
  enabled: boolean;
  is_gold_profile?: boolean;
  digits: number;
  pip_size: number;
  contract_size: number;
  min_lot: number;
  max_lot: number;
  lot_step: number;
  max_spread_points: number;
  min_atr: number;
  max_atr: number;
  sl_atr_multiplier: number;
  min_sl_pips: number;
  max_sl_pips: number;
  tp_rr_ratio: number;
  breakeven_rr: number;
  partial_close_rr: number;
  trailing_atr_multiplier: number;
  max_trade_duration_minutes: number;
  allowed_sessions_utc: string[];
  correlation_group: string;
  news_currencies: string[];
  volatility_regime: string;
  position_size_dampener?: number;
  macro_drivers?: string[];
}

export interface RiskPolicy {
  risk_per_trade_pct: number;
  max_risk_per_trade_pct: number;
  max_daily_loss_pct: number;
  max_account_drawdown_pct: number;
  min_risk_reward_ratio: number;
  max_simultaneous_positions: number;
  max_positions_per_symbol: number;
  max_correlated_exposure_pct: number;
  max_correlated_positions_per_group: number;
  martingale_enabled: boolean;
  grid_recovery_enabled: boolean;
  uncontrolled_averaging_enabled: boolean;
  min_confidence_score: number;
}

export interface EffectiveRiskProfile {
  mode: string;
  risk_per_trade_pct: number;
  max_risk_per_trade_pct: number;
  max_daily_loss_pct: number;
  max_account_drawdown_pct: number;
  max_simultaneous_positions: number;
  auto_increase_risk: boolean;
}

export interface ConfigFreezeInfo {
  hash: string;
  baseline_hash?: string;
  frozen: boolean;
  modified_during_test: boolean;
  validation_started_at: string;
}

export interface TelemetrySummary {
  orders: number;
  rejected_orders: number;
  rejection_rate_pct: number;
  avg_spread_points: number;
  avg_slippage_points: number;
  avg_execution_ms: number;
  total_commission_usd: number;
}

export interface LiveVsDemoDrift {
  demo_baseline: TelemetrySummary;
  live_actual: TelemetrySummary;
  anomalies: string[];
  drift_suspended: boolean;
}

export interface Mt5AccountProfile {
  id: number;
  label: string;
  mt5_login: string;
  broker: string;
  server: string;
  account_type: string;
  environment: 'DEMO' | 'LIVE';
  connection_mode: 'EA_BRIDGE' | 'WINDOWS_DIRECT';
  bridge_token_hint: string;
  status: string;
  last_error: string;
  is_active: boolean;
  has_password: boolean;
  last_connected_at: string;
  created_at: string;
}

export interface DashboardPayload {
  system_state: SystemState;
  effective_risk?: EffectiveRiskProfile;
  config_freeze?: ConfigFreezeInfo;
  live_vs_demo_drift?: LiveVsDemoDrift;
  broker_info: BrokerInfo;
  backups: BackupItem[];
  live_readiness: LiveReadinessReport;
  account: AccountState;
  positions: OpenPosition[];
  signals: SignalItem[];
  trades: TradeRecord[];
  equity_history: { step: number; time: string; equity: number; symbol: string }[];
  performance: {
    overall: {
      total_trades: number;
      win_rate_pct: number;
      profit_factor: number;
      net_pnl_usd: number;
      avg_r_multiple: number;
      expectancy_usd: number;
    };
    xauusd: PairPerformance;
    forex_aggregate: {
      trades: number;
      win_rate_pct: number;
      profit_factor: number;
      net_pnl_usd: number;
    };
    per_pair: PairPerformance[];
  };
  news_events: NewsEvent[];
  decision_logs: DecisionLog[];
  notifications: NotificationItem[];
  instruments: Record<string, InstrumentProfile>;
  risk_policy: RiskPolicy;
  mt5_accounts?: Mt5AccountProfile[];
  active_mt5_account?: Mt5AccountProfile | null;
  native_mt5_available?: boolean;
  master_key_configured?: boolean;
  exness_servers?: string[];
}

export interface CandleBar {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface BacktestMetricsBlock {
  total_trades: number;
  win_rate_pct: number;
  profit_factor: number;
  net_profit_usd: number;
  net_return_pct: number;
  net_expectancy_usd: number;
  avg_r_multiple: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  sortino_ratio?: number;
  avg_spread_pts: number;
  avg_slippage_pts: number;
  total_commission_usd?: number;
  total_slippage_usd?: number;
}

export interface BacktestBreakdownRow {
  label: string;
  trades: number;
  win_rate_pct: number;
  profit_factor: number;
  net_pnl_usd: number;
  avg_r: number;
  status: 'PROFITABLE' | 'UNPROFITABLE';
}

export interface BacktestAnalytics {
  data_source: string;
  days_covered: number;
  execution_delay_ms: number;
  news_filtered_setups: number;
  spread_filtered_setups: number;
  tick_7d_ticks_processed: number;
  buy_vs_sell: BacktestBreakdownRow[];
  sessions: BacktestBreakdownRow[];
  market_conditions: BacktestBreakdownRow[];
  profitable_conditions: string[];
  unprofitable_conditions: string[];
}

export interface BacktestRun {
  id: number;
  symbol: string;
  timeframe: string;
  mode: string;
  params: Record<string, number>;
  metrics: {
    full: BacktestMetricsBlock;
    in_sample: BacktestMetricsBlock;
    validation?: BacktestMetricsBlock;
    out_of_sample: BacktestMetricsBlock;
    tick_7d?: BacktestMetricsBlock;
    analytics?: BacktestAnalytics;
  };
  equity_curve: { step: number; time: string; equity: number; dd_pct: number }[];
  monte_carlo: {
    iterations: number;
    ruin_6pct_dd_prob: number;
    median_final_equity: number;
    p5_final_equity: number;
    p95_final_equity: number;
    p95_max_dd_pct: number;
    fan_paths: { step: number; p5: number; p25: number; p50: number; p75: number; p95: number }[];
  };
  walk_forward: {
    fold: number;
    bars: number;
    trades: number;
    win_rate_pct: number;
    profit_factor: number;
    net_return_pct: number;
    max_dd_pct: number;
    expectancy_usd: number;
  }[];
  created_at: string;
}

export interface PeriodReportRow {
  period: string;
  trades: number;
  win_rate_pct: number;
  profit_factor: number;
  net_pnl_usd: number;
  avg_r: number;
  commission_usd: number;
  avg_slippage_pts: number;
}

export interface FormalQaReport {
  generated_at_utc: string;
  verdict: string;
  approved: boolean;
  failing_criteria: string[];
  effective_risk_profile: EffectiveRiskProfile;
  config_freeze: ConfigFreezeInfo;
  criteria_matrix: {
    criterion: string;
    threshold: string;
    actual: string;
    passed: boolean;
  }[];
  instrument_matrix: {
    symbol: string;
    asset_class?: string;
    tested: boolean;
    passed: boolean;
    reason?: string;
    net_profit_usd?: number;
    validation_pf?: number;
    oos_pf?: number;
    oos_expectancy_usd?: number;
    oos_sharpe?: number;
    max_dd_pct?: number;
    mc_6pct_ruin_prob?: number;
    wf_profitable_ratio?: number;
  }[];
  demo_summary: {
    total_trades: number;
    profit_factor: number;
    net_pnl_usd: number;
    current_drawdown_pct: number;
    daily_reports_count: number;
    weekly_reports_count: number;
  };
  daily_reports: PeriodReportRow[];
  weekly_reports: PeriodReportRow[];
  strategy_degradation: {
    count: number;
    profit_factor: number;
    net_pnl_usd: number;
    degradation_detected: boolean;
  };
  live_vs_demo_drift: LiveVsDemoDrift;
  live_initial_safeguards: {
    initial_risk_per_trade_pct: number;
    initial_max_daily_loss_pct: number;
    auto_increase_risk: boolean;
    explicit_manual_auth_required: boolean;
    high_win_rate_alone_insufficient: boolean;
  };
}
