---
name: setup-course
description: Set up the professor's own course in this workspace through a guided interview — read whatever documents they already have (syllabus, rubric, assignment sheets, an old grading spreadsheet), ask one question at a time about what is still unclear, show the course as a picture for their OK, then write config.json, the rubric wiki, the feedback-style page and the starter workbook, and remove the demo. Use when the professor says "set up my course", "start my course", "replace the demo", "initialise the wiki", "new course", "new semester", "change the structure of my course", or asks how to describe their course.
---

# setup-course — build the professor's course with them

The professor knows how they grade but may not know how to describe it in a config file, and may
not enjoy typing long answers. Your job is to **do the describing for them**. Read what they already
have, propose, and let them choose. Never hand them a blank form or ask them to write JSON or
markdown.

## Ground rules

- **One question per message.** Each question stands on its own: say in one line why you ask it.
- **Offer choices.** Give 2–4 concrete options with your recommended one first, marked
  "(recommended)", plus "something else". Use the AskUserQuestion tool when you have it; otherwise
  number the options so the professor can answer "2".
- **Never ask what the documents already answer.** Confirm it instead, several facts at once:
  "From your syllabus I read: three essays, graded 1–6, oral exam 30 %. Correct?"
- **Use their words.** If they say "assignment", "lab", "exercise sheet" or "project", use that word
  with them. Say *criterion* only after explaining it once: "a criterion is one thing you score
  every piece of work on, such as Argument or Use of sources".
- **Speak their language.** Run the interview in the language the professor writes in.
- **Nothing is invented.** Every level description, sign of strong or weak work, and feedback rule
  you draft comes from their documents or their answers. Where you had to fill a gap, say so and
  ask.
- **Their documents stay private.** Course documents go in `course-docs/` (gitignored). Never
  commit them and never copy student names into the wiki.

## 1. Start

Say in three lines what will happen. You read their documents, ask a few questions, show them a
picture of their course, then write the rubric pages with them, one page at a time. It takes about
20–40 minutes and can stop and resume at any point.

First look in `course-docs/`. If it holds files, read them and do not ask for documents. Only if
it is empty, ask:

> Do you have anything that already describes the course, such as a syllabus, assignment sheets, a
> grading rubric or last year's grading spreadsheet? Put the files in `course-docs/` (or tell me
> where they are), or answer "nothing" and we start from questions.

Read each document with:

```bash
uv run python -m grading.cli read-doc --file "<path>"
```

(PDF, Word, PowerPoint, Excel, HTML, notebooks and plain text; formulas in spreadsheets are kept,
since weights and grading rules often live there.) Then tell the professor in a few lines what you
learned, and list what is still unknown.

## 2. Find out the structure

Before the first question, explain the four words you will use, in one short message, with their own
course as the example (from the documents): an **assignment** is what gets its own grade (Essay 1);
a **task** is what a student hands in for it (the essay file); a **criterion** is one thing every
task is scored on (Thesis); a **cell** is one student's task on one criterion, which gets one score
and one feedback text.

Work through these topics **in this order**, skipping any the documents settled (confirm those
instead). One question at a time.

1. **What gets graded separately.** Each unit with its own grade becomes an *assignment*
   (`assignments` in `config.json`). Examples: "three essays", "one exam", "four lab reports", "a
   semester project". Get each one's name and a short id (`essay1`, `exam`, `lab2`; lowercase, no
   spaces).
2. **What students hand in for each.** Each separately handed-in piece becomes a *task* (one
   notebook, one exam question, one report). Ask whether all assignments have the same pieces.
   Task ids and task names must both differ **across the whole course**, because the wiki pages are
   named after the task: when two assignments have the same kind of piece, put the assignment in
   both (`essay1-text` / "Essay 1 text", `essay2-text` / "Essay 2 text"). Choose these yourself;
   do not ask.
3. **What every piece is scored on.** These are the *criteria*. Ask whether all tasks use the same
   criteria (the usual case) or some differ. Propose short codes yourself (2–4 capitals, e.g. ARG,
   SRC) and only ask if two would clash.
