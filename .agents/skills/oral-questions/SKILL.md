---
name: oral-questions
description: Suggest oral-exam questions for a student — per task, 2-3 suggestions for main question and 1–2 follow-ups, aimed at that student's own work and weakest graded criteria — and put them into the oral sheet of the exported workbook. Use when the professor asks to prepare, draft, or suggest oral exam / oral assessment questions ("prepare the oral for demo-a", "suggest oral questions for regression for all"). Never scores the oral exam.
---

# oral-questions — help the professor prepare the oral exam

The oral exam is the professor's: they ask the questions and score them in the `Oral exam`
sheet of the exported workbook. You only **suggest** questions. You never score, never write a grade,
and never touch the wiki (the oral exam deliberately stays out of it).

## 1. Resolve what to prepare

From the request take the **student(s)** (`all` is fine), the **Assignment**, and optionally the **task(s)**.
No task named → every task of that Assignment that has at least one stored record for the student. If the Assignment
is ambiguous, ask.

## 2. Load, per (student, task) — read-only

1. **The stored grades** — for each criterion, the newest record in
   `generated/records/<student>/<assignment>/<task>/<criterion>/` (highest `batch`): its `score` and
   `feedback`. This tells you where the student is weakest. If the task has no records at all, say so
   and work from the submission alone.
2. **The task page** (`wiki/<assignment>/tasks/<Task Name>.md`) — what the task asked the students to do.
3. **The submission** — get `submission_file` from
   `uv run python -m grading.cli enumerate --students <id> --assignment <assignment> --task <task>` and read it through
   `uv run python -m grading.cli preprocess --file <submission_file>` (strips images). You need it for
   the concrete details: the student's data, parameters, metric, and claims. Do not execute student
   code.

Do not read other students' work.

## 3. Write the questions

An oral question checks that the work is the student's own and that they understand it. Unless the
task page says what the professor wants to probe, write:

- **Main question (1)** — about the core concept of the task, asked through the student's *own* work.
  E.g. not "What is imputation?" but "You filled the missing temperatures with the previous day's
  value. Walk me through why that is safe for gaps of up to two days in your data."
- **Follow-ups (1–2)** — changed conditions or the student's weakest point. Prefer the criterion with
  the lowest stored score, and the gap the feedback names. E.g. "Your evaluation compared three
  configurations but didn't pick one. If you had to deploy one tomorrow, which and why?" or "What
  happens to your slope estimate if the three hottest days are removed?"

Rules:
- Each question must be answerable out loud in about 2–3 minutes. One question per sentence, no
  multi-part lists, no yes/no questions.
- Name the student's concrete choices (data, values, method, metric) so the question can't be
  answered from the lecture slides alone.
- Never reveal or hint at their written scores.
- Language: the `feedback_language` in `config.json` (default English).

## 4. Save and export

For each (student, task), pass `--model` with the model id you are actually running as:

```
uv run python -m grading.cli write-oral \
  --student <id> --assignment <assignment> --task <task> \
  --main "<main question>" --follow-up "<follow-up 1>" [--follow-up "<follow-up 2>"] \
  --model <your-model-id>
```

This overwrites any earlier suggestion for that task in `generated/oral/<student>/<assignment>/<task>.json`.
Then refresh the workbook:

```
uv run python -m grading.cli export --student <id>
```

The main question lands in column C ("Question") of the task's *Main* row, the follow-ups in the
*Follow-up* row. The export keeps everything the professor already entered on that sheet (questions,
points, notes); a question cell that already has text is **not** overwritten. If they want new
suggestions in place of old ones, they clear those cells in column C first, then ask again. If a
workbook has no `Oral exam` sheet, the questions are only saved and shown.

## 5. Show the professor

Print the questions per task in the chat, each with one line on *why* you chose it (which criterion
or gap it targets), and name the workbook path.
