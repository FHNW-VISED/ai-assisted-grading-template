---
name: grade
description: Grade student submissions cell-by-cell from the wiki. Use when the professor says "grade <task> [criterion codes] for <student|all>" or any request to score, mark, or assess submissions. When no criterion is specified, the agent asks before proceeding. The configured backend produces the {score, feedback} judgment; the coding agent orchestrates the run and handles fallback.
---

# grade — score submissions cell by cell

You orchestrate grading using the backend selected in `.env`. With the default **`agent`** backend,
you read the wiki and submission and make one `{score, feedback}` judgment per cell, with
the score on the scale in `config.json` (each cell carries `score_min` and `score_max`).
With **`swissai`**, the CLI obtains exactly three valid Swiss AI judgments per cell and records their
majority; if that attempt fails, you grade the cell yourself. Never compute the final grade — the
Excel workbook formulas do that.

## 1. Parse the request

From the professor's natural language, resolve:
- **student(s)** — a name like `demo-a`, a comma list, or `all`.
- **assignment** — an `id` from `config.json` `assignments` (optional; omit to grade all).
- **task** — a task `id` from `config.json` (optional; omit to grade every task).
- **criterion** — one or more criterion codes from `config.json`.
  **If no criterion is named in the request**, output the following prompt verbatim and wait for the
  professor's answer before doing anything else:
  ```
  Which criteria should I grade?
  Available: <the criterion codes from config.json, separated by ' · '>
  Enter codes separated by spaces, or type 'all' to grade all of them.
  ```
  Resolve the answer: `all` → every code in `config.json`; otherwise split on whitespace, uppercase,
  and validate each code. Unknown codes: list them, warn, and ask again.
- **re-grade intent** — note if the request explicitly asks to re-grade already-graded work (e.g.
  *"re-grade demo-a cleaning COR"*, *"regrade all"*). Plain grading requests carry no such intent;
  see Step 5 for what this changes.

If the request is ambiguous (no student at all), ask before running anything.

## 2. Scan for ambiguous directories and propose manifests

Before stamping the batch, run:

```
uv run python -m grading.cli scan-ambiguous --students <a,b|all> [--assignment <assignment>] [--task <task>]
```

This returns a JSON list of task directories that have **more than one** submission file (`.ipynb`, `.html`, `.md`, `.txt`, `.py`, `.docx`, `.pdf`) and
no `manifest.json`. If the list is empty, skip silently and proceed to Step 3.

If any ambiguous directories are found, **propose a manifest for each one**:
- For each file in the directory, check whether its stem contains a criterion code as a standalone
  token (surrounded by non-alphanumeric characters or at string boundaries, case-insensitive).
  Mark those mappings **confident** (✓).
- For files that do not match any code, reason from the filename (e.g. `charts.html` → the criterion
  named Charts, `part2` → the second criterion of the task) and mark those **uncertain** (~).
- Files that cannot be matched to any criterion code are listed as **unmapped**.

Present proposals in this compact format:

```
submissions/demo-d/lab1/cleaning/
  COR  → cleaning_COR.html    ✓
  CODE → cleaning_CODE.html   ✓
  REA  → part2.html           ~ (guessed: second criterion of the task)
  notebook.html — unmapped (will be used as combined fallback for any missing codes)
```

Then ask the professor:
> **Write these manifests?** Reply `yes` to write all, `no` to skip all, or tell me which entries
> to change before writing.

Wait for the answer. Apply any edits the professor requests. Then write each accepted manifest as
`manifest.json` directly into the submission directory using the JSON format:
```json
{ "criteria": { "COR": "cleaning_COR.html", "CODE": "cleaning_CODE.html" } }
```
Only include criteria that were **confidently or acceptedly mapped** — leave out unmapped codes
so they fall back to combined-notebook mode automatically.

Proceed to Step 3 only after all manifests are written (or professor said no to all).

## 3. Stamp ONE batch for the whole run

Run once and capture the value — every cell in this run must share it:

```
uv run python -m grading.cli new-batch
```

Call the result `BATCH`.

## 4. Enumerate the cells

```
uv run python -m grading.cli enumerate --students <a,b|all> [--assignment <assignment>] [--task <task>] [--criterion COR REA]
```

