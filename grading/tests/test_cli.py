"""End-to-end CLI tests: invoke build_parser/main in-process against a seeded tmp_path repo."""
import io
import json
import shutil
import subprocess
from collections import deque
from pathlib import Path

import pytest
from openpyxl import Workbook

from grading.cli import main
from grading.records import write_record

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def workspace(tmp_path):
    """A minimal self-contained grading repo: config + submissions + rubric template."""
    config = {
        "course": "DEMO",
        "scale": {"0": "Fail", "1": "Pass", "2": "Good", "3": "Excellent"},
        "criteria": [
            {"code": "COR", "name": "Correctness"},
            {"code": "CODE", "name": "Code Quality"},
        ],
        "assignments": [
            {
                "id": "assignment-x",
                "label": "X",
                "title": "Assignment-X",
                "workbook": "demo_assignment_x",
                "tasks": [
                    {"id": "t1", "name": "Task One", "sheet": "task1", "criteria": ["COR", "CODE"]},
                ],
            }
        ],
        "paths": {
            "submissions": "submissions/",
            "records": "records/",
            "memory": "memory/",
            "notes": "notes/profile-notes.jsonl",
            "out": "out/",
            "proposals": "proposals/",
            "reports": "reports/",
            "templates": "templates/",
            "wiki": "wiki/",
            "oral": "oral/",
        },
    }
    (tmp_path / "config.json").write_text(json.dumps(config))
    for student in ("demo-a", "demo-b"):
        sub = tmp_path / "submissions" / student / "assignment-x" / "t1"
        sub.mkdir(parents=True)
        (sub / "notebook.html").write_text("<html>work</html>")
    (tmp_path / "templates").mkdir()
    _wb = Workbook()
    _wb.remove(_wb.active)
    _ws = _wb.create_sheet("task1")
    _ws["A1"] = "Criterion"
    _ws["A2"] = "Correctness"
    _ws["A4"] = "Code Quality"
    _ws["K1"] = "=A2"
    _wb.save(tmp_path / "templates" / "demo_assignment_x.xlsx")
    (tmp_path / "wiki" / "criteria").mkdir(parents=True)
    page = tmp_path / "wiki" / "criteria" / "cor.md"
    page.write_text("# COR\n\n## Calibration notes\n\n- old note\n")
    (tmp_path / "wiki" / "criteria" / "Correctness.md").write_text("# COR")
    (tmp_path / "wiki" / "Philosophy.md").write_text("# Philosophy")
    task_dir = tmp_path / "wiki" / "assignment-x" / "tasks"
    task_dir.mkdir(parents=True)
    (task_dir / "Task One.md").write_text("# Task One")
    cell_dir = tmp_path / "wiki" / "assignment-x" / "cells" / "task 1 - Task One"
    cell_dir.mkdir(parents=True)
    (cell_dir / "Task One · COR.md").write_text("# COR calibration")
    (tmp_path / "PLAYBOOK.md").write_text("# Playbook")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed"],
        cwd=tmp_path,
        check=True,
    )
    return tmp_path


def run(workspace, *argv, capsys):
    main(["--config", str(workspace / "config.json"), *argv])
    return capsys.readouterr().out


class _SwissAIResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _mock_swissai(monkeypatch, replies):
    from grading import swissai

    replies = deque(replies)

    def urlopen(request, timeout=None):
        if request.full_url.endswith("/models"):
            body = {
                "data": [
                    {
                        "id": "SwissAI-Research/zai-org/GLM-4.7-Flash",
                        "launched_by": "k8s",
                        "status": "ready",
                    }
                ]
            }
        else:
            body = {"choices": [{"message": {"content": replies.popleft()}}]}
        return _SwissAIResponse(json.dumps(body).encode())

    monkeypatch.setenv("SWISSAI_API_KEY", "sk-test")
    monkeypatch.setattr(swissai.urllib.request, "urlopen", urlopen)


def _grade_cell_args(*extra):
    return [
        "grade-cell",
        "--student",
        "demo-a",
        "--assignment",
        "assignment-x",
        "--task",
        "t1",
        "--criterion",
        "COR",
        "--batch",
        "batch-1",
        *extra,
    ]


def test_enumerate_resolves_all_students(workspace, capsys):
    out = run(workspace, "enumerate", "--students", "all", capsys=capsys)
    cells = json.loads(out)
    assert {c["student"] for c in cells} == {"demo-a", "demo-b"}
    assert {c["criterion"] for c in cells} == {"COR", "CODE"}
    assert {c["assignment"] for c in cells} == {"assignment-x"}
    assert all(Path(c["submission_dir"]).is_dir() for c in cells)


