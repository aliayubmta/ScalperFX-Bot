import hashlib
import importlib
import importlib.util
import os
import platform
import re
import secrets
from typing import Any, Dict, List, Optional, Tuple

from configuration.config_loader import get_instruments_config
from database import db
from python_engine.market_analysis.market_data import market_store
from python_engine.security.credentials import encrypt_secret

EXNESS_SERVERS: List[str] = [
    "Exness-MT5Trial",
    "Exness-MT5Trial2",
    "Exness-MT5Trial3",
    "Exness-MT5Trial4",
    "Exness-MT5Trial5",
    "Exness-MT5Trial6",
    "Exness-MT5Trial7",
    "Exness-MT5Trial8",
    "Exness-MT5Trial9",
    "Exness-MT5Trial10",
    "Exness-MT5Trial11",
    "Exness-MT5Trial12",
    "Exness-MT5Trial13",
    "Exness-MT5Trial14",
    "Exness-MT5Trial15",
    "Exness-MT5Trial16",
    "Exness-MT5Real",
    "Exness-MT5Real2",
    "Exness-MT5Real3",
    "Exness-MT5Real4",
    "Exness-MT5Real5",
    "Exness-MT5Real6",
    "Exness-MT5Real7",
    "Exness-MT5Real8",
    "Exness-MT5Real9",
    "Exness-MT5Real10",
    "Exness-MT5Real11",
    "Exness-MT5Real12",
    "Exness-MT5Real13",
    "Exness-MT5Real14",
]

VALID_ACCOUNT_TYPES = ("Standard", "Pro", "Raw", "Zero")
VALID_ENVIRONMENTS = ("DEMO", "LIVE")
VALID_MODES = ("EA_BRIDGE", "WINDOWS_DIRECT")
_LOGIN_RE = re.compile(r"^\d{4,16}$")
_SERVER_RE = re.compile(r"^[A-Za-z0-9._-]{3,64}$")


def hash_bridge_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_bridge_token() -> Tuple[str, str, str]:
    raw_token = f"aq_mt5_{secrets.token_urlsafe(24)}"
    token_hash = hash_bridge_token(raw_token)
    token_hint = f"{raw_token[:10]}...{raw_token[-4:]}"
    return raw_token, token_hash, token_hint


def is_native_windows_mt5_available() -> bool:
    return platform.system() == "Windows" and importlib.util.find_spec("MetaTrader5") is not None


def _normalize_account_type(value: str) -> str:
    cleaned = value.strip().lower()
    mapping = {
        "standard": "Standard",
        "pro": "Pro",
        "raw": "Raw",
        "zero": "Zero",
    }
    return mapping.get(cleaned, "")


def validate_account_payload(payload: Dict[str, Any]) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
    label = str(payload.get("label", "")).strip()
    mt5_login = str(payload.get("mt5_login", "")).strip()
    server = str(payload.get("server", "")).strip()
    account_type = _normalize_account_type(str(payload.get("account_type", "Standard")))
    environment = str(payload.get("environment", "DEMO")).strip().upper()
    connection_mode = str(payload.get("connection_mode", "EA_BRIDGE")).strip().upper()

    if not _LOGIN_RE.match(mt5_login):
        return None, "MT5 Account Login must be 4 to 16 digits (numbers only)."
    if not _SERVER_RE.match(server):
        return None, "Exness server name contains invalid characters (use e.g. Exness-MT5Trial8 or Exness-MT5Real)."
    if not account_type:
        return None, "Account type must be Standard, Pro, Raw, or Zero."
    if environment not in VALID_ENVIRONMENTS:
        return None, "Environment must be DEMO or LIVE."
    if connection_mode not in VALID_MODES:
        return None, "Connection mode must be EA_BRIDGE or WINDOWS_DIRECT."

    if not label:
        label = f"Trader {mt5_login}"
    if len(label) > 48:
        label = label[:48]

    return (
        {
            "label": label,
            "mt5_login": mt5_login,
            "server": server,
            "account_type": account_type,
            "environment": environment,
            "connection_mode": connection_mode,
        },
        None,
    )


