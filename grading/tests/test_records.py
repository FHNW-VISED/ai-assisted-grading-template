import json

import pytest

from grading.records import (
    RecordError,
    read_records,
    validate_record,
    write_record,
)


def make_record(**overrides):
    record = {
        "student": "demo-a",
        "assignment": "lab1",
        "task": "cleaning",
        "criterion": "COR",
        "batch": "2026-05-01T09-00-00",
        "score": 2,
        "feedback": "Solid framing.",
        "agent": "claude-code",
        "model": "claude-opus-4-8",
        "wiki_version": "seed",
    }
    record.update(overrides)
    return record


def test_write_read_round_trip(tmp_path):
    rec = make_record()
    path = write_record(rec, tmp_path)
    assert path.name == "demo-a__lab1__cleaning__COR__2026-05-01T09-00-00.json"
    assert json.loads(path.read_text()) == rec
    assert read_records(tmp_path) == [rec]


def test_write_record_nests_by_student_assignment_task_criterion(tmp_path):
    """Records nest under <student>/<assignment>/<task>/<criterion>/ so a cell's re-grades sit together."""
    path = write_record(make_record(), tmp_path)
    assert path.parent == tmp_path / "demo-a" / "lab1" / "cleaning" / "COR"


def test_read_records_finds_nested(tmp_path):
    write_record(make_record(), tmp_path)
    write_record(make_record(student="demo-b", criterion="CODE"), tmp_path)
    got = read_records(tmp_path)
    assert len(got) == 2
    assert make_record() in got


def test_read_empty_dir_returns_empty(tmp_path):
    assert read_records(tmp_path / "nope") == []


def test_validate_requires_assignment():
    bad = make_record()
    del bad["assignment"]
    with pytest.raises(RecordError, match="assignment"):
        validate_record(bad)


def test_validate_rejects_out_of_range_score():
    with pytest.raises(RecordError, match="score"):
        validate_record(make_record(score=4))


def test_validate_rejects_non_int_score():
    with pytest.raises(RecordError, match="score"):
        validate_record(make_record(score=2.5))


def test_validate_rejects_bool_score():
    with pytest.raises(RecordError, match="score"):
        validate_record(make_record(score=True))


def test_validate_rejects_missing_field():
    bad = make_record()
    del bad["wiki_version"]
    with pytest.raises(RecordError, match="wiki_version"):
        validate_record(bad)


def test_write_rejects_invalid(tmp_path):
    with pytest.raises(RecordError):
        write_record(make_record(score=9), tmp_path)


def test_score_range_is_configurable():
    validate_record(make_record(score=6), score_range=(1, 6))
    with pytest.raises(RecordError, match="1-6"):
        validate_record(make_record(score=0), score_range=(1, 6))
