"""Generate per-student coverage notes for the Obsidian vault (wiki/students/).

Derived from the submissions tree + config; **ungated, regenerable, and never grading input**
(ADR-0015 supersedes ADR-0012's folder separation — the gate is now a subfolder convention:
wiki/students/ is generated, everything else under wiki/ is the gated rubric). Coverage only —
no grades, no history. Deleting and rebuilding is a no-op diff.
"""
from pathlib import Path


def submitted_pairs(submissions_root, config) -> dict[str, list[tuple]]:
    """Map each student to the [(Assignment, Task)] they have a non-empty submission for."""
    submissions_root = Path(submissions_root)
    result: dict[str, list[tuple]] = {}
    if not submissions_root.exists():
        return result
    for student_dir in sorted(p for p in submissions_root.iterdir() if p.is_dir()):
        pairs = []
        for assignment in config.assignments:
            for task in assignment.tasks:
                d = student_dir / assignment.id / task.id
                if d.is_dir() and any(d.iterdir()):
                    pairs.append((assignment, task))
        if pairs:
            result[student_dir.name] = pairs
    return result


def _student_note(student: str, pairs: list[tuple], config) -> str:
    lines = ["---", "tags: [student]", "---", f"# {student}", "",
             "Submission coverage (no grades). Generated — do not edit by hand.", ""]
    for assignment in config.assignments:
        assignment_tasks = [t for (m, t) in pairs if m.id == assignment.id]
        if not assignment_tasks:
            continue
        lines.append(f"## [[{assignment.title}]]")
        for task in assignment_tasks:
            cells = " · ".join(f"[[{task.name} · {code}]]" for code in task.criteria)
            lines.append(f"- [[{task.name}]] — {cells}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_coverage(submissions_root, config, students_dir) -> list[Path]:
    students_dir = Path(students_dir)
    students_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for student, pairs in submitted_pairs(submissions_root, config).items():
        path = students_dir / f"{student}.md"
        path.write_text(_student_note(student, pairs, config))
        written.append(path)
    return written
