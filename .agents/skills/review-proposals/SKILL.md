---
name: review-proposals
description: Walk the professor through pending wiki/rubric calibration proposals one at a time — show the before/after diff and on their decision approve (PR-ready branch + commit) or reject (archive). Use when the professor asks to review proposals, look at queued calibration changes, or approve/reject a rubric edit. Nothing touches the wiki until the professor approves.
---

# review-proposals — the approval gate

Calibration changes to the wiki are **proposals**, not edits. **The wiki is never modified until the
professor explicitly approves a proposal.** Your job is to present each pending proposal and execute the
professor's decision via the CLI — you do not decide for them.

## 1. List what is pending

```
uv run python -m grading.cli list-proposals
```

This prints the pending proposals as JSON (each has `id, target_page, section, append_line, rationale,
source, created`). If the list is empty, tell the professor there is nothing to review and stop.

## 2. For each proposal, show the diff

```
uv run python -m grading.cli diff --id <slug>
```

Show the before/after wiki diff and summarize in plain language: which page, what calibration line would
be added, the rationale, and whether it came from a professor `override` or was `agent`-volunteered.

## 3. Ask, then act on the professor's decision

Ask the professor to **approve** or **reject** this specific proposal. Do not batch-decide.

- **Approve** → creates a PR-ready `proposal/<slug>` branch + commit applying the change, and archives the
  proposal to `generated/proposals/applied/`:

  ```
  uv run python -m grading.cli approve --id <slug>
  ```

  Add `--remote` **only if the repo has a git remote** — that runs a real `gh pr create`:

  ```
  uv run python -m grading.cli approve --id <slug> --remote
  ```

  Report the branch name, commit sha, and PR url (if any).

- **Reject** → moves it to `generated/proposals/rejected/`, untouched wiki:

  ```
  uv run python -m grading.cli reject --id <slug>
  ```

## Hard rule

Until `approve` runs, the wiki page is unchanged. Approve writes the change onto a **branch** (and a PR
when remote), so the professor still owns the merge. Never edit a `wiki/` file directly from this skill.
