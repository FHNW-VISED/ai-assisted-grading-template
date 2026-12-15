---
name: report
description: Render grading history as markdown — a per-student trajectory (how scores moved across batches and tasks), a cross-student comparison for one (task, criterion) cell, or a whole-task comparison (every student × all criteria). Use when the professor asks for a trajectory, progress, trend, ranking, or comparison over the existing records.
---

# report — trajectory & comparison read-models

Reports are **derived read-models over the JSON records**; they never change a grade. Parse the
professor's request into one of two CLI calls, then show the returned markdown.

## Trajectory (one student over time)

"trajectory for demo-a", "how did demo-b progress", "show demo-a's trend":

```
uv run python -m grading.cli report trajectory --student <id>
```

Shows per-cell scores by batch with an up/flat/down trend, plus a latest-score-per-criterion grid
across tasks. The CLI both writes `generated/reports/trajectory-<id>.md` and prints the markdown.

## Comparison (across students)

Two shapes — pick by whether the professor named **one criterion** or **the whole task**:

**One cell** — "compare cleaning COR", "who did best on regression reasoning", "rank students on cleaning CODE":

```
uv run python -m grading.cli report comparison --task <task> --criterion <CODE>
```

Each student's latest score and batch for that `(task, criterion)`, ranked highest first. Writes
`generated/reports/comparison-<task>-<CODE>.md`.

**The whole task** — "compare students on cleaning", "how does everyone stack up on regression", "cleaning across
all criteria" (no single criterion named): **omit `--criterion`**:

```
uv run python -m grading.cli report comparison --task <task>
```

A student × criterion table (one row per student, a column per criterion, latest score in each cell;
`-` where a cell is ungraded). Writes `generated/reports/comparison-<task>.md`.

## Then

Display the markdown to the professor (render the table). Mention the report file path. If the request
maps to none of these shapes, ask which they want.