def test_grade_cell_rejects_an_explicit_model_outside_ready_catalogue(
    workspace, capsys, monkeypatch
):
    _mock_swissai(monkeypatch, [])

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--config",
                str(workspace / "config.json"),
                *_grade_cell_args("--model", "researcher/expiring-model"),
            ]
        )

    assert exc.value.code == 2
    assert "not available as a platform-managed model" in capsys.readouterr().err
    assert not list((workspace / "records").rglob("*.json"))


def test_grade_cell_incomplete_ballot_exits_for_fallback_without_record(
    workspace, capsys, monkeypatch
):
    grade = json.dumps({"score": 2, "feedback": "Good work."})
    _mock_swissai(monkeypatch, [grade, "", grade])

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--config",
                str(workspace / "config.json"),
                *_grade_cell_args(),
            ]
        )

    assert exc.value.code == 2
    assert "incomplete ballot" in capsys.readouterr().err
    assert not list((workspace / "records").rglob("*.json"))


def test_grade_cell_model_rejected_prompt_exits_for_fallback_without_record(
    workspace, capsys, monkeypatch
):
    from grading import swissai

    def urlopen(request, timeout=None):
        if request.full_url.endswith("/models"):
            body = {
                "data": [
                    {
                        "id": "SwissAI-Research/zai-org/GLM-4.7-Flash",
                        "launched_by": "k8s",
                        "status": "ready",
                    }
                ]
            }
            return _SwissAIResponse(json.dumps(body).encode())
        raise swissai.urllib.error.HTTPError(
            request.full_url,
            413,
            "Payload Too Large",
            {},
            io.BytesIO(b"context length exceeded"),
        )

    monkeypatch.setenv("SWISSAI_API_KEY", "sk-test")
    monkeypatch.setattr(swissai.urllib.request, "urlopen", urlopen)

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--config",
                str(workspace / "config.json"),
                *_grade_cell_args(),
            ]
        )

    assert exc.value.code == 2
    assert "context length exceeded" in capsys.readouterr().err
    assert not list((workspace / "records").rglob("*.json"))


@pytest.mark.parametrize(
    ("scores", "expected_score", "expected_contested"),
    [([2, 2, 2], 2, False), ([2, 3, 3], 3, True)],
)
def test_grade_cell_complete_ballot_persists_swiss_record(
    workspace,
    capsys,
    monkeypatch,
    scores,
    expected_score,
    expected_contested,
):
    replies = [
        json.dumps({"score": score, "feedback": f"Feedback {score}."})
        for score in scores
    ]
    _mock_swissai(monkeypatch, replies)

    out = run(
        workspace,
        *_grade_cell_args(),
        capsys=capsys,
    )

    result = json.loads(out)
    record = json.loads(Path(result["record"]).read_text())
    assert record["score"] == expected_score
    assert record["agent"] == "swissai"
    assert record["model"] == "SwissAI-Research/zai-org/GLM-4.7-Flash"
    if expected_contested:
        assert record["contested"] is True
        assert sorted(record["votes"]) == sorted(scores)
    else:
        assert "contested" not in record
        assert "votes" not in record


def test_grade_cell_dry_run_returns_verdict_without_record(workspace, capsys, monkeypatch):
    replies = [
        json.dumps({"score": score, "feedback": f"Feedback {score}."})
        for score in (2, 3, 3)
    ]
    _mock_swissai(monkeypatch, replies)

    out = run(
        workspace,
        *_grade_cell_args("--dry-run"),
        capsys=capsys,
    )

    assert json.loads(out)["contested"] is True
    assert not list((workspace / "records").rglob("*.json"))


def test_backend_defaults_to_normal_agent_path(workspace, capsys):
    assert run(workspace, "backend", capsys=capsys).strip() == "agent"


def test_enumerate_annotates_graded_and_ungraded_cells(workspace, capsys):
    batch = "2026-05-01T09-00-00"
    write_record(
        {
            "student": "demo-a", "assignment": "assignment-x", "task": "t1", "criterion": "COR",
            "batch": batch, "score": 2, "feedback": "fb",
            "agent": "claude-code", "model": "", "wiki_version": "seed",
        },
        workspace / "records",
    )
    out = run(workspace, "enumerate", "--students", "demo-a", capsys=capsys)
    cells = {c["criterion"]: c for c in json.loads(out)}

    graded = cells["COR"]
    assert graded["already_graded"] is True
    assert graded["latest_score"] == 2
    assert graded["latest_batch"] == batch

    ungraded = cells["CODE"]
    assert ungraded["already_graded"] is False
    assert ungraded["latest_score"] is None
    assert ungraded["latest_batch"] is None


