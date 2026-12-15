"""Suggested oral-exam questions: 2-3 main question and 1–2 follow-ups per (student, Assignment, task).

Layout: oral_dir/<student>/<assignment>/<task>.json. A new suggestion for the same task replaces the old
one — these are preparation notes for the professor, not grades, so they carry no history.
The tool never scores the oral exam; the professor does that in the workbook's oral sheet.
"""

import json
from pathlib import Path

MAX_FOLLOW_UPS = 2


class OralError(ValueError):
    """Raised when a suggestion is missing its main question or has the wrong number of follow-ups."""


def validate_oral(suggestion: dict) -> None:
    for field in ("student", "assignment", "task", "main"):
        if not isinstance(suggestion.get(field), str) or not suggestion[field].strip():
            raise OralError(f"{field!r} must be a non-empty string")
    follow_ups = suggestion.get("follow_ups")
    if not isinstance(follow_ups, list) or not 1 <= len(follow_ups) <= MAX_FOLLOW_UPS:
        raise OralError(f"'follow_ups' must be a list of 1-{MAX_FOLLOW_UPS} questions")
    if not all(isinstance(q, str) and q.strip() for q in follow_ups):
        raise OralError("every follow-up must be a non-empty string")


def write_oral(suggestion: dict, oral_dir) -> Path:
    validate_oral(suggestion)
    path = Path(oral_dir) / suggestion["student"] / suggestion["assignment"] / f"{suggestion['task']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(suggestion, indent=2, ensure_ascii=False) + "\n")
    return path


def read_oral(oral_dir) -> list[dict]:
    oral_dir = Path(oral_dir)
    if not oral_dir.exists():
        return []
    return [json.loads(p.read_text()) for p in sorted(oral_dir.rglob("*.json"))]
