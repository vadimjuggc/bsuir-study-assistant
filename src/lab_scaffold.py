"""Lab workspace & report template scaffolder."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from config import DATA_DIR, LABS_DIR


def scaffold_lab(subject_code: str, lab_num: int, subject_name: str = "") -> Path:
    """Create a lab directory with README checklist and report template."""
    lab_dir = LABS_DIR / subject_code / f"lab_{lab_num}"
    lab_dir.mkdir(parents=True, exist_ok=True)

    readme = lab_dir / "README.md"
    if not readme.exists():
        title = f"{subject_code} ({subject_name})" if subject_name else subject_code
        readme.write_text(
            f"# Лабораторная работа №{lab_num} — {title}\n\n"
            "## Чек-лист\n"
            "- [ ] Прочитать методичку и выписать требования варианта\n"
            "- [ ] Реализовать код / расчёты\n"
            "- [ ] Проверить на тестах и собрать скриншоты/графики\n"
            "- [ ] Заполнить `report.md` и подготовить ответы к защите\n\n"
            "## Вопросы к защите\n"
            "*(Сюда добавим разбор кода и вероятные вопросы преподавателя)*\n",
            encoding="utf-8",
        )

    report = lab_dir / "report.md"
    if not report.exists():
        report.write_text(
            f"# Отчёт по лабораторной работе №{lab_num}\n"
            f"**Дисциплина:** {subject_name or subject_code}\n"
            "**Студент:** гр. 513801\n\n"
            "## 1. Цель работы\n\n"
            "## 2. Задание и вариант\n\n"
            "## 3. Ход работы и результаты\n\n"
            "## 4. Выводы\n",
            encoding="utf-8",
        )
    return lab_dir


def scaffold_all_pending() -> list[Path]:
    """Create folders for all incomplete labs found in student_state.json."""
    state = json.loads((DATA_DIR / "student_state.json").read_text(encoding="utf-8"))
    created: list[Path] = []
    for subj in state.get("subjects") or []:
        labs = subj.get("labs") or {}
        done, total = labs.get("done", 0), labs.get("total", 0)
        for num in range(done + 1, total + 1):
            created.append(scaffold_lab(subj["code"], num, subj.get("name", "")))
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="Scaffold BSUIR lab folders")
    parser.add_argument("--subject", help="Subject code (e.g. ЭП, ПнаЯВУ, БЖЧ)")
    parser.add_argument("--lab", type=int, help="Lab number")
    parser.add_argument("--all-pending", action="store_true", help="Create folders for all pending labs")
    args = parser.parse_args()

    if args.all_pending:
        paths = scaffold_all_pending()
        print(f"Prepared {len(paths)} lab directories:")
        for p in paths:
            print(f"  - {p}")
    elif args.subject and args.lab:
        p = scaffold_lab(args.subject, args.lab)
        print(f"Created lab directory: {p}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
