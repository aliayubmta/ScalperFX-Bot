import hmac
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(__file__).resolve().parent
LOGS_DIR = ROOT_DIR / "logs"
DB_PATH = DATA_DIR / "trading_system.db"

_DB_LOCK = threading.RLock()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db() -> None:
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS system_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS account_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    balance REAL NOT NULL,
                    equity REAL NOT NULL,
                    peak_equity REAL NOT NULL,
                    day_start_equity REAL NOT NULL,
                    daily_pnl REAL NOT NULL,
                    weekly_pnl REAL NOT NULL,
                    monthly_pnl REAL NOT NULL,
                    drawdown_pct REAL NOT NULL,
                    margin_used REAL NOT NULL,
                    free_margin REAL NOT NULL,
                    leverage INTEGER NOT NULL DEFAULT 100,
                    currency TEXT NOT NULL DEFAULT 'USD',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS positions (
                    ticket INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    lots REAL NOT NULL,
                    open_price REAL NOT NULL,
                    current_price REAL NOT NULL,
                    sl REAL NOT NULL,
                    tp REAL NOT NULL,
                    initial_sl REAL NOT NULL,
                    atr_at_entry REAL NOT NULL,
                    breakeven_done INTEGER NOT NULL DEFAULT 0,
                    partial_closed INTEGER NOT NULL DEFAULT 0,
                    confidence_score REAL NOT NULL,
                    unrealized_pnl REAL NOT NULL DEFAULT 0.0,
                    opened_at TEXT NOT NULL,
                    magic_number INTEGER NOT NULL,
                    source TEXT NOT NULL DEFAULT 'SIM_ENGINE'
                );

                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket INTEGER NOT NULL,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    lots REAL NOT NULL,
                    open_price REAL NOT NULL,
                    close_price REAL NOT NULL,
                    sl REAL NOT NULL,
                    tp REAL NOT NULL,
                    pnl_usd REAL NOT NULL,
                    pnl_pips REAL NOT NULL,
                    r_multiple REAL NOT NULL,
                    commission_usd REAL NOT NULL DEFAULT 0.0,
                    slippage_points REAL NOT NULL DEFAULT 0.0,
                    confidence_score REAL NOT NULL,
                    strategy_tag TEXT NOT NULL,
                    close_reason TEXT NOT NULL,
                    opened_at TEXT NOT NULL,
                    closed_at TEXT NOT NULL,
                    duration_minutes REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    confidence_score REAL NOT NULL,
                    status TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    sl REAL NOT NULL,
                    tp REAL NOT NULL,
                    risk_reward REAL NOT NULL,
                    lot_size REAL NOT NULL,
                    spread_points REAL NOT NULL,
                    atr_value REAL NOT NULL,
                    mtf_bias_json TEXT NOT NULL,
                    gates_json TEXT NOT NULL,
                    rejection_reasons_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS news_events (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    impact TEXT NOT NULL,
                    event_time_utc TEXT NOT NULL,
                    forecast TEXT,
                    previous TEXT,
                    actual TEXT,
                    source TEXT NOT NULL,
                    gold_driver_tag TEXT,
                    blackout_active INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS decision_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    category TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS backtest_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    params_json TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    equity_curve_json TEXT NOT NULL,
                    monte_carlo_json TEXT NOT NULL,
                    walk_forward_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    acknowledged INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS execution_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    expected_price REAL NOT NULL DEFAULT 0.0,
                    fill_price REAL NOT NULL DEFAULT 0.0,
                    spread_points REAL NOT NULL DEFAULT 0.0,
                    slippage_points REAL NOT NULL DEFAULT 0.0,
                    execution_ms REAL NOT NULL DEFAULT 0.0,
                    commission_usd REAL NOT NULL DEFAULT 0.0,
                    rejected INTEGER NOT NULL DEFAULT 0,
                    reject_reason TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS mt5_accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    label TEXT NOT NULL,
                    mt5_login TEXT NOT NULL,
                    broker TEXT NOT NULL DEFAULT 'Exness',
                    server TEXT NOT NULL,
                    account_type TEXT NOT NULL DEFAULT 'Standard',
                    environment TEXT NOT NULL DEFAULT 'DEMO',
                    connection_mode TEXT NOT NULL DEFAULT 'EA_BRIDGE',
                    encrypted_password TEXT NOT NULL DEFAULT '',
                    bridge_token_hash TEXT NOT NULL,
                    bridge_token_hint TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'AWAITING_MT5',
                    last_error TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 0,
                    last_connected_at TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(mt5_login, server)
                );
                """
            )
            conn.commit()
        finally:
            conn.close()


def get_system_state_map() -> Dict[str, str]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT key, value FROM system_state").fetchall()
            return {r["key"]: r["value"] for r in rows}
        finally:
            conn.close()


def set_system_state(key: str, value: str) -> None:
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO system_state (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, str(value), utc_now_iso()),
            )
            conn.commit()
        finally:
            conn.close()


def get_account_state() -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM account_state WHERE id = 1").fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def upsert_account_state(data: Dict[str, Any]) -> None:
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO account_state (
                    id, balance, equity, peak_equity, day_start_equity,
                    daily_pnl, weekly_pnl, monthly_pnl, drawdown_pct,
                    margin_used, free_margin, leverage, currency, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    balance=excluded.balance,
                    equity=excluded.equity,
                    peak_equity=excluded.peak_equity,
                    day_start_equity=excluded.day_start_equity,
                    daily_pnl=excluded.daily_pnl,
                    weekly_pnl=excluded.weekly_pnl,
                    monthly_pnl=excluded.monthly_pnl,
                    drawdown_pct=excluded.drawdown_pct,
                    margin_used=excluded.margin_used,
                    free_margin=excluded.free_margin,
                    leverage=excluded.leverage,
                    currency=excluded.currency,
                    updated_at=excluded.updated_at
                """,
                (
                    data["balance"],
                    data["equity"],
                    data["peak_equity"],
                    data["day_start_equity"],
                    data["daily_pnl"],
                    data["weekly_pnl"],
                    data["monthly_pnl"],
                    data["drawdown_pct"],
                    data["margin_used"],
                    data["free_margin"],
                    data.get("leverage", 100),
                    data.get("currency", "USD"),
                    utc_now_iso(),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def log_decision(level: str, category: str, symbol: str, message: str, details: Optional[Dict[str, Any]] = None) -> None:
    ts = utc_now_iso()
    payload = details or {}
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO decision_logs (timestamp, level, category, symbol, message, details_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts, level, category, symbol, message, json.dumps(payload)),
            )
            conn.execute(
                "DELETE FROM decision_logs WHERE id NOT IN (SELECT id FROM decision_logs ORDER BY id DESC LIMIT 500)"
            )
            conn.commit()
        finally:
            conn.close()
        try:
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            with (LOGS_DIR / "decisions.jsonl").open("a", encoding="utf-8") as lf:
                lf.write(json.dumps({"timestamp": ts, "level": level, "category": category, "symbol": symbol, "message": message, "details": payload}) + "\n")
        except Exception:
            pass


