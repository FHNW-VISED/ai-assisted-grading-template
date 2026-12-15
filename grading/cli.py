"""Thin argparse boundary over the grading helpers. Plumbing only; the agent does the judgment.

Run as `uv run python -m grading.cli <subcommand> ...`. Each subcommand parses args,
reads paths from config.json, calls one helper, and prints. Boundary error handling only.
"""

import argparse
import io
import json
import logging
import os
import subprocess
import sys
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

from grading.config import ConfigError, enumerate_cells, load_config
from grading.coverage import build_coverage
from grading.excel import export_student
from grading.manifest import SUBMISSION_PATTERNS, SubmissionFileError, resolve_submission_file
from grading.memory import add_note, build_memory
from grading.oral import OralError, read_oral, write_oral
from grading.preprocess import extract_section, strip_base64_images, truncate_outputs
from grading.proposals import (
    approve,
    create_proposal,
    diff_for,
    list_pending,
    reject,
)
from grading.records import latest_by_cell, read_records, write_record
from grading.reports import comparison, comparison_task, trajectory
from grading.swissai import (
    SwissAIError,
    fetch_catalogue,
    grade_cell,
    pick_model,
    settings_from_env,
)
from grading.scaffold import scaffold_wiki
from grading.setup import SetupError, course_tree, read_document, remove_demo, submission_text
from grading.workbook import build_workbook
from grading.tokens import (
    count_cells_in_batch,
    find_latest_rollout,
    format_report,
    latest_batch,
    parse_rollout,
    per_cell,
    report_row,
    summarize,
)


def _repo_root(config_path: Path) -> Path:
    return config_path.resolve().parent


def _wiki_version(repo_root: Path, wiki_path: str = "wiki/") -> str:
    """Tree hash of the wiki/ subtree at HEAD, so the stamp is stable across non-wiki commits.

    Reflects the last *committed* wiki, not uncommitted edits — commit wiki changes before grading.
    """
    subtree = wiki_path.rstrip("/") or "wiki"
    result = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", f"HEAD:{subtree}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return "unknown"
    return result.stdout.strip() or "unknown"


def _resolve_students(arg: str, submissions_root: Path) -> list[str]:
    if arg == "all":
        return sorted(p.name for p in submissions_root.iterdir() if p.is_dir())
    return [s for s in arg.split(",") if s]


def _proposal_by_id(proposals_dir: Path, slug: str) -> dict:
    for proposal in list_pending(proposals_dir):
        if proposal["id"] == slug:
            return proposal
    print(f"error: no pending proposal with id {slug!r}", file=sys.stderr)
    raise SystemExit(1)


def cmd_enumerate(args, config, repo_root) -> None:
    submissions_root = repo_root / config.paths["submissions"]
    students = _resolve_students(args.students, submissions_root)
    cells = enumerate_cells(
        config,
        students,
        assignment=args.assignment,
        task=args.task,
        criterion=args.criterion,
        repo_root=repo_root,
    )
    valid_codes = {c.code for c in config.criteria}
    graded = latest_by_cell(repo_root / config.paths["records"])
    out = []
    for c in cells:
        submission_dir = repo_root / c.submission_dir
        try:
            sub_file, sub_mode = resolve_submission_file(
                submission_dir, c.criterion, valid_codes
            )
            sub_file_str = str(sub_file)
        except SubmissionFileError as exc:
            sub_file_str = None
            sub_mode = "error"
            logger.warning(
                "submission resolve failed for %s/%s/%s: %s",
                c.student,
                c.task,
                c.criterion,
                exc,
            )
        record = graded.get((c.student, c.assignment, c.task, c.criterion))
        out.append(
            {
                "student": c.student,
                "assignment": c.assignment,
                "assignment_title": c.assignment_title,
                "task": c.task,
                "task_name": c.task_name,
                "criterion": c.criterion,
                "criterion_name": c.criterion_name,
                "criterion_aliases": list(c.criterion_aliases),
                "section_names": list(config.section_names),
                "sheet": c.sheet,
                "criterion_page": c.criterion_page,
                "calibration_page": c.calibration_page,
                "task_page": c.task_page,
                "assignment_page": c.assignment_page,
                "submission_dir": str(submission_dir),
                "submission_file": sub_file_str,
                "submission_mode": sub_mode,
                "already_graded": record is not None,
                "latest_score": record["score"] if record else None,
                "latest_batch": record["batch"] if record else None,
                "score_min": config.score_range[0],
                "score_max": config.score_range[1],
            }
        )
    print(json.dumps(out, indent=2, ensure_ascii=False))


