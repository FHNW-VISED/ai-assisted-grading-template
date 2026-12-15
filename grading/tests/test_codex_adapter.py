"""Codex adapter boundary tests.

The Codex wrapper (`adapters/codex/grade_cell.py`) is the one place untrusted model output
crosses into the helper. These tests pin that boundary — `_validate_grade` must turn a raw
Codex reply into a clean {score, feedback} or reject it with a clear error — and assert
the wrapper's grade feeds the SAME record schema the Claude path writes (record-shape parity).
They do not require a live Codex.
"""
import importlib.util
from pathlib import Path

import pytest

from grading.records import REQUIRED_FIELDS, validate_record

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_adapter():
    spec = importlib.util.spec_from_file_location(
        "codex_grade_cell", REPO_ROOT / "adapters" / "codex" / "grade_cell.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


adapter = _load_adapter()


def test_validate_grade_accepts_clean_object():
    grade = adapter._validate_grade('{"score": 2, "feedback": "Solid work."}')
    assert grade == {"score": 2, "feedback": "Solid work."}


def test_validate_grade_strips_accidental_code_fence():
    fenced = '```json\n{"score": 3, "feedback": "Excellent."}\n```'
    assert adapter._validate_grade(fenced) == {"score": 3, "feedback": "Excellent."}


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        "[1, 2, 3]",                                              # JSON, but not an object
        '{"feedback": "missing score"}',                         # missing key
        '{"score": 2, "feedback": "x", "note": 1}',  # extra key
        '{"score": 5, "feedback": "x"}',             # score out of range
        '{"score": true, "feedback": "x"}',          # bool is not a valid score
        '{"score": 2, "feedback": "   "}',           # blank feedback
        '{"score": 2, "feedback": 7}',               # feedback not a string
    ],
)
def test_validate_grade_rejects_malformed(raw):
    with pytest.raises(ValueError):
        adapter._validate_grade(raw)


def test_codex_grade_closes_stdin_and_returns_parsed_grade(monkeypatch):
    """codex >= 0.142 blocks on stdin when it is not a TTY; the wrapper must close it.
    Also checks the captured -o output is parsed and validated into a clean grade."""
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["kwargs"] = kwargs
        out_path = Path(cmd[cmd.index("-o") + 1])
        out_path.write_text('{"score": 2, "feedback": "fb"}')

        class _Result:
            returncode = 0
            stderr = ""

        return _Result()

    monkeypatch.setattr(adapter.subprocess, "run", fake_run)
    grade = adapter._codex_grade("PROMPT", "gpt-5.5")
    assert grade == {"score": 2, "feedback": "fb"}
    assert captured["kwargs"].get("stdin") is adapter.subprocess.DEVNULL


def test_codex_grade_feeds_the_same_record_schema_as_claude():
    """A validated Codex grade + provenance is a record the helper accepts, with identical
    fields to any record the Claude path writes (both go through write-record)."""
    grade = adapter._validate_grade('{"score": 2, "feedback": "fb"}')
    record = {
        "student": "demo-a",
        "assignment": "lab1",
        "task": "cleaning",
        "criterion": "COR",
        "batch": "2026-06-25T10-00-00",
        **grade,
        "agent": "codex",
        "model": "gpt-5.5",
        "wiki_version": "deadbeef",
    }
    validate_record(record)  # raises if the Codex-shaped record is invalid
    assert set(record) == set(REQUIRED_FIELDS)


def test_validate_grade_honours_a_configured_scale():
    assert adapter._validate_grade('{"score": 5, "feedback": "x"}', (1, 6))["score"] == 5
    with pytest.raises(ValueError, match="1-6"):
        adapter._validate_grade('{"score": 0, "feedback": "x"}', (1, 6))


def _capture_cmd(monkeypatch):
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        Path(cmd[cmd.index("-o") + 1]).write_text('{"score": 1, "feedback": "fb"}')

        class _Result:
            returncode = 0
            stderr = ""

        return _Result()

    monkeypatch.setattr(adapter.subprocess, "run", fake_run)
    return captured


def test_codex_uses_the_accounts_default_model_unless_one_is_named(monkeypatch):
    """Which models Codex accepts depends on the account, so the wrapper pins none by default."""
    captured = _capture_cmd(monkeypatch)
    adapter._codex_grade("PROMPT", None)
    assert "-m" not in captured["cmd"]
    adapter._codex_grade("PROMPT", "some-model")
    assert captured["cmd"][captured["cmd"].index("-m") + 1] == "some-model"


def test_word_submissions_reach_codex_as_text(tmp_path):
    import zipfile
    doc = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           "<w:body><w:p><w:r><w:t>Essay text here.</w:t></w:r></w:p></w:body></w:document>")
    path = tmp_path / "essay.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", doc)
    assert "Essay text here." in adapter._submission_text(path)
