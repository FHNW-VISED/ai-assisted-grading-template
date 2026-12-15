"""Helpers for the `setup-course` skill, which turns a professor's course into config.json and a wiki.

- `read_document`: the text of a syllabus, rubric, assignment sheet or old grading spreadsheet, so
  the agent can draft the course from what the professor already has.
- `course_tree`: the course as a text picture, shown to the professor before anything is written
  and again at the end, with the rubric pages still to write.
- `remove_demo`: deletes the made-up demo course once the professor's own config.json is in place.
"""
import html
import json
import re
import shutil
import zipfile
from pathlib import Path

from openpyxl import load_workbook

from grading.config import Config, cell_pages
from grading.memory import build_memory
from grading.scaffold import PHILOSOPHY
from grading.preprocess import notebook_text
from grading.records import RecordError, read_records

TEXT_SUFFIXES = {".md", ".txt", ".csv", ".tsv", ".json", ".py", ".tex", ".rst"}

DEMO_COURSE = "DEMO"
DEMO_STUDENTS = ("demo-a", "demo-b", "demo-c")
DEMO_ASSIGNMENT = "lab1"
DEMO_TASKS = ("cleaning", "regression")
DEMO_CODES = ("COR", "REA", "CODE", "PRES")
DEMO_WORKBOOK = "demo_lab1"
DEMO_CRITERIA = ("Correctness", "Reasoning", "Code Quality", "Presentation")
# Every wiki page of the demo carries `demo: true` in its frontmatter; remove-demo deletes exactly those.
DEMO_MARK = re.compile(r"\A---\n(?:.*\n)*?demo:\s*true\s*\n(?:.*\n)*?---\n")


class SetupError(ValueError):
    """Raised when a document cannot be read or the demo cannot be removed safely."""


