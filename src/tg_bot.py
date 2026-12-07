"""Interactive Telegram bot for BSUIR Study Assistant (Webhook on Render + local polling fallback)."""

from __future__ import annotations

import http.server
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import ROOT_DIR, load_env, minsk_now
from iis_client import sync_schedule
from tg_views import (
    apply_progress_action,
    get_pending_lab_buttons,
    refresh_iis_and_render,
    render_focus_plan,
    render_labs_and_deadlines,
    render_lecturer_announcements,
    render_omissions,
    render_session_and_gpa,
    render_summary,
)

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": "📊 Сводка"}, {"text": "🧠 План на сегодня"}],
        [{"text": "🔥 Дедлайны и лабы"}, {"text": "⚠️ Пропуски"}],
        [{"text": "🎓 Сессия и балл"}, {"text": "📢 Объявления"}],
        [{"text": "✅ Отметить лабу"}, {"text": "🔄 Обновить ИИС"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}


def _api_call(token: str, method: str, payload: dict[str, Any] | None = None, timeout: int = 35) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _send_message(
    token: str,
    chat_id: str | int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
) -> bool:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text[:4096],
        "parse_mode": "HTML",
        "reply_markup": reply_markup or MAIN_KEYBOARD,
    }
    try:
        _api_call(token, "sendMessage", payload, timeout=15)
        return True
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"[TG sendMessage error] {exc}")
        return False


def _answer_callback(token: str, callback_id: str) -> None:
    try:
        _api_call(token, "answerCallbackQuery", {"callback_query_id": callback_id}, timeout=10)
    except (urllib.error.URLError, urllib.error.HTTPError):
        pass


def _save_chat_id_to_env(chat_id: str) -> None:
    os.environ["TELEGRAM_CHAT_ID"] = chat_id
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    lines = env_path.read_text(encoding="utf-8").splitlines()
    updated = []
    found = False
    for line in lines:
        if line.strip().startswith("TELEGRAM_CHAT_ID="):
            updated.append(f"TELEGRAM_CHAT_ID={chat_id}")
            found = True
        else:
            updated.append(line)
    if not found:
        updated.append(f"TELEGRAM_CHAT_ID={chat_id}")
    env_path.write_text("\n".join(updated) + "\n", encoding="utf-8")


def _handle_update(token: str, bot_id: str, upd: dict[str, Any]) -> None:
    """Process a single Telegram update (from Webhook or getUpdates)."""
    try:
        if "callback_query" in upd:
            cq = upd["callback_query"]
            chat_id = str(cq["message"]["chat"]["id"])
            _answer_callback(token, cq["id"])
            msg = apply_progress_action(cq.get("data") or "")
            _send_message(token, chat_id, msg)
            _send_message(token, chat_id, render_labs_and_deadlines())
            return

        msg = upd.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id") or "")
        text = (msg.get("text") or "").strip()
        if not chat_id or not text:
            return

        curr_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if curr_id in ("", bot_id):
            _save_chat_id_to_env(chat_id)

        if text in ("/start", "/menu"):
            _send_message(
                token,
                chat_id,
                "👋 <b>Привет! Я твой учебный ассистент БГУИР (гр. 513801, 1 подгр.).</b>\n\n"
                "Уведомления подключены — буду присылать сводки в <b>08:00</b> и <b>20:00</b> (по Минску), "
                "а в любой момент ты можешь нажать кнопки ниже:",
            )
            _send_message(token, chat_id, render_summary())
        elif text == "📊 Сводка":
            _send_message(token, chat_id, render_summary())
        elif text == "🧠 План на сегодня":
            _send_message(token, chat_id, render_focus_plan())
        elif text == "🔥 Дедлайны и лабы":
            _send_message(token, chat_id, render_labs_and_deadlines())
        elif text == "⚠️ Пропуски":
            _send_message(token, chat_id, render_omissions())
        elif text == "🎓 Сессия и балл":
            _send_message(token, chat_id, render_session_and_gpa())
        elif text == "📢 Объявления":
            _send_message(token, chat_id, render_lecturer_announcements())
        elif text == "✅ Отметить лабу":
            buttons = get_pending_lab_buttons()
            if not buttons:
                _send_message(token, chat_id, "🎉 Все лабораторные и курсовой уже закрыты!")
            else:
                _send_message(
                    token,
                    chat_id,
                    "Выбери, что ты сдал:",
                    reply_markup={"inline_keyboard": buttons},
                )
        elif text == "🔄 Обновить ИИС":
            _send_message(token, chat_id, refresh_iis_and_render())
        else:
            _send_message(token, chat_id, "Выбери нужный раздел на кнопках внизу 👇")
    except Exception as exc:
        print(f"[Update error] {exc}")


