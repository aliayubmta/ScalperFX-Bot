import json
import os
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(__file__).resolve().parent

_EXNESS_PROFILE_MAP = {
    "standard": "Standard",
    "pro": "Pro",
    "raw": "Raw",
    "raw spread": "Raw",
    "zero": "Zero",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_instruments_config() -> Dict[str, Any]:
    return load_json(CONFIG_DIR / "instruments.json")


def get_risk_policy() -> Dict[str, Any]:
    return load_json(CONFIG_DIR / "risk_policy.json")


def get_exness_account_profile(default: str = "Standard") -> str:
    raw = os.environ.get("EXNESS_ACCOUNT_PROFILE", "").strip().lower()
    if raw in _EXNESS_PROFILE_MAP:
        return _EXNESS_PROFILE_MAP[raw]
    return default


def get_system_settings() -> Dict[str, Any]:
    settings = load_json(CONFIG_DIR / "system_settings.json")
    settings["account_type"] = get_exness_account_profile(str(settings.get("account_type", "Standard")))
    return settings


def add_or_update_instrument(symbol: str, profile: Dict[str, Any]) -> Dict[str, Any]:
    cfg = get_instruments_config()
    if not cfg.get("allow_custom_broker_symbols", True):
        raise ValueError("Custom broker symbols are disabled in configuration.")
    sym = symbol.strip().upper()
    cfg["instruments"][sym] = profile
    save_json(CONFIG_DIR / "instruments.json", cfg)
    return cfg
