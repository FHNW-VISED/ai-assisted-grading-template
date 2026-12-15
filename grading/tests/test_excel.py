import json
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from grading.config import load_config
from grading.excel import ExcelExportError, export_student
from grading.workbook import build_workbook

NAMES = {
    "COR": "Correctness",
    "REA": "Reasoning",
    "CODE": "Code Quality",
    "PRES": "Presentation",
}
CODES = list(NAMES)

CONFIG = {
    "course": "DEMO",
    "scale": {"1": "Beginning", "4": "Exemplary"},
    "criteria": [{"code": c, "name": n} for c, n in NAMES.items()],
    "assignments": [
        {
            "id": "lab1", "label": "Lab 1", "title": "Lab 1 — Housing Data", "workbook": "demo_lab1",
            "tasks": [
                {"id": "cleaning", "name": "Data Cleaning", "sheet": "Cleaning", "criteria": CODES},
                {"id": "regression", "name": "Linear Regression", "sheet": "Regression", "criteria": CODES},
            ],
        },
        {
            "id": "lab2", "label": "Lab 2", "title": "Lab 2 — Models", "workbook": "demo_lab2",
            "tasks": [
                {"id": "classification", "name": "Classification", "sheet": "Cleaning", "criteria": CODES},
            ],
        },
    ],
    "paths": {"submissions": "submissions/", "templates": "templates/"},
}


def _build_template(path: Path, sheets):
    """Mimic a hand-made workbook: one row per criterion (rows 2-5), Score in C, Feedback in E,
    and a professor's formula in G that the export must leave alone."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet_name in sheets:
        ws = wb.create_sheet(sheet_name)
        ws["A1"], ws["C1"], ws["E1"] = "Criterion", "Score", "Feedback"
        for row, code in enumerate(CODES, start=2):
            ws[f"A{row}"] = NAMES[code]
        ws["G1"] = "=A2"  # sentinel formula that must stay intact
    wb.save(path)


def _setup(tmp_path):
    tdir = tmp_path / "templates"
    tdir.mkdir()
    _build_template(tdir / "demo_lab1.xlsx", ["Cleaning", "Regression"])
    _build_template(tdir / "demo_lab2.xlsx", ["Cleaning"])
    p = tmp_path / "config.json"
    p.write_text(json.dumps(CONFIG))
    return tdir, load_config(p)


def make_record(student, assignment, task, criterion, score, feedback, batch="2026-05-01T09-00-00"):
    return {
        "student": student, "assignment": assignment, "task": task, "criterion": criterion,
        "batch": batch, "score": score, "feedback": feedback,
        "agent": "claude-code", "model": "claude-opus-4-8", "wiki_version": "seed",
    }


def test_writes_one_workbook_per_assignment(tmp_path):
    tdir, config = _setup(tmp_path)
    records = [
        make_record("demo-a", "lab1", "cleaning", "CODE", 4, "Readable code."),
        make_record("demo-a", "lab2", "classification", "COR", 1, "Wrong labels."),
    ]
    out = export_student(records, config, tdir, tmp_path / "out")
    assert {p.name for p in out} == {"demo_lab1_demo-a.xlsx", "demo_lab2_demo-a.xlsx"}

    wb1 = load_workbook(next(p for p in out if "lab1" in p.name))
    sheet = wb1["Cleaning"]  # CODE is the third criterion: row 4
    assert sheet["C4"].value == 4
    assert sheet["E4"].value == "Readable code."
    wb2 = load_workbook(next(p for p in out if "lab2" in p.name))
    assert wb2["Cleaning"]["C2"].value == 1
    assert wb2["Cleaning"]["E2"].value == "Wrong labels."


def test_matches_criterion_by_name_across_sheets(tmp_path):
    tdir, config = _setup(tmp_path)
    records = [make_record("demo-a", "lab1", "regression", "PRES", 2, "ok")]
    out = export_student(records, config, tdir, tmp_path / "out")
    sheet = load_workbook(out[0])["Regression"]
    assert sheet["C5"].value == 2
    assert sheet["E5"].value == "ok"


def test_leaves_sentinel_formula_intact(tmp_path):
    tdir, config = _setup(tmp_path)
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 2, "ok")]
    out = export_student(records, config, tdir, tmp_path / "out")
    assert load_workbook(out[0])["Cleaning"]["G1"].value == "=A2"


def test_latest_batch_wins_per_cell(tmp_path):
    tdir, config = _setup(tmp_path)
    records = [
        make_record("demo-a", "lab1", "cleaning", "COR", 1, "older", batch="2026-05-01T09-00-00"),
        make_record("demo-a", "lab1", "cleaning", "COR", 3, "newer", batch="2026-05-02T09-00-00"),
    ]
    out = export_student(records, config, tdir, tmp_path / "out")
    sheet = load_workbook(out[0])["Cleaning"]
    assert sheet["C2"].value == 3 and sheet["E2"].value == "newer"


def test_feedback_cell_wraps_and_top_aligns(tmp_path):
    tdir, config = _setup(tmp_path)
    long_feedback = "Para one.\n\nPara two with detail.\n\nForward close."
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 2, long_feedback)]
    out = export_student(records, config, tdir, tmp_path / "out")
    cell = load_workbook(out[0])["Cleaning"]["E2"]
    assert cell.value == long_feedback
    assert cell.alignment.wrap_text is True and cell.alignment.vertical == "top"


def test_contested_ballot_is_visible_in_workbook_feedback(tmp_path):
    tdir, config = _setup(tmp_path)
    record = make_record("demo-a", "lab1", "cleaning", "COR", 3, "Solid checks.")
    record.update({"contested": True, "votes": [2, 3, 3]})

    out = export_student([record], config, tdir, tmp_path / "out")

    feedback = load_workbook(out[0])["Cleaning"]["E2"].value
    assert feedback.startswith("[CONTESTED — samples: 2, 3, 3. Check this cell.]")
    assert feedback.endswith("Solid checks.")


def test_rejects_records_for_multiple_students(tmp_path):
    tdir, config = _setup(tmp_path)
    records = [
        make_record("demo-a", "lab1", "cleaning", "COR", 2, "ok"),
        make_record("b-other", "lab1", "cleaning", "COR", 3, "ok"),
    ]
    with pytest.raises(ExcelExportError):
        export_student(records, config, tdir, tmp_path / "out")


def test_missing_template_raises_and_says_how_to_make_one(tmp_path):
    _, config = _setup(tmp_path)
    empty = tmp_path / "no-templates"
    empty.mkdir()
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 2, "ok")]
    with pytest.raises(ExcelExportError, match="make-workbooks"):
        export_student(records, config, empty, tmp_path / "out")


def test_columns_are_found_by_their_header_wherever_they_sit(tmp_path):
    tdir, config = _setup(tmp_path)
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet("Cleaning")
    ws["A1"], ws["J1"], ws["L1"] = "Criterion", "Score", "Feedback"
    ws["A2"] = "Correctness"
    wb.save(tdir / "demo_lab1.xlsx")
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 2, "moved")]
    sheet = load_workbook(export_student(records, config, tdir, tmp_path / "out")[0])["Cleaning"]
    assert (sheet["J2"].value, sheet["L2"].value) == (2, "moved")
    assert sheet["C2"].value is None


ORAL_CONFIG = {
    **CONFIG,
    "assignments": [
        {**CONFIG["assignments"][0], "tasks": [
            *CONFIG["assignments"][0]["tasks"],
            {"id": "clustering", "name": "Clustering", "sheet": "Clustering", "criteria": CODES},
        ]},
        CONFIG["assignments"][1],
    ],
}


def _generated(tmp_path):
    """Workbooks built by grading.workbook, as `make-workbooks` ships them; lab2's oral sheet removed."""
    p = tmp_path / "config.json"
    p.write_text(json.dumps(ORAL_CONFIG))
    config = load_config(p)
    tdir = tmp_path / "templates"
    tdir.mkdir(exist_ok=True)
    for assignment in config.assignments:
        wb = build_workbook(config, assignment)
        if assignment.id == "lab2":
            del wb["Oral exam"]
        wb.save(tdir / f"{assignment.workbook}.xlsx")
    return tdir, config