def send_scheduled_digest(token: str, bot_id: str) -> bool:
    """Sync IIS schedule and send daily summary to configured TELEGRAM_CHAT_ID."""
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not chat_id or chat_id == bot_id:
        print("[Digest skipped] TELEGRAM_CHAT_ID is not configured")
        return False
    try:
        sync_schedule()
    except Exception as exc:
        print(f"[Digest sync warning] {exc}")
    return _send_message(token, chat_id, render_summary())


def _scheduler_loop(token: str, bot_id: str) -> None:
    """Send automatic digests at 08:00 and 20:00 Europe/Minsk time when awake."""
    sent_slots: set[str] = set()
    while True:
        try:
            now = minsk_now()
            slot = now.strftime("%Y-%m-%d %H")
            if now.hour in (8, 20) and now.minute < 10 and slot not in sent_slots:
                if send_scheduled_digest(token, bot_id):
                    sent_slots.add(slot)
        except Exception as exc:
            print(f"[Scheduler error] {exc}")
        time.sleep(30)


def _make_handler(token: str, bot_id: str) -> type[http.server.BaseHTTPRequestHandler]:
    class BotHandler(http.server.BaseHTTPRequestHandler):
        def _reply(self, status: int, body: bytes, content_type: str = "text/plain; charset=utf-8") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/notify":
                ok = send_scheduled_digest(token, bot_id)
                self._reply(200, json.dumps({"ok": ok}).encode("utf-8"), "application/json")
                return
            self._reply(200, b"OK")

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            if path == "/notify":
                ok = send_scheduled_digest(token, bot_id)
                self._reply(200, json.dumps({"ok": ok}).encode("utf-8"), "application/json")
                return
            if path == "/webhook":
                try:
                    upd = json.loads(raw.decode("utf-8"))
                    threading.Thread(target=_handle_update, args=(token, bot_id, upd), daemon=True).start()
                except Exception as exc:
                    print(f"[Webhook parse error] {exc}")
                self._reply(200, b'{"ok":true}', "application/json")
                return
            self._reply(404, b"Not found")

        def log_message(self, format: str, *args: Any) -> None:
            return

    return BotHandler


def run_bot() -> None:
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in .env")

    me = _api_call(token, "getMe", timeout=15)
    bot_id = str(me["result"]["id"])
    print(f"Started @{me['result'].get('username')} (id={bot_id})")

    sched_thread = threading.Thread(target=_scheduler_loop, args=(token, bot_id), daemon=True)
    sched_thread.start()

    base_url = (os.environ.get("WEBHOOK_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    port = int(os.environ.get("PORT", "8080"))
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), _make_handler(token, bot_id))

    if base_url:
        webhook_url = f"{base_url}/webhook"
        res = _api_call(token, "setWebhook", {"url": webhook_url, "drop_pending_updates": False}, timeout=15)
        print(f"Webhook mode enabled -> {webhook_url} ({res.get('ok')})")
        server.serve_forever()
    else:
        _api_call(token, "deleteWebhook", {"drop_pending_updates": False}, timeout=15)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print("Polling mode enabled (local)")
        offset = 0
        while True:
            try:
                resp = _api_call(token, "getUpdates", {"offset": offset, "timeout": 25}, timeout=35)
                for upd in resp.get("result") or []:
                    offset = upd["update_id"] + 1
                    _handle_update(token, bot_id, upd)
            except Exception as exc:
                print(f"[Polling error] {exc}")
                time.sleep(3)


if __name__ == "__main__":
    run_bot()
