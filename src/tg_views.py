"""HTML card formatters and state mutations for the Telegram bot UI."""

from __future__ import annotations

import datetime as dt
import html
import json
from typing import Any

from analyzer import (
    WEEKDAYS_RU,
    _parse_ru_date,
    analyze_omissions,
    compute_gpa_targets,
    generate_lab_deadlines,
    lessons_for_date,
    week_for_date,
)
from config import DATA_DIR, get_subgroup, minsk_today
from iis_client import fetch_lecturer_announcements, sync_schedule


def _ensure_fresh_schedule() -> dict[str, Any]:
    """Ensure schedule_latest.json exists and was synced on the current Minsk date."""
    p = DATA_DIR / "schedule_latest.json"
    today_iso = minsk_today().isoformat()
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        if (data.get("_meta") or {}).get("synced_date") == today_iso:
            return data
    try:
        sync_schedule()
    except Exception:
        pass
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _load_state() -> dict[str, Any]:
    return json.loads((DATA_DIR / "student_state.json").read_text(encoding="utf-8"))


def _save_state(state: dict[str, Any]) -> None:
    (DATA_DIR / "student_state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _load_schedule() -> dict[str, Any]:
    return _ensure_fresh_schedule()


def _progress_bar(done: int, total: int, width: int = 8) -> str:
    if total <= 0:
        return "—"
    filled = round(width * done / total)
    return "🟩" * filled + "⬜" * (width - filled)


def render_summary() -> str:
    """Render concise, high-signal daily summary card in Telegram HTML."""
    today = minsk_today()
    tomorrow = today + dt.timedelta(days=1)
    state = _load_state()
    sched = _load_schedule()
    meta = sched.get("_meta") or {}
    ref_week = int(meta.get("current_week") or 1)
    subgroup = get_subgroup()

    tmrw_week = week_for_date(tomorrow, today, ref_week)
    tmrw_lessons = lessons_for_date(sched, tomorrow, tmrw_week, subgroup)
    om = analyze_omissions(state, today)
    deadlines = generate_lab_deadlines(state, today)
    gpa = compute_gpa_targets(state)

    pending_codes = {
        s["code"]
        for s in (state.get("subjects") or [])
        if (s.get("labs", {}).get("done", 0) < s.get("labs", {}).get("total", 0))
        or (s.get("course_project") and s["course_project"].get("progress_pct", 100) < 100)
    }

    lines = [
        f"📊 <b>Учебная сводка — {today.strftime('%d.%m.%Y')}</b> ({WEEKDAYS_RU[today.weekday()]})",
        f"🎓 Гр. <b>{state['student']['group']}</b> (подгр. {subgroup or 'все'}) • Неделя <b>{ref_week}</b> • Балл: <b>{gpa['overall_gpa']}</b>",
        "",
        f"🟢 <b>Пропуски ({om['curr_ym']}):</b> <code>{om['curr_month_hours']} ч / {om['monthly_limit']} ч</code> "
        f"(запас <b>{om['left_this_month']} ч</b> = {om['left_this_month'] // 2} пар)",
        "",
        "🔥 <b>Ближайшие дедлайны:</b>",
    ]
    for item in deadlines[:4]:
        icon = "🔴" if item["priority"] == "CRITICAL" else "🟠"
        lines.append(
            f"{icon} <b>{item['due_date'].strftime('%d.%m')}</b> (через {item['days_left']} дн.) — <b>{html.escape(item['subject'])}</b>: {html.escape(item['task'])}"
        )

    lines.append("")
    lines.append(f"📅 <b>На что обратить внимание завтра ({tomorrow.strftime('%d.%m')}, нед. {tmrw_week}):</b>")
    if not tmrw_lessons:
        lines.append("• Завтра пар нет 🎉")
    else:
        for l in tmrw_lessons:
            code = l.get("subject") or ""
            notes: list[str] = []
            if code in pending_codes:
                notes.append("долги по лабам/КП")
            if code in om["counted_by_subj"]:
                notes.append(f"{om['counted_by_subj'][code]} ч за семестр")
            tag = f" — <b>⚠️ {', '.join(notes)}</b>" if notes else ""
            lines.append(
                f"• <code>{l.get('startLessonTime')}</code> <b>{html.escape(code)}</b> [{html.escape(l.get('lessonTypeAbbrev') or '')}]{tag}"
            )

    return "\n".join(lines)


def render_labs_and_deadlines() -> str:
    """Render progress bars and paced deadlines for all incomplete subjects."""
    today = minsk_today()
    state = _load_state()
    deadlines = generate_lab_deadlines(state, today)

    lines = ["🔥 <b>Лабораторные, курсовой и дедлайны</b>", ""]
    for s in state.get("subjects") or []:
        labs = s.get("labs") or {}
        done, total = labs.get("done", 0), labs.get("total", 0)
        if total > 0:
            pct = round(100 * done / total)
            bar = _progress_bar(done, total)
            icon = "✅" if done == total else ("🔴" if done == 0 else "🟡")
            lines.append(f"{icon} <b>{html.escape(s['code'])}</b>: {bar} <b>{done}/{total}</b> ({pct}%)")
        cp = s.get("course_project")
        if cp:
            pct = cp.get("progress_pct", 0)
            sub_pct = cp.get("submitted_pct")
            bar = _progress_bar(pct, 100)
            icon = "✅" if pct >= 100 else "🟡"
            extra = f" <i>(скинуто {sub_pct}%, ждёт проверки)</i>" if sub_pct and sub_pct > pct else ""
            lines.append(f"{icon} <b>{html.escape(s['code'])} (КП)</b>: {bar} <b>{pct}%</b>{extra}")

    lines.extend(["", "🗓 <b>План сдачи до зачётной недели (26.12):</b>"])
    if not deadlines:
        lines.append("🎉 Все лабораторные и курсовой закрыты!")
    else:
        for item in deadlines[:10]:
            icon = "🔴" if item["priority"] == "CRITICAL" else "🟠"
            lines.append(
                f"{icon} <b>{item['due_date'].strftime('%d.%m')}</b> ({item['days_left']} дн.) — <b>{html.escape(item['subject'])}</b>: {html.escape(item['task'])}"
            )
    return "\n".join(lines)


def render_omissions() -> str:
    """Render monthly omission budget card excluding PE and curatorial hours."""
    today = minsk_today()
    state = _load_state()
    om = analyze_omissions(state, today)

    lines = [
        "⚠️ <b>Анализ пропусков (правило 10 ч/месяц)</b>",
        "",
        f"📆 <b>Текущий месяц ({om['curr_ym']}):</b> <code>{om['curr_month_hours']} ч</code> из <code>{om['monthly_limit']} ч</code>",
        f"🟢 <b>Можно ещё пропустить в этом месяце:</b> <b>{om['left_this_month']} ч</b> ({om['left_this_month'] // 2} пар)",
        "",
        "📊 <b>По месяцам за семестр (учитываемые):</b>",
    ]
    for ym, hrs in om["by_month"].items():
        status = "✅" if hrs < om["monthly_limit"] else "🚨"
        lines.append(f"{status} <code>{ym}</code>: <b>{hrs} ч</b> / {om['monthly_limit']} ч")

    lines.extend([
        "",
        f"<i>Всего за семестр: {om['counted_total']} ч учитываемых (+{om['ignored_hours']} ч за {', '.join(om['ignored_subjects'])} не считаются).</i>",
    ])
    return "\n".join(lines)


def render_session_and_gpa() -> str:
    """Render exam countdown, GPA stats, and target GPA simulator."""
    today = minsk_today()
    state = _load_state()
    gpa = compute_gpa_targets(state)

    # Approximate 3rd semester target calculator: 2 past semesters avg=8.33, 7 graded items in sem 3
    past_gpa = gpa["overall_gpa"]
    lines = [
        "🎓 <b>Сессия и симулятор балла</b>",
        "",
        f"📈 Общий средний балл (за 1–2 сем.): <b>{past_gpa}</b>",
        f"📊 Текущий ср. балл по лабам/ПЗ (3 сем.): <b>{gpa['semester_running_avg']}</b>",
        "",
        "🎯 <b>На сколько сдать сессию (5 экз. + КП + дифф. зачёт):</b>",
    ]
    for target in (8.5, 8.7, 9.0):
        # Approx weight: 2 past semesters ~2/3, 3rd semester ~1/3
        needed = round(target * 3 - past_gpa * 2, 2)
        if needed <= 10.0:
            lines.append(f"• Чтобы выйти на <b>{target}</b>: средний по сессии нужен <b>{needed}</b>")
        else:
            lines.append(f"• На <b>{target}</b> за один семестр выйти нельзя (нужно {needed} > 10)")

    lines.extend(["", "📅 <b>Экзамены (обратный отсчёт):</b>"])
    for s in state.get("subjects") or []:
        ex_d = _parse_ru_date(s.get("exam_date"))
        if ex_d:
            days_left = (ex_d - today).days
            prep = ex_d - dt.timedelta(days=5)
            lines.append(
                f"• <b>{ex_d.strftime('%d.%m.%Y')}</b> (<b>{days_left} дн.</b>) — <b>{html.escape(s['code'])}</b> "
                f"<i>({html.escape(s.get('lecturer') or '—')}, учить с {prep.strftime('%d.%m')})</i>"
            )
    return "\n".join(lines)


def render_focus_plan() -> str:
    """Generate a concrete, actionable 2-hour study plan for today."""
    today = minsk_today()
    state = _load_state()
    deadlines = generate_lab_deadlines(state, today)

    lines = [
        f"🧠 <b>План фокуса на сегодня ({today.strftime('%d.%m')})</b>",
        "<i>Чтобы не держать всё в голове — вот 3 конкретных шага:</i>",
        "",
    ]
    if not deadlines:
        lines.append("🎉 Все лабы и КП закрыты! Можно спокойно готовиться к первому экзамену (БЖЧ, 05.01).")
    else:
        for i, item in enumerate(deadlines[:3], start=1):
            lines.append(
                f"{i}️⃣ <b>{html.escape(item['subject'])}</b> — {html.escape(item['task'])} "
                f"(цель до <b>{item['due_date'].strftime('%d.%m')}</b>)"
            )
        lines.extend([
            "",
            "💡 <b>Совет:</b> если есть методичка по <b>ЭП</b> или <b>ПнаЯВУ</b> — скинь её в чат Antigravity, сделаем код и отчёт под ключ.",
        ])
    return "\n".join(lines)


def render_lecturer_announcements() -> str:
    """Query IIS API for current announcements from all lecturers teaching this group."""
    sched = _load_schedule()
    seen_ids: dict[str, str] = {}
    for items in (sched.get("schedules") or {}).values():
        for l in items or []:
            for emp in l.get("employees") or []:
                uid = emp.get("urlId")
                if uid and uid not in seen_ids:
                    name = f"{emp.get('lastName', '')} {emp.get('firstName', '')[:1]}.{emp.get('middleName', '')[:1]}."
                    seen_ids[uid] = name

    found: list[str] = []
    for uid, name in seen_ids.items():
        try:
            anns = fetch_lecturer_announcements(uid)
            for a in anns:
                txt = (a.get("content") or a.get("text") or "").strip()
                if txt:
                    found.append(f"👤 <b>{html.escape(name)}</b>:\n{html.escape(txt[:300])}")
        except Exception:
            continue

    lines = [f"📢 <b>Объявления преподавателей</b> (проверено: {len(seen_ids)})", ""]
    if not found:
        lines.append("✅ Активных объявлений от преподавателей сейчас нет.")
    else:
        lines.extend(found[:8])
    return "\n".join(lines)


def get_pending_lab_buttons() -> list[list[dict[str, str]]]:
    """Build inline keyboard rows for marking labs or course project progress."""
    state = _load_state()
    rows: list[list[dict[str, str]]] = []
    for s in state.get("subjects") or []:
        labs = s.get("labs") or {}
        done, total = labs.get("done", 0), labs.get("total", 0)
        if total > 0 and done < total:
            rows.append([{
                "text": f"✅ +1 лаба: {s['code']} ({done}/{total} → {done + 1}/{total})",
                "callback_data": f"lab_inc:{s['code']}",
            }])
        cp = s.get("course_project")
        if cp and cp.get("progress_pct", 100) < 100:
            pct = cp["progress_pct"]
            nxt = min(pct + 10, 100)
            rows.append([{
                "text": f"📘 +10% КП: {s['code']} ({pct}% → {nxt}%)",
                "callback_data": f"cp_inc:{s['code']}",
            }])
    return rows


def apply_progress_action(callback_data: str) -> str:
    """Apply lab/course-project increment to student_state.json and return confirmation."""
    state = _load_state()
    action, _, code = callback_data.partition(":")
    for s in state.get("subjects") or []:
        if s["code"] != code:
            continue
        if action == "lab_inc":
            labs = s.setdefault("labs", {"done": 0, "total": 0})
            if labs["done"] < labs["total"]:
                labs["done"] += 1
                _save_state(state)
                return f"✅ Отлично! <b>{html.escape(code)}</b>: теперь сдано <b>{labs['done']}/{labs['total']}</b> лаб."
            return f"🎉 По <b>{html.escape(code)}</b> уже все лабы сданы!"
        if action == "cp_inc":
            cp = s.get("course_project")
            if cp and cp["progress_pct"] < 100:
                cp["progress_pct"] = min(cp["progress_pct"] + 10, 100)
                _save_state(state)
                return f"📘 <b>{html.escape(code)} (КП)</b>: прогресс обновлён до <b>{cp['progress_pct']}%</b>."
    return "Не удалось обновить статус."


def refresh_iis_and_render() -> str:
    """Sync IIS schedule and return diff status."""
    info = sync_schedule()
    diffs = info.get("diffs") or {}
    added = diffs.get("added") or []
    removed = diffs.get("removed") or []
    lines = [
        "🔄 <b>Расписание ИИС обновлено</b>",
        f"Группа: <b>{info['group']}</b> • Текущая неделя: <b>{info['current_week']}</b>",
        "",
    ]
    if not added and not removed:
        lines.append("✅ Изменений в расписании не обнаружено.")
    else:
        for item in added:
            lines.append(f"➕ {html.escape(item)}")
        for item in removed:
            lines.append(f"➖ {html.escape(item)}")
    return "\n".join(lines)
