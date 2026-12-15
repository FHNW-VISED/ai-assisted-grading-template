"""latest_by_cell() helper + enumerate's already_graded/latest_score/latest_batch annotation."""
import json

from grading.records import latest_by_cell, write_record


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


def test_latest_by_cell_empty_dir(tmp_path):
    assert latest_by_cell(tmp_path / "nope") == {}


def test_latest_by_cell_single_record(tmp_path):
    rec = make_record()
    write_record(rec, tmp_path)
    index = latest_by_cell(tmp_path)
    assert index == {("demo-a", "lab1", "cleaning", "COR"): rec}


def test_latest_by_cell_picks_newest_batch(tmp_path):
    older = make_record(batch="2026-05-01T09-00-00", score=1)
    newer = make_record(batch="2026-06-01T09-00-00", score=3)
    write_record(older, tmp_path)
    write_record(newer, tmp_path)
    index = latest_by_cell(tmp_path)
    assert index[("demo-a", "lab1", "cleaning", "COR")] == newer


def test_latest_by_cell_keys_by_full_cell_tuple(tmp_path):
    write_record(make_record(criterion="COR"), tmp_path)
    write_record(make_record(criterion="CODE"), tmp_path)
    index = latest_by_cell(tmp_path)
    assert set(index.keys()) == {
        ("demo-a", "lab1", "cleaning", "COR"),
        ("demo-a", "lab1", "cleaning", "CODE"),
    }