def test_enumerate_annotates_with_newest_batch_on_regrade(workspace, capsys):
    for batch, score in (("2026-05-01T09-00-00", 1), ("2026-06-01T09-00-00", 3)):
        write_record(
            {
                "student": "demo-a", "assignment": "assignment-x", "task": "t1", "criterion": "COR",
                "batch": batch, "score": score, "feedback": "fb",
                "agent": "claude-code", "model": "", "wiki_version": "seed",
            },
            workspace / "records",
        )
    out = run(workspace, "enumerate", "--students", "demo-a", "--criterion", "COR", capsys=capsys)
    cell = json.loads(out)[0]
    assert cell["latest_score"] == 3
    assert cell["latest_batch"] == "2026-06-01T09-00-00"


def test_enumerate_filters_assignment_task_and_criterion(workspace, capsys):
    out = run(
        workspace, "enumerate", "--students", "demo-a",
        "--assignment", "assignment-x", "--task", "t1", "--criterion", "COR", capsys=capsys,
    )
    cells = json.loads(out)
    assert len(cells) == 1
    assert cells[0]["criterion"] == "COR"
    assert cells[0]["assignment"] == "assignment-x"


def test_enumerate_multiple_criteria_flag(workspace, capsys):
    # --criterion accepts multiple codes; only those criteria are returned.
    out = run(workspace, "enumerate", "--students", "all", "--criterion", "COR", "CODE", capsys=capsys)
    cells = json.loads(out)
    criteria = {c["criterion"] for c in cells}
    assert criteria == {"COR", "CODE"}
    assert {c["student"] for c in cells} == {"demo-a", "demo-b"}


def test_enumerate_single_criterion_flag_backward_compat(workspace, capsys):
    # Single --criterion value still works (backward-compatible).
    out = run(workspace, "enumerate", "--students", "all", "--criterion", "COR", capsys=capsys)
    cells = json.loads(out)
    assert {c["criterion"] for c in cells} == {"COR"}


def test_write_record_then_export_writes_workbook(workspace, capsys):
    from openpyxl import load_workbook

    batch = run(workspace, "new-batch", capsys=capsys).strip()
    for comp, score in (("COR", 2), ("CODE", 3)):
        run(
            workspace, "write-record", "--student", "demo-a", "--assignment", "assignment-x", "--task", "t1",
            "--criterion", comp, "--score", str(score),
            "--feedback", f"fb-{comp}", "--batch", batch, capsys=capsys,
        )
    records = list((workspace / "records").rglob("*.json"))
    assert len(records) == 2
    for r in records:
        assert r.parent.parent.parent == workspace / "records" / "demo-a" / "assignment-x"
    written = json.loads(records[0].read_text())
    assert written["wiki_version"] != "unknown"
    assert written["agent"] == "claude-code"
    assert written["assignment"] == "assignment-x"

    out = run(workspace, "export", "--student", "demo-a", capsys=capsys)
    wb_path = Path(out.strip().splitlines()[-1])
    assert wb_path.name == "demo_assignment_x_demo-a.xlsx"
    sheet = load_workbook(wb_path)["task1"]
    rows = {sheet[f"A{r}"].value: r for r in range(2, sheet.max_row + 1)}
    assert sheet[f"C{rows['Correctness']}"].value == 2
    assert sheet[f"C{rows['Code Quality']}"].value == 3


def _read_only_record(workspace):
    return json.loads(sorted((workspace / "records").rglob("*.json"))[-1].read_text())


def _commit(workspace, message):
    subprocess.run(["git", "-C", str(workspace), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(workspace), "-c", "user.name=t", "-c", "user.email=t@t",
         "commit", "-q", "-m", message],
        check=True,
    )


