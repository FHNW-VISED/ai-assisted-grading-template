import json
from pathlib import Path

import pytest

from grading.swissai import (
    SwissAIError,
    Settings,
    build_cell_prompt,
    majority_vote,
    parse_grade,
    pick_model,
    settings_from_env,
)


# ── model discovery ────────────────────────────────────────────────────────────
# The catalogue is a shared research cluster: most entries are other people's Slurm
# jobs that expire within hours. Only platform-managed (launched_by == "k8s") models
# are stable enough to grade against.

def _model(mid, launched_by="k8s", status="ready"):
    return {"id": mid, "launched_by": launched_by, "status": status}


def test_pick_model_ignores_expiring_slurm_jobs():
    catalogue = [
        _model("someone/Experiment-70B", launched_by="rwindesheim"),
        _model("SwissAI-Research/Qwen/Qwen2.5-7B-Instruct"),
        _model("SwissAI-Research/zai-org/GLM-4.7-Flash"),
    ]
    assert pick_model(catalogue, preferred=None) == "SwissAI-Research/zai-org/GLM-4.7-Flash"


def test_pick_model_honours_preference_order():
    catalogue = [
        _model("apertus-ai/Apertus-v1.5-70B-integration"),
        _model("SwissAI-Research/zai-org/GLM-4.7-Flash"),
    ]
    assert pick_model(catalogue, preferred="SwissAI-Research/zai-org/GLM-4.7-Flash") == "SwissAI-Research/zai-org/GLM-4.7-Flash"


def test_pick_model_rejects_a_preference_that_is_not_serving():
    catalogue = [_model("SwissAI-Research/zai-org/GLM-4.7-Flash")]
    with pytest.raises(SwissAIError, match="not available"):
        pick_model(catalogue, preferred="apertus-ai/Apertus-v1.5-70B-integration")


def test_pick_model_skips_models_that_are_not_ready():
    catalogue = [
        _model("SwissAI-Research/zai-org/GLM-4.7-Flash", status="pending"),
        _model("apertus-ai/Apertus-v1.5-70B-integration"),
    ]
    assert pick_model(catalogue, preferred=None) == "apertus-ai/Apertus-v1.5-70B-integration"


def test_pick_model_raises_when_nothing_is_serving():
    with pytest.raises(SwissAIError, match="no platform-managed model"):
        pick_model([_model("x/y", launched_by="someone")], preferred=None)


# ── majority vote ──────────────────────────────────────────────────────────────
# Swiss AI inference is not bit-reproducible even at temperature 0, so a cell is
# required to return three valid judgments. Unanimity means confident; a split means the cell sits on the
# 2-vs-3 line and the professor should look at it themselves.

def test_majority_vote_unanimous_is_not_contested():
    assert majority_vote([2, 2, 2]) == (2, False)


def test_majority_vote_split_takes_the_majority_and_flags_it():
    assert majority_vote([2, 3, 3]) == (3, True)


def test_majority_vote_breaks_a_tie_conservatively():
    # PLAYBOOK: "when unsure between 2 and 3, choose 2". A tie is the definition of unsure.
    assert majority_vote([2, 3]) == (2, True)


def test_majority_vote_rejects_an_empty_ballot():
    with pytest.raises(SwissAIError, match="no valid"):
        majority_vote([])


# ── untrusted model output ─────────────────────────────────────────────────────

def test_parse_grade_accepts_the_playbook_contract():
    raw = json.dumps({"score": 2, "feedback": "Solid framing of the use case."})
    assert parse_grade(raw)["score"] == 2


def test_parse_grade_tolerates_a_code_fence():
    raw = '```json\n{"score": 1, "feedback": "Thin."}\n```'
    assert parse_grade(raw)["score"] == 1


def test_parse_grade_rejects_a_truncated_reply():
    # A reasoning model that exhausts max_tokens returns content=None -> "".
    with pytest.raises(ValueError):
        parse_grade("")


def test_parse_grade_rejects_an_out_of_range_score():
    with pytest.raises(ValueError, match="score"):
        parse_grade(json.dumps({"score": 5, "feedback": "x"}))