def build_mt5_preset_content(
    bridge_url: str,
    bridge_token: str,
    authorize_live: bool = False,
) -> str:
    cfg = get_instruments_config()
    enabled = [sym for sym, prof in cfg.get("instruments", {}).items() if prof.get("enabled", True)]
    symbols_csv = ",".join(enabled) if enabled else "EURUSD,GBPUSD,USDJPY,USDCHF,USDCAD,AUDUSD,NZDUSD,XAUUSD"
    safe_url = bridge_url.strip().rstrip("/")
    lines = [
        f"InpPythonBridgeUrl={safe_url}",
        f"InpBridgeToken={bridge_token}",
        f"InpSymbolsCSV={symbols_csv}",
        "InpMagicNumber=20261128",
        "InpRiskPerTradePct=0.25",
        "InpMaxDailyLossPct=2.0",
        "InpMaxDrawdownPct=6.0",
        "InpMinConfidence=82.0",
        "InpPollIntervalSec=5",
        "InpAllowAutoTrading=true",
        f"InpAuthorizeLiveTrading={'true' if authorize_live else 'false'}",
    ]
    return "\r\n".join(lines) + "\r\n"


def _attempt_native_windows_login(mt5_login: str, password: str, server: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not is_native_windows_mt5_available():
        return (
            False,
            "Direct Windows MT5 terminal login requires running the Python engine on a Windows PC or VPS with MetaTrader 5 and the MetaTrader5 Python package installed. Use the generated Bridge Token & .set preset with your Exness MT5 Expert Advisor to connect remotely to this server.",
            None,
        )
    if not password:
        return False, "MT5 trading password is required for Direct Windows MT5 login.", None

    try:
        mt5 = importlib.import_module("MetaTrader5")
        initialized = mt5.initialize(login=int(mt5_login), password=password, server=server)
        if not initialized:
            err = mt5.last_error()
            return False, f"MetaTrader 5 rejected login or terminal failed to initialize: {err}", None
        info = mt5.account_info()
        if info is None:
            return False, "MetaTrader 5 initialized but account_info() returned None.", None

        acct_snapshot = {
            "balance": float(getattr(info, "balance", 0.0)),
            "equity": float(getattr(info, "equity", 0.0)),
            "margin_used": float(getattr(info, "margin", 0.0)),
            "free_margin": float(getattr(info, "margin_free", 0.0)),
            "leverage": int(getattr(info, "leverage", 100) or 100),
            "currency": str(getattr(info, "currency", "USD") or "USD"),
            "trade_mode": "LIVE" if int(getattr(info, "trade_mode", 0)) == 2 else "DEMO",
        }
        return True, f"Connected directly to {server} (Login {mt5_login}).", acct_snapshot
    except Exception as exc:
        return False, f"Direct MT5 initialization error: {exc}", None


def connect_mt5_account_profile(
    payload: Dict[str, Any],
    bridge_base_url: str = "http://127.0.0.1:3000",
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    cleaned, err = validate_account_payload(payload)
    if err or not cleaned:
        return None, err or "Invalid account payload"

    raw_password = str(payload.get("password", ""))
    encrypted_pw = encrypt_secret(raw_password) if raw_password else ""

    raw_token, token_hash, token_hint = generate_bridge_token()

    initial_status = "AWAITING_MT5"
    last_error = ""
    connected_now = False

    account_id = db.upsert_mt5_account(
        label=cleaned["label"],
        mt5_login=cleaned["mt5_login"],
        server=cleaned["server"],
        account_type=cleaned["account_type"],
        environment=cleaned["environment"],
        connection_mode=cleaned["connection_mode"],
        encrypted_password=encrypted_pw,
        bridge_token_hash=token_hash,
        bridge_token_hint=token_hint,
        status=initial_status,
        last_error=last_error,
        activate=True,
    )

    if cleaned["connection_mode"] == "WINDOWS_DIRECT":
        ok, msg, acct_snap = _attempt_native_windows_login(
            cleaned["mt5_login"],
            raw_password,
            cleaned["server"],
        )
        if ok and acct_snap:
            connected_now = True
            initial_status = "CONNECTED"
            db.update_mt5_account_status(account_id, "CONNECTED", "", connected=True)
            db.set_system_state("mt5_connected", "true")
            db.set_system_state("mt5_last_heartbeat", db.utc_now_iso())
            prev = db.get_account_state() or {}
            eq = acct_snap["equity"]
            peak = max(float(prev.get("peak_equity", eq)), eq)
            dd = round(max(0.0, ((peak - eq) / max(peak, 1.0)) * 100.0), 2)
            db.upsert_account_state(
                {
                    "balance": acct_snap["balance"],
                    "equity": eq,
                    "peak_equity": peak,
                    "day_start_equity": float(prev.get("day_start_equity", acct_snap["balance"])),
                    "daily_pnl": float(prev.get("daily_pnl", 0.0)),
                    "weekly_pnl": float(prev.get("weekly_pnl", 0.0)),
                    "monthly_pnl": float(prev.get("monthly_pnl", 0.0)),
                    "drawdown_pct": dd,
                    "margin_used": acct_snap["margin_used"],
                    "free_margin": acct_snap["free_margin"],
                    "leverage": acct_snap["leverage"],
                    "currency": acct_snap["currency"],
                }
            )
        else:
            initial_status = "WINDOWS_HOST_REQUIRED" if not is_native_windows_mt5_available() else "ERROR"
            last_error = msg
            db.update_mt5_account_status(account_id, initial_status, msg, connected=False)

    market_store.set_active_broker_profile(
        server=cleaned["server"],
        account_type=cleaned["account_type"],
        trade_mode=cleaned["environment"],
    )

    db.log_decision(
        "INFO",
        "MT5_ACCOUNT_PROFILE",
        "BROKER",
        f"Registered Exness MT5 profile '{cleaned['label']}' (Login {cleaned['mt5_login']}, {cleaned['server']}, {cleaned['account_type']}, {cleaned['environment']}, mode={cleaned['connection_mode']}).",
    )

    account_row = db.get_mt5_account(account_id)
    state = db.get_system_state_map()
    live_gate_open = state.get("live_trading_authorized", "false") == "true" and cleaned["environment"] == "LIVE"
    preset_content = build_mt5_preset_content(bridge_base_url, raw_token, authorize_live=live_gate_open)

    return (
        {
            "account": account_row,
            "bridge_token": raw_token,
            "preset_filename": f"AegisQuant_{cleaned['mt5_login']}.set",
            "preset_content": preset_content,
            "connected": connected_now,
            "native_mt5_available": is_native_windows_mt5_available(),
            "master_key_configured": bool(os.environ.get("AEGIS_MASTER_KEY", "").strip()),
            "message": last_error
            if last_error
            else (
                "Connected directly to Exness MT5 terminal."
                if connected_now
                else "Exness profile saved. Load the generated Bridge Token or .set preset into AI_Forex_Scalper.mq5 on your Windows/Mac MT5 terminal to begin streaming ticks and executing trades."
            ),
        },
        None,
    )


def activate_mt5_account_profile(account_id: int) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    acct = db.set_active_mt5_account(account_id)
    if not acct:
        return None, "MT5 account profile not found."

    market_store.set_active_broker_profile(
        server=acct["server"],
        account_type=acct["account_type"],
        trade_mode=acct["environment"],
    )

    msg = f"Switched active Exness profile to '{acct['label']}' ({acct['server']})."
    connected_now = acct.get("status") == "CONNECTED"
    if acct.get("connection_mode") == "WINDOWS_DIRECT" and is_native_windows_mt5_available():
        from python_engine.security.credentials import decrypt_secret

        enc = db.get_mt5_account_encrypted_password(account_id)
        pw = decrypt_secret(enc) if enc else None
        if pw:
            ok, login_msg, _snap = _attempt_native_windows_login(acct["mt5_login"], pw, acct["server"])
            if ok:
                db.update_mt5_account_status(account_id, "CONNECTED", "", connected=True)
                db.set_system_state("mt5_connected", "true")
                connected_now = True
            else:
                db.update_mt5_account_status(account_id, "ERROR", login_msg, connected=False)
            msg = login_msg

    db.log_decision("INFO", "MT5_ACCOUNT_SWITCH", "BROKER", msg)
    return {
        "account": db.get_mt5_account(account_id),
        "connected": connected_now,
        "message": msg,
    }, None


def rotate_mt5_account_token(
    account_id: int,
    bridge_base_url: str = "http://127.0.0.1:3000",
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    existing = db.get_mt5_account(account_id)
    if not existing:
        return None, "MT5 account profile not found."
    raw_token, token_hash, token_hint = generate_bridge_token()
    updated = db.update_mt5_account_bridge_token(account_id, token_hash, token_hint)
    state = db.get_system_state_map()
    live_gate_open = state.get("live_trading_authorized", "false") == "true" and existing["environment"] == "LIVE"
    preset_content = build_mt5_preset_content(bridge_base_url, raw_token, authorize_live=live_gate_open)
    db.log_decision("INFO", "MT5_TOKEN_ROTATED", "BROKER", f"Rotated EA bridge token for '{existing['label']}' ({existing['mt5_login']}).")
    return {
        "account": updated,
        "bridge_token": raw_token,
        "preset_filename": f"AegisQuant_{existing['mt5_login']}.set",
        "preset_content": preset_content,
    }, None

