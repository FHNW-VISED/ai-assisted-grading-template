"""Helpers behind the `setup-course` skill: read a professor's documents, picture the course, drop the demo."""
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from grading.cli import main
from grading.config import load_config
from grading.setup import SetupError, course_tree, read_document, remove_demo


# ── read_document ──────────────────────────────────────────────────────────────

def test_reads_every_sheet_of_a_spreadsheet_with_its_formulas(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Rubric"
    ws.append(["Criterion", "Weight", "Max"])
    ws.append(["Argument", 2, 6])
    ws["D2"] = "=B2*C2"
    wb.create_sheet("Notes")["A1"] = "Oral exam counts 30 %"
    path = tmp_path / "old_grades.xlsx"
    wb.save(path)

    text = read_document(path)
    assert "## Sheet: Rubric" in text and "## Sheet: Notes" in text
    assert "Argument\t2\t6\t=B2*C2" in text
    assert "Oral exam counts 30 %" in text


def _docx(path: Path, body_xml: str) -> None:
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", doc)


def test_reads_paragraphs_and_tables_of_a_word_file(tmp_path):
    path = tmp_path / "syllabus.docx"
    _docx(path,
          "<w:p><w:r><w:t>Course: Ethics </w:t></w:r><w:r><w:t>101</w:t></w:r></w:p>"
          "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Essay</w:t></w:r></w:p></w:tc>"
          "<w:tc><w:p><w:r><w:t>40 %</w:t></w:r></w:p></w:tc></w:tr></w:tbl>")
    text = read_document(path)
    assert "Course: Ethics 101" in text
    assert "Essay | 40 %" in text


def _minimal_pdf(text: str) -> bytes:
    """A one-page PDF with one line of text, with a correct cross-reference table."""
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def test_reads_the_text_of_a_pdf_page_by_page(tmp_path):
    path = tmp_path / "rubric.pdf"
    path.write_bytes(_minimal_pdf("Grading scale 1 to 6"))
    text = read_document(path)
    assert "## Page 1" in text
    assert "Grading scale 1 to 6" in text


def test_reads_plain_text_and_notebooks(tmp_path):
    (tmp_path / "a.md").write_text("# Assignment 2\nWrite an essay.")
    assert read_document(tmp_path / "a.md") == "# Assignment 2\nWrite an essay."
    nb = {"cells": [{"cell_type": "markdown", "source": ["# Sheet 3"]}]}
    (tmp_path / "b.ipynb").write_text(json.dumps(nb))
    assert "# Sheet 3" in read_document(tmp_path / "b.ipynb")


def test_reads_html_tables_cell_by_cell(tmp_path):
    page = tmp_path / "rubric.html"
    page.write_text("<table><tr><th>Level</th><th>Meaning</th></tr>"
                    "<tr><td>4</td><td>Exemplary &amp; clear</td></tr></table><p>After</p>")
    text = read_document(page)
    assert "Level | Meaning" in text
    assert "4 | Exemplary & clear" in text
    assert "After" in text


def test_reads_html_tables_written_over_several_lines_or_without_closing_tags(tmp_path):
    page = tmp_path / "rubric.html"
    page.write_text("<table>\n  <tr>\n    <td>3</td>\n    <td>Proficient</td>\n  </tr>\n"
                    "  <tr><td>4<td>Exemplary\n</table>")
    text = read_document(page)
    assert "3 | Proficient" in text
    assert "4 | Exemplary" in text


def test_unknown_or_missing_files_raise_a_clear_error(tmp_path):
    with pytest.raises(SetupError, match="not found"):
        read_document(tmp_path / "nope.pdf")
    (tmp_path / "pic.png").write_bytes(b"\x89PNG")
    with pytest.raises(SetupError, match="cannot read"):
        read_document(tmp_path / "pic.png")


def test_cli_read_doc_needs_no_valid_config(tmp_path, capsys):
    (tmp_path / "notes.txt").write_text("three essays, graded 1-6")
    main(["--config", str(tmp_path / "missing.json"), "read-doc", "--file", str(tmp_path / "notes.txt")])
    assert "three essays, graded 1-6" in capsys.readouterr().out


# ── course_tree ────────────────────────────────────────────────────────────────

# These build the demo course in a temporary folder, so they keep passing after a professor has
# replaced the demo in the repo with their own course.

DEMO_CONFIG = {
    "course": "DEMO",
    "feedback_language": "en",
    "scale": {"1": "Beginning", "2": "Developing", "3": "Proficient", "4": "Exemplary"},
    "criteria": [
        {"code": "COR", "name": "Correctness"},
        {"code": "REA", "name": "Reasoning"},
        {"code": "CODE", "name": "Code Quality"},
        {"code": "PRES", "name": "Presentation"},
    ],
    "assignments": [{
        "id": "lab1", "label": "Lab 1", "title": "Lab 1 — From Raw Data to a First Model",
        "workbook": "demo_lab1",
        "tasks": [
            {"id": "cleaning", "name": "Data Cleaning", "sheet": "Cleaning",
             "criteria": ["COR", "REA", "CODE", "PRES"]},
            {"id": "regression", "name": "Linear Regression", "sheet": "Regression",
             "criteria": ["COR", "REA", "CODE", "PRES"]},
        ],
    }],
    "paths": {"submissions": "submissions/", "records": "generated/records/", "out": "generated/out/",
              "templates": "templates/", "wiki": "wiki/"},
}


def _workspace(tmp_path) -> Path:
    """The demo course as the template ships it: config, written wiki, workbook, demo students."""
    (tmp_path / "config.json").write_text(json.dumps(DEMO_CONFIG))
    main(["--config", str(tmp_path / "config.json"), "scaffold-wiki"])
    main(["--config", str(tmp_path / "config.json"), "make-workbooks"])
    for page in (tmp_path / "wiki").rglob("*.md"):  # shipped demo pages are written and marked
        page.write_text(page.read_text().replace("TODO", "written").replace("---\n", "---\ndemo: true\n", 1))
    for student in ("demo-a", "demo-b", "demo-c"):
        (tmp_path / "submissions" / student / "lab1" / "cleaning").mkdir(parents=True)
    return tmp_path


def test_course_tree_pictures_the_course(tmp_path):
    ws = _workspace(tmp_path)
    tree = course_tree(load_config(ws / "config.json"), ws)
    assert "oral exam: yes" in tree
    assert "Lab 1 — From Raw Data to a First Model" in tree
    assert "├─ Data Cleaning" in tree and "└─ Linear Regression" in tree
    assert "COR Correctness" in tree
    assert "1 Beginning" in tree and "4 Exemplary" in tree
    assert "8 cells per student" in tree
    assert "16 of 16 written" in tree


def test_course_tree_lists_pages_that_still_say_todo(tmp_path):
    ws = _workspace(tmp_path)
    page = ws / "wiki" / "criteria" / "Reasoning.md"
    page.write_text(page.read_text() + "\nTODO: describe level 4\n")
    tree = course_tree(load_config(ws / "config.json"), ws)
    assert "still to write" in tree
    assert "wiki/criteria/Reasoning.md" in tree


def test_cli_show_course_prints_the_tree(tmp_path, capsys):
    ws = _workspace(tmp_path)
    capsys.readouterr()
    main(["--config", str(ws / "config.json"), "show-course"])
    assert "└─ Linear Regression" in capsys.readouterr().out


# ── remove_demo ────────────────────────────────────────────────────────────────

def _own_course(ws: Path) -> None:
    config = json.loads((ws / "config.json").read_text())
    config["course"] = "ETHICS"
    config["criteria"] = [{"code": "ARG", "name": "Argument"}, {"code": "COR", "name": "Correctness"}]
    config["assignments"] = [{
        "id": "essay1", "label": "Essay 1", "title": "Essay 1", "workbook": "ethics_essay1",
        "tasks": [{"id": "draft", "name": "Draft", "sheet": "Draft", "criteria": ["ARG", "COR"]}],
    }]
    (ws / "config.json").write_text(json.dumps(config))


def test_remove_demo_refuses_while_the_demo_config_is_still_in_place(tmp_path):
    ws = _workspace(tmp_path)
    with pytest.raises(SetupError, match="config.json"):
        remove_demo(load_config(ws / "config.json"), ws)
    assert (ws / "submissions" / "demo-a").exists()


def test_remove_demo_deletes_every_demo_page_and_keeps_the_professors_own(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    (ws / "wiki" / "criteria" / "Argument.md").write_text("---\ntags: [criterion]\n---\n# Argument\n")
    (ws / "submissions" / "student-07").mkdir()
    removed = remove_demo(load_config(ws / "config.json"), ws)

    assert not (ws / "submissions" / "demo-a").exists()
    assert not (ws / "wiki" / "lab1").exists()
    assert not (ws / "templates" / "demo_lab1.xlsx").exists()
    # demo pages go even when the professor's course reuses the name: their text is the demo's
    assert not (ws / "wiki" / "criteria" / "Correctness.md").exists()
    assert not (ws / "wiki" / "Philosophy.md").exists()
    assert (ws / "wiki" / "criteria" / "Argument.md").exists()
    assert (ws / "submissions" / "student-07").exists()
    assert ws / "submissions" / "demo-a" in removed

    main(["--config", str(ws / "config.json"), "scaffold-wiki"])
    assert "TODO" in (ws / "wiki" / "criteria" / "Correctness.md").read_text()
    assert "TODO" in (ws / "wiki" / "Philosophy.md").read_text()


def test_remove_demo_keeps_exports_of_a_course_that_reuses_the_demo_workbook_name(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    config = json.loads((ws / "config.json").read_text())
    config["assignments"][0]["workbook"] = "demo_lab1"
    (ws / "config.json").write_text(json.dumps(config))
    (ws / "generated" / "out").mkdir(parents=True)
    (ws / "generated" / "out" / "demo_lab1_alice.xlsx").write_bytes(b"x")
    remove_demo(load_config(ws / "config.json"), ws)
    assert (ws / "generated" / "out" / "demo_lab1_alice.xlsx").exists()


def test_cli_remove_demo_with_student_data_outside_the_repo(tmp_path, capsys):
    (tmp_path / "repo").mkdir()
    ws = _workspace(tmp_path / "repo")
    _own_course(ws)
    drive = tmp_path / "drive"
    (drive / "subs" / "demo-a").mkdir(parents=True)
    config = json.loads((ws / "config.json").read_text())
    config["paths"]["submissions"] = str(drive / "subs") + "/"
    (ws / "config.json").write_text(json.dumps(config))
    main(["--config", str(ws / "config.json"), "remove-demo"])
    assert not (drive / "subs" / "demo-a").exists()
    assert str(drive / "subs" / "demo-a") in capsys.readouterr().out


def _demo_was_graded(ws: Path) -> None:
    """What trying the demo leaves behind: records, memory, coverage notes, oral questions, notes,
    reports and calibration proposals, for the demo students and for one real student."""
    g = ws / "generated"
    for student, task in (("demo-a", "cleaning"), ("student-07", "draft")):
        (g / "records" / student).mkdir(parents=True, exist_ok=True)
        (g / "records" / student / f"{task}.json").write_text(json.dumps({
            "student": student, "assignment": "lab1" if student == "demo-a" else "essay1",
            "task": task, "criterion": "COR", "score": 3, "feedback": "ok",
            "batch": "2026-12-01T09-00-00"}))
        (g / "oral" / student).mkdir(parents=True, exist_ok=True)
        (g / "reports").mkdir(parents=True, exist_ok=True)
        (g / "reports" / f"trajectory-{student}.md").write_text("x")
    (ws / "wiki" / "students").mkdir(parents=True, exist_ok=True)
    for student in ("demo-a", "student-07"):
        (ws / "wiki" / "students" / f"{student}.md").write_text(f"# {student}\n")
    (g / "reports" / "comparison-cleaning-COR.md").write_text("x")
    (g / "reports" / "comparison-draft.md").write_text("x")
    (g / "memory" / "students").mkdir(parents=True)
    (g / "memory" / "students" / "demo-a.md").write_text("# demo-a\n")
    (g / "memory" / "tasks").mkdir()
    (g / "memory" / "tasks" / "cleaning.md").write_text("# cleaning\n")
    (g / "notes").mkdir()
    (g / "notes" / "profile-notes.jsonl").write_text(
        json.dumps({"student": "demo-a", "source": "s", "note": "demo note"}) + "\n"
        + json.dumps({"student": "student-07", "source": "s", "note": "real note"}) + "\n")
    demo_page = next(str(p.relative_to(ws)) for p in (ws / "wiki" / "lab1").rglob("*.md"))
    for name, target in (("demo", demo_page), ("own", "wiki/criteria/Argument.md")):
        (g / "proposals" / "pending").mkdir(parents=True, exist_ok=True)
        (g / "proposals" / "pending" / f"{name}.json").write_text(json.dumps({"id": name, "target_page": target}))


def test_remove_demo_also_clears_what_grading_the_demo_left_behind(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    (ws / "wiki" / "criteria" / "Argument.md").write_text("---\ntags: [criterion]\n---\n# Argument\n")
    _demo_was_graded(ws)
    remove_demo(load_config(ws / "config.json"), ws)
    g = ws / "generated"

    assert not (ws / "wiki" / "students" / "demo-a.md").exists()
    assert (ws / "wiki" / "students" / "student-07.md").exists()
    assert not (g / "oral" / "demo-a").exists() and (g / "oral" / "student-07").exists()
    assert not (g / "reports" / "trajectory-demo-a.md").exists()
    assert not (g / "reports" / "comparison-cleaning-COR.md").exists()
    assert (g / "reports" / "trajectory-student-07.md").exists()
    assert (g / "reports" / "comparison-draft.md").exists()
    assert not (g / "proposals" / "pending" / "demo.json").exists()
    assert (g / "proposals" / "pending" / "own.json").exists()
    notes = (g / "notes" / "profile-notes.jsonl").read_text()
    assert "demo note" not in notes and "real note" in notes
    # memory is a projection of the records: rebuilt from what is left, without the demo
    assert not (g / "memory" / "students" / "demo-a.md").exists()
    assert not (g / "memory" / "tasks" / "cleaning.md").exists()
    assert (g / "memory" / "students" / "student-07.md").exists()


def test_remove_demo_drops_memory_and_notes_that_held_only_the_demo(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    _demo_was_graded(ws)
    shutil.rmtree(ws / "generated" / "records" / "student-07")
    notes = ws / "generated" / "notes" / "profile-notes.jsonl"
    notes.write_text(notes.read_text().splitlines()[0] + "\n")
    removed = remove_demo(load_config(ws / "config.json"), ws)
    assert not (ws / "generated" / "memory").exists()
    assert not notes.exists()
    assert ws / "generated" / "memory" in removed and notes in removed


def test_remove_demo_keeps_reports_of_tasks_whose_id_only_starts_like_a_demo_task(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    reports = ws / "generated" / "reports"
    reports.mkdir(parents=True)
    for name in ("comparison-cleaning-v2.md", "comparison-cleaning-v2-COR.md", "comparison-cleaning-REA.md"):
        (reports / name).write_text("x")
    remove_demo(load_config(ws / "config.json"), ws)
    assert (reports / "comparison-cleaning-v2.md").exists()
    assert (reports / "comparison-cleaning-v2-COR.md").exists()
    assert not (reports / "comparison-cleaning-REA.md").exists()


def test_remove_demo_stops_before_deleting_anything_when_a_record_is_broken(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    _demo_was_graded(ws)
    (ws / "generated" / "records" / "student-07" / "bad.json").write_text("{not json")
    with pytest.raises(SetupError, match="bad.json"):
        remove_demo(load_config(ws / "config.json"), ws)
    assert (ws / "submissions" / "demo-a").exists()
    assert (ws / "generated" / "memory" / "students" / "demo-a.md").exists()


def test_remove_demo_keeps_the_old_memory_when_the_notes_cannot_be_read(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    _demo_was_graded(ws)
    notes = ws / "generated" / "notes" / "profile-notes.jsonl"
    notes.write_text(notes.read_text() + "{broken line\n")
    with pytest.raises(SetupError, match="build-memory"):
        remove_demo(load_config(ws / "config.json"), ws)
    assert (ws / "generated" / "memory" / "tasks" / "cleaning.md").exists()


def test_remove_demo_skips_proposal_files_it_cannot_read(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    pending = ws / "generated" / "proposals" / "pending"
    pending.mkdir(parents=True)
    (pending / "list.json").write_text(json.dumps({"target_page": ["wiki/x.md"]}))
    (pending / "latin1.json").write_bytes(b'{"target_page": "caf\xe9"}')
    (pending / "array.json").write_text("[1, 2]")
    remove_demo(load_config(ws / "config.json"), ws)
    assert len(list(pending.iterdir())) == 3


@pytest.mark.parametrize("bad", ["", ".", "./", "wiki/", "generated/", "submissions"])
def test_remove_demo_refuses_a_memory_path_that_holds_other_data(tmp_path, bad):
    ws = _workspace(tmp_path)
    _own_course(ws)
    config = json.loads((ws / "config.json").read_text())
    config["paths"]["memory"] = bad
    (ws / "config.json").write_text(json.dumps(config))
    with pytest.raises(SetupError, match="memory"):
        remove_demo(load_config(ws / "config.json"), ws)
    assert (ws / "submissions" / "demo-a").exists()


def test_remove_demo_finds_the_demo_pages_in_wiki_whatever_paths_wiki_says(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    config = json.loads((ws / "config.json").read_text())
    config["paths"]["wiki"] = "vault/"
    (ws / "config.json").write_text(json.dumps(config))
    remove_demo(load_config(ws / "config.json"), ws)
    assert not (ws / "wiki" / "lab1").exists()


def test_remove_demo_leaves_an_empty_notes_file_alone(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    notes = ws / "generated" / "notes" / "profile-notes.jsonl"
    notes.parent.mkdir(parents=True)
    notes.write_text("")
    assert notes not in remove_demo(load_config(ws / "config.json"), ws)
    assert notes.exists()


def test_remove_demo_twice_is_harmless(tmp_path):
    ws = _workspace(tmp_path)
    _own_course(ws)
    remove_demo(load_config(ws / "config.json"), ws)
    assert remove_demo(load_config(ws / "config.json"), ws) == []


def test_cli_preprocess_reads_a_word_submission(tmp_path, capsys):
    ws = _workspace(tmp_path)
    _docx(ws / "essay.docx", "<w:p><w:r><w:t>My argument is this.</w:t></w:r></w:p>")
    main(["--config", str(ws / "config.json"), "preprocess", "--file", str(ws / "essay.docx")])
    assert "My argument is this." in capsys.readouterr().out
