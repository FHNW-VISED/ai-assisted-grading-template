"""Derived Excel export: one filled workbook per (student, Assignment).

Copies that Assignment's template and writes the score and feedback of each cell. Criterion rows
are matched by the criterion NAME in column A. The score and feedback columns are found by their
row-1 header ("Score", "Feedback"), falling back to C and E when a header is absent. Every other
cell is left alone, so the professor's own formulas and columns survive. On the "Oral exam" sheet
only the Question column is filled (with suggestions), and the professor's entries survive a
re-export. The workbook computes the final grade; the grader never does.
"""
import shutil
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment

SCORE_COL = "C"
FEEDBACK_COL = "E"
NAME_COL = "A"
SCORE_HEADER = "Score"
FEEDBACK_HEADER = "Feedback"

ORAL_SHEET = "Oral exam"
ORAL_TASK_COL = "A"
ORAL_KIND_COL = "B"
ORAL_QUESTION_COL = "C"
ORAL_SCORE_COL = "D"
ORAL_NOTES_COL = "E"
# The professor's own entries on the oral sheet; carried over when a workbook is re-exported.
ORAL_KEPT_COLS = (ORAL_QUESTION_COL, ORAL_SCORE_COL, ORAL_NOTES_COL)

FEEDBACK_COL_WIDTH = 80
GRADED_ROW_HEIGHT = 160


class ExcelExportError(ValueError):
    """Raised when a record's workbook, task sheet, or criterion row is missing."""


def _feedback(record: dict) -> str:
    """The Feedback cell. A contested cell is marked so it is visible at a glance in the workbook.

    The record keeps clean feedback; the marker is presentation, added only on export.
    """
    if not record.get("contested"):
        return record["feedback"]
    votes = ", ".join(str(v) for v in record.get("votes", []))
    return f"[CONTESTED — samples: {votes}. Check this cell.]\n\n{record['feedback']}"


def _columns(sheet) -> tuple[str, str]:
    """(score, feedback) column letters, located by their header in row 1."""
    headers = {str(c.value).strip(): c.column_letter for c in sheet[1] if c.value is not None}
    return headers.get(SCORE_HEADER, SCORE_COL), headers.get(FEEDBACK_HEADER, FEEDBACK_COL)


def _row_for_name(sheet, name: str) -> int:
    for row in range(2, sheet.max_row + 1):
        if sheet[f"{NAME_COL}{row}"].value == name:
            return row
    raise ExcelExportError(f"criterion {name!r} not found in sheet {sheet.title!r}")


def _latest_per_cell(records) -> dict[tuple, dict]:
    latest: dict[tuple, dict] = {}
    for r in records:
        key = (r["task"], r["criterion"])
        if key not in latest or r["batch"] > latest[key]["batch"]:
            latest[key] = r
    return latest


def _oral_rows(sheet) -> dict[tuple, int]:
    """Row of each (task id, kind) pair on the oral sheet; kind is "Main" or "Follow-up"."""
    rows = {}
    for row in range(2, sheet.max_row + 1):
        task, kind = sheet[f"{ORAL_TASK_COL}{row}"].value, sheet[f"{ORAL_KIND_COL}{row}"].value
        if task and kind:
            rows[(task, kind)] = row
    return rows


def _previous_oral_entries(out_path: Path) -> dict[tuple, dict[str, object]]:
    """The professor's entries on the last export, keyed by (task id, kind) and not by row, so they
    stay with their question even when the professor sorted or reordered the sheet."""
    if not out_path.exists():
        return {}
    wb = load_workbook(out_path)
    if ORAL_SHEET not in wb.sheetnames:
        return {}
    sheet = wb[ORAL_SHEET]
    return {
        key: {col: sheet[f"{col}{row}"].value for col in ORAL_KEPT_COLS}
        for key, row in _oral_rows(sheet).items()
    }


def _write_oral(sheet, previous: dict, suggestions) -> None:
    rows = _oral_rows(sheet)
    for key, entries in previous.items():
        row = rows.get(key)
        if row is None:  # the task left the course since the last export
            continue
        for col, value in entries.items():
            sheet[f"{col}{row}"] = value
    for s in suggestions:
        for kind, text in (("Main", s["main"]), ("Follow-up", "\n".join(s["follow_ups"]))):
            row = rows.get((s["task"], kind))
            # A question the professor already typed in wins over a fresh suggestion.
            if row is None or previous.get((s["task"], kind), {}).get(ORAL_QUESTION_COL) not in (None, ""):
                continue
            cell = sheet[f"{ORAL_QUESTION_COL}{row}"]
            cell.value = text
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def export_student(records_for_student, config, templates_dir, out_dir, oral=()) -> list[Path]:
    students = {r["student"] for r in records_for_student}
    if len(students) > 1:
        raise ExcelExportError(f"records span multiple students: {students}")
    student = next(iter(students))

    templates_dir = Path(templates_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    by_assignment: dict[str, list] = {}
    for r in records_for_student:
        by_assignment.setdefault(r["assignment"], []).append(r)

    written: list[Path] = []
    for assignment_id, records in by_assignment.items():
        assignment = config.assignment(assignment_id)
        template = templates_dir / f"{assignment.workbook}.xlsx"
        if not template.exists():
            raise ExcelExportError(
                f"workbook not found: {template} — create a starter one with "
                "`uv run python -m grading.cli make-workbooks`"
            )
        out_path = out_dir / f"{assignment.workbook}_{student}.xlsx"
        previous_oral = _previous_oral_entries(out_path)
        shutil.copyfile(template, out_path)

        wb = load_workbook(out_path)
        for record in _latest_per_cell(records).values():
            _, task = config.locate_task(record["task"], assignment_id)
            if task.sheet not in wb.sheetnames:
                raise ExcelExportError(f"sheet {task.sheet!r} missing from {template.name}")
            sheet = wb[task.sheet]
            row = _row_for_name(sheet, config.criterion(record["criterion"]).name)
            score_col, feedback_col = _columns(sheet)
            sheet[f"{score_col}{row}"] = record["score"]
            feedback_cell = sheet[f"{feedback_col}{row}"]
            feedback_cell.value = _feedback(record)
            feedback_cell.alignment = Alignment(wrap_text=True, vertical="top")
            sheet.column_dimensions[feedback_col].width = FEEDBACK_COL_WIDTH
            sheet.row_dimensions[row].height = GRADED_ROW_HEIGHT
        if ORAL_SHEET in wb.sheetnames:
            mine = [s for s in oral if s["student"] == student and s["assignment"] == assignment_id]
            _write_oral(wb[ORAL_SHEET], previous_oral, mine)
        wb.save(out_path)
        written.append(out_path)
    return written
