"""Configuration and environment loader for BSUIR Study Assistant."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
REPORTS_DIR = ROOT_DIR / "reports"
LABS_DIR = ROOT_DIR / "labs"
MINSK_TZ = dt.timezone(dt.timedelta(hours=3))


def minsk_now() -> dt.datetime:
    """Return current datetime in Europe/Minsk (UTC+3)."""
    return dt.datetime.now(MINSK_TZ)


def minsk_today() -> dt.date:
    """Return current date in Europe/Minsk (UTC+3)."""
    return minsk_now().date()


def load_env(env_path: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from .env into os.environ (without overwriting existing vars)."""
    path = env_path or (ROOT_DIR / ".env")
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)
            loaded[key] = val
    return loaded


def get_group() -> str:
    """Return configured BSUIR student group number."""
    load_env()
    return os.environ.get("IIS_GROUP", "513801").strip() or "513801"


def get_subgroup() -> int:
    """Return configured subgroup (0 = all, 1 or 2)."""
    load_env()
    raw = os.environ.get("IIS_SUBGROUP", "0").strip()
    try:
        return int(raw)
    except ValueError:
        return 0