@pytest.mark.parametrize("assignment_id", ["lab1", "lab2"])
def test_exports_every_cell_into_a_generated_workbook(tmp_path, assignment_id):
    tdir, config = _generated(tmp_path)
    assignment = config.assignment(assignment_id)
    records = [
        make_record("demo-a", assignment.id, task.id, code, 2, f"{task.id}-{code}")
        for task in assignment.tasks for code in task.criteria
    ]
    wb = load_workbook(export_student(records, config, tdir, tmp_path / "out")[0])
    for task in assignment.tasks:
        sheet = wb[task.sheet]
        for code in task.criteria:
            row = next(r for r in range(2, sheet.max_row + 1)
                       if sheet[f"A{r}"].value == config.criterion(code).name)
            assert sheet[f"C{row}"].value == 2
            assert sheet[f"E{row}"].value == f"{task.id}-{code}"


def test_generated_task_sheet_keeps_its_total_formula(tmp_path):
    tdir, config = _generated(tmp_path)
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 3, "ok")]
    sheet = load_workbook(export_student(records, config, tdir, tmp_path / "out")[0])["Cleaning"]
    assert sheet["A6"].value == "Total"
    assert sheet["C6"].value == "=SUM(C2:C5)"


def test_generated_oral_sheet_keeps_its_total_formula(tmp_path):
    tdir, config = _generated(tmp_path)
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 3, "ok")]
    oral = load_workbook(export_student(records, config, tdir, tmp_path / "out")[0])["Oral exam"]
    assert oral["A8"].value == "Total"
    assert oral["D8"].value == "=SUM(D2:D7)"


def _oral_rows(sheet):
    return {(sheet[f"A{r}"].value, sheet[f"B{r}"].value): r for r in range(2, 8)}


