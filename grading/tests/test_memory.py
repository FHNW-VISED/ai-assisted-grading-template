"""Tests for the derived student-memory knowledge graph (generated/memory/)."""
from pathlib import Path

from grading.memory import add_note, build_memory


def rec(student, task, criterion, batch, score):
    return {
        "student": student,
        "task": task,
        "criterion": criterion,
        "batch": batch,
        "score": score,
        "feedback": "",
        "agent": "claude-code",
        "model": "claude-opus-4-8",
        "wiki_version": "seed",
    }


COURSE = "DEMO"


def small_records():
    return [
        rec("alice", "task1", "COR", "2026-01-01T09-00-00", 1),
        rec("alice", "task1", "COR", "2026-02-01T09-00-00", 3),  # up
        rec("alice", "task1", "CODE", "2026-01-01T09-00-00", 2),
        rec("bob", "task1", "COR", "2026-02-01T09-00-00", 2),
    ]


def test_builds_student_and_task_pages_with_wikilinks(tmp_path):
    memory_dir = tmp_path / "memory"
    notes_path = tmp_path / "notes.jsonl"
    build_memory(small_records(), memory_dir, notes_path, course=COURSE)

    alice = (memory_dir / "students" / "alice.md").read_text()
    assert "[[DEMO]]" in alice
    assert "[[task1]]" in alice
    # per-(task,criterion) trajectory arrow + trend
    assert "1 → 3" in alice
    assert "up" in alice

    task_page = (memory_dir / "tasks" / "task1.md").read_text()
    assert "[[alice]]" in task_page
    assert "[[bob]]" in task_page


def test_rebuild_is_idempotent(tmp_path):
    memory_dir = tmp_path / "memory"
    notes_path = tmp_path / "notes.jsonl"
    records = small_records()
    build_memory(records, memory_dir, notes_path, course=COURSE)
    first = {p.relative_to(memory_dir): p.read_bytes() for p in memory_dir.rglob("*.md")}

    import shutil
    shutil.rmtree(memory_dir)
    build_memory(records, memory_dir, notes_path, course=COURSE)
    second = {p.relative_to(memory_dir): p.read_bytes() for p in memory_dir.rglob("*.md")}

    assert first == second


def test_profile_notes_survive_rebuild_with_source_stamp(tmp_path):
    memory_dir = tmp_path / "memory"
    notes_path = tmp_path / "notes.jsonl"
    records = small_records()
    build_memory(records, memory_dir, notes_path, course=COURSE)

    add_note(
        notes_path,
        student="alice",
        source="2026-02-01T09-00-00/task1/COR",
        note="States choices without justifying them.",
    )
    build_memory(records, memory_dir, notes_path, course=COURSE)

    alice = (memory_dir / "students" / "alice.md").read_text()
    assert "## Profile notes" in alice
    assert "States choices without justifying them." in alice
    assert "2026-02-01T09-00-00/task1/COR" in alice

    # rebuild from scratch: note is re-injected from the tracked notes file
    import shutil
    shutil.rmtree(memory_dir)
    build_memory(records, memory_dir, notes_path, course=COURSE)
    alice = (memory_dir / "students" / "alice.md").read_text()
    assert "States choices without justifying them." in alice
    assert "2026-02-01T09-00-00/task1/COR" in alice
