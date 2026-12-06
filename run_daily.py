"""Main daily orchestrator: sync IIS schedule -> analyze -> export .ics -> notify."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from analyzer import build_daily_report
from calendar_export import export_ics
from iis_client import sync_schedule
from notify import send_telegram


def main() -> None:
    sync_info = sync_schedule()
    report_text, report_path = build_daily_report(diffs=sync_info.get("diffs"))
    ics_path = export_ics()
    tg_sent = send_telegram(report_text)

    print(report_text)
    print(f"Report saved: {report_path}")
    print(f"Calendar exported: {ics_path}")
    print(f"Telegram sent: {'yes' if tg_sent else 'no (configure .env to enable)'}")


if __name__ == "__main__":
    main()
