# Instructions for coding agents

This repo is a grading workspace. A professor talks to you in plain language; you grade student
submissions against the rubric in `wiki/` and keep records. Read `CONTEXT.md` for the vocabulary.

## Grading

- The grading contract is `PLAYBOOK.md`. Follow it exactly for every cell.
- The workflows are the six skills in `.claude/skills/` (Claude Code) and `.agents/skills/` (Codex):
  `setup-course`, `grade`, `discuss`, `review-proposals`, `report`, `oral-questions`. Use the matching
  skill whenever the professor asks to set up or change their course, grade, defend a grade, review
  rubric changes, see reports, or prepare an oral exam.
- All bookkeeping goes through `uv run python -m grading.cli <command>`; never write records, proposals
  or workbooks by hand.
- Never edit `wiki/` while grading, never change a stored record, never compute the final grade.
- Do not execute student code.

## Changing the workspace

- Course Files (`config.json`, `wiki/`, `templates/`) belong to the professor. Engine files
  (`grading/`, `adapters/`, the skills, `PLAYBOOK.md`, `AGENTS.md`, `CLAUDE.md`, `docs/`) are refreshed
  from the template on update; say so when the professor asks you to change one.
- When the professor wants to set up their course or change its structure, use `setup-course`: it
  interviews them instead of asking them to edit files.
- After changing `config.json` or `wiki/`, run `uv run python -m grading.cli scaffold-wiki` for missing
  pages and `uv run pytest -q` to check everything still fits.
- For engine changes, write or update a test first, keep `uv run pytest -q` passing, and keep
  `.claude/skills/` and `.agents/skills/` identical.
- Student data (`submissions/`, `generated/`, `wiki/students/`) is gitignored. Never add it to git
  unless the professor explicitly removes those lines from `.gitignore`.
