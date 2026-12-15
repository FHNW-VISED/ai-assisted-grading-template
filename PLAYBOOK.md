# PLAYBOOK — how to grade one cell (agent-neutral)

Every agent adapter (`adapters/codex/AGENTS.md`, `adapters/generic/PROMPT.md`, and the Claude Code /
Codex skills) points here. It describes how to grade **one cell**, which is one
`(student, assignment, task, criterion)`.

The Python helper (`grading/`) does the deterministic plumbing: enumerating cells, loading files,
validating output, writing records and Excel. **You (the agent) do the judgment.**

## The course

`config.json` describes the course: its **assignments** (graded units), each with its **tasks**, each
task assessed on a list of **criteria**, and the **scale** every cell is scored on (any whole number
from the lowest to the highest `scale` key; each enumerated cell carries `score_min` and `score_max`).
`wiki/<assignment>/<Assignment title>.md` explains an assignment in prose. Each assignment is graded
independently into its own workbook.

## What you read before scoring one cell

`enumerate` (`uv run python -m grading.cli enumerate --students <id> --assignment <assignment>
--task <task> --criterion <code>`) prints, per cell, the exact note paths to read:

1. **`criterion_page`**: `wiki/criteria/<Criterion>.md` (a per-assignment
   `wiki/<assignment>/criteria/<Criterion>.md` overrides it when present). It holds what each level of
   the scale looks like and the strong and weak signs. This is your rubric for this criterion.
2. **`calibration_page`**: `wiki/<assignment>/cells/task <N> - <Task>/<Task> · <CODE>.md`, the
   professor's notes for this task and criterion. A cell that has none yet falls back to the
   criterion page; that is expected, not a gap.
3. **`task_page`**: `wiki/<assignment>/tasks/<Task>.md`, the task the students received.
4. **`wiki/Philosophy.md`**: how the professor wants feedback written and how strictly to score.
5. **The submission** under the cell's `submission_dir` (`.ipynb`, `.html`, `.md`, `.txt`, `.py`, `.docx` or `.pdf`;
   read Word and PDF files through `uv run python -m grading.cli preprocess --file <file>`).
   Grade **only this criterion**. If `submission_dir` contains a `manifest.json`
   (`{"criteria": {"CODE": "filename.ipynb"}}`), the grading system resolves the file for this
   criterion from it. Otherwise, read the **section** of this criterion: it starts at a heading
   (markdown `#` or HTML `<h1>`–`<h6>`) that names the criterion or one of its `heading_aliases`, and
   runs to the next heading that names any criterion. Sections can come in any order. **If no
   heading in the file names a criterion, the whole file is the evidence for every criterion.**
   **Do not execute student code.**

Load *only* these, to keep context lean. Do not read other criteria's pages, other students' work,
the whole wiki, or any student's prior grades or coverage notes.

A task's shared inputs (the submission, `task_page`, `Philosophy.md`) may be read once and reused to
score every criterion requested for that `(student, assignment, task)` in one pass. Each criterion
still gets its own `criterion_page` and `calibration_page`, its own evidence citation and its own
record.

## How you score

Reason from the **evidence to the level description**, not from a gut feeling to a number:

1. Match what you see in the submission to the strong and weak signs on the criterion page.
2. Place it against the level descriptions of the scale.
3. Apply the cell's calibration page: it is the professor's own correction and wins over your
   default reading of the criterion page.
4. Write **feedback** as `Philosophy.md` asks.

### Hard rules

- **Never compute the final grade.** You produce only `{score, feedback}` for one cell; the
  workbook computes the grade. Do not mention or imply it.
- **Follow `Philosophy.md`** for tone, length and strictness. It is the professor's voice, not yours.
- **Never edit the wiki while grading.** Rubric changes go through the proposal gate
  (`review-proposals`), never inline. `wiki/students/` is generated and is never grading input.
- **Grade only from evidence.** If a file is unreadable, flag the cell and skip it; do not invent a
  score.

## What you emit: strict JSON, one object, nothing else

```json
{ "score": 3, "feedback": "…feedback prose…" }
```

- `score`: integer from `score_min` to `score_max` (the `scale` in `config.json`).
- `feedback`: string in the `feedback_language` set in `config.json` (default English).

Return **only** this JSON object: no prose, no markdown fences, no extra keys. The helper parses it
and adds provenance (`student, assignment, task, criterion, batch, agent, model, wiki_version`); you
do not.