def test_wiki_version_tracks_wiki_subtree_not_repo_head(workspace, capsys):
    batch = run(workspace, "new-batch", capsys=capsys).strip()

    def write_and_read_version():
        run(
            workspace, "write-record", "--student", "demo-a", "--assignment", "assignment-x", "--task", "t1",
            "--criterion", "COR", "--score", "2",
            "--feedback", "fb", "--batch", batch, capsys=capsys,
        )
        return _read_only_record(workspace)["wiki_version"]

    v1 = write_and_read_version()
    assert v1 != "unknown"

    # A commit that does NOT touch wiki/ must not change the stamped version.
    (workspace / "config.json").write_text((workspace / "config.json").read_text() + "\n")
    _commit(workspace, "noise outside wiki")
    assert write_and_read_version() == v1

    # A commit that DOES touch wiki/ must change it.
    page = workspace / "wiki" / "criteria" / "cor.md"
    page.write_text(page.read_text() + "- newer note\n")
    _commit(workspace, "edit wiki")
    assert write_and_read_version() != v1


def test_propose_stamps_base_wiki_version(workspace, capsys):
    run(
        workspace, "propose", "--page", "wiki/criteria/cor.md",
        "--line", "- 2026-06-24: note", "--rationale", "r", "--source", "override", capsys=capsys,
    )
    listed = json.loads(run(workspace, "list-proposals", capsys=capsys))
    assert listed[0]["base_wiki_version"] not in (None, "", "unknown")


def test_report_trajectory_and_comparison_emit_markdown(workspace, capsys):
    batch = run(workspace, "new-batch", capsys=capsys).strip()
    for student, score in (("demo-a", 3), ("demo-b", 1)):
        run(
            workspace, "write-record", "--student", student, "--assignment", "assignment-x", "--task", "t1",
            "--criterion", "COR", "--score", str(score),
            "--feedback", "fb", "--batch", batch, capsys=capsys,
        )
    traj = run(workspace, "report", "trajectory", "--student", "demo-a", capsys=capsys)
    assert "# Trajectory — demo-a" in traj
    assert (workspace / "reports" / "trajectory-demo-a.md").exists()

    comp = run(workspace, "report", "comparison", "--task", "t1", "--criterion", "COR", capsys=capsys)
    assert "# Comparison — t1 / COR" in comp
    # higher score ranks first
    assert comp.index("demo-a") < comp.index("demo-b")


def test_enumerate_two_criteria_via_cli(tmp_path, capsys):
    """nargs="+" path: --criterion COR M (two tokens) filters to exactly those two codes."""
    config = {
        "course": "DEMO",
        "scale": {"0": "Fail", "1": "Pass"},
        "criteria": [
            {"code": "COR", "name": "Correctness"},
            {"code": "REA", "name": "Reasoning"},
            {"code": "CODE", "name": "Code Quality"},
            {"code": "CHK", "name": "Checks"},
            {"code": "PRES", "name": "Presentation"},
        ],
        "assignments": [
            {
                "id": "assignment-y",
                "label": "Y",
                "title": "Assignment-Y",
                "workbook": "demo_assignment_y",
                "tasks": [
                    {
                        "id": "ty1",
                        "name": "Task Y1",
                        "sheet": "task1",
                        "criteria": ["COR", "REA", "CODE", "CHK", "PRES"],
                    }
                ],
            }
        ],
        "paths": {
            "submissions": "submissions/",
            "records": "records/",
            "out": "out/",
            "proposals": "proposals/",
            "reports": "reports/",
            "wiki": "wiki/",
        },
    }
    (tmp_path / "config.json").write_text(json.dumps(config))
    (tmp_path / "submissions" / "alice" / "assignment-y" / "ty1").mkdir(parents=True)
    main(
        [
            "--config", str(tmp_path / "config.json"),
            "enumerate", "--students", "alice",
            "--criterion", "COR", "REA",
        ]
    )
    out = capsys.readouterr().out
    cells = json.loads(out)
    criteria = {c["criterion"] for c in cells}
    assert criteria == {"COR", "REA"}
    assert "CODE" not in criteria
    assert "CHK" not in criteria
    assert "PRES" not in criteria


def test_build_memory_and_add_note(workspace, capsys):
    batch = run(workspace, "new-batch", capsys=capsys).strip()
    run(
        workspace, "write-record", "--student", "demo-a", "--assignment", "assignment-x", "--task", "t1",
        "--criterion", "COR", "--score", "2",
        "--feedback", "fb", "--batch", batch, capsys=capsys,
    )
    run(workspace, "build-memory", capsys=capsys)
    student_page = workspace / "memory" / "students" / "demo-a.md"
    assert student_page.exists()
    assert "[[DEMO]]" in student_page.read_text()