def add_notification(severity: str, title: str, message: str) -> None:
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO notifications (timestamp, severity, title, message, acknowledged) VALUES (?, ?, ?, ?, 0)",
                (utc_now_iso(), severity, title, message),
            )
            conn.execute(
                "DELETE FROM notifications WHERE id NOT IN (SELECT id FROM notifications ORDER BY id DESC LIMIT 100)"
            )
            conn.commit()
        finally:
            conn.close()


def get_open_positions() -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM positions ORDER BY opened_at DESC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_recent_trades(limit: int = 200) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM trades ORDER BY closed_at DESC, id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_latest_signals(limit: int = 40) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT s.* FROM signals s
                INNER JOIN (
                    SELECT symbol, MAX(id) AS max_id FROM signals GROUP BY symbol
                ) latest ON s.id = latest.max_id
                ORDER BY s.confidence_score DESC
                """
            ).fetchall()
            if not rows:
                rows = conn.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["mtf_bias"] = json.loads(d.pop("mtf_bias_json"))
                d["gates"] = json.loads(d.pop("gates_json"))
                d["rejection_reasons"] = json.loads(d.pop("rejection_reasons_json"))
                out.append(d)
            return out
        finally:
            conn.close()


def get_signal_history(limit: int = 80) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["mtf_bias"] = json.loads(d.pop("mtf_bias_json"))
                d["gates"] = json.loads(d.pop("gates_json"))
                d["rejection_reasons"] = json.loads(d.pop("rejection_reasons_json"))
                out.append(d)
            return out
        finally:
            conn.close()


def get_news_events() -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM news_events ORDER BY event_time_utc ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_decision_logs(limit: int = 120) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM decision_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["details"] = json.loads(d.pop("details_json"))
                out.append(d)
            return out
        finally:
            conn.close()


def get_notifications(limit: int = 30) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def save_backtest_run(
    symbol: str,
    timeframe: str,
    mode: str,
    params: Dict[str, Any],
    metrics: Dict[str, Any],
    equity_curve: List[Dict[str, Any]],
    monte_carlo: Dict[str, Any],
    walk_forward: List[Dict[str, Any]],
) -> int:
    with _DB_LOCK:
        conn = get_connection()
        try:
            cur = conn.execute(
                """
                INSERT INTO backtest_runs (
                    symbol, timeframe, mode, params_json, metrics_json,
                    equity_curve_json, monte_carlo_json, walk_forward_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    symbol,
                    timeframe,
                    mode,
                    json.dumps(params),
                    json.dumps(metrics),
                    json.dumps(equity_curve),
                    json.dumps(monte_carlo),
                    json.dumps(walk_forward),
                    utc_now_iso(),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()


def get_backtest_runs(limit: int = 20) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM backtest_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["params"] = json.loads(d.pop("params_json"))
                d["metrics"] = json.loads(d.pop("metrics_json"))
                d["equity_curve"] = json.loads(d.pop("equity_curve_json"))
                d["monte_carlo"] = json.loads(d.pop("monte_carlo_json"))
                d["walk_forward"] = json.loads(d.pop("walk_forward_json"))
                out.append(d)
            return out
        finally:
            conn.close()


def record_execution_telemetry(
    environment: str,
    symbol: str,
    direction: str,
    expected_price: float = 0.0,
    fill_price: float = 0.0,
    spread_points: float = 0.0,
    slippage_points: float = 0.0,
    execution_ms: float = 0.0,
    commission_usd: float = 0.0,
    rejected: bool = False,
    reject_reason: str = "",
) -> None:
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO execution_telemetry (
                    timestamp, environment, symbol, direction, expected_price, fill_price,
                    spread_points, slippage_points, execution_ms, commission_usd, rejected, reject_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now_iso(),
                    environment,
                    symbol,
                    direction,
                    expected_price,
                    fill_price,
                    spread_points,
                    slippage_points,
                    execution_ms,
                    commission_usd,
                    1 if rejected else 0,
                    reject_reason,
                ),
            )
            conn.execute(
                "DELETE FROM execution_telemetry WHERE id NOT IN (SELECT id FROM execution_telemetry ORDER BY id DESC LIMIT 1000)"
            )
            conn.commit()
        finally:
            conn.close()


