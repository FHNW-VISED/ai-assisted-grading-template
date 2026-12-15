---
name: discuss
description: Hold a grounded, back-and-forth conversation about ONE already-graded cell — justify the stored score by citing the specific level description or sign on the criterion page and the evidence in the submission, and explain the boundary to the next level. Use when the professor interrogates a grade ("why a 2 and not a 3 for demo-a on cleaning COR?", "defend this score", "talk me through demo-b's CODE"). Read-only on the grade; any calibration insight is routed through the proposal gate, never an auto-edit.
---

# discuss — interrogate one grade, like the professor would in person

This is the conversational core of the MVP. The professor questions a stored grade exactly as they would
challenge a TA: *"Why a 2 and not a 3? Where does the submission fall short of the next level?"* You **defend
the stored judgment with citations**, concede uncertainty honestly, and — crucially — **never change the
grade**.

## 1. Identify the cell

Resolve `(student, task, criterion)` from the request (e.g. `demo-a`, `cleaning`, `COR`). If any part is
missing, ask.

## 2. Load the grounding (read-only)

1. **The stored record** — read the latest-batch record for this cell from
   `generated/records/<student>/<assignment>/<task>/<criterion>/`. Files are named
   `<student>__<assignment>__<task>__<criterion>__<batch>.json`; pick the one with the newest `batch`. Note
   its `score` and `feedback`. This is the grade under discussion and **must not be mutated**.
2. **The cell's rubric notes** (from `enumerate`: `criterion_page` + `calibration_page` + `task_page`)
   — the level descriptions, strong and weak signs, and that cell's calibration notes. This is the rubric you
   cite.
3. **`wiki/Philosophy.md`** — how the professor wants feedback written and how strictly to score.
4. **The submission** under `submissions/<student>/<assignment>/<task>/` (only this criterion's section,
   or the whole file if no heading names a criterion) — the evidence. Do not execute student code.

## 3. Discuss — cite, don't assert

Hold a real back-and-forth. For each question:

- **Justify the stored score** by tying it to a **specific level description or sign** on the criterion page and a
  **specific piece of evidence** in the submission. Quote or point to the exact passage on both sides.
- **Explain the boundary to the next level for this cell**: what concrete signal would have been needed
  to score one level higher (as the criterion page and `Philosophy.md` define it), and where this
  submission stops short.
- **Surface your uncertainty.** If the evidence is genuinely borderline, say so and say what decided
  it (the criterion page, the calibration notes or `Philosophy.md`). Do not manufacture false confidence.
- Mirror how the professor would interrogate a grade in a real situation — be specific, be honest, defend
  the call without being defensive.

## 4. Offer a calibration proposal — on your own initiative

When the discussion settles, **you decide whether the rubric should learn something** — don't wait for the
professor to dictate a rule. Read the conversation for a *generalizable* lesson (a pattern that would
recur across students), not a one-off opinion about this single submission.

- **If you see a generalizable lesson**, say so in your own words and propose it. For example: *"This
  keeps coming up — a data choice that's stated but never justified. I'd suggest the COR page say
  explicitly that this stays below the top level. Want me to queue that as a proposal? It changes nothing until you approve
  it."* Then file it with **`--source agent`** (you volunteered it) and **show the diff so the professor
  can preview the change before deciding**:

  ```
  uv run python -m grading.cli propose \
    --page "wiki/criteria/<Criterion>.md"   # or the cell's calibration_page \
    --line "- <YYYY-MM-DD>: <calibration line learned from this discussion>" \
    --rationale "<why, grounded in this cell's evidence>" \
    --source agent --model <your-model-id>
  uv run python -m grading.cli diff --id <slug>      # show the before/after wiki diff, then STOP
  ```

  After showing the diff, **stop**: tell the professor the proposal is queued and changes nothing until
  they approve it via `review-proposals`, and that they can discard it with
  `uv run python -m grading.cli reject --id <slug>`. This is how the professor tries the update flow
  *without* committing — they see exactly what would change, then approve or reject at their leisure.
- **If it's genuinely a one-off**, say that plainly — *"I don't think this needs a rubric change; it's
  specific to this submission"* — and propose nothing. A proposal every discussion is noise.
- Use `--source override` instead only when the professor articulated the rule themselves.

## Hard rules

- **Discussion never mutates the stored grade.** You do not call `write-record`, do not re-grade, do not
  touch `generated/records/`. The score under discussion stays exactly as stored.
- **Never auto-edit the wiki.** Every calibration change goes through `propose` → the professor's
  approval gate. You may file and show a proposal; you may never approve it.
