![AI-assisted grading: the agent proposes, you decide](docs/img/logo.png)

A workspace where a coding agent (Claude Code or Codex) helps you grade student work. You write your
rubric as plain markdown pages in `wiki/`. The agent reads those pages and each submission, and
proposes a score and written feedback for every task and criterion. You check and own every grade,
and your Excel workbook computes the final grade. When the agent thinks the rubric should learn
something, it proposes the change, and nothing in the rubric moves until you approve it.

![Your rubric is a set of plain text pages that link to each other; the agent reads them as a new teaching assistant would](docs/img/llm-wiki.png)

![The agent reads the rubric and the student's work and writes one score with feedback per cell; the workbook computes the final grade](docs/img/one-grade.png)

The repo ships with a small made-up course so you can try everything before changing anything: one
assignment (`lab1`), two tasks (`cleaning`, `regression`), four criteria scored 1–4, and
three demo students, `demo-a` (strong), `demo-b` (middle) and `demo-c` (weak).

## What you need

- git and a GitHub account.
- [uv](https://docs.astral.sh/uv/), which also installs Python. On macOS or Linux run
  `curl -LsSf https://astral.sh/uv/install.sh | sh`; on Windows run
  `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
- Claude Code or Codex, with a subscription. No API key and no Docker.

## Start

1. On GitHub, click **Use this template → Create a new repository** and choose **Private**. Do not
   click "Fork": a fork of a public repo cannot be made private, and yours will hold student data.
2. Clone your new repo and check the install:

   ```bash
   git clone https://github.com/<your-account>/<your-repo>.git
   cd <your-repo>
   uv sync
   uv run pytest -q
   ```

3. Start `claude` or `codex` in that folder and type `grade cleaning for demo-a`. When it asks which
   criteria, answer `all`. The grades land in `generated/records/` and a filled workbook in
   `generated/out/demo_lab1_demo-a.xlsx`.

[docs/TRY-IT.md](docs/TRY-IT.md) is a ten-minute tour with lines to paste.

## What you can ask

- "grade cleaning for all" scores every student on that task.
- "why a 2 and not a 3 for demo-b on cleaning REA?" makes the agent defend a stored grade, citing the
  rubric and the submission. It never changes the grade.
- "review proposals" shows the rubric changes the agent suggested, as a diff. Approving one turns it
  into a git branch you merge.
- "show the trajectory for demo-a" or "compare all students on cleaning" prints a report.
- "prepare oral questions for demo-a" writes suggested oral-exam questions into the workbook. You ask
  and score them.

![A discussion never changes a stored grade; a rubric change is a proposal that you approve or reject](docs/img/rubric-gate.png)

Every step also exists as a plain command: see [docs/HOWTO.md](docs/HOWTO.md).

## Where student data lives

![Engine updates come from this template into your private repo; your course files and the student data, which stay out of git, are never touched](docs/img/where-things-live.png)

Student files and grades stay out of git by default. `submissions/`, `generated/` and
`wiki/students/` are listed in `.gitignore`; the three demo students are the only exception, so the
template works on the first clone. Delete them when you start.

Where you keep the data is your choice:

- On your computer, backed up like any other exam material.
- On a university drive. In `config.json`, set every entry under `paths` except `templates` and
  `wiki` to an absolute path of a folder on that drive.
- In git, in a private repository only. Remove the student-data lines from `.gitignore`, after
  checking your institution's data-protection rules.

Grading sends submission text to your agent's provider (Anthropic or OpenAI), or to the Swiss AI
platform if you turn that on. Use pseudonyms as student folder names, and check that your institution
allows this.

## Make it your own

Type `set up my course`. The agent reads whatever you already have (a syllabus, assignment sheets,
a rubric, last year's grading spreadsheet), asks you one question at a time about the rest, mostly
as choices to pick from, and shows you your course as a picture before it writes anything. Then it
drafts your rubric pages one by one for you to approve, builds your workbook and removes the demo.
You never have to edit a config file.

Your course does not have to look like the demo. A written exam scored in points, or one project
graded on a 1–6 scale, fits the same slots. [docs/CUSTOMIZE.md](docs/CUSTOMIZE.md) explains what the
setup does underneath, for when you want to change things by hand.

If you run out of plan usage, the reading and scoring can move to free compute on the Swiss AI
Research Platform (CSCS); see the last section of [docs/HOWTO.md](docs/HOWTO.md).

## Get engine updates

The engine is `grading/`, `adapters/`, the skills, `PLAYBOOK.md`, `AGENTS.md`, `CLAUDE.md`, `docs/`
and the Python project files. Your course lives in `config.json`, `wiki/`, `templates/` and your
data, which an update never touches. To pull the latest engine:

```bash
git remote add template https://github.com/FHNW-VISED/ai-assisted-grading-template.git   # once
git fetch template
git checkout template/main -- grading adapters .claude/skills .agents/skills PLAYBOOK.md AGENTS.md CLAUDE.md docs pyproject.toml uv.lock .github
uv sync
uv run pytest -q
git commit -m "Update the grading engine"
```

If you changed an engine file yourself, leave it out of the `checkout` line, or your change is
overwritten. The tests check that your config and wiki still fit the new engine.

## Limits

Tested on macOS with Claude Code and Codex. Not yet tested on Windows. MIT licence.
