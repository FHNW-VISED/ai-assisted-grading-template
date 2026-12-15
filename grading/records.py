"""Per-cell JSON grading records: write, read, validate. Records are the source of truth.

Layout (student-first): records_dir/<student>/<assignment>/<task>/<criterion>/<student>__<assignment>__<task>__<criterion>__<batch>.json
"""

import json
from pathlib import Path

REQUIRED_FIELDS = (
    "student",
    "assignment",
    "task",
    "criterion",
    "batch",
    "score",
    "feedback",
    "agent",
    "model",
    "wiki_version",
)


class RecordError(ValueError):
    """Raised when a record is missing fields or has an out-of-range score."""


def validate_record(record: dict, score_range: tuple[int, int] = (0, 3)) -> None:
    if not isinstance(record, dict):
        raise RecordError("record must be a JSON object")
    for field in REQUIRED_FIELDS:
        if field not in record:
            raise RecordError(f"record missing required field: {field!r}")
    score = record["score"]
    low, high = score_range
    if not isinstance(score, int) or isinstance(score, bool) or not low <= score <= high:
        raise RecordError(f"score must be an int {low}-{high}, got {score!r}")
    for field in ("student", "assignment", "task", "criterion", "batch"):
        if not isinstance(record[field], str) or not record[field]:
            raise RecordError(f"{field!r} must be a non-empty string")


def record_filename(record: dict) -> str:
    return (
        f"{record['student']}__{record['assignment']}__{record['task']}"
        f"__{record['criterion']}__{record['batch']}.json"
    )


def record_dir(records_dir, record: dict) -> Path:
    return Path(records_dir) / record["student"] / record["assignment"] / record["task"] / record["criterion"]


def write_record(record: dict, records_dir, score_range: tuple[int, int] = (0, 3)) -> Path:
    validate_record(record, score_range)
    dest_dir = record_dir(records_dir, record)
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / record_filename(record)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return path


def read_records(records_dir) -> list[dict]:
    records_dir = Path(records_dir)
    if not records_dir.exists():
        return []
    records = []
    for path in sorted(records_dir.rglob("*.json")):
        try:
            record = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise RecordError(f"record is not valid JSON: {path}: {exc}") from exc
        records.append(record)
    return records


def latest_by_cell(records_dir) -> dict[tuple[str, str, str, str], dict]:
    """Map (student, assignment, task, criterion) -> its newest-batch record, for skip-if-graded checks."""
    index: dict[tuple[str, str, str, str], dict] = {}
    for record in read_records(records_dir):
        key = (record["student"], record["assignment"], record["task"], record["criterion"])
        current = index.get(key)
        if current is None or record["batch"] > current["batch"]:
            index[key] = record
    return index
