#!/usr/bin/env python3
"""Reference Codex wrapper: grade ONE cell via `codex exec` and persist through grading.cli.

This is the thin glue PLAYBOOK.md and adapters/codex/AGENTS.md point at. It does NOT
reimplement any grading logic — it calls the helper (`enumerate`, `new-batch`,
`write-record`) and hands the judgment to Codex. Run from the repo root:

    python adapters/codex/grade_cell.py --student demo-a --task cleaning --criterion COR

It runs read-only (-s read-only), pre-injects every file Codex needs to read into the
prompt so Codex never scans the tree, and captures the final message deterministically
via `codex exec -o <file>` (parsed as JSON, not scraped from stdout). It uses the model
your Codex account defaults to; pass --model to pin one, which is then stamped into the
record via write-record --model.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

# Which models Codex accepts depends on the account (API key vs ChatGPT plan), so none is
# pinned by default; the record then says "codex-default".
UNPINNED_MODEL = "codex-default"
REPO_ROOT = Path(__file__).resolve().parents[2]
GRADE_KEYS = {"score", "feedback"}


def _run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, **kwargs)


def _enumerate(student: str, task: str, criterion: str) -> dict:
    result = _run([
        "uv", "run", "python", "-m", "grading.cli", "enumerate",
        "--students", student, "--task", task, "--criterion", criterion,
    ])
    if result.returncode != 0:
        sys.exit(f"enumerate failed:\n{result.stderr}")
    cells = json.loads(result.stdout)
    if not cells:
        sys.exit(f"no cell for student={student} task={task} criterion={criterion}")
    return cells[0]


def _read(path: Path) -> str:
    if not path.exists():
        sys.exit(f"required file missing: {path}")
    return path.read_text()


# Read through the helper, which turns these into text; the rest are text already.
CONVERTED_SUFFIXES = {".docx", ".pdf", ".pptx"}


def _submission_text(path: Path) -> str:
    if path.suffix.lower() not in CONVERTED_SUFFIXES:
        return path.read_text(errors="replace")
    result = _run(["uv", "run", "python", "-m", "grading.cli", "read-doc", "--file", str(path)])
    if result.returncode != 0:
        sys.exit(f"could not read {path}:\n{result.stderr}")
    return result.stdout


def _submission_files(submission_dir: Path) -> list[Path]:
    return sorted(p for p in submission_dir.rglob("*") if p.is_file())


def _build_prompt(student: str, task: str, criterion: str, cell: dict) -> str:
    submission_dir = Path(cell["submission_dir"])
    # The layered rubric notes for this cell (paths come from `enumerate`).
    sections = [
        ("PLAYBOOK.md (grading contract — follow it exactly)", _read(REPO_ROOT / "PLAYBOOK.md")),
        (f"CRITERION PAGE ({cell['criterion_page']})", _read(REPO_ROOT / cell["criterion_page"])),
        (f"CALIBRATION ({cell['calibration_page']})", _read(REPO_ROOT / cell["calibration_page"])),
        (f"TASK ({cell['task_page']})", _read(REPO_ROOT / cell["task_page"])),
        ("wiki/Philosophy.md", _read(REPO_ROOT / "wiki" / "Philosophy.md")),
    ]
    for sub in _submission_files(submission_dir):
        sections.append((f"SUBMISSION FILE ({sub.relative_to(REPO_ROOT)})", _submission_text(sub)))

    body = "\n\n".join(f"===== {title} =====\n{content}" for title, content in sections)
    low, high = cell.get("score_min", 0), cell.get("score_max", 3)
    return (
        f"Grade the cell student={student}, task={task}, criterion={criterion}.\n"
        "Follow PLAYBOOK.md exactly. All files you need are embedded below — do NOT scan "
        "or read the repository tree; reason only from the embedded contents. Do not execute "
        "student code. Do not edit the wiki. Do not compute the final grade.\n\n"
        "Output ONLY the strict JSON object "
        f'{{"score": <int {low}-{high}>, '
        '"feedback": "<feedback prose in the voice of wiki/Philosophy.md>"} '
        "— no prose, no code fences, no extra keys.\n\n"
        f"{body}\n"
    )


def _validate_grade(raw: str, score_range: tuple[int, int] = (0, 3)) -> dict:
    """Turn a raw Codex reply into a clean {score, feedback}, or raise ValueError.

    This is the untrusted-output boundary (PLAYBOOK: the helper rejects anything that is not the
    strict grade object). Tolerates an accidental ```json fence; rejects non-objects, missing or
    extra keys, out-of-range score, and empty/non-string feedback — the same rules the
    record validator enforces, applied before we shell out to write-record.
    """
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        grade = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"codex output was not JSON: {exc}\n--- captured ---\n{raw}") from exc
    if not isinstance(grade, dict):
        raise ValueError(f"codex output must be a JSON object, got {type(grade).__name__}")
    if set(grade) != GRADE_KEYS:
        raise ValueError(f"codex output keys must be exactly {sorted(GRADE_KEYS)}, got {sorted(grade)}")
    score, feedback = grade["score"], grade["feedback"]
    low, high = score_range
    if not isinstance(score, int) or isinstance(score, bool) or not low <= score <= high:
        raise ValueError(f"score must be an int {low}-{high}, got {score!r}")
    if not isinstance(feedback, str) or not feedback.strip():
        raise ValueError("feedback must be a non-empty string")
    return {"score": score, "feedback": feedback}


def _codex_grade(prompt: str, model: str | None, score_range: tuple[int, int] = (0, 3)) -> dict:
    with tempfile.NamedTemporaryFile("r", suffix=".json", delete=False) as tmp:
        out_file = Path(tmp.name)
    # stdin=DEVNULL: codex >= 0.142 reads "additional input from stdin" when stdin is not a
    # TTY (subprocess, `multipass exec`, CI) and blocks forever. Closing it makes exec
    # non-interactive regardless of how the wrapper is launched.
    model_args = ["-m", model] if model else []
    result = _run([
        "codex", "exec", "-s", "read-only", *model_args, "-o", str(out_file), prompt,
    ], stdin=subprocess.DEVNULL)
    if not out_file.exists():
        sys.exit(f"codex produced no output file (exit {result.returncode}):\n{result.stderr}")
    raw = out_file.read_text().strip()
    out_file.unlink()
    if not raw:
        sys.exit(f"codex output file was empty (exit {result.returncode}):\n{result.stderr}")
    try:
        return _validate_grade(raw, score_range)
    except ValueError as exc:
        sys.exit(str(exc))


def _new_batch() -> str:
    result = _run(["uv", "run", "python", "-m", "grading.cli", "new-batch"])
    if result.returncode != 0:
        sys.exit(f"new-batch failed:\n{result.stderr}")
    return result.stdout.strip()


def _write_record(student, assignment, task, criterion, grade, batch, model) -> str:
    result = _run([
        "uv", "run", "python", "-m", "grading.cli", "write-record",
        "--student", student, "--assignment", assignment, "--task", task, "--criterion", criterion,
        "--score", str(grade["score"]),
        "--feedback", grade["feedback"], "--batch", batch,
        "--agent", "codex", "--model", model,
    ])
    if result.returncode != 0:
        sys.exit(f"write-record rejected codex output:\n{result.stderr}")
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Grade one cell via Codex.")
    parser.add_argument("--student", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--criterion", required=True)
    parser.add_argument("--model", help="pin a Codex model; default: your account's default")
    args = parser.parse_args()

    cell = _enumerate(args.student, args.task, args.criterion)
    prompt = _build_prompt(args.student, args.task, args.criterion, cell)
    grade = _codex_grade(prompt, args.model, (cell.get("score_min", 0), cell.get("score_max", 3)))
    batch = _new_batch()
    model = args.model or UNPINNED_MODEL
    path = _write_record(args.student, cell["assignment"], args.task, args.criterion, grade, batch, model)
    print(json.dumps({"batch": batch, "record": path, "grade": grade}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