def get_execution_telemetry(environment: Optional[str] = None, limit: int = 300) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            if environment:
                rows = conn.execute(
                    "SELECT * FROM execution_telemetry WHERE environment = ? ORDER BY id DESC LIMIT ?",
                    (environment, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM execution_telemetry ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def _sanitize_mt5_account(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    has_pw = bool(d.pop("encrypted_password", ""))
    d.pop("bridge_token_hash", None)
    d["has_password"] = has_pw
    d["is_active"] = bool(d.get("is_active", 0))
    return d


def list_mt5_accounts() -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM mt5_accounts ORDER BY is_active DESC, id DESC"
            ).fetchall()
            return [_sanitize_mt5_account(r) for r in rows]
        finally:
            conn.close()


def get_mt5_account(account_id: int) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM mt5_accounts WHERE id = ?", (int(account_id),)).fetchone()
            return _sanitize_mt5_account(row) if row else None
        finally:
            conn.close()


def get_active_mt5_account() -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM mt5_accounts WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return _sanitize_mt5_account(row) if row else None
        finally:
            conn.close()


def get_mt5_account_encrypted_password(account_id: int) -> str:
    with _DB_LOCK:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT encrypted_password FROM mt5_accounts WHERE id = ?",
                (int(account_id),),
            ).fetchone()
            return str(row["encrypted_password"]) if row and row["encrypted_password"] else ""
        finally:
            conn.close()


def upsert_mt5_account(
    label: str,
    mt5_login: str,
    server: str,
    account_type: str,
    environment: str,
    connection_mode: str,
    encrypted_password: str,
    bridge_token_hash: str,
    bridge_token_hint: str,
    status: str = "AWAITING_MT5",
    last_error: str = "",
    activate: bool = True,
) -> int:
    now_iso = utc_now_iso()
    with _DB_LOCK:
        conn = get_connection()
        try:
            if activate:
                conn.execute("UPDATE mt5_accounts SET is_active = 0")
            existing = conn.execute(
                "SELECT id, encrypted_password FROM mt5_accounts WHERE mt5_login = ? AND server = ?",
                (mt5_login, server),
            ).fetchone()
            if existing:
                acc_id = int(existing["id"])
                pw_to_save = encrypted_password if encrypted_password else str(existing["encrypted_password"] or "")
                conn.execute(
                    """
                    UPDATE mt5_accounts
                    SET label = ?,
                        account_type = ?,
                        environment = ?,
                        connection_mode = ?,
                        encrypted_password = ?,
                        bridge_token_hash = ?,
                        bridge_token_hint = ?,
                        status = ?,
                        last_error = ?,
                        is_active = ?
                    WHERE id = ?
                    """,
                    (
                        label,
                        account_type,
                        environment,
                        connection_mode,
                        pw_to_save,
                        bridge_token_hash,
                        bridge_token_hint,
                        status,
                        last_error,
                        1 if activate else 0,
                        acc_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO mt5_accounts (
                        label, mt5_login, broker, server, account_type, environment,
                        connection_mode, encrypted_password, bridge_token_hash, bridge_token_hint,
                        status, last_error, is_active, last_connected_at, created_at
                    ) VALUES (?, ?, 'Exness', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?)
                    """,
                    (
                        label,
                        mt5_login,
                        server,
                        account_type,
                        environment,
                        connection_mode,
                        encrypted_password,
                        bridge_token_hash,
                        bridge_token_hint,
                        status,
                        last_error,
                        1 if activate else 0,
                        now_iso,
                    ),
                )
                acc_id = int(cur.lastrowid)
            conn.commit()
            return acc_id
        finally:
            conn.close()


def set_active_mt5_account(account_id: int) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            target = conn.execute("SELECT * FROM mt5_accounts WHERE id = ?", (int(account_id),)).fetchone()
            if not target:
                return None
            conn.execute("UPDATE mt5_accounts SET is_active = 0")
            conn.execute("UPDATE mt5_accounts SET is_active = 1 WHERE id = ?", (int(account_id),))
            conn.commit()
            updated = conn.execute("SELECT * FROM mt5_accounts WHERE id = ?", (int(account_id),)).fetchone()
            return _sanitize_mt5_account(updated) if updated else None
        finally:
            conn.close()


def update_mt5_account_bridge_token(account_id: int, token_hash: str, token_hint: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE mt5_accounts SET bridge_token_hash = ?, bridge_token_hint = ? WHERE id = ?",
                (token_hash, token_hint, int(account_id)),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM mt5_accounts WHERE id = ?", (int(account_id),)).fetchone()
            return _sanitize_mt5_account(row) if row else None
        finally:
            conn.close()


def update_mt5_account_status(account_id: int, status: str, last_error: str = "", connected: bool = False) -> None:
    with _DB_LOCK:
        conn = get_connection()
        try:
            if connected:
                conn.execute(
                    "UPDATE mt5_accounts SET status = ?, last_error = ?, last_connected_at = ? WHERE id = ?",
                    (status, last_error, utc_now_iso(), int(account_id)),
                )
            else:
                conn.execute(
                    "UPDATE mt5_accounts SET status = ?, last_error = ? WHERE id = ?",
                    (status, last_error, int(account_id)),
                )
            conn.commit()
        finally:
            conn.close()


def find_mt5_account_by_bridge_token_hash(token_hash: str) -> Optional[Dict[str, Any]]:
    if not token_hash:
        return None
    with _DB_LOCK:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM mt5_accounts").fetchall()
            for r in rows:
                stored_hash = str(r["bridge_token_hash"] or "")
                if stored_hash and hmac.compare_digest(stored_hash, token_hash):
                    return _sanitize_mt5_account(r)
            return None
        finally:
            conn.close()


def delete_mt5_account(account_id: int) -> bool:
    with _DB_LOCK:
        conn = get_connection()
        try:
            row = conn.execute("SELECT is_active FROM mt5_accounts WHERE id = ?", (int(account_id),)).fetchone()
            if not row:
                return False
            was_active = bool(row["is_active"])
            conn.execute("DELETE FROM mt5_accounts WHERE id = ?", (int(account_id),))
            if was_active:
                next_row = conn.execute("SELECT id FROM mt5_accounts ORDER BY id DESC LIMIT 1").fetchone()
                if next_row:
                    conn.execute("UPDATE mt5_accounts SET is_active = 1 WHERE id = ?", (int(next_row["id"]),))
            conn.commit()
            return True
        finally:
            conn.close()
