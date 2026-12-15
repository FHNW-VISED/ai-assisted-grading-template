import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


# File types the grader reads, in order of preference when a folder holds several.
SUBMISSION_PATTERNS = ("*.ipynb", "*.html", "*.md", "*.txt", "*.py", "*.docx", "*.pdf")


class SubmissionFileError(Exception):
    pass


def resolve_submission_file(
    submission_dir: Path,
    criterion_code: str,
    valid_codes: set[str],
) -> tuple[Path, str]:
    manifest_path = submission_dir / "manifest.json"

    if not manifest_path.exists():
        split = _find_split_by_code(submission_dir, criterion_code)
        if split:
            return split, "split-auto"
        logger.warning("no manifest.json in %s; using combined-notebook fallback", submission_dir)
        return _find_combined(submission_dir), "combined-fallback"

    try:
        manifest = json.loads(manifest_path.read_text())
    except json.JSONDecodeError as exc:
        raise SubmissionFileError(f"invalid manifest JSON in {manifest_path}: {exc}") from exc

    unknown = set(manifest.get("criteria", {}).keys()) - valid_codes
    if unknown:
        raise SubmissionFileError(f"manifest lists unknown criterion codes: {unknown}")

    criteria = manifest.get("criteria", {})
    if criterion_code not in criteria:
        split = _find_split_by_code(submission_dir, criterion_code)
        if split:
            return split, "split-auto"
        logger.warning("manifest in %s has no entry for %s; using combined-fallback", submission_dir, criterion_code)
        return _find_combined(submission_dir), "combined-fallback"

    resolved = submission_dir / criteria[criterion_code]
    if not resolved.exists():
        raise SubmissionFileError(f"manifest points to missing file: {resolved}")

    return resolved, "manifest"


def _find_split_by_code(submission_dir: Path, criterion_code: str) -> Path | None:
    # match code as a standalone token (not a substring of a word)
    pattern = re.compile(r"(?<![a-zA-Z0-9])" + re.escape(criterion_code) + r"(?![a-zA-Z0-9])", re.IGNORECASE)
    for glob_pattern in SUBMISSION_PATTERNS:
        matches = [p for p in submission_dir.glob(glob_pattern) if pattern.search(p.stem)]
        if matches:
            return sorted(matches)[0]
    return None


def _find_combined(submission_dir: Path) -> Path:
    for pattern in SUBMISSION_PATTERNS:
        matches = list(submission_dir.glob(pattern))
        if matches:
            return sorted(matches)[0]
    raise SubmissionFileError(f"no submission file found in {submission_dir}")
