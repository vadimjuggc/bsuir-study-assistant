"""Export BSUIR schedule and exams to an .ics iCalendar file."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

from analyzer import _parse_ru_date, lessons_for_date, week_for_date
from config import DATA_DIR, get_group, get_subgroup


def _ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _make_uid(seed: str) -> str:
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]
    return f"{digest}@bsuir-assistant.local"


def _fmt_dt(d: dt.date, time_str: str) -> str:
    hh, mm = (time_str.split(":") + ["00"])[:2]
    return f"{d.strftime('%Y%m%d')}T{hh.zfill(2)}{mm.zfill(2)}00"


def export_ics(days_ahead: int = 14, today: dt.date | None = None) -> Path:
    """Generate .ics calendar with classes for the next `days_ahead` days and all exams."""
    today = today or dt.date.today()
    sched_path = DATA_DIR / "schedule_latest.json"
    schedule = json.loads(sched_path.read_text(encoding="utf-8"))

    meta = schedule.get("_meta") or {}
    ref_week = int(meta.get("current_week") or 1)
    subgroup = get_subgroup()
    group = get_group()

    events: list[str] = []

    for offset in range(days_ahead):
        d = today + dt.timedelta(days=offset)
        w = week_for_date(d, today, ref_week)
        for lesson in lessons_for_date(schedule, d, w, subgroup):
            t_start = lesson.get("startLessonTime") or "08:30"
            t_end = lesson.get("endLessonTime") or "09:55"
            subj = lesson.get("subject") or "Занятие"
            ltype = lesson.get("lessonTypeAbbrev") or ""
            aud = ", ".join(lesson.get("auditories") or [])
            emps = ", ".join(
                f"{e.get('lastName', '')} {e.get('firstName', '')[:1]}.{e.get('middleName', '')[:1]}."
                for e in (lesson.get("employees") or [])
            )
            summary = f"{subj} [{ltype}]" if ltype else subj
            desc = f"{lesson.get('subjectFullName') or subj} | Преп.: {emps or '—'}"
            if lesson.get("note"):
                desc += f" | {lesson['note']}"

            events.extend([
                "BEGIN:VEVENT",
                f"UID:{_make_uid(f'{d}_{t_start}_{summary}_{aud}')}",
                f"DTSTART;TZID=Europe/Minsk:{_fmt_dt(d, t_start)}",
                f"DTEND;TZID=Europe/Minsk:{_fmt_dt(d, t_end)}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"LOCATION:{_ics_escape(aud)}",
                f"DESCRIPTION:{_ics_escape(desc)}",
                "END:VEVENT",
            ])

    for exam in schedule.get("exams") or []:
        ex_date = _parse_ru_date(exam.get("dateLesson"))
        if not ex_date:
            continue
        t_start = exam.get("startLessonTime") or "09:00"
        t_end = exam.get("endLessonTime") or "12:00"
        subj = exam.get("subject") or exam.get("subjectFullName") or "Экзамен"
        ltype = exam.get("lessonTypeAbbrev") or "Экзамен"
        aud = ", ".join(exam.get("auditories") or [])
        summary = f"[{ltype}] {subj}"
        events.extend([
            "BEGIN:VEVENT",
            f"UID:{_make_uid(f'exam_{ex_date}_{t_start}_{summary}')}",
            f"DTSTART;TZID=Europe/Minsk:{_fmt_dt(ex_date, t_start)}",
            f"DTEND;TZID=Europe/Minsk:{_fmt_dt(ex_date, t_end)}",
            f"SUMMARY:{_ics_escape(summary)}",
            f"LOCATION:{_ics_escape(aud)}",
            f"DESCRIPTION:{_ics_escape(exam.get('subjectFullName') or subj)}",
            "END:VEVENT",
        ])

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//BSUIR Study Assistant//RU",
        f"X-WR-CALNAME:БГУИР {group}",
        "X-WR-TIMEZONE:Europe/Minsk",
        *events,
        "END:VCALENDAR",
    ]
    out_path = DATA_DIR / f"bsuir_{group}.ics"
    out_path.write_text("\r\n".join(ics_lines) + "\r\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    p = export_ics()
    print(f"Exported iCalendar to: {p}")
