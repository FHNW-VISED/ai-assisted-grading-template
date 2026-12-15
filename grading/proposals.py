"""Proposal queue + PR mechanics for wiki/rubric changes. Wiki is untouched until approve()."""
import difflib
import hashlib
import json
import re
import subprocess
from pathlib import Path

DEFAULT_SECTION = "Calibration notes"


class ProposalError(ValueError):
    """Raised when a proposal target page or section header cannot be resolved."""


def _slug(target_page: str, append_line: str) -> str:
    stem = Path(target_page).stem
    base = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")
    digest = hashlib.sha1(append_line.encode("utf-8")).hexdigest()[:8]
    return f"{base}-{digest}"


def create_proposal(
    target_page: str,
    append_line: str,
    rationale: str,
    source: str,
    proposals_dir,
    created: str,
    section: str = DEFAULT_SECTION,
    base_wiki_version: str = "unknown",
    model: str = "",
) -> Path:
    slug = _slug(target_page, append_line)
    pending = Path(proposals_dir) / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    proposal = {
        "id": slug,
        "target_page": target_page,
        "section": section,
        "append_line": append_line,
        "rationale": rationale,
        "source": source,
        "created": created,
        "base_wiki_version": base_wiki_version,
        "model": model,
    }
    path = pending / f"{slug}.json"
    path.write_text(json.dumps(proposal, indent=2, ensure_ascii=False) + "\n")
    return path


def list_pending(proposals_dir) -> list[dict]:
    pending = Path(proposals_dir) / "pending"
    if not pending.exists():
        return []
    proposals = []
    for path in sorted(pending.glob("*.json")):
        try:
            proposals.append(json.loads(path.read_text()))
        except json.JSONDecodeError as exc:
            raise ProposalError(f"proposal is not valid JSON: {path}: {exc}") from exc
    return proposals


PLACEHOLDER_PREFIX = "_None yet"
NO_CALIBRATION_MARK = "calibration yet"  # "No calibration yet — grade against the anchors…"


def _append_under_section(text: str, section: str, append_line: str) -> str:
    """Put append_line at the top of the section (newest first), dropping the "_None yet…_"
    placeholder. A page with no calibration section gets one at the end, and its
    "No calibration yet" sentence goes; any other missing section is an error."""
    lines = text.splitlines()
    header = f"## {section}"
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == header or stripped.startswith(header + " "):
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
            body = lines[i + 1:end]
            lead = 0
            while lead < len(body) and body[lead].strip() == "":
                lead += 1
            rest = [l for l in body[lead:] if not l.strip().startswith(PLACEHOLDER_PREFIX)]
            while rest and rest[-1].strip() == "":
                rest.pop()
            body = body[:lead] + [append_line] + rest + ([""] if end < len(lines) else [])
            lines = lines[:i + 1] + body + lines[end:]
            return "\n".join(lines) + "\n"
    if section == DEFAULT_SECTION:
        lines = [l for l in lines if NO_CALIBRATION_MARK not in l]
        while lines and lines[-1].strip() == "":
            lines.pop()
        lines += ["", f"## {DEFAULT_SECTION} (newest first)", append_line]
        return "\n".join(lines) + "\n"
    raise ProposalError(f"section {section!r} not found in target page")


def diff_for(proposal: dict, repo_root) -> str:
    page = Path(repo_root) / proposal["target_page"]
    if not page.exists():
        raise ProposalError(f"target page not found: {page}")
    before = page.read_text()
    after = _append_under_section(before, proposal["section"], proposal["append_line"])
    return "\n".join(
        difflib.unified_diff(
            before.splitlines(), after.splitlines(),
            f"{proposal['target_page']} (before)", f"{proposal['target_page']} (after)",
            lineterm="", n=3,
        )
    )


def _git(repo_root, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ProposalError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def _has_remote(repo_root) -> bool:
    result = subprocess.run(
        ["git", "-C", str(repo_root), "remote"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and bool(result.stdout.strip())


def approve(proposal: dict, repo_root, remote: bool = False, proposals_subdir: str = "proposals") -> dict:
    repo_root = Path(repo_root)
    slug = proposal["id"]
    branch = f"proposal/{slug}"
    page = repo_root / proposal["target_page"]
    if not page.exists():
        raise ProposalError(f"target page not found: {page}")

    _git(repo_root, "checkout", "-b", branch)
    page.write_text(
        _append_under_section(page.read_text(), proposal["section"], proposal["append_line"])
    )
    _git(repo_root, "add", proposal["target_page"])
    _git(
        repo_root,
        "-c",
        "user.name=proposal-bot",
        "-c",
        "user.email=proposal@example.com",
        "commit",
        "-m",
        f"proposal: {slug}",
    )
    sha = _git(repo_root, "rev-parse", "HEAD")

    pr_url = None
    if remote and _has_remote(repo_root):
        try:
            pr = subprocess.run(
                ["gh", "pr", "create", "--title", f"proposal: {slug}", "--body", proposal["rationale"]],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
            )
            if pr.returncode == 0:
                pr_url = pr.stdout.strip()
        except FileNotFoundError:
            pr_url = None

    pending = repo_root / proposals_subdir / "pending" / f"{slug}.json"
    src = pending if pending.exists() else None
    applied_dir = repo_root / proposals_subdir / "applied"
    applied_dir.mkdir(parents=True, exist_ok=True)
    if src is not None:
        src.rename(applied_dir / f"{slug}.json")

    return {"branch": branch, "sha": sha, "pr_url": pr_url}


def reject(proposal: dict, proposals_dir) -> Path:
    proposals_dir = Path(proposals_dir)
    slug = proposal["id"]
    src = proposals_dir / "pending" / f"{slug}.json"
    if not src.exists():
        raise ProposalError(f"pending proposal not found: {src}")
    rejected = proposals_dir / "rejected"
    rejected.mkdir(parents=True, exist_ok=True)
    dest = rejected / f"{slug}.json"
    src.rename(dest)
    return dest
