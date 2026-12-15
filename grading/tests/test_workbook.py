"""The starter workbook `make-workbooks` builds from config.json when a professor has none."""
import json

from grading.config import load_config
from grading.workbook import build_workbook

CONFIG = {
    "course": "DEMO",
    "scale": {"1": "Beginning", "2": "Developing", "3": "Proficient", "4": "Exemplary"},
    "criteria": [
        {"code": "COR", "name": "Correctness"},
        {"code": "CODE", "name": "Code Quality"},
    ],
    "assignments": [
        {
            "id": "lab1", "label": "One", "title": "Lab 1", "workbook": "demo_lab1",
            "tasks": [
                {"id": "t1", "name": "Task One", "sheet": "Task One", "criteria": ["COR", "CODE"]},
                {"id": "t2", "name": "Task Two", "sheet": "Task Two", "criteria": ["CODE"]},
            ],
        }
    ],
    "paths": {"submissions": "submissions/"},
}


def _config(tmp_path, **overrides):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({**CONFIG, **overrides}))
    return load_config(p)


def _headers(sheet):
    return [c.value for c in sheet[1] if c.value is not None]


def test_one_sheet_per_task_plus_summary_and_oral(tmp_path):
    config = _config(tmp_path)
    wb = build_workbook(config, config.assignments[0])
    assert wb.sheetnames == ["Summary", "Task One", "Task Two", "Oral exam"]


def test_task_sheet_has_one_row_per_criterion(tmp_path):
    config = _config(tmp_path)
    sheet = build_workbook(config, config.assignments[0])["Task One"]
    assert _headers(sheet) == ["Criterion", "Code", "Score", "Max", "Feedback"]
    assert [sheet[f"A{r}"].value for r in (2, 3, 4)] == ["Correctness", "Code Quality", "Total"]
    assert [sheet[f"B{r}"].value for r in (2, 3)] == ["COR", "CODE"]


def test_max_follows_the_top_of_the_scale_and_totals_are_formulas(tmp_path):
    config = _config(tmp_path, scale={"0": "None", "10": "Full marks"})
    sheet = build_workbook(config, config.assignments[0])["Task One"]
    assert sheet["D2"].value == 10 and sheet["D3"].value == 10
    assert sheet["C4"].value == "=SUM(C2:C3)"
    assert sheet["D4"].value == "=SUM(D2:D3)"


def test_summary_sums_the_tasks_and_computes_no_grade(tmp_path):
    config = _config(tmp_path)
    sheet = build_workbook(config, config.assignments[0])["Summary"]
    labels = [sheet[f"A{r}"].value for r in range(1, sheet.max_row + 1)]
    assert labels[:4] == ["Task", "Task One", "Task Two", "Total"]
    assert sheet["B2"].value == "='Task One'!C4"
    percent_row = labels.index("Percent") + 1
    assert sheet[f"B{percent_row}"].value == "=IF(C4=0,0,B4/C4)"
    assert not any(str(label).lower().startswith("grade") for label in labels if label)


def test_oral_sheet_has_a_main_and_follow_up_row_per_task(tmp_path):
    config = _config(tmp_path)
    sheet = build_workbook(config, config.assignments[0])["Oral exam"]
    assert _headers(sheet) == ["Task", "Kind", "Question", "Score", "Notes"]
    rows = [(sheet[f"A{r}"].value, sheet[f"B{r}"].value) for r in range(2, 6)]
    assert rows == [("t1", "Main"), ("t1", "Follow-up"), ("t2", "Main"), ("t2", "Follow-up")]
    assert sheet["A6"].value == "Total"
    assert sheet["D6"].value == "=SUM(D2:D5)"


def test_no_oral_sheet_when_the_assignment_has_no_oral_exam(tmp_path):
    data = json.loads(json.dumps(CONFIG))
    data["assignments"][0]["oral_exam"] = False
    config = _config(tmp_path, assignments=data["assignments"])
    assert build_workbook(config, config.assignments[0]).sheetnames == ["Summary", "Task One", "Task Two"]
