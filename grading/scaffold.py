"""Create the rubric pages config.json implies, as stubs for the professor to fill in.

Never overwrites a page that exists. Paths come from `cell_pages`, the same function the grader
uses, so a scaffolded wiki always matches what `enumerate` asks the agent to read.
"""
from pathlib import Path

from grading.config import Config, cell_pages

PHILOSOPHY = """---
tags: [philosophy]
---
# Grading philosophy

TODO: how feedback should sound, and how generous the grader may be. Read by the agent before
every cell.
"""


def scaffold_wiki(config: Config, repo_root) -> tuple[list[Path], list[Path]]:
    """Write every missing page. Returns (created, kept)."""
    repo_root = Path(repo_root)
    pages: dict[str, str] = {"wiki/Philosophy.md": PHILOSOPHY}
    for comp in config.criteria:
        pages[f"wiki/criteria/{comp.name}.md"] = _criterion(config, comp)
    for assignment in config.assignments:
        first = assignment.tasks[0]
        pages[cell_pages(assignment, first, config.criterion(first.criteria[0]))["assignment_page"]] = _assignment(assignment)
        for number, task in enumerate(assignment.tasks, start=1):
            for code in task.criteria:
                comp = config.criterion(code)
                paths = cell_pages(assignment, task, comp)
                pages[paths["task_page"]] = _task(assignment, task, number)
                pages[paths["calibration_page"]] = _cell(task, comp)

    created, kept = [], []
    for rel, text in pages.items():
        path = repo_root / rel
        if path.exists():
            kept.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        created.append(path)
    return created, kept


def _criterion(config: Config, comp) -> str:
    levels = sorted(config.scale.items(), key=lambda kv: int(kv[0]))
    low, high = config.score_range
    level_lines = "\n".join(f"- **{k} – {label}.** TODO: what work at this level looks like." for k, label in levels)
    return f"""---
tags: [criterion]
---
# {comp.name}

Code: {comp.code}. See [[Philosophy]] for the grading philosophy.

**What it looks at.** TODO: one sentence on what this criterion assesses.

## Levels ({low}–{high})
{level_lines}

## Signs of strong work
- TODO

## Signs of weak work
- TODO

## Calibration notes (newest first)
_None yet. Approved proposals are added here, newest first._
"""


def _assignment(assignment) -> str:
    tasks = " · ".join(f"[[{t.name}]]" for t in assignment.tasks)
    return f"""---
tags: [assignment]
---
# {assignment.title}

TODO: what this graded unit is and how students hand in their work.

Tasks: {tasks}.
"""


def _task(assignment, task, number: int) -> str:
    cells = " · ".join(f"[[{task.name} · {code}]]" for code in task.criteria)
    return f"""---
tags: [task]
---
# {task.name}

Task {number} of [[{assignment.title}]].

Cells: {cells}.

## Instructions
TODO: paste the task description the students received.
"""


def _cell(task, comp) -> str:
    return f"""---
tags: [cell]
---
# {task.name} · {comp.code} — {comp.name}

Links: [[{task.name}]] · [[{comp.name}]]

No calibration yet — grade against the levels in [[{comp.name}]].
"""