def test_write_oral_stores_the_suggestion_with_provenance(workspace, capsys):
    run(
        workspace, "write-oral", "--student", "demo-a", "--assignment", "assignment-x", "--task", "t1",
        "--main", "Explain your kernel choice.",
        "--follow-up", "What if the noise doubled?", "--follow-up", "Why not a median filter?",
        capsys=capsys,
    )
    stored = json.loads((workspace / "oral" / "demo-a" / "assignment-x" / "t1.json").read_text())
    assert stored["main"] == "Explain your kernel choice."
    assert stored["follow_ups"] == ["What if the noise doubled?", "Why not a median filter?"]
    assert stored["wiki_version"] != "unknown"


def test_write_oral_rejects_an_unknown_task(workspace, capsys):
    with pytest.raises(SystemExit):
        run(
            workspace, "write-oral", "--student", "demo-a", "--assignment", "assignment-x", "--task", "nope",
            "--main", "q", "--follow-up", "f", capsys=capsys,
        )


def test_enumerate_reports_the_score_range(workspace, capsys):
    cells = json.loads(run(workspace, "enumerate", "--students", "demo-a", capsys=capsys))
    assert (cells[0]["score_min"], cells[0]["score_max"]) == (0, 3)


def test_write_record_accepts_a_score_on_a_wider_scale(workspace, capsys):
    cfg_path = workspace / "config.json"
    cfg = json.loads(cfg_path.read_text())
    cfg["scale"] = {"0": "Nothing", "10": "Full marks"}
    cfg_path.write_text(json.dumps(cfg))
    path = run(
        workspace, "write-record", "--student", "demo-a", "--assignment", "assignment-x", "--task", "t1",
        "--criterion", "COR", "--score", "8", "--feedback", "fb",
        "--batch", "b1", capsys=capsys,
    ).strip()
    assert json.loads(Path(path).read_text())["score"] == 8


def test_make_workbooks_writes_missing_ones_and_keeps_existing(workspace, capsys):
    existing = workspace / "templates" / "demo_assignment_x.xlsx"
    before = existing.read_bytes()
    out = run(workspace, "make-workbooks", capsys=capsys)
    assert existing.read_bytes() == before
    assert "kept" in out
    run(workspace, "make-workbooks", "--force", capsys=capsys)
    assert existing.read_bytes() != before


def test_scaffold_wiki_creates_missing_pages_and_keeps_existing(workspace, capsys):
    run(workspace, "scaffold-wiki", capsys=capsys)
    wiki = workspace / "wiki"
    cell = wiki / "assignment-x" / "cells" / "task 1 - Task One" / "Task One · CODE.md"
    assert (wiki / "criteria" / "Code Quality.md").exists()
    assert (wiki / "assignment-x" / "Assignment-X.md").exists()
    assert "tags: [cell]" in cell.read_text()
    assert "[[Task One]]" in cell.read_text() and "[[Code Quality]]" in cell.read_text()
    assert (wiki / "criteria" / "Correctness.md").read_text() == "# COR"
    assert (wiki / "Philosophy.md").read_text() == "# Philosophy"


def test_scaffolded_criterion_page_lists_every_scale_level(workspace, capsys):
    run(workspace, "scaffold-wiki", capsys=capsys)
    page = (workspace / "wiki" / "criteria" / "Code Quality.md").read_text()
    for level in ("0 – Fail", "1 – Pass", "2 – Good", "3 – Excellent"):
        assert level in page


def test_student_data_can_live_outside_the_repo(workspace, tmp_path_factory, capsys):
    """A professor can point the data paths at a university drive with absolute paths."""
    drive = tmp_path_factory.mktemp("drive")
    shutil.move(str(workspace / "submissions"), str(drive / "submissions"))
    cfg_path = workspace / "config.json"
    cfg = json.loads(cfg_path.read_text())
    for key in ("submissions", "records", "out", "oral", "reports"):
        cfg["paths"][key] = str(drive / key) + "/"
    cfg_path.write_text(json.dumps(cfg))

    cells = json.loads(run(workspace, "enumerate", "--students", "all", capsys=capsys))
    assert {c["student"] for c in cells} == {"demo-a", "demo-b"}
    assert all(c["submission_file"] and c["submission_file"].startswith(str(drive)) for c in cells)
    run(
        workspace, "write-record", "--student", "demo-a", "--assignment", "assignment-x", "--task", "t1",
        "--criterion", "COR", "--score", "2", "--feedback", "fb",
        "--batch", "b1", capsys=capsys,
    )
    assert list((drive / "records").rglob("*.json"))
    out = run(workspace, "export", "--student", "demo-a", capsys=capsys)
    assert out.strip().startswith(str(drive / "out"))