> Omit `--criterion` entirely when all codes are selected (the CLI returns all criteria by default).
> Pass only the codes the professor chose when a subset was selected.

This prints a JSON list; each cell carries `student, assignment, task, criterion, sheet, criterion_page,
calibration_page, task_page, assignment_page, submission_dir, already_graded, latest_score, latest_batch`.
`already_graded` is `true` when a record already exists for this exact `(student, assignment, task,
criterion)` cell; `latest_score` and `latest_batch` report that existing record's score and batch
id. These are the only cells you consider — what you do with each one next depends on
`already_graded` (Step 5).

## 5. Skip already-graded cells

By **default**, skip every cell where `already_graded` is `true` — do not read its wiki pages or its
submission for these cells. This is the main token saving of this skill: don't re-derive a judgment
that's already on record.

Split the enumerated cells into **already graded** (`already_graded == true`) and **to grade**
(`already_graded == false`). Before doing anything else, report to the professor:

```
<N> already graded — skipping; <M> to grade
```

Re-grade a cell only on **explicit request** — natural language like *"re-grade demo-a cleaning
COR"* or *"regrade all"* (see the re-grade intent you resolved in Step 1). When the professor asks
for a re-grade, move the matching cells from "already graded" into "to grade" for this run; grading
them again **appends a new record beside the old one** — history is append-only, nothing is
overwritten or replaced.

If **every** cell the professor asked for is already graded and no re-grade was requested, do not
silently no-op: **ask** the professor whether to re-grade before doing anything.

Carry only the "to grade" set into Step 6.

## 6. Grade EACH task in one pass (this is your job)

**First, check who is doing the judging:**

```
uv run python -m grading.cli backend
```

- **`agent`** (default) — you grade, exactly as described in the rest of this step.
- **`swissai`** — the judgment runs on the Swiss AI Research Platform (free compute) instead of
  costing plan usage. Do **not** read the submissions yourself. For each cell in the "to grade"
  set run:

  ```
  uv run python -m grading.cli grade-cell \
    --student <id> --assignment <assignment> --task <task> --criterion <CODE> --batch BATCH
  ```

  It reads the same wiki pages and the same manifest-resolved submission you would, removes only
  non-text image payloads, and requires exactly three valid judgments before writing the record —
  so **skip the `write-record` call below** for cells graded this way. It prints
  `{record, score, votes, contested, model}`. An incomplete ballot or a prompt rejected for context
  length exits non-zero and writes no Swiss record.

  Tell the professor once, before the first cell: `Grading via <model> (Swiss AI)`.

  **If a cell exits non-zero**, say so plainly (`Swiss AI unavailable — grading <cell> myself`)
  and grade that one cell yourself using the rest of this step. A backend failure never aborts
  the batch. If the professor asks you to grade a cell yourself ("you grade this one"), do that
  regardless of the configured backend.

  Then go to Step 7.

Group the "to grade" cells by `(student, assignment, task)` — every requested criterion for that task is
scored together in one pass, instead of one criterion at a time. This amortises the shared reads
across criteria instead of paying for them per cell.

For each `(student, assignment, task)` group:

1. Read the **shared inputs once**:
   - The submission file — use `submission_file` from the cell JSON (resolved by the CLI via
     `grading.manifest.resolve_submission_file`). A Word or PDF file is read through
     `uv run python -m grading.cli preprocess --file <submission_file>`, which prints its text:
     - If `submission_mode` is `"error"` or `submission_file` is `null`: **flag the cell and skip it**.
     - If `submission_mode` is `"manifest"` or `"split-auto"`: read the entire `submission_file` — it
       contains only this criterion, so no section searching is needed.
     - If `submission_mode` is `"combined-fallback"`: read `submission_file`, but for each criterion
       grade **only that criterion's own section** — find the section that starts at a heading
       naming the criterion (or one of its `criterion_aliases`) and runs to the next heading that
       names any criterion; sections can come in any order. **If no heading in the file names a
       criterion, grade the whole file for each criterion.**
   - The `task_page` — what the students were asked to do.
   - `wiki/Philosophy.md` — how the professor wants feedback written and how strictly to score.

   If the submission file is large or bloated, don't pull the whole thing into your own context:
   spawn an **extraction subagent** that removes only non-text payloads, so the raw file never
   reaches the main grader's context. It must preserve all Criterion-Relevant Text and must never
   truncate it. What it extracts depends on `submission_mode`:
   - **`combined-fallback`:** return only the section(s) of the criterion(s) you're about to
     grade, or the whole text if no heading in the file names a criterion. `uv run python -m
     grading.cli preprocess --file <f> --criterion-name "<name>"` does this deterministically.
   - **`manifest` / `split-auto`:** the file is already this criterion's work with no section
     to find — do **not** section-search; strip base64 image data but preserve all remaining
     text.

   **Do not execute student code.**