def test_parse_grade_rejects_extra_keys():
    raw = json.dumps({"score": 2, "feedback": "x", "final_grade": 5.5})
    with pytest.raises(ValueError, match="keys"):
        parse_grade(raw)


# ── settings ───────────────────────────────────────────────────────────────────

def test_settings_from_env_requires_the_api_key():
    with pytest.raises(SwissAIError, match="SWISSAI_API_KEY"):
        settings_from_env({})


def test_settings_from_env_defaults_are_usable():
    s = settings_from_env({"SWISSAI_API_KEY": "sk-test"})
    assert s.base_url == "https://api.swissai.svc.cscs.ch/v1"
    # Reasoning traces run to ~26k characters before the answer starts; a small
    # budget silently returns empty content.
    assert s.max_tokens == 32000


def test_settings_from_env_raises_a_low_response_budget_to_the_safe_floor():
    s = settings_from_env({"SWISSAI_API_KEY": "sk-test", "SWISSAI_MAX_TOKENS": "16000"})
    assert s.max_tokens == 32000


def test_settings_from_env_ignores_sample_count_override():
    s = settings_from_env(
        {
            "SWISSAI_API_KEY": "sk-test",
            "SWISSAI_MODEL": "SwissAI-Research/zai-org/GLM-4.7-Flash",
            "SWISSAI_SAMPLES": "not-configurable",
        }
    )
    assert s.model == "SwissAI-Research/zai-org/GLM-4.7-Flash"


# ── prompt assembly ────────────────────────────────────────────────────────────

def _cell(tmp_path):
    (tmp_path / "PLAYBOOK.md").write_text("PLAYBOOK BODY")
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "Philosophy.md").write_text("PHILOSOPHY BODY")
    for name in ("comp.md", "calib.md", "task.md"):
        (tmp_path / "wiki" / name).write_text(f"{name} BODY")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "notebook.html").write_text(
        "<h2>Charts &amp; Tables</h2>"
        '<img src="data:image/png;base64,' + "A" * 400 + '">'
    )
    return {
        "student": "demo-a",
        "assignment": "lab1",
        "task": "cleaning",
        "criterion": "CT",
        "criterion_name": "Charts & Tables",
        "section_names": ["Charts & Tables", "Reasoning", "Presentation", "Write-up"],
        "criterion_page": "wiki/comp.md",
        "calibration_page": "wiki/calib.md",
        "task_page": "wiki/task.md",
        "submission_file": str(sub / "notebook.html"),
        "submission_mode": "combined-fallback",
    }


def test_build_cell_prompt_injects_every_rubric_page(tmp_path):
    prompt = build_cell_prompt(_cell(tmp_path), tmp_path)
    for expected in ("PLAYBOOK BODY", "PHILOSOPHY BODY", "comp.md BODY", "calib.md BODY", "task.md BODY"):
        assert expected in prompt


def test_build_cell_prompt_strips_base64_so_a_10mb_notebook_fits(tmp_path):
    prompt = build_cell_prompt(_cell(tmp_path), tmp_path)
    assert "A" * 400 not in prompt
    assert "image stripped" in prompt


def test_build_cell_prompt_preserves_middle_of_criterion_relevant_text(tmp_path):
    cell = _cell(tmp_path)
    evidence = "CRITERION-RELEVANT-MIDDLE-EVIDENCE"
    Path(cell["submission_file"]).write_text(
        "<h2>Charts &amp; Tables</h2>"
        + "A" * 1500
        + evidence
        + "B" * 1500
    )

    assert evidence in build_cell_prompt(cell, tmp_path)


def test_build_cell_prompt_refuses_a_cell_with_no_resolvable_submission(tmp_path):
    cell = _cell(tmp_path)
    cell["submission_file"] = None
    cell["submission_mode"] = "error"
    with pytest.raises(SwissAIError, match="submission"):
        build_cell_prompt(cell, tmp_path)


# ── transport resilience ───────────────────────────────────────────────────────
# The platform is a shared HPC cluster and returns transient 500s on large prompts
# (measured: roughly 1 in 3 at ~9k tokens). Without retries a cohort-sized batch
# would fall back to the agent on a third of its cells, defeating the point.

