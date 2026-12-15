import subprocess

import pytest

from grading.proposals import (
    ProposalError,
    approve,
    create_proposal,
    _append_under_section,
    diff_for,
    list_pending,
    reject,
)

WIKI_PAGE = "wiki/criteria/data-and-domain.md"
WIKI_BODY = """# Correctness

## Anchors

- 2: solid
- 3: excellent

## Calibration notes

2026-06-01   first note
"""


def seed_repo(tmp_path):
    page = tmp_path / WIKI_PAGE
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(WIKI_BODY)
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@e.com",
         "commit", "-q", "-m", "seed"],
        check=True,
    )
    return tmp_path


def test_create_list_round_trip(tmp_path):
    path = create_proposal(
        WIKI_PAGE,
        "2026-06-24   tighten the 2-vs-3 line",
        "override after calibration",
        "override",
        tmp_path / "proposals",
        created="2026-06-24T10:00:00",
    )
    assert path.exists()
    pending = list_pending(tmp_path / "proposals")
    assert len(pending) == 1
    p = pending[0]
    assert p["target_page"] == WIKI_PAGE
    assert p["source"] == "override"
    assert p["created"] == "2026-06-24T10:00:00"
    assert p["section"] == "Calibration notes"
    assert path.name == f"{p['id']}.json"


def test_create_proposal_stamps_base_wiki_version(tmp_path):
    """A proposal records the wiki version it was written against, to detect later drift."""
    create_proposal(
        WIKI_PAGE, "2026-06-24   note", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
        base_wiki_version="abc123",
    )
    p = list_pending(tmp_path / "proposals")[0]
    assert p["base_wiki_version"] == "abc123"


def test_create_proposal_records_model(tmp_path):
    """A proposal filed by an agent stamps which model made the judgment call."""
    create_proposal(
        WIKI_PAGE, "2026-06-24   note", "r", "agent",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
        model="claude-opus-4-8",
    )
    p = list_pending(tmp_path / "proposals")[0]
    assert p["model"] == "claude-opus-4-8"


def test_create_proposal_model_defaults_to_empty(tmp_path):
    create_proposal(
        WIKI_PAGE, "2026-06-24   note", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
    )
    p = list_pending(tmp_path / "proposals")[0]
    assert p["model"] == ""


def test_diff_shows_appended_line(tmp_path):
    seed_repo(tmp_path)
    create_proposal(
        WIKI_PAGE, "2026-06-24   new note", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
    )
    proposal = list_pending(tmp_path / "proposals")[0]
    diff = diff_for(proposal, tmp_path)
    assert "+2026-06-24   new note" in diff


def test_approve_creates_branch_commit_and_appends(tmp_path):
    seed_repo(tmp_path)
    create_proposal(
        WIKI_PAGE, "2026-06-24   tighten 2-vs-3", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
    )
    proposal = list_pending(tmp_path / "proposals")[0]
    result = approve(proposal, tmp_path)

    assert result["branch"] == f"proposal/{proposal['id']}"
    assert result["sha"]
    assert result["pr_url"] is None

    branches = subprocess.run(
        ["git", "-C", str(tmp_path), "branch", "--list", result["branch"]],
        capture_output=True, text=True,
    ).stdout
    assert proposal["id"] in branches

    body = (tmp_path / WIKI_PAGE).read_text()
    assert "2026-06-24   tighten 2-vs-3" in body
    lines = body.splitlines()
    cal = lines.index("## Calibration notes")
    assert "2026-06-24   tighten 2-vs-3" in lines[cal:]

    # moved from pending to applied
    assert list_pending(tmp_path / "proposals") == []
    assert (tmp_path / "proposals" / "applied" / f"{proposal['id']}.json").exists()


def test_approve_unknown_section_raises(tmp_path):
    seed_repo(tmp_path)
    create_proposal(
        WIKI_PAGE, "x", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
        section="Nonexistent",
    )
    proposal = list_pending(tmp_path / "proposals")[0]
    with pytest.raises(ProposalError):
        approve(proposal, tmp_path)