def _oral(task, main, follow_ups):
    return {"student": "demo-a", "assignment": "lab1", "task": task, "main": main,
            "follow_ups": follow_ups, "agent": "claude-code", "model": "m", "wiki_version": "v"}


def test_oral_suggestions_land_in_the_question_column(tmp_path):
    tdir, config = _generated(tmp_path)
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 3, "ok")]
    oral = [_oral("cleaning", "Why drop those rows?", ["What if you imputed?", "How many were lost?"])]
    out = export_student(records, config, tdir, tmp_path / "out", oral)
    sheet = load_workbook(out[0])["Oral exam"]
    rows = _oral_rows(sheet)
    assert sheet[f"C{rows[('cleaning', 'Main')]}"].value == "Why drop those rows?"
    assert sheet[f"C{rows[('cleaning', 'Follow-up')]}"].value == "What if you imputed?\nHow many were lost?"
    assert sheet[f"C{rows[('regression', 'Main')]}"].value is None


def test_re_export_keeps_the_professors_oral_scores_and_notes(tmp_path):
    tdir, config = _generated(tmp_path)
    out_dir = tmp_path / "out"
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 3, "ok")]
    first = export_student(records, config, tdir, out_dir)[0]

    wb = load_workbook(first)
    sheet = wb["Oral exam"]
    rows = _oral_rows(sheet)
    sheet[f"D{rows[('regression', 'Main')]}"] = 2
    sheet[f"E{rows[('regression', 'Main')]}"] = "Explained the slope clearly."
    sheet[f"C{rows[('clustering', 'Main')]}"] = "The professor's own question"
    wb.save(first)

    records.append(make_record("demo-a", "lab1", "regression", "PRES", 2, "later",
                               batch="2026-06-01T09-00-00"))
    again = export_student(records, config, tdir, out_dir)[0]
    sheet = load_workbook(again)["Oral exam"]
    assert sheet[f"D{rows[('regression', 'Main')]}"].value == 2
    assert sheet[f"E{rows[('regression', 'Main')]}"].value == "Explained the slope clearly."
    assert sheet[f"C{rows[('clustering', 'Main')]}"].value == "The professor's own question"
    assert load_workbook(again)["Regression"]["C5"].value == 2


def test_re_export_keeps_oral_entries_with_their_question_when_rows_were_reordered(tmp_path):
    tdir, config = _generated(tmp_path)
    out_dir = tmp_path / "out"
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 3, "ok")]
    first = export_student(records, config, tdir, out_dir)[0]

    wb = load_workbook(first)
    sheet = wb["Oral exam"]
    rows = _oral_rows(sheet)
    a, b = rows[("cleaning", "Main")], rows[("regression", "Main")]
    sheet[f"D{a}"] = 1
    sheet[f"E{a}"] = "Unsure about dropped rows."
    sheet[f"D{b}"] = 3
    sheet[f"E{b}"] = "Explained the slope clearly."
    for col in "ABCDE":  # the professor sorts the sheet: the two rows swap places
        sheet[f"{col}{a}"].value, sheet[f"{col}{b}"].value = sheet[f"{col}{b}"].value, sheet[f"{col}{a}"].value
    wb.save(first)

    again = export_student(records, config, tdir, out_dir)[0]
    sheet = load_workbook(again)["Oral exam"]
    rows = _oral_rows(sheet)
    assert sheet[f"D{rows[('cleaning', 'Main')]}"].value == 1
    assert sheet[f"E{rows[('cleaning', 'Main')]}"].value == "Unsure about dropped rows."
    assert sheet[f"D{rows[('regression', 'Main')]}"].value == 3
    assert sheet[f"E{rows[('regression', 'Main')]}"].value == "Explained the slope clearly."


def test_oral_suggestions_for_an_assignment_without_an_oral_sheet_are_ignored(tmp_path):
    tdir, config = _generated(tmp_path)
    records = [make_record("demo-a", "lab2", "classification", "COR", 2, "ok")]
    oral = [{**_oral("classification", "q", ["f"]), "assignment": "lab2"}]
    out = export_student(records, config, tdir, tmp_path / "out", oral)
    assert "Oral exam" not in load_workbook(out[0]).sheetnames


def test_a_question_already_in_the_workbook_is_not_overwritten_by_a_new_suggestion(tmp_path):
    tdir, config = _generated(tmp_path)
    out_dir = tmp_path / "out"
    records = [make_record("demo-a", "lab1", "cleaning", "COR", 3, "ok")]
    export_student(records, config, tdir, out_dir, [_oral("cleaning", "Asked in the exam", ["f"])])
    again = export_student(records, config, tdir, out_dir,
                           [_oral("cleaning", "Newer suggestion", ["f2"])])[0]
    sheet = load_workbook(again)["Oral exam"]
    assert sheet[f"C{_oral_rows(sheet)[('cleaning', 'Main')]}"].value == "Asked in the exam"
