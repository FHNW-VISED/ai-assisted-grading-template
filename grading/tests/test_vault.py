"""Obsidian vault-integrity checks for wiki/.

Guards the layered rubric the grader reads and the Obsidian graph the professor browses:
unique note basenames, no dangling [[wikilinks]], the expected tag distribution, and that
every per-cell calibration note links both its criterion anchor and its task.
"""
import re
from collections import Counter
from pathlib import Path

from grading.config import load_config

ROOT = Path(__file__).resolve().parents[2]
WIKI = ROOT / "wiki"
CONFIG = load_config(ROOT / "config.json")

LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
TAGS_RE = re.compile(r"^tags:\s*\[([^\]]+)\]\s*$", re.MULTILINE)


def _notes():
    return [p for p in WIKI.rglob("*.md") if ".obsidian" not in p.parts]


def _tag(text: str) -> str | None:
    m = TAGS_RE.search(text)
    if not m:
        return None
    return m.group(1).split(",")[0].strip()


def _links(text: str) -> list[str]:
    out = []
    for raw in LINK_RE.findall(text):
        target = raw.split("|")[0].split("#")[0].strip()
        if target:
            out.append(target)
    return out


def _load():
    notes = {}
    for path in _notes():
        text = path.read_text()
        notes[path.stem] = {"path": path, "tag": _tag(text), "links": _links(text)}
    return notes


def test_note_basenames_are_unique():
    stems = [p.stem for p in _notes()]
    dupes = [s for s, n in Counter(stems).items() if n > 1]
    assert not dupes, f"duplicate note basenames break Obsidian links: {dupes}"


def test_no_dangling_wikilinks():
    notes = _load()
    known = set(notes)
    dangling = []
    for stem, meta in notes.items():
        for target in meta["links"]:
            if target not in known:
                dangling.append(f"{stem} -> [[{target}]]")
    assert not dangling, f"dangling wikilinks: {dangling}"


def test_tag_distribution_matches_the_config():
    """One assignment note per Assignment, one task note per task, one cell note per (task, criterion)."""
    tags = Counter(m["tag"] for m in _load().values() if m["tag"])
    tasks = [t for assignment in CONFIG.assignments for t in assignment.tasks]
    assert tags["assignment"] == len(CONFIG.assignments)
    assert tags["task"] == len(tasks)
    assert tags["criterion"] >= len(CONFIG.criteria)  # per-Assignment overrides add to this
    assert tags["cell"] == sum(len(t.criteria) for t in tasks)
    assert tags["philosophy"] >= 1


def test_every_cell_links_a_criterion_and_a_task():
    notes = _load()
    tag_of = {stem: m["tag"] for stem, m in notes.items()}
    offenders = []
    for stem, meta in notes.items():
        if meta["tag"] != "cell":
            continue
        linked_tags = {tag_of.get(t) for t in meta["links"]}
        if "criterion" not in linked_tags or "task" not in linked_tags:
            offenders.append(stem)
    assert not offenders, f"cell notes not linking a criterion+task: {offenders}"
