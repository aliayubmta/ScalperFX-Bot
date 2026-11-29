import json
import os
import urllib.request
from typing import Tuple

from database import db


def is_telegram_configured() -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    return bool(token and chat_id)


def send_telegram_alert(title: str, message: str, severity: str = "INFO") -> Tuple[bool, str]:
    """
    Sends critical event alerts via Telegram Bot API using environment credentials.
    Never stores bot tokens or chat IDs in source code.
    """
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False, "TELEGRAM_NOT_CONFIGURED"

    text = f"[{severity}] {title}\n{message}"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            if resp.status == 200:
                return True, "SENT"
            return False, f"HTTP_{resp.status}"
    except Exception as exc:
        db.log_decision("WARN", "TELEGRAM_ERROR", "SYSTEM", f"Telegram send failed: {type(exc).__name__}")
        return False, type(exc).__name__
