# Make it your own

## The easy way: let the agent interview you

Open `claude` or `codex` in the repo and type:

```
set up my course
```

The agent asks whether you have documents that describe the course: a syllabus, assignment sheets,
a rubric, last year's grading spreadsheet. Put them in `course-docs/` (it stays out of git). It reads
them, tells you what it understood, and then asks one question at a time about what is still open,
usually with a few choices to pick from. Before it writes anything it shows your course as a
picture like this one:

```
Lab 1 — From Raw Data to a First Model   [lab1]   workbook templates/demo_lab1.xlsx (✓)
├─ Data Cleaning   [cleaning]   sheet "Cleaning"   criteria COR REA CODE PRES
│     hand-in: submissions/<student>/lab1/cleaning/
└─ Linear Regression   [regression]   sheet "Regression"   criteria COR REA CODE PRES
      hand-in: submissions/<student>/lab1/regression/
```

Once you say it is right, the agent writes `config.json`, removes the demo, builds a starter
workbook, and drafts your rubric pages one at a time for you to approve. It takes 20–40 minutes and
can stop and resume at any point. Use the same request later to add an assignment or a criterion.

The rest of this page is what happens underneath, for when you want to change things by hand.

## The words

The agent grades **cells**. A cell is one student, one task and one criterion. In the demo,
demo-a's Data Cleaning notebook judged on Reasoning is one cell.

An **assignment** is a unit with its own grade and its own workbook: an exam, a project, a lab, an
essay. In `config.json` it is an entry of `assignments`.

A **task** is one piece of work the student hands in for that assignment: a notebook, an exam
question, a report. In `config.json` it is an entry of the assignment's `tasks`, with the name of the
workbook sheet its scores go into.

A **criterion** is one thing every task is scored on, such as Correctness or Use of sources. In
`config.json` it is an entry of `criteria`, with a short `code`.

A **section** is the part of a submission that belongs to one criterion. It starts at a heading that
names the criterion (`## Reasoning`, or `<h2>Reasoning</h2>` in HTML) and runs to the next heading
that names any criterion. Students do not have to use sections: when no heading names a criterion,
the agent grades the whole file for each criterion, as in the demo.

Submission files go in `submissions/<student>/<assignment-id>/<task-id>/` and can be `.ipynb`,
`.html`, `.md`, `.txt`, `.py`, Word (`.docx`) or PDF. A scanned PDF has no text to read: ask for
the original file instead.

When a task has several files, name each with its criterion code (`cleaning_COR.ipynb`), or add a
`manifest.json` in the task folder:

```json
{ "criteria": { "COR": "file_a.ipynb", "REA": "file_b.html" } }
```

## Three worked examples

Each example shows only the parts of `config.json` that change. Keep `feedback_language` and the
whole `paths` block from the demo config.

### The demo: a lab in two notebooks

Four criteria, each task scored 1–4, each notebook graded as a whole.

```json
{
  "course": "DEMO",
  "scale": { "1": "Beginning", "2": "Developing", "3": "Proficient", "4": "Exemplary" },
  "criteria": [
    { "code": "COR", "name": "Correctness" },
    { "code": "REA", "name": "Reasoning" },
    { "code": "CODE", "name": "Code Quality" },
    { "code": "PRES", "name": "Presentation", "heading_aliases": ["Write-up"] }
  ],
  "assignments": [
    {
      "id": "lab1",
      "label": "Lab 1",
      "title": "Lab 1 — From Raw Data to a First Model",
      "workbook": "demo_lab1",
      "tasks": [
        { "id": "cleaning", "name": "Data Cleaning", "sheet": "Cleaning", "criteria": ["COR", "REA", "CODE", "PRES"] },
        { "id": "regression", "name": "Linear Regression", "sheet": "Regression", "criteria": ["COR", "REA", "CODE", "PRES"] }
      ]
    }
  ]
}
```

`heading_aliases` lets a section heading use another name for a criterion: a student's
`## Write-up` counts as the Presentation section. Add `"oral_exam": false` to an assignment that has no oral exam,
and its workbook gets no oral sheet. Task names must differ across the whole course, since the wiki
pages are named after them.

### A written exam: five questions, 0–10

One criterion, one task per question, each question its own sheet.

