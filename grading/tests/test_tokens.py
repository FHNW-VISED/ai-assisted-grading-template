"""Unit tests for token-cost parsing/summarising plus an end-to-end cmd_tokens run."""
import json
from types import SimpleNamespace

from grading.tokens import (
    count_cells_in_batch,
    format_report,
    latest_batch,
    parse_rollout,
    per_cell,
    report_row,
    summarize,
)


def _event_line(*, total, secondary_pct, primary_pct):
    return json.dumps(
        {
            "timestamp": "2026-06-25T09:15:00.553Z",
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": total,
                        "cached_input_tokens": total // 2,
                        "output_tokens": total // 10,
                        "reasoning_output_tokens": total // 100,
                        "total_tokens": total * 2,
                    },
                    "last_token_usage": {"total_tokens": total},
                    "model_context_window": 258400,
                },
                "rate_limits": {
                    "primary": {"used_percent": primary_pct, "window_minutes": 300, "resets_at": 1},
                    "secondary": {"used_percent": secondary_pct, "window_minutes": 10080, "resets_at": 2},
                },
            },
        }
    )


ROLLOUT = "\n".join(
    [
        json.dumps({"timestamp": "t", "type": "session_meta", "payload": {"type": "session_meta"}}),
        _event_line(total=1000, secondary_pct=2.0, primary_pct=1.0),
        json.dumps({"type": "response_item", "payload": {"type": "message"}}),
        _event_line(total=5000, secondary_pct=12.0, primary_pct=5.0),
        "this is not json {{{",
    ]
)


def test_parse_rollout_keeps_only_token_count_events_in_order():
    events = parse_rollout(ROLLOUT)
    assert len(events) == 2
    assert events[0]["input"] == 1000
    assert events[0]["secondary_pct"] == 2.0
    assert events[0]["primary_pct"] == 1.0
    assert events[1]["input"] == 5000
    assert events[1]["cached_input"] == 2500
    assert events[1]["output"] == 500
    assert events[1]["reasoning"] == 50
    assert events[1]["total"] == 10000
    assert events[1]["secondary_pct"] == 12.0


def test_summarize_uses_last_event_tokens_and_pct_deltas():
    summary = summarize(parse_rollout(ROLLOUT))
    assert summary["input"] == 5000
    assert summary["total"] == 10000
    assert summary["secondary_pct_delta"] == 10.0
    assert summary["primary_pct_delta"] == 4.0
    assert summary["secondary_pct_end"] == 12.0
    assert summary["primary_pct_end"] == 5.0


def test_summarize_empty():
    assert summarize([]) == {}


def test_summarize_single_event_has_zero_deltas():
    text = _event_line(total=4000, secondary_pct=7.0, primary_pct=3.0)
    summary = summarize(parse_rollout(text))
    assert summary["total"] == 8000
    assert summary["secondary_pct_delta"] == 0.0
    assert summary["primary_pct_delta"] == 0.0
    assert summary["secondary_pct_end"] == 7.0


def test_summarize_clamps_negative_delta_on_reset():
    text = "\n".join(
        [
            _event_line(total=1000, secondary_pct=90.0, primary_pct=80.0),
            _event_line(total=2000, secondary_pct=5.0, primary_pct=3.0),
        ]
    )
    summary = summarize(parse_rollout(text))
    assert summary["secondary_pct_delta"] == 0.0
    assert summary["primary_pct_delta"] == 0.0
    assert summary["secondary_pct_end"] == 5.0


def test_per_cell_divides_and_guards_zero():
    summary = summarize(parse_rollout(ROLLOUT))
    pc = per_cell(summary, 5)
    assert pc["tokens_per_cell"] == 2000
    assert pc["secondary_pct_per_cell"] == 2.0
    assert pc["primary_pct_per_cell"] == 0.8
    assert per_cell(summary, 0) == {}
    assert per_cell({}, 5) == {}


def test_latest_batch_and_count():
    records = [
        {"batch": "2026-07-01T10-00-00", "student": "a"},
        {"batch": "2026-07-06T09-00-00", "student": "a"},
        {"batch": "2026-07-06T09-00-00", "student": "b"},
    ]
    assert latest_batch(records) == "2026-07-06T09-00-00"
    assert count_cells_in_batch(records, "2026-07-06T09-00-00") == 2
    assert count_cells_in_batch(records, "nope") == 0
    assert latest_batch([]) is None


def test_format_report_leads_with_percent_of_plan():
    summary = summarize(parse_rollout(ROLLOUT))
    report = format_report(summary, 5, "2026-07-06T09-00-00", "rollout-x")
    assert "7-day" in report
    assert "10.0" in report  # secondary delta headline
    assert "5 cells" in report


def test_format_report_empty_is_graceful():
    report = format_report({}, 0, None, "rollout-x")
    assert "no token events" in report.lower()


def test_report_row_is_flat_json_serialisable():
    summary = summarize(parse_rollout(ROLLOUT))
    row = report_row(summary, 5, "2026-07-06T09-00-00", "rollout-x")
    round_tripped = json.loads(json.dumps(row))
    assert round_tripped["session_name"] == "rollout-x"
    assert round_tripped["batch"] == "2026-07-06T09-00-00"
    assert round_tripped["cells"] == 5
    assert round_tripped["secondary_pct_delta"] == 10.0
    assert round_tripped["total"] == 10000


def test_cmd_tokens_end_to_end(tmp_path, capsys):
    from grading.cli import cmd_tokens
    from grading.records import write_record

    sessions_root = tmp_path / "sessions"
    day = sessions_root / "2026" / "07" / "06"
    day.mkdir(parents=True)
    (day / "rollout-2026-07-06T09-15-00-abc.jsonl").write_text(ROLLOUT)

    records_dir = tmp_path / "records"
    batch = "2026-07-06T09-00-00"
    for comp in ("COR", "CODE"):
        write_record(
            {
                "student": "demo-a", "assignment": "assignment-x", "task": "t1", "criterion": comp,
                "batch": batch, "score": 2, "feedback": "fb",
                "agent": "claude-code", "model": "", "wiki_version": "x",
            },
            records_dir,
        )

    config = SimpleNamespace(paths={"records": "records/"})
    args = SimpleNamespace(session=None, batch=None, sessions_root=str(sessions_root))

    cmd_tokens(args, config, tmp_path)

    out = capsys.readouterr().out
    assert "7-day" in out
    assert "10.0" in out
    assert "2 cells" in out

    log = tmp_path / "generated" / "token-reports.jsonl"
    assert log.exists()
    lines = [line for line in log.read_text().splitlines() if line.strip()]
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["cells"] == 2
    assert row["batch"] == batch
    assert "at" in row


def test_cmd_tokens_no_rollout_exits(tmp_path):
    import pytest

    from grading.cli import cmd_tokens

    config = SimpleNamespace(paths={"records": "records/"})
    args = SimpleNamespace(
        session=None, batch=None, sessions_root=str(tmp_path / "empty")
    )
    with pytest.raises(SystemExit) as exc:
        cmd_tokens(args, config, tmp_path)
    assert exc.value.code == 1