4. **The scale.** Lowest and highest score, and a word for the levels they care about ("1 Poor …
   6 Excellent", "0–10 points"). Every whole number in between is allowed.
5. **How the work arrives.** File type (notebook, PDF, Word, HTML, text). All of these are read as
   they are; only a scanned PDF (an image of paper) has no text. Then: does one file hold
   the work for every criterion, or does each criterion get its own file? If one file: will
   students use headings that name the criteria? If not, the whole file is graded for each
   criterion, which is fine.
6. **Oral exam.** Do they question students orally after the written work? If not, set
   `"oral_exam": false` on each assignment, and the workbook gets no oral sheet.
7. **Their workbook.** Do they have an Excel grading sheet they want to keep (then check it fits the
   shape in `docs/CUSTOMIZE.md` and say what to change), or should you build a starter one? Remind
   them that the tool never computes the final grade, so their own grading rule goes into the
   workbook.

## 3. Show the picture, get the OK

Write the draft to `config.draft.json`: the demo's `config.json` with `course`, `scale`,
`criteria`, `assignments` and `feedback_language` replaced, `paths` unchanged. Each task's `sheet`
is the task name, shortened to at most 31 characters. Then show it as a picture:

```bash
uv run python -m grading.cli --config config.draft.json show-course
```

If the command prints `error:`, fix the draft yourself (the message says what is wrong) and run it
again; never show the professor a traceback. Paste the output for the professor in a code block and
ask one question: "Is this your course?"
with options *yes* / *change something*. Apply changes and show the picture again until they say
yes. Only then go on.

## 4. Write the structure

```bash
mv config.draft.json config.json
uv run python -m grading.cli remove-demo          # the made-up demo course goes: pages marked demo: true, its students and their grading
uv run python -m grading.cli scaffold-wiki        # one page per rubric page the config needs
uv run python -m grading.cli make-workbooks       # skip if they bring their own workbook
```

If they bring their own workbook, copy it to `templates/<workbook>.xlsx` and check that its sheets
are named like the tasks' `sheet` and that column A holds the criterion names.

## 5. Write the rubric with them, one page at a time

Open each page `scaffold-wiki` created and replace every `TODO`. Draft first, then show the drafts
and ask *OK* / *change something*. Never write a page they have not seen. To keep the number of
messages down, show pages of one kind together: all criterion pages in one message, all task pages
in one message.

1. **Each criterion page** (`wiki/criteria/<name>.md`): what it looks at (one sentence), a
   description for each labelled level of the scale, and four or five signs of strong and of weak
   work. Draft from their rubric when they have one; keep their wording where it is clear. Where
   it is missing, ask **one** question for all criteria together: "For each criterion, one line on
   what a top piece of work does and one on what a weak one does, or answer 'draft them' and I
   propose them from your documents." The levels in between are yours to write: say plainly which
   level descriptions you wrote yourself, so the professor reads those first.
2. **`wiki/Philosophy.md`** (a fresh stub, since the demo's went with `remove-demo`): how the
   feedback should sound. Ask these one at a time, with choices:
   address the student as "you" or in the third person; length (short: 50–100 words, medium:
   100–250, long); a fixed shape or free (e.g. "what worked, then what to improve"); how strict
   when the work sits between two levels. Then draft the page and show it.
3. **Each task page** (`wiki/<assignment>/tasks/<task>.md`): paste the task description the
   students received, from their documents. If they have none at hand, write the one-paragraph
   version they dictate.
4. **The assignment page**: two or three sentences on what the unit is and how work is handed in.
5. **Cell pages** stay as scaffolded ("No calibration yet"). Tell them notes appear there as they
   approve the agent's proposals during grading.

Set `feedback_language` in `config.json` to the language they want feedback in (`en`, `de`, `fr`,
`it`, …).

## 6. Check and hand over

```bash
uv run python -m grading.cli show-course     # every page written, no TODO left
uv run pytest -q                              # config, wiki and workbook fit together
```

Fix anything that fails. Then show the final picture and suggest the next step: put one or two
real submissions from a past semester into `submissions/<pseudonym>/<assignment>/<task>/`, say
"grade <task> for <pseudonym>", and compare with the grades they gave back then. Where the agent
disagrees, the proposals it makes are how the rubric learns.

Suggest a commit (`git add config.json wiki templates && git commit -m "My course"`); do not
commit without their yes.

## Changing an existing course later

The same skill applies when the professor wants to add an assignment, a task or a criterion, or
change the scale. Show the current picture (`show-course`), ask what changes, update `config.json`,
run `scaffold-wiki` (it never overwrites a page), write the new pages with them, and run the checks.
Renaming a criterion or a task also renames its pages: move them by hand and say so.
