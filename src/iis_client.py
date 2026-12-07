"""Client for BSUIR IIS public API (schedule, current week, announcements, and diffs)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from config import DATA_DIR, get_group, minsk_today

BASE_URL = "https://iis.bsuir.by/api/v1"
USER_AGENT = "BSUIR-Study-Assistant/1.0"


def _get_json(endpoint: str, params: dict[str, str] | None = None, timeout: int = 15) -> Any:
    """Perform a GET request against BSUIR IIS API and parse JSON response."""
    url = f"{BASE_URL}{endpoint}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_schedule(group: str | None = None) -> dict[str, Any]:
    """Fetch full schedule (weekly classes + exams) for a student group."""
    grp = group or get_group()
    return _get_json("/schedule", {"studentGroup": grp})


def fetch_current_week() -> int | None:
    """Fetch current academic week number (1..4)."""
    data = _get_json("/schedule/current-week")
    return int(data) if isinstance(data, (int, str)) else None


def fetch_last_update(group: str | None = None) -> str | None:
    """Fetch last update date string for the student group schedule."""
    grp = group or get_group()
    try:
        data = _get_json("/last-update-date/student-group", {"groupNumber": grp})
        if isinstance(data, dict):
            return data.get("lastUpdateDate")
    except (urllib.error.URLError, urllib.error.HTTPError):
        return None
    return None


def fetch_lecturer_announcements(url_id: str) -> list[dict[str, Any]]:
    """Fetch current announcements for a lecturer by urlId."""
    data = _get_json("/announcements/employees", {"url-id": url_id})
    return data if isinstance(data, list) else []


def _lesson_signature(day: str, lesson: dict[str, Any]) -> tuple[str, ...]:
    """Create a normalized tuple representing a schedule entry for diffing."""
    auditories = ",".join(lesson.get("auditories") or [])
    weeks = ",".join(str(w) for w in (lesson.get("weekNumber") or []))
    return (
        day,
        str(lesson.get("startLessonTime") or ""),
        str(lesson.get("subject") or ""),
        str(lesson.get("lessonTypeAbbrev") or ""),
        str(lesson.get("numSubgroup") or 0),
        auditories,
        weeks,
    )


def diff_schedules(prev: dict[str, Any], curr: dict[str, Any]) -> dict[str, list[str]]:
    """Compare two schedule snapshots and return human-readable added/removed entries."""
    prev_set: set[tuple[str, ...]] = set()
    curr_set: set[tuple[str, ...]] = set()

    for day, items in (prev.get("schedules") or {}).items():
        for item in items or []:
            prev_set.add(_lesson_signature(day, item))

    for day, items in (curr.get("schedules") or {}).items():
        for item in items or []:
            curr_set.add(_lesson_signature(day, item))

    def fmt(sig: tuple[str, ...]) -> str:
        day, time_s, subj, ltype, subg, aud, weeks = sig
        subg_str = f" (подгр. {subg})" if subg != "0" else ""
        return f"{day} {time_s}: {subj} [{ltype}]{subg_str}, ауд. {aud or '—'}, нед. {weeks or 'все'}"

    added = sorted(fmt(s) for s in (curr_set - prev_set))
    removed = sorted(fmt(s) for s in (prev_set - curr_set))
    return {"added": added, "removed": removed}


def sync_schedule(group: str | None = None) -> dict[str, Any]:
    """Fetch latest schedule and current week, rotate snapshots, and compute diffs."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    grp = group or get_group()
    latest_path = DATA_DIR / "schedule_latest.json"
    prev_path = DATA_DIR / "schedule_prev.json"

    prev_data: dict[str, Any] = {}
    if latest_path.exists():
        prev_data = json.loads(latest_path.read_text(encoding="utf-8"))
        prev_path.write_text(json.dumps(prev_data, ensure_ascii=False, indent=2), encoding="utf-8")

    curr_data = fetch_schedule(grp)
    curr_week = fetch_current_week()
    last_upd = fetch_last_update(grp)

    curr_data["_meta"] = {
        "group": grp,
        "current_week": curr_week,
        "last_update_date": last_upd,
        "synced_date": minsk_today().isoformat(),
    }
    latest_path.write_text(json.dumps(curr_data, ensure_ascii=False, indent=2), encoding="utf-8")

    diffs = diff_schedules(prev_data, curr_data) if prev_data else {"added": [], "removed": []}
    return {
        "group": grp,
        "current_week": curr_week,
        "last_update_date": last_upd,
        "diffs": diffs,
        "schedule_path": str(latest_path),
    }


if __name__ == "__main__":
    result = sync_schedule()
    print(json.dumps(result, ensure_ascii=False, indent=2))
