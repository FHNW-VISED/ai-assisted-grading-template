"""Tests for the generated student coverage notes (wiki/students/), issue #93."""
import json

from grading.config import load_config
from grading.coverage import build_coverage, submitted_pairs

CONFIG = {
    "course": "DEMO",
    "scale": {"0": "Fail", "3": "Excellent"},
    "criteria": [
        {"code": "COR", "name": "Correctness"},
        {"code": "REA", "name": "Reasoning"},
        {"code": "CODE", "name": "Code Quality"},
        {"code": "CHK", "name": "Checks"},
        {"code": "PRES", "name": "Presentation"},
    ],
    "assignments": [
        {
            "id": "lab1", "label": "Data", "title": "Lab 1 — Data", "workbook": "demo_lab1",
            "tasks": [
                {"id": "cleaning", "name": "Data Cleaning", "sheet": "task1", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
                {"id": "regression", "name": "Linear Regression", "sheet": "task2", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
            ],
        },
    ],
    "paths": {"submissions": "submissions/", "wiki": "wiki/"},
}


def _config(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps(CONFIG))
    return load_config(p)


def _seed_submission(tmp_path, student, assignment, task):
    d = tmp_path / "submissions" / student / assignment / task
    d.mkdir(parents=True)
    (d / "notebook.html").write_text("<html>x</html>")


def test_submitted_pairs_only_counts_nonempty(tmp_path):
    config = _config(tmp_path)
    _seed_submission(tmp_path, "demo-a", "lab1", "cleaning")
    (tmp_path / "submissions" / "demo-a" / "lab1" / "regression").mkdir()  # empty -> ignored
    pairs = submitted_pairs(tmp_path / "submissions", config)
    assert [t.id for (_, t) in pairs["demo-a"]] == ["cleaning"]


def test_student_note_links_only_submitted_cells(tmp_path):
    config = _config(tmp_path)
    _seed_submission(tmp_path, "demo-a", "lab1", "cleaning")
    written = build_coverage(tmp_path / "submissions", config, tmp_path / "wiki" / "students")
    note = (tmp_path / "wiki" / "students" / "demo-a.md").read_text()
    assert "tags: [student]" in note
    assert "[[Lab 1 — Data]]" in note
    assert "[[Data Cleaning · COR]]" in note
    assert "[[Data Cleaning · PRES]]" in note
    # a task with no submission is not linked
    assert "Linear Regression" not in note
    assert len(written) == 1


def test_rebuild_is_idempotent(tmp_path):
    config = _config(tmp_path)
    _seed_submission(tmp_path, "demo-a", "lab1", "cleaning")
    students_dir = tmp_path / "wiki" / "students"
    build_coverage(tmp_path / "submissions", config, students_dir)
    first = (students_dir / "demo-a.md").read_text()
    build_coverage(tmp_path / "submissions", config, students_dir)
    assert (students_dir / "demo-a.md").read_text() == first