```json
{
  "course": "EXAM",
  "scale": { "0": "No answer", "10": "Full marks" },
  "criteria": [ { "code": "A", "name": "Answer" } ],
  "assignments": [
    {
      "id": "exam-2027",
      "label": "Exam",
      "title": "Written exam 2027",
      "workbook": "exam_2027",
      "tasks": [
        { "id": "q1", "name": "Question 1", "sheet": "Q1", "criteria": ["A"] },
        { "id": "q2", "name": "Question 2", "sheet": "Q2", "criteria": ["A"] },
        { "id": "q3", "name": "Question 3", "sheet": "Q3", "criteria": ["A"] },
        { "id": "q4", "name": "Question 4", "sheet": "Q4", "criteria": ["A"] },
        { "id": "q5", "name": "Question 5", "sheet": "Q5", "criteria": ["A"] }
      ]
    }
  ]
}
```

### A project report: four criteria, 1–6

One task, scored on four criteria on a 1–6 scale.

```json
{
  "course": "PROJECT",
  "scale": { "1": "Insufficient", "6": "Excellent" },
  "criteria": [
    { "code": "RQ", "name": "Research Question" },
    { "code": "MET", "name": "Method" },
    { "code": "RES", "name": "Results" },
    { "code": "WR", "name": "Writing" }
  ],
  "assignments": [
    {
      "id": "project-2027",
      "label": "Project",
      "title": "Project report 2027",
      "workbook": "project_2027",
      "tasks": [
        { "id": "report", "name": "Project report", "sheet": "Report", "criteria": ["RQ", "MET", "RES", "WR"] }
      ]
    }
  ]
}
```

The lowest and highest `scale` keys set the range, and any whole number between them is allowed, so
the exam above runs 0–10 and the report runs 1–6. Label the levels you want to describe.

## Replace the demo by hand

```bash
# 1. describe your course: edit config.json
# 2. see it as a picture, to check it
uv run python -m grading.cli show-course
# 3. remove the demo (only after config.json describes your course): its students, its workbook,
#    every wiki page marked `demo: true`, and anything left from grading it
uv run python -m grading.cli remove-demo
# 4. create a stub page for every rubric page your config needs, then fill them in
uv run python -m grading.cli scaffold-wiki
# 5. build a starter workbook per assignment (skip if you bring your own)
uv run python -m grading.cli make-workbooks
# 6. check everything fits; show-course also lists pages that still say TODO
uv run pytest -q
uv run python -m grading.cli show-course
```

To read a document the way the agent does (PDF, Word, PowerPoint, Excel, HTML, text):

```bash
uv run python -m grading.cli read-doc --file course-docs/syllabus.pdf
```

Then add your student folders, write `wiki/Philosophy.md` to set how the feedback should sound and
how strict the grader is, commit, and grade. The wiki is plain markdown and opens nicely in
Obsidian. For feedback in German, set `"feedback_language": "de"` in `config.json`.

## The rubric pages

`scaffold-wiki` writes a stub for each page your config needs:

- A **criterion page** (`wiki/criteria/<name>.md`) says what the criterion looks at, describes each
  level of the scale, and lists signs of strong and of weak work. Every task shares it.
- A **cell page** holds your notes for one task and criterion. It starts empty; notes arrive there
  when you approve the agent's proposals.
- A **task page** is the task text the students got.
- The **assignment page** is an overview of the unit.
- `wiki/Philosophy.md` sets the voice, length and shape of the feedback, and how strict to be.

Commit your wiki changes before grading. Each record stores the wiki version it was graded against,
so a grade always points at the exact rubric that produced it.

## Your own workbook

The export writes into the workbook your config points to, so the file needs a fixed shape:

- One sheet per task, named as the task's `sheet` in `config.json`.
- The criterion NAME in column A of that sheet, one row per criterion.
- Row-1 headers "Score" and "Feedback". If a header is missing, the export falls back to columns C
  and E.

Nothing else is touched, so your formulas and extra columns stay. Name the file
`templates/<workbook>.xlsx`. If the workbook has an `Oral exam` sheet, put the task id in column A,
"Main" or "Follow-up" in column B, and the export fills the questions into column C; your points in
D and notes in E are kept when you export again. The generated starter workbook adds up the scores
on its `Summary` sheet and shows the percentage. It computes no grade: add your own grading rule
there.

## Use your own words

The built-in words stay in the engine, in CLI flags and folder names. The words people read you can
change without touching code: `title`, `label` and `name` in `config.json`, and the wiki pages. If
you call an assignment an "Exam" and a criterion a "Dimension", change those and nothing breaks.
Renaming the words throughout the engine as well is possible but not tested, and it makes engine
updates harder to apply.

## When your course does not fit

Sometimes the shape is different enough that config alone is not enough. The coding agent can change
the engine for you, and the tests are the safety net. Give it a prompt like this:

```
Read PLAYBOOK.md, CONTEXT.md and grading/. My course works like this: <describe>. Propose the
smallest change to config, wiki and engine that fits it, write tests first, and keep
`uv run pytest -q` passing.
```