def submission_text(path) -> str:
    """A submission as text for grading: notebooks as markdown, Word/PDF/PowerPoint as their text."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".docx", ".pdf", ".pptx"):
        return read_document(path)
    text = path.read_text(errors="ignore")
    return notebook_text(text) if suffix == ".ipynb" else text


# ── reading the professor's documents ──────────────────────────────────────────

def read_document(path) -> str:
    path = Path(path)
    if not path.exists():
        raise SetupError(f"file not found: {path}")
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        return path.read_text(errors="replace")
    if suffix in (".html", ".htm"):
        return _html_text(path.read_text(errors="replace"))
    if suffix == ".ipynb":
        return notebook_text(path.read_text(errors="replace"))
    if suffix in (".xlsx", ".xlsm"):
        return _spreadsheet_text(path)
    if suffix == ".docx":
        return _docx_text(path)
    if suffix == ".pptx":
        return _pptx_text(path)
    if suffix == ".pdf":
        return _pdf_text(path)
    raise SetupError(
        f"cannot read {path.name}: supported are PDF, Word (.docx), PowerPoint (.pptx), Excel "
        "(.xlsx), HTML, notebooks and plain text. Save other formats as PDF first."
    )


def _spreadsheet_text(path: Path) -> str:
    wb = load_workbook(path)  # formulas kept: weights and grading rules live in them
    parts = []
    for ws in wb.worksheets:
        parts.append(f"## Sheet: {ws.title}")
        for row in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v) for v in row]
            while cells and cells[-1] == "":
                cells.pop()
            if cells:
                parts.append("\t".join(cells))
        parts.append("")
    return "\n".join(parts)


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_text(path: Path) -> str:
    import xml.etree.ElementTree as ET

    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(f"{_W}body")
    lines = []
    for block in body if body is not None else []:
        if block.tag == f"{_W}p":
            lines.append(_runs(block))
        elif block.tag == f"{_W}tbl":
            for tr in block.iter(f"{_W}tr"):
                cells = [" ".join(_runs(p) for p in tc.iter(f"{_W}p")).strip() for tc in tr.iter(f"{_W}tc")]
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def _runs(paragraph) -> str:
    return "".join(t.text or "" for t in paragraph.iter(f"{_W}t"))


def _pptx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        slides = sorted(
            (n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()),
        )
        parts = []
        for i, name in enumerate(slides, start=1):
            texts = re.findall(r"<a:t>([^<]*)</a:t>", z.read(name).decode("utf-8", "replace"))
            parts.append(f"## Slide {i}\n" + "\n".join(html.unescape(t) for t in texts))
    return "\n\n".join(parts)


def _pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    return "\n\n".join(
        f"## Page {i}\n{(page.extract_text() or '').strip()}" for i, page in enumerate(reader.pages, start=1)
    )


def _html_text(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", text)
    # Tables: one line per row, cells joined with " | " as in Word tables. Closing </td> and </tr>
    # are optional in HTML, so rows and cells are found by their opening tags.
    text = re.sub(r"(?i)\s+(?=</?(?:t[dhr]|table)\b)", "", text)
    text = re.sub(r"(?i)<tr\b[^>]*>", "\n", text)
    text = re.sub(r"(?i)<t[dh]\b[^>]*>", "\x1f", text)
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|tr|table)>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"(?m)^[ \t]*\x1f", "", text).replace("\x1f", " | ")
    return html.unescape(text)


# ── the course as a picture ────────────────────────────────────────────────────

def course_tree(config: Config, repo_root) -> str:
    repo_root = Path(repo_root)
    scale = " · ".join(f"{k} {v}" for k, v in sorted(config.scale.items(), key=lambda kv: int(kv[0])))
    low, high = config.score_range
    lines = [
        f"Course: {config.course}",
        f"Scale: {low}–{high}  ({scale})",
        "Criteria: " + " · ".join(f"{c.code} {c.name}" for c in config.criteria),
        f"Feedback language: {config.feedback_language}",
        "",
    ]
    pages: list[str] = ["wiki/Philosophy.md", *(f"wiki/criteria/{c.name}.md" for c in config.criteria)]
    cells = 0
    for assignment in config.assignments:
        workbook = Path(config.paths.get("templates", "templates/")) / f"{assignment.workbook}.xlsx"
        mark = "✓" if (repo_root / workbook).exists() else "not made yet"
        oral = "yes" if assignment.oral_exam else "no"
        lines.append(f"{assignment.title}   [{assignment.id}]   workbook {workbook} ({mark}),"
                     f" oral exam: {oral}")
        for i, task in enumerate(assignment.tasks):
            last = i == len(assignment.tasks) - 1
            branch, cont = ("└─", "   ") if last else ("├─", "│  ")
            lines.append(f"{branch} {task.name}   [{task.id}]   sheet \"{task.sheet}\"   "
                         f"criteria {' '.join(task.criteria)}")
            lines.append(f"{cont}   hand-in: {config.paths.get('submissions', 'submissions/')}"
                         f"<student>/{assignment.id}/{task.id}/")
            cells += len(task.criteria)
            for code in task.criteria:
                paths = cell_pages(assignment, task, config.criterion(code))
                pages += [paths["assignment_page"], paths["task_page"], paths["calibration_page"]]
        lines.append("")
    lines.append(f"{cells} cells per student (one score and one feedback text each).")

    unique = list(dict.fromkeys(pages))
    missing = [p for p in unique if not (repo_root / p).exists()]
    todo = [p for p in unique if (repo_root / p).exists() and "TODO" in (repo_root / p).read_text()]
    lines.append(f"Rubric pages: {len(unique) - len(missing) - len(todo)} of {len(unique)} written.")
    if missing:
        lines.append(f"Not created yet ({len(missing)}): run scaffold-wiki.")
    if todo:
        lines.append(f"Pages still to write ({len(todo)}, they contain TODO):")
        lines += [f"  {p}" for p in todo]
    return "\n".join(lines)


# ── removing the demo ──────────────────────────────────────────────────────────

def _under(repo_root: Path, path: str) -> Path:
    """A path from config.json: absolute ones (a university drive) as they are, others under the repo."""
    return repo_root / path  # pathlib keeps an absolute right-hand side as it is


def remove_demo(config: Config, repo_root) -> list[Path]:
    """Delete the demo course: its students, its workbook and every wiki page marked `demo: true`.

    Also clears what grading the demo left behind, if the professor tried it first: the demo
    students' coverage notes, oral questions, notes and reports (reports are rebuilt with
    `report`), calibration proposals for demo pages, and the student memory, rebuilt from the
    records that remain. Run it before `scaffold-wiki`, so a criterion or task that shares a name
    with the demo gets a fresh page instead of the demo's text. Returns what went.

    Everything that could stop it half way (a broken record, a dangerous path) is checked
    before the first file is deleted.
    """
    if config.course == DEMO_COURSE:
        raise SetupError(
            "config.json still describes the demo course; write your own config.json first, "
            "then remove the demo"
        )
    repo_root = Path(repo_root)
    paths = config.paths
    used_workbooks = {a.workbook for a in config.assignments}
    submissions = _under(repo_root, paths.get("submissions", "submissions/"))
    records = _under(repo_root, paths.get("records", "generated/records/"))
    out = _under(repo_root, paths.get("out", "generated/out/"))
    oral = _under(repo_root, paths.get("oral", "generated/oral/"))
    reports = _under(repo_root, paths.get("reports", "generated/reports/"))
    proposals = _under(repo_root, paths.get("proposals", "generated/proposals/"))
    notes = _under(repo_root, paths.get("notes", "generated/notes/profile-notes.jsonl"))
    memory = _under(repo_root, paths.get("memory", "generated/memory/"))
    coverage = _under(repo_root, paths.get("wiki", "wiki/")) / "students"
    wiki = repo_root / "wiki"  # the demo and scaffold-wiki always write their pages here

    # The memory folder is deleted and rebuilt: it must not hold anything else the professor owns.
    for kept in (repo_root, wiki, submissions, records, notes.parent):
        if kept.resolve().is_relative_to(memory.resolve()):
            raise SetupError(f"paths.memory in config.json ({paths.get('memory')!r}) contains {kept}; "
                             "give the student memory a folder of its own, e.g. generated/memory/")
    try:
        remaining = [r for r in read_records(records) if r.get("student") not in DEMO_STUDENTS]
    except RecordError as exc:
        raise SetupError(f"{exc}; fix or delete that file, then run remove-demo again") from exc

    demo_pages = sorted(p for p in wiki.rglob("*.md") if DEMO_MARK.match(p.read_text(errors="ignore")))
    candidates = [submissions / s for s in DEMO_STUDENTS]
    candidates += [records / s for s in DEMO_STUDENTS]
    candidates += [oral / s for s in DEMO_STUDENTS]
    candidates += [coverage / f"{s}.md" for s in DEMO_STUDENTS]
    candidates += [reports / f"trajectory-{s}.md" for s in DEMO_STUDENTS]
    candidates += [reports / f"comparison-{t}{c}.md" for t in DEMO_TASKS
                   for c in ("", *(f"-{code}" for code in DEMO_CODES))]
    if DEMO_WORKBOOK not in used_workbooks:
        candidates += sorted(out.glob(f"{DEMO_WORKBOOK}_*.xlsx")) if out.exists() else []
        candidates.append(_under(repo_root, paths.get("templates", "templates/")) / f"{DEMO_WORKBOOK}.xlsx")
    candidates += _proposals_for(proposals, {_rel(p, repo_root) for p in demo_pages})
    candidates += demo_pages

    removed = []
    for path in candidates:
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
        else:
            continue
        removed.append(path)
    # folders that only held demo pages (wiki/lab1/...) go too
    for page in (r for r in removed if r.suffix == ".md" and r.is_relative_to(wiki)):
        folder = page.parent
        while folder != wiki and folder.exists() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    if _drop_demo_notes(notes):
        removed.append(notes)
    removed += _rebuild_memory(memory, remaining, notes, config.course)
    return removed


def _rel(path: Path, repo_root: Path) -> str:
    return str(path.relative_to(repo_root)) if path.is_relative_to(repo_root) else str(path)


def _proposals_for(proposals_dir: Path, pages: set[str]) -> list[Path]:
    """Calibration proposals (pending, applied or rejected) whose target page is a demo page.
    A file that cannot be read as a proposal is left where it is."""
    found = []
    for path in sorted(proposals_dir.rglob("*.json")) if proposals_dir.exists() else []:
        try:
            proposal = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        target = proposal.get("target_page") if isinstance(proposal, dict) else None
        if isinstance(target, str) and target in pages:
            found.append(path)
    return found


def _drop_demo_notes(notes: Path) -> bool:
    """Take the demo students' lines out of the profile notes; True when that left the file empty
    and it was deleted. Lines it cannot read are kept."""
    if not notes.exists():
        return False
    lines = notes.read_text(encoding="utf-8", errors="replace").splitlines()
    kept = [line for line in lines if line.strip() and _note_student(line) not in DEMO_STUDENTS]
    if len(kept) == len([line for line in lines if line.strip()]):
        return False  # no demo line in it
    if kept:
        notes.write_text("\n".join(kept) + "\n", encoding="utf-8")
        return False
    notes.unlink()
    return True


def _note_student(line: str):
    try:
        note = json.loads(line)
    except json.JSONDecodeError:
        return None
    return note.get("student") if isinstance(note, dict) else None


def _rebuild_memory(memory: Path, remaining: list[dict], notes: Path, course: str) -> list[Path]:
    """The student memory is a projection of the records: rebuild it without the demo students,
    or delete it when no records are left. It is built beside the old one first, so the old one
    stays if the rebuild fails."""
    if not memory.exists():
        return []
    if not remaining:
        shutil.rmtree(memory)
        return [memory]
    fresh = memory.with_name(memory.name + ".rebuilding")
    shutil.rmtree(fresh, ignore_errors=True)
    try:
        build_memory(remaining, fresh, notes, course=course)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        shutil.rmtree(fresh, ignore_errors=True)
        raise SetupError(
            f"the demo is removed, but the student memory could not be rebuilt ({exc}); the old one "
            f"is kept. Fix {notes} or the records, then run build-memory"
        ) from exc
    had_demo = [memory / "students" / f"{s}.md" for s in DEMO_STUDENTS]
    had_demo = [p for p in had_demo if p.exists()]
    shutil.rmtree(memory)
    fresh.rename(memory)
    return had_demo
