import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from database.db import DB_PATH

BACKUP_DIR = Path(__file__).resolve().parent / "backups"


def create_database_backup(retention_count: int = 14) -> Dict[str, str]:
    """Performs a consistent online SQLite backup and prunes old snapshots."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    dest = BACKUP_DIR / f"trading_system_{ts}.db"

    src_conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    dst_conn = sqlite3.connect(str(dest), timeout=30.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    backups: List[Path] = sorted(BACKUP_DIR.glob("trading_system_*.db"), reverse=True)
    for old in backups[retention_count:]:
        try:
            old.unlink()
        except Exception:
            pass

    return {
        "backup_file": str(dest.name),
        "size_bytes": str(dest.stat().st_size),
        "retained_count": str(min(len(backups), retention_count)),
        "created_at": ts,
    }


def list_backups() -> List[Dict[str, str]]:
    if not BACKUP_DIR.exists():
        return []
    out = []
    for p in sorted(BACKUP_DIR.glob("trading_system_*.db"), reverse=True):
        out.append({"file": p.name, "size_bytes": str(p.stat().st_size)})
    return out
