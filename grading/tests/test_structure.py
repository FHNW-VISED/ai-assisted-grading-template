"""Structural-integrity checks for the grading scaffold.

These guard the wiring the grading agent depends on: config, the Excel template it
writes into, and the committed records. The agent's judgment is non-deterministic, so
it is not tested here; what *is* tested is that the scaffold stays internally
consistent so a grading run can even start.

Vault-content integrity (per-cell rubric notes, wikilinks) is checked separately in
test_vault.py. Everything here is driven by config.json, so it keeps passing after a
professor replaces the demo course with their own.
"""

from pathlib import Path

import openpyxl

from grading.config import load_config
from grading.excel import _columns
from grading.records import read_records, validate_record

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = load_config(REPO_ROOT / "config.json")


def test_config_hierarchy_is_well_formed():
    assert len(CONFIG.assignments) >= 1
    all_task_ids = [t.id for assignment in CONFIG.assignments for t in assignment.tasks]
    assert len(all_task_ids) == len(set(all_task_ids)), "task ids must be globally unique"
    valid_codes = {c.code for c in CONFIG.criteria}
    for assignment in CONFIG.assignments:
        assert assignment.tasks, f"{assignment.id} has no tasks"
        for task in assignment.tasks:
            assert task.criteria, f"{task.id} has no criteria"
            assert set(task.criteria) <= valid_codes


def test_per_assignment_templates_have_their_task_sheets():
    templates_dir = REPO_ROOT / CONFIG.paths["templates"]
    for assignment in CONFIG.assignments:
        template = templates_dir / f"{assignment.workbook}.xlsx"
        assert template.exists(), f"missing Assignment template: {template}"
        wb = openpyxl.load_workbook(template)
        for task in assignment.tasks:
            assert task.sheet in wb.sheetnames, f"{template.name} has no sheet '{task.sheet}'"


def test_per_assignment_templates_ship_with_blank_feedback():
    """Templates must not carry real grading feedback (student data). The Feedback column body
    stays blank; only the header and formulas remain."""
    templates_dir = REPO_ROOT / CONFIG.paths["templates"]
    for assignment in CONFIG.assignments:
        wb = openpyxl.load_workbook(templates_dir / f"{assignment.workbook}.xlsx")
        for task in assignment.tasks:
            ws = wb[task.sheet]
            _, feedback_col = _columns(ws)
            feedback = [ws[f"{feedback_col}{r}"].value for r in range(2, ws.max_row + 1)]
            assert all(v in (None, "") for v in feedback), (
                f"{assignment.workbook}/{task.sheet} has text in the Feedback column (student data risk)"
            )


def test_committed_records_are_valid():
    records = read_records(REPO_ROOT / CONFIG.paths["records"])
    if not records:
        return  # a fresh checkout may have no committed records yet
    valid_codes = {c.code for c in CONFIG.criteria}
    valid_tasks = {t.id for assignment in CONFIG.assignments for t in assignment.tasks}
    valid_assignments = {assignment.id for assignment in CONFIG.assignments}
    for rec in records:
        validate_record(rec, CONFIG.score_range)
        assert rec["criterion"] in valid_codes, f"record has unknown criterion: {rec}"
        assert rec["task"] in valid_tasks, f"record has unknown task: {rec}"
        assert rec["assignment"] in valid_assignments, f"record has unknown assignment: {rec}"


def test_playbook_and_skills_present():
    assert (REPO_ROOT / "PLAYBOOK.md").exists()
    for skill in ["setup-course", "grade", "report", "review-proposals", "discuss", "oral-questions"]:
        assert (REPO_ROOT / ".claude" / "skills" / skill / "SKILL.md").exists(), (
            f"missing skill: {skill}"
        )
