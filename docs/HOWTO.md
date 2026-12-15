# Commands and options

This is the reference for working without the agent: every raw command the skills run for you. Run
them from the repo root. Each one reads `config.json` for the paths, so where your student data,
records and workbooks live is decided there.

## Grading

A grading round stamps one batch id, enumerates the cells, writes one record per cell, then rebuilds
the workbook.

```bash
BATCH=$(uv run python -m grading.cli new-batch)

uv run python -m grading.cli enumerate --students demo-a --assignment lab1 --task cleaning

uv run python -m grading.cli write-record \
  --student demo-a --assignment lab1 --task cleaning --criterion COR \
  --score 3 --feedback "<feedback prose>" --batch "$BATCH" --model <your-model-id>

uv run python -m grading.cli export --student demo-a
```

`enumerate` prints one JSON object per cell: the student, assignment, task and criterion, the sheet, the
wiki page paths to read (`criterion_page`, `calibration_page`, `task_page`), the submission file,
and whether the cell is already graded. `--students all` covers every folder under `submissions/`,
and `--criterion COR REA` narrows to those codes. `write-record` checks the score against the scale in
`config.json` before it writes. `export` fills the workbook for one student, or all of them with
`--student all`.

## Skipping already-graded cells, and re-grading

`enumerate` reports `already_graded`, `latest_score` and `latest_batch` for each cell, and the
`grade` skill skips the cells that are already graded. That is what keeps a second round cheap: a
judgment on record is not re-derived.

To grade a cell again, ask in plain language, for example "re-grade demo-a cleaning COR". That cell
gets a fresh record, and the new record lands beside the old one. Records are append-only: nothing is
overwritten, so the history stays intact and the newest batch is what the workbook shows.

## Proposals

A rubric change is a proposal until you approve it. Nothing in `wiki/` moves before then.

```bash
uv run python -m grading.cli propose \
  --page "wiki/criteria/Reasoning.md" \
  --line "- 2027-01-15: a before/after table with no decision stays below the top level." \
  --rationale "recurred across demo-a and demo-b on cleaning REA" \
  --source override

uv run python -m grading.cli list-proposals
uv run python -m grading.cli diff --id <slug>

uv run python -m grading.cli approve --id <slug>
uv run python -m grading.cli approve --id <slug> --remote
uv run python -m grading.cli reject --id <slug>
```

Use `--source override` when you articulated the rule, and `--source agent` when the agent raised it.
`list-proposals` prints the pending queue as JSON, and `diff` shows the before and after for one of
them. `approve` writes the change onto a branch named `proposal/<slug>` and commits it, so you still
own the merge; adding `--remote` also opens a pull request if the repo has a GitHub remote. `reject`
archives the proposal and leaves the wiki alone.

## Reports

Reports are read-only views over the records and never change a grade. Each prints markdown and
writes a file under `generated/reports/`.

```bash
uv run python -m grading.cli report trajectory --student demo-a
uv run python -m grading.cli report comparison --task cleaning --criterion COR
uv run python -m grading.cli report comparison --task cleaning
```

`trajectory` shows one student's scores by batch, with a trend per cell. Naming a `--criterion`
compares each student on that one cell, ranked highest first. Leaving `--criterion` out compares
everyone on the task across all its criteria.

## The oral exam

The tool suggests the questions; you ask them and enter the points.

```bash
uv run python -m grading.cli write-oral \
  --student demo-a --assignment lab1 --task cleaning \
  --main "<main question>" --follow-up "<follow-up>" --follow-up "<follow-up>" \
  --model <your-model-id>

uv run python -m grading.cli export --student demo-a
```

The questions land in the `Oral exam` sheet of the workbook, in column C on the task's Main and
Follow-up rows. Anything you have already typed on that sheet survives a later export, even if you
sorted the rows (entries follow their task and Main/Follow-up label, and the export puts the rows back
in course order), and a question cell that already has text is left as it is. To get fresh suggestions somewhere, clear those cells
first and ask again.

## Setting up and maintenance

```bash
uv run python -m grading.cli read-doc --file <document>
uv run python -m grading.cli show-course
uv run python -m grading.cli scaffold-wiki
uv run python -m grading.cli remove-demo
uv run python -m grading.cli make-workbooks
uv run python -m grading.cli make-workbooks --force
uv run python -m grading.cli build-coverage
uv run python -m grading.cli build-memory
uv run python -m grading.cli preprocess --file <submission-file>
uv run python -m grading.cli preprocess --file <submission-file> --criterion-name "Reasoning"
uv run python -m grading.cli tokens
```

`read-doc` prints the text of a PDF, Word, PowerPoint, Excel, HTML or text file and needs no
`config.json`. `show-course` draws the course in `config.json` as a tree and lists rubric pages that
still say TODO. `scaffold-wiki` writes a stub for every rubric page your config implies and leaves existing pages
untouched. `remove-demo` deletes the demo course (its students, its workbook and every wiki page marked
`demo: true`, plus whatever grading the demo left: coverage notes, oral questions, reports, notes and
calibration proposals of the demo, and the student memory, rebuilt without it) once `config.json` describes your own; it refuses while the demo config is still in
place. Run it before `scaffold-wiki`. `make-workbooks` writes a starter workbook per assignment, keeping any that already
exist unless you pass `--force`. `build-coverage` writes one coverage note per student under
`wiki/students/`; that folder is generated and is never grading input. `build-memory` rebuilds the
per-student memory from the records into `generated/memory/`. `preprocess` prints a submission file
with images stripped (a notebook is turned into markdown with its code fenced), optionally only
the section of one criterion, which is what the oral skill
reads. `tokens` reports the token cost of the latest Codex session, reading `~/.codex/sessions` by
default; `--session`, `--batch` and `--sessions-root` point it elsewhere.

## Free Swiss compute (optional)

Grading normally uses your coding agent's plan. You can move the reading and scoring onto the Swiss
AI Research Platform, which is free. Set it up once by copying the example file and editing two
lines:

```bash
cp .env.example .env
```

```bash
GRADING_BACKEND=swissai
SWISSAI_API_KEY=sk-rc-…      # sign in at https://serving.swissai.svc.cscs.ch/ to get one
```

`.env` is gitignored, so your key stays on your laptop. The agent then grades each cell with
`uv run python -m grading.cli grade-cell --student <id> --assignment <assignment> --task <task> --criterion <CODE>
--batch <batch>`. Every cell needs three valid judgments and the majority wins; when they disagree,
the majority score is recorded and the cell is marked `[CONTESTED — samples: …]` in the workbook's
Feedback column. If any judgment fails, no Swiss record is written and the coding agent grades that cell
itself. This backend is experimental and less aligned to your rubric than Claude or Codex, so check
its results. Set `GRADING_BACKEND=agent` to go back.

## Grade one cell with Codex directly

The reference wrapper runs Codex on a single cell and persists the result the same way the skill
does.

```bash
python adapters/codex/grade_cell.py --student demo-a --task cleaning --criterion COR
```