2. For each requested criterion in this task, additionally read that criterion's `criterion_page`
   and `calibration_page`.

3. Score **every requested criterion for this task in a single reasoning pass**. For **each**
   criterion, write down a specific per-criterion evidence citation — the exact signal in the
   submission, and the level description or sign on that criterion's page it maps to. This citation is your
   guard against cross-criterion "halo" bleed: one criterion's score must be justified by evidence for
   that criterion, not by an impression left over from grading another one a moment ago. If you cannot point to a criterion-specific
   signal, you have not earned that criterion's score yet.

Then, for every criterion, follow `PLAYBOOK.md` exactly — unchanged:
- Reason from **evidence → level description**, not gut → number.
- Score as strictly as `Philosophy.md` says.
- Apply the calibration page — it is the professor's own correction.
- Write `feedback` as `Philosophy.md` asks, in the language set by `feedback_language` (default
  English), consistently for every cell.
- If a submission file is unreadable, **flag the cell and skip it**.

Persist your judgment — write **one record per criterion**, and pass `--model` with the exact
model id you are actually running as (e.g. `claude-opus-4-8` or `gpt-5.5` — substitute whatever model is
producing these judgments; do **not** copy the example verbatim), so provenance is recorded:

```
uv run python -m grading.cli write-record \
  --student <id> --assignment <assignment> --task <task> --criterion <CODE> \
  --score <score_min..score_max> --feedback "<feedback prose>" \
  --batch BATCH --model <your-model-id>
```

### Context hygiene

Run `/clear` between students **and between task groups** — once a task's records are written, its
submission and evidence must not linger in context while you grade the next task or student. Step 6
deliberately holds a whole task's submission in context for its one-pass grading, so an un-cleared
previous task risks a wrong-task evidence citation landing in a permanent record. Within a task,
read only the current cell's own wiki notes: never a criterion page beyond the ones you are grading
in this task, another student's work, or any `wiki/students/` coverage note.

## 7. Regenerate the Excel export

After all cells for a student are written:

```
uv run python -m grading.cli export --student <id>
```

(or `--student all`). This fills the Score and Feedback columns per cell; the professor's formulas stay intact.

## 8. Report back

Show the professor a compact summary table: one row per cell with `student | task | criterion | score`, note any flagged/skipped cells, and the path(s) of the written Excel workbook(s). When the
`swissai` backend graded a cell and reported `contested: true`, mark that row `⚑ contested (<votes>)`
and say how many cells were contested — those are the ones sitting on a boundary between two levels
and are worth the professor's eye. They are already marked in the workbook's Feedback column. Remind them the
final grade is theirs and is computed by the workbook, not by you.

## 9. Offer calibration proposals — on your own initiative

After the batch is done, decide whether the rubric should learn something — don't wait for the
professor to ask. Look back across **all** the cells you just graded for a **generalizable** lesson:
a boundary call between two levels that recurred across **at least two** cells or students, not a one-off
judgment specific to a single submission. A proposal every run is noise.

- **If you find one**, file it as a PENDING proposal and preview it:
  ```
  uv run python -m grading.cli propose \
    --page "wiki/criteria/<Criterion>.md"   # or the cell's calibration_page \
    --line "- <YYYY-MM-DD>: <calibration line learned from this batch>" \
    --rationale "<why, grounded in the recurring evidence across cells>" \
    --source agent --model <your-model-id>
  uv run python -m grading.cli diff --id <slug>      # show the before/after wiki diff, then STOP
  ```
  Show the diff, then **stop**: nothing touches the wiki. The professor approves or rejects it later
  via `review-proposals`.
- **If nothing generalizable turned up**, say so plainly and propose nothing.