def cmd_new_batch(args, config, repo_root) -> None:
    print(datetime.now().strftime("%Y-%m-%dT%H-%M-%S"))


def cmd_write_record(args, config, repo_root) -> None:
    record = {
        "student": args.student,
        "assignment": args.assignment,
        "task": args.task,
        "criterion": args.criterion,
        "batch": args.batch,
        "score": args.score,
        "feedback": args.feedback,
        "agent": args.agent,
        "model": args.model,
        "wiki_version": _wiki_version(repo_root, config.paths["wiki"]),
    }
    if args.contested:
        record["contested"] = True
    if args.votes:
        record["votes"] = [int(v) for v in args.votes.split(",") if v.strip()]
    path = write_record(record, repo_root / config.paths["records"], config.score_range)
    print(str(path))


def cmd_write_oral(args, config, repo_root) -> None:
    suggestion = {
        "student": args.student,
        "assignment": args.assignment,
        "task": args.task,
        "main": args.main,
        "follow_ups": args.follow_up,
        "agent": args.agent,
        "model": args.model,
        "wiki_version": _wiki_version(repo_root, config.paths["wiki"]),
    }
    try:
        config.locate_task(args.task, args.assignment)
        path = write_oral(suggestion, repo_root / config.paths["oral"])
    except (ConfigError, OralError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(str(path))


def cmd_backend(args, config, repo_root) -> None:
    """Print the grading backend the professor configured, so the grade skill can branch on it."""
    print(_load_dotenv(repo_root).get("GRADING_BACKEND", "agent").strip() or "agent")


def cmd_grade_cell(args, config, repo_root) -> None:
    """Grade ONE cell on the Swiss AI platform and persist it. See ADR-0018.

    Failure is never fatal to a batch: it exits non-zero with a reason, and the grade skill
    falls back to grading that cell itself.
    """
    env = {**_load_dotenv(repo_root), **os.environ}
    try:
        settings = settings_from_env(env)
        model = pick_model(fetch_catalogue(settings), args.model or settings.model)
    except SwissAIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)

    cells = _enumerate_one(config, repo_root, args)
    if not cells:
        print(
            f"error: no cell for {args.student}/{args.task}/{args.criterion}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    try:
        verdict = grade_cell(cells[0], repo_root, settings, model)
    except SwissAIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)

    if args.dry_run:
        print(json.dumps(verdict, indent=2, ensure_ascii=False))
        return

    record = {
        "student": cells[0]["student"],
        "assignment": cells[0]["assignment"],
        "task": cells[0]["task"],
        "criterion": cells[0]["criterion"],
        "batch": args.batch,
        "score": verdict["score"],
        "feedback": verdict["feedback"],
        "agent": "swissai",
        "model": model,
        "wiki_version": _wiki_version(repo_root, config.paths["wiki"]),
    }
    if verdict["contested"]:
        record["contested"] = True
        record["votes"] = verdict["votes"]
    path = write_record(record, repo_root / config.paths["records"], config.score_range)
    print(
        json.dumps(
            {
                "record": str(path),
                "score": verdict["score"],
                "votes": verdict["votes"],
                "contested": verdict["contested"],
                "model": model,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


def _enumerate_one(config, repo_root, args) -> list[dict]:
    """Reuse `enumerate`'s own resolution so the Swiss AI path reads exactly what the agent reads."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        cmd_enumerate(
            argparse.Namespace(
                students=args.student,
                assignment=args.assignment,
                task=args.task,
                criterion=[args.criterion],
            ),
            config,
            repo_root,
        )
    return json.loads(buffer.getvalue())


def _load_dotenv(repo_root: Path) -> dict:
    """Read .env as plain KEY=VALUE. The professor edits this file; there is no shell to export it."""
    env_path = repo_root / ".env"
    if not env_path.exists():
        return {}
    values = {}
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def cmd_make_workbooks(args, config, repo_root) -> None:
    """Write a starter workbook per Assignment; never overwrite one unless --force."""
    templates_dir = repo_root / config.paths["templates"]
    templates_dir.mkdir(parents=True, exist_ok=True)
    for assignment in config.assignments:
        path = templates_dir / f"{assignment.workbook}.xlsx"
        if path.exists() and not args.force:
            print(f"kept {path} (already exists; pass --force to rebuild it)")
            continue
        build_workbook(config, assignment).save(path)
        print(f"wrote {path}")


def cmd_read_doc(args, config, repo_root) -> None:
    """Print the text of a professor's document (PDF, Word, Excel, ...). Needs no config.json."""
    try:
        print(read_document(args.file))
    except SetupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)


def cmd_show_course(args, config, repo_root) -> None:
    print(course_tree(config, repo_root))


def cmd_remove_demo(args, config, repo_root) -> None:
    try:
        removed = remove_demo(config, repo_root)
    except SetupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    for path in removed:
        shown = path.relative_to(repo_root) if path.is_relative_to(repo_root) else path
        print(f"removed {shown}")
    print(f"{len(removed)} demo item(s) removed")


def cmd_scaffold_wiki(args, config, repo_root) -> None:
    """Create a stub for every rubric page config.json implies; never touch an existing page."""
    created, kept = scaffold_wiki(config, repo_root)
    for path in created:
        print(f"created {path.relative_to(repo_root)}")
    print(f"{len(created)} page(s) created, {len(kept)} existing page(s) kept")


def cmd_export(args, config, repo_root) -> None:
    records = read_records(repo_root / config.paths["records"])
    submissions_root = repo_root / config.paths["submissions"]
    students = _resolve_students(args.student, submissions_root)
    templates_dir = repo_root / config.paths["templates"]
    out_dir = repo_root / config.paths["out"]
    oral = read_oral(repo_root / config.paths["oral"])
    for student in students:
        mine = [r for r in records if r["student"] == student]
        if not mine:
            print(f"error: no records for student {student!r}", file=sys.stderr)
            raise SystemExit(1)
        for path in export_student(mine, config, templates_dir, out_dir, oral):
            print(str(path))


def cmd_report(args, config, repo_root) -> None:
    records = read_records(repo_root / config.paths["records"])
    reports_dir = repo_root / config.paths["reports"]
    reports_dir.mkdir(parents=True, exist_ok=True)
    if args.kind == "trajectory":
        markdown = trajectory(records, args.student)
        out_path = reports_dir / f"trajectory-{args.student}.md"
    elif args.criterion:
        markdown = comparison(records, args.task, args.criterion)
        out_path = reports_dir / f"comparison-{args.task}-{args.criterion}.md"
    else:
        markdown = comparison_task(records, args.task)
        out_path = reports_dir / f"comparison-{args.task}.md"
    out_path.write_text(markdown)
    print(markdown)


def cmd_build_coverage(args, config, repo_root) -> None:
    students_dir = repo_root / config.paths["wiki"] / "students"
    written = build_coverage(
        repo_root / config.paths["submissions"], config, students_dir
    )
    for p in written:
        print(p)
    print(f"wrote {len(written)} student coverage note(s)")


def cmd_build_memory(args, config, repo_root) -> None:
    records = read_records(repo_root / config.paths["records"])
    memory_dir = repo_root / config.paths["memory"]
    notes_path = repo_root / config.paths["notes"]
    build_memory(records, memory_dir, notes_path, course=config.course)
    print(str(memory_dir))


def cmd_add_note(args, config, repo_root) -> None:
    source = f"{args.batch}/{args.task}/{args.criterion}"
    path = add_note(
        repo_root / config.paths["notes"],
        student=args.student,
        source=source,
        note=args.note,
    )
    print(str(path))


def cmd_scan_ambiguous(args, config, repo_root) -> None:
    submissions_root = repo_root / config.paths["submissions"]
    students = _resolve_students(args.students, submissions_root)
    cells = enumerate_cells(config, students, assignment=args.assignment, task=args.task, repo_root=repo_root)

    seen: set[str] = set()
    results = []
    for c in cells:
        submission_dir = repo_root / c.submission_dir
        key = str(submission_dir)
        if key in seen:
            continue
        seen.add(key)

        if not submission_dir.exists():
            continue
        if (submission_dir / "manifest.json").exists():
            continue

        files = sorted(
            p.name
            for pattern in SUBMISSION_PATTERNS
            for p in submission_dir.glob(pattern)
        )
        if len(files) <= 1:
            continue

        results.append(
            {
                "student": c.student,
                "assignment": c.assignment,
                "task": c.task,
                "dir": str(submission_dir),
                "files": files,
            }
        )

    print(json.dumps(results, indent=2, ensure_ascii=False))


def cmd_propose(args, config, repo_root) -> None:
    created = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    path = create_proposal(
        target_page=args.page,
        append_line=args.line,
        rationale=args.rationale,
        source=args.source,
        proposals_dir=repo_root / config.paths["proposals"],
        created=created,
        base_wiki_version=_wiki_version(repo_root, config.paths["wiki"]),
        model=args.model,
    )
    print(str(path))


def cmd_list_proposals(args, config, repo_root) -> None:
    print(
        json.dumps(
            list_pending(repo_root / config.paths["proposals"]),
            indent=2,
            ensure_ascii=False,
        )
    )


def cmd_diff(args, config, repo_root) -> None:
    proposal = _proposal_by_id(repo_root / config.paths["proposals"], args.id)
    print(diff_for(proposal, repo_root))


def cmd_approve(args, config, repo_root) -> None:
    proposal = _proposal_by_id(repo_root / config.paths["proposals"], args.id)
    result = approve(
        proposal,
        repo_root,
        remote=args.remote,
        proposals_subdir=config.paths["proposals"],
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


def cmd_reject(args, config, repo_root) -> None:
    proposal = _proposal_by_id(repo_root / config.paths["proposals"], args.id)
    dest = reject(proposal, repo_root / config.paths["proposals"])
    print(str(dest))


def cmd_preprocess(args, config, repo_root) -> None:
    path = Path(args.file)
    if not path.exists():
        print(f"error: no such file {args.file!r}", file=sys.stderr)
        raise SystemExit(1)
    text = submission_text(path)
    if args.criterion_name:
        aliases = next((c.heading_aliases for c in config.criteria if c.name == args.criterion_name), ())
        section = extract_section(text, args.criterion_name, aliases, config.section_names)
        if section is not None:
            text = section
    text = strip_base64_images(text)
    if args.max_chars is not None:
        text = truncate_outputs(text, max_chars=args.max_chars)
    print(text)


def cmd_tokens(args, config, repo_root) -> None:
    sessions_root = (
        Path(args.sessions_root)
        if args.sessions_root
        else Path.home() / ".codex" / "sessions"
    )
    rollout = Path(args.session) if args.session else find_latest_rollout(sessions_root)
    if rollout is None:
        print(f"error: no rollout found under {sessions_root}", file=sys.stderr)
        raise SystemExit(1)

    events = parse_rollout(rollout.read_text())
    records = read_records(repo_root / config.paths["records"])
    batch = args.batch or latest_batch(records)
    cells = count_cells_in_batch(records, batch) if batch else 0
    summary = summarize(events)

    print(format_report(summary, cells, batch, rollout.name))

    log_path = repo_root / "generated" / "token-reports.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    row = report_row(summary, cells, batch, rollout.name)
    row["at"] = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    with log_path.open("a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="grading.cli")
    parser.add_argument("--config", default="config.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("enumerate")
    p.add_argument("--students", required=True)
    p.add_argument("--assignment")
    p.add_argument("--task")
    p.add_argument("--criterion", nargs="+")
    p.set_defaults(func=cmd_enumerate)

    p = sub.add_parser("new-batch")
    p.set_defaults(func=cmd_new_batch)

    p = sub.add_parser("write-record")
    p.add_argument("--student", required=True)
    p.add_argument("--assignment", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--criterion", required=True)
    p.add_argument("--score", type=int, required=True)
    p.add_argument("--feedback", required=True)
    p.add_argument("--batch", required=True)
    p.add_argument("--agent", default="claude-code")
    p.add_argument("--model", default="")
    p.add_argument("--contested", action="store_true")
    p.add_argument("--votes", default="")
    p.set_defaults(func=cmd_write_record)

    p = sub.add_parser("write-oral")
    p.add_argument("--student", required=True)
    p.add_argument("--assignment", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--main", required=True)
    p.add_argument("--follow-up", action="append", default=[])
    p.add_argument("--agent", default="claude-code")
    p.add_argument("--model", default="")
    p.set_defaults(func=cmd_write_oral)

    p = sub.add_parser("backend")
    p.set_defaults(func=cmd_backend)

    p = sub.add_parser("grade-cell")
    p.add_argument("--student", required=True)
    p.add_argument("--assignment")
    p.add_argument("--task", required=True)
    p.add_argument("--criterion", required=True)
    p.add_argument("--batch", required=True)
    p.add_argument("--model", help="override the discovered model for this cell")
    p.add_argument("--dry-run", action="store_true", help="print the verdict, write no record")
    p.set_defaults(func=cmd_grade_cell)

    p = sub.add_parser("scaffold-wiki")
    p.set_defaults(func=cmd_scaffold_wiki)

    p = sub.add_parser("make-workbooks")
    p.add_argument("--force", action="store_true", help="rebuild workbooks that already exist")
    p.set_defaults(func=cmd_make_workbooks)

    p = sub.add_parser("export")
    p.add_argument("--student", required=True)
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("report")
    report_sub = p.add_subparsers(dest="kind", required=True)
    pt = report_sub.add_parser("trajectory")
    pt.add_argument("--student", required=True)
    pt.set_defaults(func=cmd_report)
    pc = report_sub.add_parser("comparison")
    pc.add_argument("--task", required=True)
    pc.add_argument("--criterion")  # omit for a whole-task student×criterion table
    pc.set_defaults(func=cmd_report)

    p = sub.add_parser("scan-ambiguous")
    p.add_argument("--students", required=True)
    p.add_argument("--assignment")
    p.add_argument("--task")
    p.set_defaults(func=cmd_scan_ambiguous)

    p = sub.add_parser("build-coverage")
    p.set_defaults(func=cmd_build_coverage)

    p = sub.add_parser("build-memory")
    p.set_defaults(func=cmd_build_memory)

    p = sub.add_parser("add-note")
    p.add_argument("--student", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--criterion", required=True)
    p.add_argument("--batch", required=True)
    p.add_argument("--note", required=True)
    p.set_defaults(func=cmd_add_note)

    p = sub.add_parser("propose")
    p.add_argument("--page", required=True)
    p.add_argument("--line", required=True)
    p.add_argument("--rationale", required=True)
    p.add_argument("--source", choices=["override", "agent"], required=True)
    p.add_argument("--model", default="")
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser("list-proposals")
    p.set_defaults(func=cmd_list_proposals)

    p = sub.add_parser("diff")
    p.add_argument("--id", required=True)
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("approve")
    p.add_argument("--id", required=True)
    p.add_argument("--remote", action="store_true")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("reject")
    p.add_argument("--id", required=True)
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("preprocess")
    p.add_argument("--file", required=True)
    p.add_argument("--criterion-name")
    p.add_argument("--max-chars", type=int)
    p.set_defaults(func=cmd_preprocess)

    p = sub.add_parser("read-doc", help="print the text of a syllabus, rubric or spreadsheet")
    p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_read_doc, needs_config=False)

    p = sub.add_parser("show-course", help="picture of the course in config.json")
    p.set_defaults(func=cmd_show_course)

    p = sub.add_parser("remove-demo", help="delete the demo course once your own config is in place")
    p.set_defaults(func=cmd_remove_demo)

    p = sub.add_parser("tokens")
    p.add_argument("--session")
    p.add_argument("--batch")
    p.add_argument("--sessions-root")
    p.set_defaults(func=cmd_tokens)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path = Path(args.config)
    if not getattr(args, "needs_config", True):
        args.func(args, None, Path.cwd())
        return
    try:
        config = load_config(config_path)
    except ConfigError as exc:
        print(f"error: {config_path}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    repo_root = _repo_root(config_path)
    args.func(args, config, repo_root)


if __name__ == "__main__":
    main()
