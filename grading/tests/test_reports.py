from grading.reports import comparison, comparison_task, trajectory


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


def test_trajectory_trend_classification():
    records = [
        rec("alice", "task1", "COR", "2026-01-01T09-00-00", 1),
        rec("alice", "task1", "COR", "2026-02-01T09-00-00", 3),  # up
        rec("alice", "task1", "REA", "2026-01-01T09-00-00", 2),
        rec("alice", "task1", "REA", "2026-02-01T09-00-00", 2),  # flat
        rec("alice", "task1", "CODE", "2026-01-01T09-00-00", 3),
        rec("alice", "task1", "CODE", "2026-02-01T09-00-00", 1),  # down
    ]
    md = trajectory(records, "alice")
    assert "| task1 | COR | 1 → 3 | up |" in md
    assert "| task1 | REA | 2 → 2 | flat |" in md
    assert "| task1 | CODE | 3 → 1 | down |" in md
    assert "Across tasks" in md


def test_trajectory_across_tasks_uses_latest():
    records = [
        rec("alice", "task1", "COR", "2026-01-01T09-00-00", 1),
        rec("alice", "task1", "COR", "2026-02-01T09-00-00", 2),
        rec("alice", "task2", "COR", "2026-03-01T09-00-00", 3),
    ]
    md = trajectory(records, "alice")
    # across-task row shows latest task1 (2) and task2 (3), trend up
    assert "| COR | 2 | 3 | up |" in md


def test_trajectory_empty():
    md = trajectory([], "ghost")
    assert "No records" in md


def test_comparison_orders_high_to_low_latest_batch():
    records = [
        rec("alice", "task1", "COR", "2026-01-01T09-00-00", 1),
        rec("alice", "task1", "COR", "2026-02-01T09-00-00", 3),  # latest = 3
        rec("bob", "task1", "COR", "2026-02-01T09-00-00", 2),
        rec("carol", "task1", "COR", "2026-02-01T09-00-00", 3),
    ]
    md = comparison(records, "task1", "COR")
    rows = [line for line in md.splitlines() if line.startswith("| ") and "Student" not in line and "---" not in line]
    students = [r.split("|")[1].strip() for r in rows]
    assert students == ["alice", "carol", "bob"]


def test_comparison_empty():
    md = comparison([], "task1", "COR")
    assert "No records" in md


def test_comparison_task_builds_student_by_criterion_table():
    records = [
        rec("alice", "task1", "COR", "2026-01-01T09-00-00", 1),
        rec("alice", "task1", "COR", "2026-02-01T09-00-00", 3),  # latest 3
        rec("alice", "task1", "CODE", "2026-02-01T09-00-00", 2),
        rec("bob", "task1", "COR", "2026-02-01T09-00-00", 2),
        # bob has no CODE record for task1
        rec("alice", "task2", "COR", "2026-02-01T09-00-00", 0),  # other task, ignored
    ]
    md = comparison_task(records, "task1")
    assert "# Comparison — task1 (all criteria)" in md
    # header lists the criteria present for the task, sorted
    assert "| Student | CODE | COR |" in md
    # alice's latest CODE is 2, COR is 3
    assert "| alice | 2 | 3 |" in md
    # bob has a gap for CODE and COR 2
    assert "| bob | - | 2 |" in md
    # task2 record did not leak in
    assert " 0 " not in md


def test_comparison_task_empty():
    md = comparison_task([], "task1")
    assert "No records" in md
