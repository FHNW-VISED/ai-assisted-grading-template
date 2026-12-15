"""Derived student-memory knowledge graph: linked markdown projected from records.

`generated/memory/` is a pure projection of `generated/records/` (+ config) and is rebuildable
at any time. The ONE non-derived part is the append-only profile notes; those are stored as raw
data in a tracked JSONL file (one note per line) so a rebuild can re-inject them after the
generated pages are deleted.
"""
import json
from pathlib import Path

from grading.reports import _trend


def add_note(notes_path, *, student: str, source: str, note: str) -> Path:
    notes_path = Path(notes_path)
    notes_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(
        {"student": student, "source": source, "note": note}, ensure_ascii=False
    )
    with notes_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return notes_path


def _read_notes(notes_path) -> list[dict]:
    notes_path = Path(notes_path)
    if not notes_path.exists():
        return []
    notes = []
    for raw in notes_path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if raw:
            notes.append(json.loads(raw))
    return notes


def _student_page(student: str, records: list[dict], course: str, notes: list[dict]) -> str:
    cells: dict[tuple[str, str], list[dict]] = {}
    for r in records:
        cells.setdefault((r["task"], r["criterion"]), []).append(r)
    tasks = sorted({r["task"] for r in records})

    lines = [f"# {student}", "", f"Course: [[{course}]]", ""]
    lines.append("Tasks: " + ", ".join(f"[[{t}]]" for t in tasks))
    lines += ["", "## Scores by cell", ""]
    lines += [
        "| Task | Criterion | Scores (by batch) | Latest | Trend |",
        "| --- | --- | --- | --- | --- |",
    ]
    for key in sorted(cells):
        ordered = sorted(cells[key], key=lambda r: r["batch"])
        scores = [r["score"] for r in ordered]
        latest = ordered[-1]
        task, comp = key
        lines.append(
            f"| [[{task}]] | {comp} | {' → '.join(str(s) for s in scores)} "
            f"| {latest['score']} | {_trend(scores)} |"
        )

    lines += ["", "## Per-criterion trend (latest score across tasks)", ""]
    by_comp: dict[str, dict[str, int]] = {}
    for (task, comp), recs in cells.items():
        latest = max(recs, key=lambda r: r["batch"])
        by_comp.setdefault(comp, {})[task] = latest["score"]
    lines += ["| Criterion | Latest scores (by task) | Trend |", "| --- | --- | --- |"]
    for comp in sorted(by_comp):
        ordered_scores = [by_comp[comp][t] for t in tasks if t in by_comp[comp]]
        lines.append(
            f"| {comp} | {' → '.join(str(s) for s in ordered_scores)} | {_trend(ordered_scores)} |"
        )

    lines += ["", "## Profile notes", ""]
    lines.append(
        "_Append-only, sourced qualitative notes. Each line stamped with its source batch/cell._"
    )
    lines.append("")
    student_notes = [n for n in notes if n["student"] == student]
    if student_notes:
        for n in student_notes:
            lines.append(f"- ({n['source']}) {n['note']}")
    else:
        lines.append("- _none yet_")
    return "\n".join(lines) + "\n"


def _task_page(task: str, records: list[dict], course: str) -> str:
    latest_by: dict[tuple[str, str], dict] = {}
    for r in records:
        key = (r["student"], r["criterion"])
        prev = latest_by.get(key)
        if prev is None or r["batch"] > prev["batch"]:
            latest_by[key] = r
    students = sorted({r["student"] for r in records})
    criteria = sorted({r["criterion"] for r in records})

    lines = [f"# {task}", "", f"Course: [[{course}]]", ""]
    lines.append("Students: " + ", ".join(f"[[{s}]]" for s in students))
    lines += ["", "## Latest score per (student, criterion)", ""]
    lines.append("| Student | " + " | ".join(criteria) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in criteria) + " |")
    for student in students:
        row = [
            str(latest_by[(student, comp)]["score"]) if (student, comp) in latest_by else "-"
            for comp in criteria
        ]
        lines.append(f"| [[{student}]] | " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"


def build_memory(records: list[dict], memory_dir, notes_path, course: str) -> Path:
    memory_dir = Path(memory_dir)
    notes = _read_notes(notes_path)

    students_dir = memory_dir / "students"
    tasks_dir = memory_dir / "tasks"
    students_dir.mkdir(parents=True, exist_ok=True)
    tasks_dir.mkdir(parents=True, exist_ok=True)

    by_student: dict[str, list[dict]] = {}
    by_task: dict[str, list[dict]] = {}
    for r in records:
        by_student.setdefault(r["student"], []).append(r)
        by_task.setdefault(r["task"], []).append(r)

    for student, recs in sorted(by_student.items()):
        page = _student_page(student, recs, course, notes)
        (students_dir / f"{student}.md").write_text(page, encoding="utf-8")

    for task, recs in sorted(by_task.items()):
        page = _task_page(task, recs, course)
        (tasks_dir / f"{task}.md").write_text(page, encoding="utf-8")

    return memory_dir
