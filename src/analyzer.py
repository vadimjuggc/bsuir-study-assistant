"""Study analytics, omission budget, smart lab deadlines, and actionable daily digest."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from config import DATA_DIR, REPORTS_DIR, get_subgroup, minsk_today

WEEKDAYS_RU = [
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
]


def _parse_ru_date(val: str | None) -> dt.date | None:
    if not val:
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(val.strip(), fmt).date()
        except ValueError:
            continue
    return None


def week_for_date(target_date: dt.date, ref_date: dt.date, ref_week: int) -> int:
    """Compute BSUIR academic week (1..4) for target_date given a reference date & week."""
    ref_monday = ref_date - dt.timedelta(days=ref_date.weekday())
    tgt_monday = target_date - dt.timedelta(days=target_date.weekday())
    delta_weeks = (tgt_monday - ref_monday).days // 7
    return ((ref_week - 1 + delta_weeks) % 4) + 1


def lessons_for_date(
    schedule: dict[str, Any],
    target_date: dt.date,
    acad_week: int,
    subgroup: int = 0,
) -> list[dict[str, Any]]:
    """Filter schedule lessons active on target_date for given academic week and subgroup."""
    day_name = WEEKDAYS_RU[target_date.weekday()]
    raw_lessons = (schedule.get("schedules") or {}).get(day_name) or []
    active: list[dict[str, Any]] = []

    for lesson in raw_lessons:
        weeks = lesson.get("weekNumber") or []
        if weeks and acad_week not in weeks:
            continue

        l_subg = int(lesson.get("numSubgroup") or 0)
        if subgroup in (1, 2) and l_subg not in (0, subgroup):
            continue

        start_d = _parse_ru_date(lesson.get("startLessonDate"))
        end_d = _parse_ru_date(lesson.get("endLessonDate"))
        exact_d = _parse_ru_date(lesson.get("dateLesson"))

        if exact_d and exact_d != target_date:
            continue
        if start_d and target_date < start_d:
            continue
        if end_d and target_date > end_d:
            continue

        active.append(lesson)

    active.sort(key=lambda x: x.get("startLessonTime") or "99:99")
    return active


def analyze_omissions(state: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    """Compute monthly and semester unexcused hours (excluding ignored subjects)."""
    today = today or minsk_today()
    curr_ym = today.strftime("%Y-%m")
    om = state.get("omissions") or {}
    ignored = set(om.get("ignored_subjects") or [])
    entries = om.get("unexcused_entries") or []

    counted_by_subj: dict[str, int] = {}
    by_month: dict[str, int] = {}
    ignored_hours = 0

    for entry in entries:
        subj = entry.get("subject", "")
        hrs = int(entry.get("hours", 0))
        ym = (entry.get("date") or "")[:7]
        if subj in ignored:
            ignored_hours += hrs
            continue
        counted_by_subj[subj] = counted_by_subj.get(subj, 0) + hrs
        if ym:
            by_month[ym] = by_month.get(ym, 0) + hrs

    counted_total = sum(counted_by_subj.values())
    curr_month_hours = by_month.get(curr_ym, 0)
    thresholds = om.get("thresholds") or {"monthly_scholarship_limit_h": 10}
    monthly_limit = int(thresholds.get("monthly_scholarship_limit_h", 10))

    return {
        "raw_total": om.get("unexcused_hours_total", counted_total + ignored_hours),
        "ignored_hours": ignored_hours,
        "ignored_subjects": sorted(ignored),
        "counted_total": counted_total,
        "counted_by_subj": counted_by_subj,
        "by_month": dict(sorted(by_month.items())),
        "curr_ym": curr_ym,
        "curr_month_hours": curr_month_hours,
        "monthly_limit": monthly_limit,
        "left_this_month": max(monthly_limit - curr_month_hours, 0),
    }


def generate_lab_deadlines(state: dict[str, Any], today: dt.date) -> list[dict[str, Any]]:
    """Create paced target deadlines for all remaining labs and course project before semester end."""
    sem_end = _parse_ru_date(state.get("semester_end_target")) or dt.date(2026, 12, 26)
    days_avail = max((sem_end - today).days, 1)
    plan: list[dict[str, Any]] = []

    for subj in state.get("subjects") or []:
        code = subj["code"]
        labs = subj.get("labs") or {}
        done, total = labs.get("done", 0), labs.get("total", 0)
        rem = total - done
        if rem > 0:
            step = max(days_avail // (rem + 1), 2)
            for idx, lab_num in enumerate(range(done + 1, total + 1), start=1):
                due = min(today + dt.timedelta(days=step * idx), sem_end)
                plan.append({
                    "due_date": due,
                    "subject": code,
                    "task": f"ЛР №{lab_num} (из {total})",
                    "days_left": (due - today).days,
                    "priority": "CRITICAL" if done == 0 else "HIGH",
                })

        cp = subj.get("course_project")
        if cp and cp.get("progress_pct", 100) < 100:
            pct = cp["progress_pct"]
            due = min(today + dt.timedelta(days=max(days_avail - 3, 5)), sem_end)
            plan.append({
                "due_date": due,
                "subject": code,
                "task": f"Курсовой проект: добить с {pct}% до 100%",
                "days_left": (due - today).days,
                "priority": "HIGH",
            })

    plan.sort(key=lambda x: (x["due_date"], 0 if x["priority"] == "CRITICAL" else 1))
    return plan


def compute_gpa_targets(state: dict[str, Any]) -> dict[str, Any]:
    """Compute current average across marks and subject breakdown."""
    all_marks: list[int] = []
    subject_avgs: dict[str, float] = {}

    for subj in state.get("subjects") or []:
        s_marks: list[int] = []
        for lst in (subj.get("marks") or {}).values():
            s_marks.extend(lst)
        if s_marks:
            subject_avgs[subj["code"]] = round(sum(s_marks) / len(s_marks), 2)
            all_marks.extend(s_marks)

    running_avg = round(sum(all_marks) / len(all_marks), 2) if all_marks else 0.0
    return {
        "overall_gpa": (state.get("gpa") or {}).get("overall", 0.0),
        "semester_running_avg": running_avg,
        "subject_avgs": subject_avgs,
    }


def build_daily_report(
    today: dt.date | None = None,
    diffs: dict[str, list[str]] | None = None,
) -> tuple[str, str]:
    """Generate actionable Markdown daily digest and return (report_text, report_path)."""
    today = today or minsk_today()
    tomorrow = today + dt.timedelta(days=1)

    state = json.loads((DATA_DIR / "student_state.json").read_text(encoding="utf-8"))
    sched_path = DATA_DIR / "schedule_latest.json"
    schedule = json.loads(sched_path.read_text(encoding="utf-8")) if sched_path.exists() else {}

    meta = schedule.get("_meta") or {}
    ref_week = int(meta.get("current_week") or 1)
    subgroup = get_subgroup()

    tmrw_week = week_for_date(tomorrow, today, ref_week)
    tmrw_lessons = lessons_for_date(schedule, tomorrow, tmrw_week, subgroup)

    om_info = analyze_omissions(state)
    deadlines = generate_lab_deadlines(state, today)
    gpa_info = compute_gpa_targets(state)

    # Identify subjects with pending work or absences that appear tomorrow
    pending_codes = {
        s["code"]
        for s in (state.get("subjects") or [])
        if (s.get("labs", {}).get("done", 0) < s.get("labs", {}).get("total", 0))
        or (s.get("course_project") and s["course_project"].get("progress_pct", 100) < 100)
    }
    absence_codes = set(om_info["counted_by_subj"].keys())

    lines: list[str] = [
        f"# Учебный контроль БГУИР — {today.strftime('%d.%m.%Y')} ({WEEKDAYS_RU[today.weekday()]})",
        f"Группа: **{state['student']['group']}** (подгруппа **{subgroup or 'все'}**) | Неделя: **{ref_week}** | Общий балл: **{gpa_info['overall_gpa']}** | Текущий ср. балл: **{gpa_info['semester_running_avg']}**",
        "",
    ]

    if diffs and (diffs.get("added") or diffs.get("removed")):
        lines.append("## Изменения в расписании ИИС")
        for item in diffs.get("added") or []:
            lines.append(f"- [+] {item}")
        for item in diffs.get("removed") or []:
            lines.append(f"- [-] {item}")
        lines.append("")

    lines.append("## 1. Бюджет пропусков (лимит 10 ч/месяц, без учёта ФизК и кураторского)")
    lines.append(
        f"- **В этом месяце ({om_info['curr_ym']}):** `{om_info['curr_month_hours']} ч` из `{om_info['monthly_limit']} ч` "
        f"— **осталось {om_info['left_this_month']} ч ({om_info['left_this_month'] // 2} пар)**."
    )
    lines.append(
        f"- **За весь семестр:** `{om_info['counted_total']} ч` учитываемых "
        f"*(+{om_info['ignored_hours']} ч за {', '.join(om_info['ignored_subjects'])} не считаются)*."
    )
    months_str = ", ".join(f"{m}: {h} ч" for m, h in om_info["by_month"].items())
    lines.append(f"- **По месяцам:** {months_str}")
    lines.append("")

    lines.append("## 2. Рекомендуемые дедлайны по лабам и курсовому (до 26.12)")
    lines.append("*(Преподаватели не выставили даты в ИИС, поэтому план разбит равномерно до зачётной недели)*")
    for item in deadlines[:8]:
        lines.append(
            f"- **{item['due_date'].strftime('%d.%m')}** (через {item['days_left']} дн.) — **[{item['priority']}] {item['subject']}**: {item['task']}"
        )
    if len(deadlines) > 8:
        lines.append(f"- *...и ещё {len(deadlines) - 8} задач(и) ближе к концу декабря*")
    lines.append("")

    lines.append("## 3. Сессия и экзамены (обратный отсчёт)")
    for subj in state.get("subjects") or []:
        ex_d = _parse_ru_date(subj.get("exam_date"))
        if ex_d:
            days_left = (ex_d - today).days
            prep_start = ex_d - dt.timedelta(days=5)
            lines.append(
                f"- **{ex_d.strftime('%d.%m.%Y')}** (через {days_left} дн.) — **{subj['code']}** ({subj.get('lecturer') or '—'}) | Начать плотно учить: `{prep_start.strftime('%d.%m')}`"
            )
    lines.append("")

    lines.append(f"## 4. На что обратить внимание завтра ({tomorrow.strftime('%d.%m')}, {WEEKDAYS_RU[tomorrow.weekday()]}, нед. {tmrw_week})")
    if not tmrw_lessons:
        lines.append("- Завтра пар нет.")
    else:
        for l in tmrw_lessons:
            code = l.get("subject") or ""
            flags: list[str] = []
            if code in pending_codes:
                flags.append("есть несданные лабы/КП")
            if code in absence_codes:
                flags.append(f"уже есть {om_info['counted_by_subj'][code]} ч пропусков — лучше не пропускать")
            flag_str = f" — **ВАЖНО: {'; '.join(flags)}**" if flags else ""
            lines.append(
                f"- `{l.get('startLessonTime')}–{l.get('endLessonTime')}` **{code}** [{l.get('lessonTypeAbbrev')}]{flag_str}"
            )

    report_text = "\n".join(lines) + "\n"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"daily_{today.isoformat()}.md"
    report_path.write_text(report_text, encoding="utf-8")
    return report_text, str(report_path)


if __name__ == "__main__":
    text, path = build_daily_report()
    print(text)
    print(f"[Saved to {path}]")
