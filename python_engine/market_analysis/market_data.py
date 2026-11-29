import csv
import math
import random
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from configuration.config_loader import get_exness_account_profile, get_instruments_config

DATA_CSV_DIR = Path(__file__).resolve().parent.parent.parent / "backtesting" / "data"

BASE_PRICES: Dict[str, float] = {
    "EURUSD": 1.08420,
    "GBPUSD": 1.26850,
    "USDJPY": 152.450,
    "USDCHF": 0.88120,
    "USDCAD": 1.39450,
    "AUDUSD": 0.65420,
    "NZDUSD": 0.59840,
    "XAUUSD": 2668.40,
}

TF_MINUTES = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "H1": 60,
    "H4": 240,
    "D1": 1440,
}


class MarketDataStore:
    """
    Holds multi-timeframe OHLCV candles and spreads for all configured symbols.
    Ingests live bars from MetaTrader 5 EA (`POST /api/mt5/candles`) when connected,
    and maintains a realistic multi-regime FX & Gold simulation stream in Demo mode
    when MT5 is not actively pushing ticks.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._mt5_candles: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        self._sim_m1: Dict[str, List[Dict[str, Any]]] = {}
        self._spreads: Dict[str, float] = {}
        self._source: Dict[str, str] = {}
        self._last_mt5_push: Dict[str, datetime] = {}
        self._broker_info: Dict[str, Any] = {
            "broker": "Exness",
            "server": "Exness-MT5Trial (Demo Ready)",
            "account_type": get_exness_account_profile("Standard"),
            "trade_mode": "DEMO",
            "deposit_currency": "USD",
            "leverage": 100,
            "available_symbols": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD", "XAUUSD"],
            "connected": False,
        }
        self._broker_specs: Dict[str, Dict[str, Any]] = {}
        self._rng = random.Random(20261128)
        self._initialize_sim_history()

    def set_active_broker_profile(self, server: str, account_type: str, trade_mode: str) -> Dict[str, Any]:
        with self._lock:
            self._broker_info["broker"] = "Exness"
            if server:
                self._broker_info["server"] = server
            if account_type:
                self._broker_info["account_type"] = account_type
            if trade_mode:
                self._broker_info["trade_mode"] = trade_mode
            return dict(self._broker_info)

    def _initialize_sim_history(self) -> None:
        cfg = get_instruments_config()
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        # Generate 2,400 M5 base candles (~8.3 days) + M1 recent candles for clean D1/H4/H1/M15/M5/M1 aggregation
        # To support D1 (100+ bars) cleanly in backtest & MTF, we generate 120 D1 bars, 400 H4, 600 H1, 900 M15, 1200 M5, 400 M1
        for sym, profile in cfg["instruments"].items():
            self._init_symbol_history(sym, profile, now)

    def _init_symbol_history(self, sym: str, profile: Dict[str, Any], now: datetime) -> None:
        base = BASE_PRICES.get(sym, 1.1000 if not profile.get("is_gold_profile") else 2650.0)
        pip = profile["pip_size"]
        digits = profile["digits"]
        is_gold = bool(profile.get("is_gold_profile", False))

        # Check if real Exness MT5 historical M5 CSV export exists in backtesting/data/<SYMBOL>_M5.csv
        csv_path = DATA_CSV_DIR / f"{sym}_M5.csv"
        if csv_path.exists():
            csv_bars: List[Dict[str, Any]] = []
            try:
                with csv_path.open("r", encoding="utf-8") as cf:
                    reader = csv.DictReader(cf)
                    for row in reader:
                        csv_bars.append(
                            {
                                "time": str(row.get("time", "")).strip(),
                                "open": float(row["open"]),
                                "high": float(row["high"]),
                                "low": float(row["low"]),
                                "close": float(row["close"]),
                                "volume": int(float(row.get("volume", 100))),
                            }
                        )
            except Exception:
                csv_bars = []
            if len(csv_bars) >= 500:
                self._mt5_candles[sym] = {"M5": csv_bars, "M1": csv_bars[-300:]}
                self._rebuild_higher_timeframes(sym, csv_bars, digits)
                self._spreads[sym] = round(profile["max_spread_points"] * (0.55 if is_gold else 0.48), 1)
                self._source[sym] = "EXNESS_HISTORICAL_CSV"
                return

        # Generate a coherent 6480-bar M5 history (~22.5 consecutive days, >3x 7-day min)
        m5_bars: List[Dict[str, Any]] = []
        price = base * (0.985 if is_gold else 0.992)
        total_m5 = 6480
        start_dt = now - timedelta(minutes=5 * total_m5)
        vol_unit = (1.15 if is_gold else pip * 4.2)
        drift_phase = self._rng.uniform(0, math.pi * 2)

        for idx in range(total_m5):
            t = start_dt + timedelta(minutes=5 * idx)
            hour = t.hour
            # Session volatility weighting (London + NY overlap higher, rollover lower)
            session_mult = 1.45 if (7 <= hour <= 17) else 0.65
            if is_gold and (12 <= hour <= 17):
                session_mult = 1.85
            regime_drift = math.sin(idx / 95.0 + drift_phase) * vol_unit * 0.28 + math.cos(idx / 310.0) * vol_unit * 0.14
            shock = self._rng.gauss(0.0, vol_unit * session_mult)
            # Occasional institutional displacement candle
            if idx % 37 == 0:
                shock *= 2.1

            open_p = round(price, digits)
            close_p = round(max(pip * 10, open_p + regime_drift + shock), digits)
            wick_up = abs(self._rng.gauss(0.0, vol_unit * 0.55 * session_mult))
            wick_dn = abs(self._rng.gauss(0.0, vol_unit * 0.55 * session_mult))
            high_p = round(max(open_p, close_p) + wick_up, digits)
            low_p = round(min(open_p, close_p) - wick_dn, digits)
            volume = int((800 if is_gold else 320) * session_mult * self._rng.uniform(0.65, 1.75))

            m5_bars.append(
                {
                    "time": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "open": open_p,
                    "high": high_p,
                    "low": low_p,
                    "close": close_p,
                    "volume": volume,
                }
            )
            price = close_p

        # Build M1 bars from last M5 close
        m1_bars: List[Dict[str, Any]] = []
        m1_vol = vol_unit * 0.42
        m1_start = now - timedelta(minutes=300)
        p_m1 = m5_bars[-61]["close"]
        for i in range(300):
            t = m1_start + timedelta(minutes=i)
            op = round(p_m1, digits)
            cl = round(op + self._rng.gauss(0.0, m1_vol), digits)
            hi = round(max(op, cl) + abs(self._rng.gauss(0, m1_vol * 0.6)), digits)
            lo = round(min(op, cl) - abs(self._rng.gauss(0, m1_vol * 0.6)), digits)
            m1_bars.append(
                {
                    "time": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "open": op,
                    "high": hi,
                    "low": lo,
                    "close": cl,
                    "volume": int((220 if is_gold else 95) * self._rng.uniform(0.7, 1.5)),
                }
            )
            p_m1 = cl

        self._sim_m1[sym] = m1_bars
        if sym not in self._mt5_candles:
            self._mt5_candles[sym] = {}
        self._mt5_candles[sym]["M5"] = m5_bars
        self._mt5_candles[sym]["M1"] = m1_bars
        self._rebuild_higher_timeframes(sym, m5_bars, digits)
        default_spread = round(profile["max_spread_points"] * (0.55 if is_gold else 0.48), 1)
        self._spreads[sym] = default_spread
        self._source[sym] = "DEMO_MARKET_SIMULATOR"

    def _aggregate_bars(self, base_bars: List[Dict[str, Any]], group_size: int, digits: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for i in range(0, len(base_bars), group_size):
            chunk = base_bars[i : i + group_size]
            if len(chunk) < group_size:
                continue
            out.append(
                {
                    "time": chunk[0]["time"],
                    "open": round(chunk[0]["open"], digits),
                    "high": round(max(c["high"] for c in chunk), digits),
                    "low": round(min(c["low"] for c in chunk), digits),
                    "close": round(chunk[-1]["close"], digits),
                    "volume": sum(c["volume"] for c in chunk),
                }
            )
        return out

    def _rebuild_higher_timeframes(self, sym: str, m5_bars: List[Dict[str, Any]], digits: int) -> None:
        self._mt5_candles[sym]["M15"] = self._aggregate_bars(m5_bars, 3, digits)
        self._mt5_candles[sym]["H1"] = self._aggregate_bars(m5_bars, 12, digits)
        self._mt5_candles[sym]["H4"] = self._aggregate_bars(m5_bars, 48, digits)
        # Ensure at least 80 D1 bars by synthesizing leading D1 history if needed
        d1_from_m5 = self._aggregate_bars(m5_bars, 288, digits)
        if len(d1_from_m5) < 90 and d1_from_m5:
            needed = 90 - len(d1_from_m5)
            first_bar = d1_from_m5[0]
            first_dt = datetime.strptime(first_bar["time"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            p = first_bar["open"]
            step_vol = max(abs(first_bar["high"] - first_bar["low"]), p * 0.004)
            prefix: List[Dict[str, Any]] = []
            for k in range(needed, 0, -1):
                dt = first_dt - timedelta(days=k)
                op = round(p * (1.0 + self._rng.gauss(0.0, 0.0025)), digits)
                cl = round(p, digits)
                hi = round(max(op, cl) + step_vol * self._rng.uniform(0.2, 0.7), digits)
                lo = round(min(op, cl) - step_vol * self._rng.uniform(0.2, 0.7), digits)
                prefix.append(
                    {
                        "time": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "open": op,
                        "high": hi,
                        "low": lo,
                        "close": cl,
                        "volume": 28000,
                    }
                )
                p = op
            d1_from_m5 = prefix + d1_from_m5
        self._mt5_candles[sym]["D1"] = d1_from_m5

    def step_simulation_tick(self) -> None:
        """Advance simulated quotes smoothly when MT5 live feed is not pushing for a symbol."""
        cfg = get_instruments_config()
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        with self._lock:
            for sym, profile in cfg["instruments"].items():
                if not profile.get("enabled", True):
                    continue
                if sym not in self._mt5_candles:
                    self._init_symbol_history(sym, profile, now)
                # If MT5 pushed within last 90 seconds, do not overwrite live MT5 prices
                last_push = self._last_mt5_push.get(sym)
                if last_push and (datetime.now(timezone.utc) - last_push).total_seconds() < 90:
                    continue

                is_gold = bool(profile.get("is_gold_profile", False))
                digits = profile["digits"]
                pip = profile["pip_size"]
                m1 = self._mt5_candles[sym]["M1"]
                m5 = self._mt5_candles[sym]["M5"]
                last_price = m1[-1]["close"]

                vol = 0.75 if is_gold else pip * 2.2
                drift = math.sin(datetime.now(timezone.utc).timestamp() / 180.0) * vol * 0.35
                delta = drift + self._rng.gauss(0.0, vol * 0.65)
                new_close = round(max(pip * 10, last_price + delta), digits)

                new_m1 = {
                    "time": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "open": last_price,
                    "high": round(max(last_price, new_close) + abs(self._rng.gauss(0, vol * 0.25)), digits),
                    "low": round(min(last_price, new_close) - abs(self._rng.gauss(0, vol * 0.25)), digits),
                    "close": new_close,
                    "volume": int((240 if is_gold else 105) * self._rng.uniform(0.7, 1.5)),
                }
                m1.append(new_m1)
                if len(m1) > 400:
                    m1.pop(0)

                # Update latest M5 bar or append new M5 bar every 5 minutes
                last_m5 = m5[-1]
                m5.append(
                    {
                        "time": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "open": last_m5["close"],
                        "high": round(max(last_m5["close"], new_close) + abs(self._rng.gauss(0, vol * 0.4)), digits),
                        "low": round(min(last_m5["close"], new_close) - abs(self._rng.gauss(0, vol * 0.4)), digits),
                        "close": new_close,
                        "volume": last_m5["volume"] + new_m1["volume"],
                    }
                )
                if len(m5) > 6600:
                    m5.pop(0)

                # Realistic dynamic spread fluctuation
                base_sp = profile["max_spread_points"] * (0.52 if is_gold else 0.45)
                self._spreads[sym] = round(max(2.0, base_sp * self._rng.uniform(0.72, 1.18)), 1)
                self._source[sym] = "DEMO_MARKET_SIMULATOR"

                # Periodically refresh M15/H1/H4 tail
                self._mt5_candles[sym]["M15"][-1]["close"] = new_close
                self._mt5_candles[sym]["M15"][-1]["high"] = max(self._mt5_candles[sym]["M15"][-1]["high"], new_m1["high"])
                self._mt5_candles[sym]["M15"][-1]["low"] = min(self._mt5_candles[sym]["M15"][-1]["low"], new_m1["low"])
                self._mt5_candles[sym]["H1"][-1]["close"] = new_close
                self._mt5_candles[sym]["H1"][-1]["high"] = max(self._mt5_candles[sym]["H1"][-1]["high"], new_m1["high"])
                self._mt5_candles[sym]["H1"][-1]["low"] = min(self._mt5_candles[sym]["H1"][-1]["low"], new_m1["low"])

    def ingest_mt5_candles(self, symbol: str, timeframe: str, candles: List[Dict[str, Any]], spread_points: Optional[float] = None) -> None:
        sym = symbol.strip().upper()
        tf = timeframe.strip().upper()
        with self._lock:
            if sym not in self._mt5_candles:
                self._mt5_candles[sym] = {}
            self._mt5_candles[sym][tf] = candles[-1500:]
            if spread_points is not None:
                self._spreads[sym] = float(spread_points)
            self._source[sym] = "MT5_LIVE_FEED"
            self._last_mt5_push[sym] = datetime.now(timezone.utc)

    def get_candles(self, symbol: str, timeframe: str, count: int = 250) -> List[Dict[str, Any]]:
        sym = symbol.strip().upper()
        tf = timeframe.strip().upper()
        with self._lock:
            if sym not in self._mt5_candles:
                cfg = get_instruments_config()
                profile = cfg["instruments"].get(sym)
                if profile:
                    self._init_symbol_history(sym, profile, datetime.now(timezone.utc).replace(second=0, microsecond=0))
            bars = self._mt5_candles.get(sym, {}).get(tf, [])
            return [dict(b) for b in bars[-count:]]

    def get_spread_points(self, symbol: str) -> float:
        with self._lock:
            return self._spreads.get(symbol.strip().upper(), 12.0)

    def get_current_price(self, symbol: str) -> float:
        candles = self.get_candles(symbol, "M1", count=2)
        if not candles:
            return BASE_PRICES.get(symbol.upper(), 1.0)
        return candles[-1]["close"]

    def get_data_source(self, symbol: str) -> str:
        with self._lock:
            return self._source.get(symbol.strip().upper(), "DEMO_MARKET_SIMULATOR")

    def update_broker_specs(self, info: Dict[str, Any], specs: List[Dict[str, Any]]) -> None:
        with self._lock:
            self._broker_info.update({**info, "connected": True})
            for item in specs:
                sym = str(item.get("canonical_symbol") or item.get("symbol", "")).upper()
                if sym:
                    self._broker_specs[sym] = item
                    if "spread_points" in item:
                        self._spreads[sym] = float(item["spread_points"])

    def get_broker_info(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._broker_info)

    def get_symbol_broker_spec(self, symbol: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._broker_specs.get(symbol.strip().upper())


market_store = MarketDataStore()
