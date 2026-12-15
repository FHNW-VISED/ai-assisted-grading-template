import json
from pathlib import Path

import pytest

from grading.config import ConfigError, enumerate_cells, load_config

VALID = {
    "course": "DEMO",
    "scale": {"0": "Fail", "1": "Pass", "2": "Good", "3": "Excellent"},
    "criteria": [
        {"code": "COR", "name": "Correctness"},
        {"code": "REA", "name": "Reasoning"},
        {"code": "CODE", "name": "Code Quality"},
        {"code": "CHK", "name": "Checks"},
        {"code": "PRES", "name": "Presentation"},
    ],
    "assignments": [
        {
            "id": "lab1",
            "label": "Data",
            "title": "Lab 1 — Data",
            "workbook": "demo_lab1",
            "tasks": [
                {"id": "cleaning", "name": "Data Cleaning", "sheet": "task1", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
                {"id": "regression", "name": "Linear Regression", "sheet": "task2", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
                {"id": "clustering", "name": "Clustering", "sheet": "task3", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
            ],
        },
        {
            "id": "lab2",
            "label": "Models",
            "title": "Lab 2 — Models",
            "workbook": "demo_lab2",
            "tasks": [
                {"id": "classification", "name": "Classification", "sheet": "task1", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
                {"id": "forecasting", "name": "Forecasting", "sheet": "task2", "criteria": ["CODE", "COR", "REA", "CHK", "PRES"]},
                {"id": "anomaly-detection", "name": "Anomaly Detection", "sheet": "task3", "criteria": ["COR", "REA", "CODE", "CHK", "PRES"]},
            ],
        },
    ],
    "paths": {
        "submissions": "submissions/",
        "records": "records/",
        "out": "out/",
        "proposals": "proposals/",
        "reports": "reports/",
        "rubric_template": "templates/rubric-template.xlsx",
        "wiki": "wiki/",
    },
}


def write(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "config.json"
    p.write_text(json.dumps(data))
    return p


def test_repo_config_loads():
    config = load_config(Path(__file__).resolve().parents[2] / "config.json")
    assert config.criteria and config.assignments
    low, high = config.score_range
    assert low < high


def test_valid_config_loads(tmp_path):
    config = load_config(write(tmp_path, VALID))
    assert config.course == "DEMO"
    assert config.criterion("CODE").name == "Code Quality"
    assert config.assignment("lab2").label == "Models"
    # forecasting keeps its reordered criterion list (CODE before COR)
    assert config.task("forecasting").criteria == ("CODE", "COR", "REA", "CHK", "PRES")
    assignment, task = config.locate_task("cleaning")
    assert assignment.id == "lab1" and task.name == "Data Cleaning"


def test_missing_file_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.json")


def test_invalid_json_rejected(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{ not json")
    with pytest.raises(ConfigError):
        load_config(p)


def test_missing_required_field_rejected(tmp_path):
    bad = {k: v for k, v in VALID.items() if k != "assignments"}
    with pytest.raises(ConfigError, match="assignments"):
        load_config(write(tmp_path, bad))


def test_task_referencing_unknown_criterion_rejected(tmp_path):
    bad = json.loads(json.dumps(VALID))
    bad["assignments"][0]["tasks"][0]["criteria"] = ["COR", "XX"]
    with pytest.raises(ConfigError, match="unknown criterion"):
        load_config(write(tmp_path, bad))


def test_duplicate_criterion_rejected(tmp_path):
    bad = json.loads(json.dumps(VALID))
    bad["criteria"].append(bad["criteria"][0])
    with pytest.raises(ConfigError, match="duplicate criterion"):
        load_config(write(tmp_path, bad))


def test_duplicate_task_id_rejected(tmp_path):
    bad = json.loads(json.dumps(VALID))
    bad["assignments"][1]["tasks"][0]["id"] = "cleaning"  # collides with lab1's task
    with pytest.raises(ConfigError, match="globally unique"):
        load_config(write(tmp_path, bad))


def test_enumerate_all(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice", "bob"])
    assert len(cells) == 2 * 2 * 3 * 5
    assert {c.student for c in cells} == {"alice", "bob"}
    assert {c.assignment for c in cells} == {"lab1", "lab2"}


def test_enumerate_single_assignment(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice"], assignment="lab2")
    assert len(cells) == 3 * 5
    assert {c.assignment for c in cells} == {"lab2"}


def test_enumerate_single_task_preserves_reordered_criteria(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice"], assignment="lab2", task="forecasting")
    assert len(cells) == 5
    assert [c.criterion for c in cells] == ["CODE", "COR", "REA", "CHK", "PRES"]
    assert all(c.sheet == "task2" for c in cells)


def test_enumerate_single_criterion(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice", "bob"], criterion=["COR"])
    assert len(cells) == 2 * 2 * 3  # 2 students x 2 Assignments x 3 tasks
    assert {c.criterion for c in cells} == {"COR"}


def test_enumerate_multiple_criteria(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice"], criterion=["COR", "REA"])
    assert {c.criterion for c in cells} == {"COR", "REA"}
    assert "CODE" not in {c.criterion for c in cells}
    assert "CHK" not in {c.criterion for c in cells}
    assert "PRES" not in {c.criterion for c in cells}


def test_enumerate_no_criterion_filter_returns_all(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells_no_filter = enumerate_cells(config, ["alice"])
    cells_none = enumerate_cells(config, ["alice"], criterion=None)
    assert len(cells_no_filter) == len(cells_none)
    assert {c.criterion for c in cells_no_filter} == {"COR", "REA", "CODE", "CHK", "PRES"}


def test_enumerate_empty_criterion_list_returns_no_cells(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice"], criterion=[])
    assert cells == []


def test_enumerate_unknown_criterion_in_list_rejected(tmp_path):
    config = load_config(write(tmp_path, VALID))
    with pytest.raises(ConfigError, match="Unknown criterion codes"):
        enumerate_cells(config, ["alice"], criterion=["ZZ"])


def test_enumerate_cell_carries_note_paths(tmp_path):
    config = load_config(write(tmp_path, VALID))
    cells = enumerate_cells(config, ["alice"], assignment="lab1", task="cleaning", criterion=["CHK"])
    assert len(cells) == 1
    cell = cells[0]
    assert cell.assignment == "lab1"
    assert cell.task == "cleaning"
    assert cell.criterion == "CHK"
    assert cell.criterion_page == "wiki/criteria/Checks.md"
    assert cell.calibration_page == "wiki/lab1/cells/task 1 - Data Cleaning/Data Cleaning · CHK.md"
    assert cell.task_page == "wiki/lab1/tasks/Data Cleaning.md"
    assert cell.assignment_page == "wiki/lab1/Lab 1 — Data.md"
    assert cell.submission_dir == Path("submissions/alice/lab1/cleaning")


def test_criterion_page_shared_by_default_and_assignment_override(tmp_path):
    config = load_config(write(tmp_path, VALID))
    kw = dict(assignment="lab1", task="cleaning", criterion=["CHK"], repo_root=tmp_path)
    # No per-Assignment override present -> the shared criterion page is used.
    cell = enumerate_cells(config, ["alice"], **kw)[0]
    assert cell.criterion_page == "wiki/criteria/Checks.md"
    # Adding a per-Assignment override file makes the resolver prefer it.
    override = tmp_path / "wiki" / "lab1" / "criteria" / "Checks.md"
    override.parent.mkdir(parents=True, exist_ok=True)
    override.write_text("# Lab-1-specific Correctness levels")
    cell = enumerate_cells(config, ["alice"], **kw)[0]
    assert cell.criterion_page == "wiki/lab1/criteria/Checks.md"


def test_enumerate_unknown_assignment_rejected(tmp_path):
    config = load_config(write(tmp_path, VALID))
    with pytest.raises(ConfigError, match="unknown assignment"):
        enumerate_cells(config, ["alice"], assignment="mc9")


def test_enumerate_unknown_task_rejected(tmp_path):
    config = load_config(write(tmp_path, VALID))
    with pytest.raises(ConfigError, match="unknown task"):
        enumerate_cells(config, ["alice"], task="task9")


def test_enumerate_unknown_criterion_rejected(tmp_path):
    config = load_config(write(tmp_path, VALID))
    with pytest.raises(ConfigError, match="Unknown criterion codes"):
        enumerate_cells(config, ["alice"], criterion=["ZZ", "UNKNOWN"])


def test_feedback_language_defaults_to_en_when_absent(tmp_path):
    config = load_config(write(tmp_path, VALID))
    assert config.feedback_language == "en"


def test_feedback_language_read_from_config(tmp_path):
    data = json.loads(json.dumps(VALID))
    data["feedback_language"] = "de"
    config = load_config(write(tmp_path, data))
    assert config.feedback_language == "de"


def test_heading_aliases_reach_every_enumerated_cell(tmp_path):
    raw = json.loads(json.dumps(VALID))
    raw["criteria"][4]["heading_aliases"] = ["Write-up"]
    config = load_config(write(tmp_path, raw))
    assert config.criterion("PRES").heading_aliases == ("Write-up",)
    assert config.criterion("COR").heading_aliases == ()
    cells = enumerate_cells(config, ["alice"], assignment="lab1")
    assert {c.criterion_aliases for c in cells if c.criterion == "PRES"} == {("Write-up",)}


def test_heading_aliases_must_be_a_list_of_strings(tmp_path):
    raw = json.loads(json.dumps(VALID))
    raw["criteria"][4]["heading_aliases"] = "Write-up"
    with pytest.raises(ConfigError, match="heading_aliases"):
        load_config(write(tmp_path, raw))


def test_score_range_comes_from_the_scale(tmp_path):
    data = {**VALID, "scale": {"1": "Insufficient", "6": "Excellent"}}
    assert load_config(write(tmp_path, data)).score_range == (1, 6)


def test_scale_levels_must_be_whole_numbers(tmp_path):
    data = {**VALID, "scale": {"A": "Excellent"}}
    with pytest.raises(ConfigError, match="scale"):
        load_config(write(tmp_path, data))


def test_duplicate_task_name_rejected_with_a_reason(tmp_path):
    data = json.loads(json.dumps(VALID))
    data["assignments"][1]["tasks"][0]["name"] = data["assignments"][0]["tasks"][0]["name"]
    with pytest.raises(ConfigError, match="task names must differ across the whole course"):
        load_config(write(tmp_path, data))


def test_duplicate_criterion_name_rejected(tmp_path):
    data = json.loads(json.dumps(VALID))
    data["criteria"][1]["name"] = data["criteria"][0]["name"]
    with pytest.raises(ConfigError, match="duplicate criterion name"):
        load_config(write(tmp_path, data))


def test_oral_exam_defaults_on_and_can_be_switched_off(tmp_path):
    data = json.loads(json.dumps(VALID))
    data["assignments"][1]["oral_exam"] = False
    config = load_config(write(tmp_path, data))
    assert config.assignments[0].oral_exam is True
    assert config.assignments[1].oral_exam is False


def test_oral_exam_must_be_true_or_false(tmp_path):
    data = json.loads(json.dumps(VALID))
    data["assignments"][0]["oral_exam"] = "no"
    with pytest.raises(ConfigError, match="oral_exam"):
        load_config(write(tmp_path, data))


def test_cli_reports_a_config_error_without_a_traceback(tmp_path, capsys):
    from grading.cli import main

    data = json.loads(json.dumps(VALID))
    data["assignments"][1]["tasks"][0]["name"] = data["assignments"][0]["tasks"][0]["name"]
    with pytest.raises(SystemExit) as exc:
        main(["--config", str(write(tmp_path, data)), "show-course"])
    assert exc.value.code == 1
    assert "error: " in capsys.readouterr().err
