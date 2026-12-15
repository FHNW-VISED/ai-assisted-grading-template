import json
import logging
import pytest
from pathlib import Path

from grading.manifest import resolve_submission_file, SubmissionFileError

VALID_CODES = {"CHK", "REA", "CODE", "COR", "PRES"}


def test_no_manifest_returns_combined_fallback_and_warns(tmp_path, caplog):
    notebook = tmp_path / "submission.ipynb"
    notebook.write_text("{}")
    with caplog.at_level(logging.WARNING, logger="grading.manifest"):
        path, mode = resolve_submission_file(tmp_path, "CHK", VALID_CODES)
    assert mode == "combined-fallback"
    assert path == notebook
    assert "no manifest.json" in caplog.text


def test_manifest_present_criterion_absent_returns_combined_fallback(tmp_path):
    manifest = {"criteria": {"REA": "m.ipynb"}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    combined = tmp_path / "combined.html"
    combined.write_text("<html/>")
    path, mode = resolve_submission_file(tmp_path, "CHK", VALID_CODES)
    assert mode == "combined-fallback"
    assert path == combined


def test_manifest_present_criterion_found_returns_file(tmp_path):
    target = tmp_path / "e_file.ipynb"
    target.write_text("{}")
    manifest = {"criteria": {"CHK": "e_file.ipynb"}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    path, mode = resolve_submission_file(tmp_path, "CHK", VALID_CODES)
    assert mode == "manifest"
    assert path == target


def test_manifest_listed_file_missing_raises(tmp_path):
    manifest = {"criteria": {"CHK": "missing.ipynb"}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(SubmissionFileError):
        resolve_submission_file(tmp_path, "CHK", VALID_CODES)


def test_manifest_invalid_json_raises(tmp_path):
    (tmp_path / "manifest.json").write_text("not valid json {{{")
    with pytest.raises(SubmissionFileError):
        resolve_submission_file(tmp_path, "CHK", VALID_CODES)


def test_manifest_unknown_criterion_code_raises(tmp_path):
    manifest = {"criteria": {"CHK": "e.ipynb", "UNKNOWN": "u.ipynb"}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(SubmissionFileError):
        resolve_submission_file(tmp_path, "CHK", VALID_CODES)


def test_no_manifest_no_combined_raises(tmp_path):
    with pytest.raises(SubmissionFileError):
        resolve_submission_file(tmp_path, "CHK", VALID_CODES)


def test_manifest_criterion_absent_no_combined_raises(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"criteria": {"REA": "m.ipynb"}}))
    with pytest.raises(SubmissionFileError):
        resolve_submission_file(tmp_path, "CHK", VALID_CODES)


def test_no_manifest_split_file_by_code_returned(tmp_path):
    split = tmp_path / "cleaning_CODE.html"
    split.write_text("<html/>")
    path, mode = resolve_submission_file(tmp_path, "CODE", VALID_CODES)
    assert mode == "split-auto"
    assert path == split


def test_no_manifest_split_file_code_case_insensitive(tmp_path):
    split = tmp_path / "cleaning_code.html"
    split.write_text("<html/>")
    path, mode = resolve_submission_file(tmp_path, "CODE", VALID_CODES)
    assert mode == "split-auto"
    assert path == split


def test_no_manifest_split_takes_priority_over_combined(tmp_path):
    combined = tmp_path / "notebook.html"
    combined.write_text("<html/>")
    split = tmp_path / "notebook_CODE.html"
    split.write_text("<html/>")
    path, mode = resolve_submission_file(tmp_path, "CODE", VALID_CODES)
    assert mode == "split-auto"
    assert path == split


def test_manifest_code_absent_split_file_used(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"criteria": {"REA": "m.ipynb"}}))
    (tmp_path / "m.ipynb").write_text("{}")
    split = tmp_path / "cleaning_CHK.html"
    split.write_text("<html/>")
    path, mode = resolve_submission_file(tmp_path, "CHK", VALID_CODES)
    assert mode == "split-auto"
    assert path == split


@pytest.mark.parametrize("name", ["answer.md", "answer.txt", "solution.py"])
def test_plain_text_submissions_are_found(tmp_path, name):
    answer = tmp_path / name
    answer.write_text("my answer")
    path, mode = resolve_submission_file(tmp_path, "CHK", VALID_CODES)
    assert (path, mode) == (answer, "combined-fallback")


def test_a_notebook_wins_over_a_text_file_in_the_same_folder(tmp_path):
    notebook = tmp_path / "work.ipynb"
    notebook.write_text("{}")
    (tmp_path / "readme.md").write_text("notes")
    assert resolve_submission_file(tmp_path, "CHK", VALID_CODES)[0] == notebook


@pytest.mark.parametrize("name", ["essay.docx", "essay.pdf"])
def test_word_and_pdf_submissions_are_found(tmp_path, name):
    (tmp_path / name).write_bytes(b"x")
    path, mode = resolve_submission_file(tmp_path, "COR", VALID_CODES)
    assert (path.name, mode) == (name, "combined-fallback")
