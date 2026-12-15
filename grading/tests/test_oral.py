import json

import pytest

from grading.oral import OralError, read_oral, write_oral


def suggestion(**overrides):
    base = {
        "student": "demo-a", "assignment": "lab1", "task": "cleaning",
        "main": "Why did you fill the gaps with the previous day's value?",
        "follow_ups": ["What changes if the gaps are a week long?"],
        "agent": "claude-code", "model": "claude-opus-5-5", "wiki_version": "abc123",
    }
    return {**base, **overrides}


def test_write_then_read_round_trips(tmp_path):
    path = write_oral(suggestion(), tmp_path)
    assert path == tmp_path / "demo-a" / "lab1" / "cleaning.json"
    assert read_oral(tmp_path) == [suggestion()]


def test_a_new_suggestion_replaces_the_old_one_for_the_same_task(tmp_path):
    write_oral(suggestion(main="first"), tmp_path)
    write_oral(suggestion(main="second"), tmp_path)
    assert [s["main"] for s in read_oral(tmp_path)] == ["second"]


def test_read_oral_on_a_missing_folder_is_empty(tmp_path):
    assert read_oral(tmp_path / "nothing-here") == []


@pytest.mark.parametrize("bad", [
    {"main": ""},
    {"follow_ups": []},
    {"follow_ups": ["one", "two", "three"]},
    {"follow_ups": ["ok", ""]},
    {"follow_ups": "not a list"},
])
def test_rejects_malformed_suggestions(tmp_path, bad):
    with pytest.raises(OralError):
        write_oral(suggestion(**bad), tmp_path)