def test_reject_moves_file(tmp_path):
    create_proposal(
        WIKI_PAGE, "2026-06-24   note", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
    )
    proposal = list_pending(tmp_path / "proposals")[0]
    dest = reject(proposal, tmp_path / "proposals")
    assert dest.exists()
    assert dest.parent.name == "rejected"
    assert list_pending(tmp_path / "proposals") == []


# The real wiki pages annotate the header as "## Calibration notes   (learned — newest first)";
# the section match must resolve it, not just the bare "## Calibration notes".
ANNOTATED_BODY = """# Correctness

## Calibration notes   (learned — newest first)

2026-06-01   first note
"""


def test_approve_matches_annotated_section_header(tmp_path):
    page = tmp_path / WIKI_PAGE
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(ANNOTATED_BODY)
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@e.com",
         "commit", "-q", "-m", "seed"],
        check=True,
    )
    create_proposal(
        WIKI_PAGE, "2026-06-24   explicit signal-pattern link required for a 3", "r", "override",
        tmp_path / "proposals", created="2026-06-24T10:00:00",
    )
    proposal = list_pending(tmp_path / "proposals")[0]
    approve(proposal, tmp_path)
    body = (tmp_path / WIKI_PAGE).read_text()
    assert "2026-06-24   explicit signal-pattern link required for a 3" in body


# The shipped and scaffolded pages start with a placeholder line under the header and say
# "newest first"; cell pages may have no calibration section at all.
PLACEHOLDER_BODY = """# Checks

## Signs of weak work
- No check

## Calibration notes (newest first)
_None yet. Approved proposals are added here, newest first._
"""


def _calibration_lines(body):
    lines = body.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("## Calibration notes"))
    return [l for l in lines[start + 1:] if l.strip()]


def test_first_note_replaces_placeholder():
    body = _append_under_section(PLACEHOLDER_BODY, "Calibration notes", "2026-12-01   first")
    assert "_None yet" not in body
    assert _calibration_lines(body) == ["2026-12-01   first"]


def test_newer_note_goes_on_top():
    body = _append_under_section(PLACEHOLDER_BODY, "Calibration notes", "2026-12-01   first")
    body = _append_under_section(body, "Calibration notes", "2026-12-02   second")
    assert _calibration_lines(body) == ["2026-12-02   second", "2026-12-01   first"]


def test_missing_calibration_section_is_created():
    body = _append_under_section("# Cell\n\n## Typical gaps\n- x\n", "Calibration notes", "2026-12-01   new")
    assert body.endswith("## Calibration notes (newest first)\n2026-12-01   new\n")
    assert "## Typical gaps\n- x\n" in body


def test_diff_shows_line_where_approve_puts_it(tmp_path):
    page = tmp_path / WIKI_PAGE
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(PLACEHOLDER_BODY)
    create_proposal(
        WIKI_PAGE, "2026-12-01   first", "r", "override",
        tmp_path / "proposals", created="2026-12-01T10:00:00",
    )
    diff = diff_for(list_pending(tmp_path / "proposals")[0], tmp_path)
    assert "-_None yet. Approved proposals are added here, newest first._" in diff
    assert "+2026-12-01   first" in diff


def test_mid_page_section_keeps_one_blank_before_next_heading():
    page = "# C\n\n## Calibration notes (newest first)\n_None yet. x._\n\n## Typical gaps\n- y\n"
    body = _append_under_section(page, "Calibration notes", "2026-12-01   new")
    assert "## Calibration notes (newest first)\n2026-12-01   new\n\n## Typical gaps\n- y\n" in body


def test_first_note_on_uncalibrated_cell_drops_the_no_calibration_sentence():
    page = "# Cell\n\nNo calibration yet — grade against the levels in [[COR]].\n"
    body = _append_under_section(page, "Calibration notes", "2026-12-01   new")
    assert "calibration yet" not in body
    assert body.endswith("## Calibration notes (newest first)\n2026-12-01   new\n")
