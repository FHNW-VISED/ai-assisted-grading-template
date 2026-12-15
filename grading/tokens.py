"""Token-cost diagnostics over a Codex rollout log.

Codex writes per-session rollouts at ~/.codex/sessions/YYYY/MM/COR/rollout-*.jsonl. Each turn
emits a `token_count` event whose `info.total_token_usage` is cumulative over the session and
whose `rate_limits.{primary,secondary}.used_percent` are *global* plan-usage figures (primary =
5h window, secondary = 7-day window). A run's cost is the last event's cumulative tokens plus the
used_percent delta between the first and last event. Pure functions only; the two filesystem
readers are thin and side-effect free apart from reading.
"""

import json
from pathlib import Path


def parse_rollout(text: str) -> list[dict]:
    events: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = obj.get("payload")
        if not isinstance(payload, dict) or payload.get("type") != "token_count":
            continue
        info = payload.get("info", {})
        usage = info.get("total_token_usage", {})
        limits = payload.get("rate_limits", {})
        primary = limits.get("primary", {})
        secondary = limits.get("secondary", {})
        events.append(
            {
                "input": usage.get("input_tokens", 0),
                "cached_input": usage.get("cached_input_tokens", 0),
                "output": usage.get("output_tokens", 0),
                "reasoning": usage.get("reasoning_output_tokens", 0),
                "total": usage.get("total_tokens", 0),
                "primary_pct": primary.get("used_percent", 0.0),
                "secondary_pct": secondary.get("used_percent", 0.0),
            }
        )
    return events


def summarize(events: list[dict]) -> dict:
    if not events:
        return {}
    first, last = events[0], events[-1]
    return {
        "input": last["input"],
        "cached_input": last["cached_input"],
        "output": last["output"],
        "reasoning": last["reasoning"],
        "total": last["total"],
        "primary_pct_delta": max(0.0, last["primary_pct"] - first["primary_pct"]),
        "secondary_pct_delta": max(0.0, last["secondary_pct"] - first["secondary_pct"]),
        "primary_pct_end": last["primary_pct"],
        "secondary_pct_end": last["secondary_pct"],
    }


def per_cell(summary: dict, cells: int) -> dict:
    if cells <= 0 or not summary:
        return {}
    return {
        "tokens_per_cell": summary["total"] / cells,
        "primary_pct_per_cell": summary["primary_pct_delta"] / cells,
        "secondary_pct_per_cell": summary["secondary_pct_delta"] / cells,
    }


def latest_batch(records: list[dict]) -> str | None:
    batches = [r["batch"] for r in records if r.get("batch")]
    return max(batches) if batches else None


def count_cells_in_batch(records: list[dict], batch: str) -> int:
    return sum(1 for r in records if r.get("batch") == batch)


def format_report(summary: dict, cells: int, batch: str | None, session_name: str) -> str:
    if not summary:
        return f"Token report — session {session_name}\n  no token events found in rollout."

    lines = [
        f"Token report — session {session_name}"
        + (f" · batch {batch}" if batch else ""),
        (
            f"  plan usage: 7-day +{summary['secondary_pct_delta']:.1f}% "
            f"(now {summary['secondary_pct_end']:.1f}%), "
            f"5h +{summary['primary_pct_delta']:.1f}% "
            f"(now {summary['primary_pct_end']:.1f}%)"
        ),
        (
            f"  tokens: {summary['total']:,} total "
            f"(input {summary['input']:,} / cached {summary['cached_input']:,} / "
            f"output {summary['output']:,} / reasoning {summary['reasoning']:,})"
        ),
        f"  {cells} cells graded",
    ]

    pc = per_cell(summary, cells)
    if pc:
        lines.append(
            f"  per cell: {pc['tokens_per_cell']:,.0f} tokens, "
            f"7-day +{pc['secondary_pct_per_cell']:.2f}%, "
            f"5h +{pc['primary_pct_per_cell']:.2f}%"
        )
    return "\n".join(lines)


def report_row(summary: dict, cells: int, batch: str | None, session_name: str) -> dict:
    pc = per_cell(summary, cells)
    return {
        "session_name": session_name,
        "batch": batch,
        "cells": cells,
        "input": summary.get("input"),
        "cached_input": summary.get("cached_input"),
        "output": summary.get("output"),
        "reasoning": summary.get("reasoning"),
        "total": summary.get("total"),
        "primary_pct_delta": summary.get("primary_pct_delta"),
        "secondary_pct_delta": summary.get("secondary_pct_delta"),
        "primary_pct_end": summary.get("primary_pct_end"),
        "secondary_pct_end": summary.get("secondary_pct_end"),
        "tokens_per_cell": pc.get("tokens_per_cell"),
        "primary_pct_per_cell": pc.get("primary_pct_per_cell"),
        "secondary_pct_per_cell": pc.get("secondary_pct_per_cell"),
    }


def find_latest_rollout(sessions_root: Path) -> Path | None:
    """Newest rollout under the YYYY/MM/COR tree. Filenames embed an ISO timestamp that sorts
    lexicographically, so the lexicographic max over the recursive glob is the newest."""
    sessions_root = Path(sessions_root)
    if not sessions_root.exists():
        return None
    rollouts = list(sessions_root.rglob("rollout-*.jsonl"))
    return max(rollouts, key=lambda p: p.name) if rollouts else None
