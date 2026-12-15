"""Derived read-models over records: per-student trajectory and cross-student comparison."""


def _trend(scores: list[int]) -> str:
    if len(scores) < 2:
        return "flat"
    delta = scores[-1] - scores[0]
    if delta > 0:
        return "up"
    if delta < 0:
        return "down"
    return "flat"


def trajectory(records: list[dict], student: str) -> str:
    mine = [r for r in records if r["student"] == student]
    cells: dict[tuple[str, str], list[dict]] = {}
    for r in mine:
        cells.setdefault((r["task"], r["criterion"]), []).append(r)

    lines = [f"# Trajectory — {student}", ""]
    if not mine:
        lines.append("_No records._")
        return "\n".join(lines) + "\n"

    lines += [
        "| Task | Criterion | Scores (by batch) | Trend |",
        "| --- | --- | --- |",
    ]
    for key in sorted(cells):
        ordered = sorted(cells[key], key=lambda r: r["batch"])
        scores = [r["score"] for r in ordered]
        task, comp = key
        lines.append(
            f"| {task} | {comp} | {' → '.join(str(s) for s in scores)} | {_trend(scores)} |"
        )

    lines += ["", "## Across tasks (latest score per criterion)", ""]
    by_comp: dict[str, dict[str, int]] = {}
    tasks: set[str] = set()
    for (task, comp), recs in cells.items():
        latest = max(recs, key=lambda r: r["batch"])
        by_comp.setdefault(comp, {})[task] = latest["score"]
        tasks.add(task)
    ordered_tasks = sorted(tasks)
    lines.append("| Criterion | " + " | ".join(ordered_tasks) + " | Trend |")
    lines.append("| --- | " + " | ".join("---" for _ in ordered_tasks) + " | --- |")
    for comp in sorted(by_comp):
        row = by_comp[comp]
        cellvals = [str(row[t]) if t in row else "-" for t in ordered_tasks]
        present = [row[t] for t in ordered_tasks if t in row]
        lines.append(f"| {comp} | " + " | ".join(cellvals) + f" | {_trend(present)} |")
    return "\n".join(lines) + "\n"


def comparison(records: list[dict], task: str, criterion: str) -> str:
    matching = [
        r for r in records if r["task"] == task and r["criterion"] == criterion
    ]
    latest_by_student: dict[str, dict] = {}
    for r in matching:
        prev = latest_by_student.get(r["student"])
        if prev is None or r["batch"] > prev["batch"]:
            latest_by_student[r["student"]] = r

    lines = [f"# Comparison — {task} / {criterion}", ""]
    if not latest_by_student:
        lines.append("_No records._")
        return "\n".join(lines) + "\n"

    lines += [
        "| Student | Score | Batch |",
        "| --- | --- | --- |",
    ]
    ranked = sorted(
        latest_by_student.values(), key=lambda r: (-r["score"], r["student"])
    )
    for r in ranked:
        lines.append(f"| {r['student']} | {r['score']} | {r['batch']} |")
    return "\n".join(lines) + "\n"


def comparison_task(records: list[dict], task: str) -> str:
    matching = [r for r in records if r["task"] == task]

    lines = [f"# Comparison — {task} (all criteria)", ""]
    if not matching:
        lines.append("_No records._")
        return "\n".join(lines) + "\n"

    latest_by: dict[tuple[str, str], dict] = {}
    for r in matching:
        key = (r["student"], r["criterion"])
        prev = latest_by.get(key)
        if prev is None or r["batch"] > prev["batch"]:
            latest_by[key] = r
    students = sorted({r["student"] for r in matching})
    criteria = sorted({r["criterion"] for r in matching})

    lines.append("| Student | " + " | ".join(criteria) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in criteria) + " |")
    for student in students:
        row = [
            str(latest_by[(student, comp)]["score"])
            if (student, comp) in latest_by
            else "-"
            for comp in criteria
        ]
        lines.append(f"| {student} | " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"
