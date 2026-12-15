"""Build a starter grading workbook for one Assignment from config.json.

For a professor who has no workbook of their own yet. It has the shape the export writes into:

- `Summary`: the score and maximum per task, their totals, and the percentage. It computes no grade:
  the professor adds their own grading rule.
- one sheet per task (named by `tasks[].sheet`). Row 1: Criterion, Code, Score, Max, Feedback. One
  row per criterion, then a Total row.
- `Oral exam`: a Main and a Follow-up row per task; the export fills the Question column.
"""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from grading.config import Assignment, Config
from grading.excel import (
    FEEDBACK_COL,
    FEEDBACK_HEADER,
    ORAL_KIND_COL,
    ORAL_NOTES_COL,
    ORAL_QUESTION_COL,
    ORAL_SCORE_COL,
    ORAL_SHEET,
    ORAL_TASK_COL,
    SCORE_COL,
    SCORE_HEADER,
)

SUMMARY_SHEET = "Summary"
CODE_COL = "B"
MAX_COL = "D"
BOLD = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")


def build_workbook(config: Config, assignment: Assignment) -> Workbook:
    wb = Workbook()
    summary = wb.active
    summary.title = SUMMARY_SHEET
    totals = [(task, _task_sheet(wb, config, task)) for task in assignment.tasks]
    _summary(summary, totals)
    if assignment.oral_exam:
        _oral_sheet(wb, assignment)
    return wb


def _bold_headers(ws, titles: dict[str, str]) -> None:
    for col, title in titles.items():
        ws[f"{col}1"] = title
        ws[f"{col}1"].font = BOLD


def _task_sheet(wb: Workbook, config: Config, task) -> dict:
    """Write one task sheet; return the cell addresses of its totals for the summary."""
    ws = wb.create_sheet(task.sheet)
    _bold_headers(ws, {"A": "Criterion", CODE_COL: "Code", SCORE_COL: SCORE_HEADER,
                       MAX_COL: "Max", FEEDBACK_COL: FEEDBACK_HEADER})
    _, high = config.score_range
    row = 2
    for code in task.criteria:
        ws[f"A{row}"] = config.criterion(code).name
        ws[f"{CODE_COL}{row}"] = code
        ws[f"{MAX_COL}{row}"] = high
        row += 1
    last = row - 1
    ws[f"A{row}"] = "Total"
    ws[f"A{row}"].font = BOLD
    for col in (SCORE_COL, MAX_COL):
        ws[f"{col}{row}"] = f"=SUM({col}2:{col}{last})"
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions[FEEDBACK_COL].width = 80
    sheet = f"'{task.sheet}'"
    return {"score": f"{sheet}!{SCORE_COL}{row}", "max": f"{sheet}!{MAX_COL}{row}"}


def _summary(ws, totals) -> None:
    _bold_headers(ws, {"A": "Task", "B": "Score", "C": "Max"})
    row = 2
    for task, refs in totals:
        ws[f"A{row}"] = task.name
        ws[f"B{row}"] = f"={refs['score']}"
        ws[f"C{row}"] = f"={refs['max']}"
        row += 1
    total = row
    ws[f"A{total}"] = "Total"
    ws[f"A{total}"].font = BOLD
    for col in "BC":
        ws[f"{col}{total}"] = f"=SUM({col}2:{col}{total - 1})"
    percent = total + 1
    ws[f"A{percent}"] = "Percent"
    ws[f"B{percent}"] = f"=IF(C{total}=0,0,B{total}/C{total})"
    ws[f"B{percent}"].number_format = "0%"
    note = percent + 2
    ws[f"A{note}"] = (
        "The grading tool never computes a grade. Add your own grading rule here, for example a "
        "formula on the percentage above, weights per task, or the oral exam."
    )
    ws[f"A{note}"].alignment = WRAP
    ws.column_dimensions["A"].width = 48


def _oral_sheet(wb: Workbook, assignment: Assignment) -> None:
    ws = wb.create_sheet(ORAL_SHEET)
    _bold_headers(ws, {ORAL_TASK_COL: "Task", ORAL_KIND_COL: "Kind", ORAL_QUESTION_COL: "Question",
                       ORAL_SCORE_COL: "Score", ORAL_NOTES_COL: "Notes"})
    row = 2
    for task in assignment.tasks:
        for kind in ("Main", "Follow-up"):
            ws[f"{ORAL_TASK_COL}{row}"] = task.id
            ws[f"{ORAL_KIND_COL}{row}"] = kind
            row += 1
    ws[f"A{row}"] = "Total"
    ws[f"A{row}"].font = BOLD
    ws[f"{ORAL_SCORE_COL}{row}"] = f"=SUM({ORAL_SCORE_COL}2:{ORAL_SCORE_COL}{row - 1})"
    ws.column_dimensions[ORAL_QUESTION_COL].width = 60
    ws.column_dimensions[ORAL_NOTES_COL].width = 40