class _FakeHTTPError(Exception):
    def __init__(self, code):
        self.code = code

    def read(self):
        return b"Internal Server Error"


def test_send_retries_a_transient_server_error(monkeypatch):
    from grading import swissai

    monkeypatch.setattr(swissai.time, "sleep", lambda _s: None)
    monkeypatch.setattr(swissai.urllib.error, "HTTPError", _FakeHTTPError)
    attempts = []

    def always_500(_request, timeout=None):
        attempts.append(1)
        raise _FakeHTTPError(500)

    monkeypatch.setattr(swissai.urllib.request, "urlopen", always_500)
    with pytest.raises(SwissAIError, match="500"):
        swissai._send(object(), "https://x/v1/chat/completions")
    assert len(attempts) == swissai.MAX_ATTEMPTS


def test_send_does_not_retry_an_auth_failure(monkeypatch):
    from grading import swissai

    monkeypatch.setattr(swissai.time, "sleep", lambda _s: None)
    monkeypatch.setattr(swissai.urllib.error, "HTTPError", _FakeHTTPError)
    attempts = []

    def unauthorized(_request, timeout=None):
        attempts.append(1)
        raise _FakeHTTPError(401)

    monkeypatch.setattr(swissai.urllib.request, "urlopen", unauthorized)
    with pytest.raises(SwissAIError, match="401"):
        swissai._send(object(), "https://x/v1/chat/completions")
    assert len(attempts) == 1


def test_grade_cell_rejects_an_incomplete_ballot(monkeypatch, tmp_path):
    from grading import swissai

    cell = _cell(tmp_path)
    settings = Settings(base_url="https://x/v1", api_key="k", model=None, max_tokens=16000)
    replies = iter(
        [
            json.dumps({"score": 2, "feedback": "ok"}),
            "",
            json.dumps({"score": 2, "feedback": "ok"}),
        ]
    )
    monkeypatch.setattr(swissai, "_complete", lambda *_a, **_k: next(replies))
    with pytest.raises(SwissAIError, match="incomplete ballot"):
        swissai.grade_cell(cell, tmp_path, settings, "SwissAI-Research/zai-org/GLM-4.7-Flash")


def test_grade_cell_rejects_a_ballot_when_every_judgment_is_invalid(monkeypatch, tmp_path):
    from grading import swissai

    settings = Settings(base_url="https://x/v1", api_key="k", model=None, max_tokens=16000)
    monkeypatch.setattr(swissai, "_complete", lambda *_a, **_k: "")
    with pytest.raises(SwissAIError, match="incomplete ballot"):
        swissai.grade_cell(_cell(tmp_path), tmp_path, settings, "m")


def test_settings_is_a_plain_value_object():
    s = Settings(base_url="https://x/v1", api_key="k", model=None, max_tokens=16000)
    assert s.max_tokens == 16000


def test_build_cell_prompt_finds_a_section_under_its_heading_alias(tmp_path):
    cell = _cell(tmp_path)
    cell.update(criterion="PRES", criterion_name="Presentation", criterion_aliases=["Write-up"])
    Path(cell["submission_file"]).write_text(
        "<h2>Reasoning</h2>\nEVAL-ONLY-TEXT\n"
        "<h2>Write-up</h2>\nPRES-ONLY-TEXT\n"
    )
    prompt = build_cell_prompt(cell, tmp_path)
    assert "PRES-ONLY-TEXT" in prompt
    assert "EVAL-ONLY-TEXT" not in prompt


def test_parse_grade_honours_a_configured_scale():
    assert parse_grade('{"score": 8, "feedback": "x"}', score_range=(0, 10))["score"] == 8
    with pytest.raises(ValueError, match="0-10"):
        parse_grade('{"score": 11, "feedback": "x"}', score_range=(0, 10))


def test_build_cell_prompt_states_the_configured_scale(tmp_path):
    cell = _cell(tmp_path)
    cell["score_min"], cell["score_max"] = 1, 6
    assert "<int 1-6>" in build_cell_prompt(cell, tmp_path)
