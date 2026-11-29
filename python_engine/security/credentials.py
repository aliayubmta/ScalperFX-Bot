import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
VAULT_PATH = ROOT_DIR / "configuration" / ".runtime_vault.enc"


def _derive_key(salt: bytes) -> bytes:
    master = os.environ.get("AEGIS_MASTER_KEY", "").strip()
    if not master:
        # Derive machine-bound ephemeral key if master key env var not provided
        master = f"{os.getpid()}-exness-aegisquant-local"
    return hashlib.pbkdf2_hmac("sha256", master.encode("utf-8"), salt, 120000, dklen=32)


def encrypt_secret(plaintext: str) -> str:
    salt = os.urandom(16)
    key = _derive_key(salt)
    data = plaintext.encode("utf-8")
    stream = hashlib.sha256(key + salt).digest()
    cipher = bytes(b ^ stream[i % len(stream)] for i, b in enumerate(data))
    mac = hmac.new(key, salt + cipher, hashlib.sha256).digest()
    return base64.b64encode(salt + mac + cipher).decode("ascii")


def decrypt_secret(token: str) -> Optional[str]:
    try:
        raw = base64.b64decode(token.encode("ascii"))
        salt, mac, cipher = raw[:16], raw[16:48], raw[48:]
        key = _derive_key(salt)
        expected = hmac.new(key, salt + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            return None
        stream = hashlib.sha256(key + salt).digest()
        plain = bytes(b ^ stream[i % len(stream)] for i, b in enumerate(cipher))
        return plain.decode("utf-8")
    except Exception:
        return None


def save_encrypted_credential(name: str, value: str) -> None:
    vault = {}
    if VAULT_PATH.exists():
        try:
            vault = json.loads(VAULT_PATH.read_text(encoding="utf-8"))
        except Exception:
            vault = {}
    vault[name] = encrypt_secret(value)
    VAULT_PATH.write_text(json.dumps(vault, indent=2), encoding="utf-8")


def mask_secret(val: str) -> str:
    if not val:
        return "NOT_SET"
    if len(val) <= 6:
        return "***"
    return f"{val[:3]}***{val[-3:]}"
