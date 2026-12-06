"""Optional Telegram notification sender (zero external dependencies)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from config import load_env


def send_telegram(text: str) -> bool:
    """Send text message via Telegram Bot API if TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID are set."""
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False

    # Telegram limit is 4096 chars per message
    chunk = text[:4000]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": chunk}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"[Telegram] Failed to send: {exc}")
        return False
