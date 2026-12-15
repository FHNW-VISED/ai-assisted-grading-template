"""Deterministic shrinkers for bloated student submissions (HTML/.ipynb read as text).

Base64 image payloads and long cell outputs cost tokens but carry ~zero grading
signal for a text grader, so they're stripped/capped before an agent ever reads them.
"""
import html
import json
import re

# Real image payloads run to thousands of chars; this floor is only large enough to
# avoid matching the replacement marker's own words on a second pass (idempotency).
_MIN_BASE64_LEN = 32
# A payload is a base64 chunk plus optional whitespace-separated continuation chunks
# (line-wrapped base64). The (?!data:image) guard stops one payload from absorbing the
# start of an adjacent data-URI when they're separated only by whitespace; the leading
# base64 requirement stops trailing structural whitespace from being counted.
_BASE64_RUN = r"[A-Za-z0-9+/=]{%d,}(?:\s+(?!data:image)[A-Za-z0-9+/=]+)*" % _MIN_BASE64_LEN

_DATA_URI_RE = re.compile(
    r"data:image/(?:png|jpe?g|gif|svg\+xml);base64,(" + _BASE64_RUN + r")"
)
_JSON_BLOB_RE = re.compile(
    r'("image/(?:png|jpeg)"\s*:\s*")(' + _BASE64_RUN + r')(")'
)


def strip_base64_images(text: str) -> str:
    text = _DATA_URI_RE.sub(
        lambda m: f"[image stripped: {len(m.group(1))} bytes]", text
    )
    text = _JSON_BLOB_RE.sub(
        lambda m: f"{m.group(1)}[image stripped: {len(m.group(2))} bytes]{m.group(3)}",
        text,
    )
    return text


def truncate_outputs(text: str, max_chars: int = 2000) -> str:
    if len(text) <= max_chars:
        return text
    marker_template = "[... {} chars truncated ...]"
    # reserve space using the digit width of len(text), an upper bound for the
    # true truncated count, so the final result never exceeds max_chars
    reserved = len(marker_template.format(len(text)))
    if reserved > max_chars:
        return text[:max_chars]
    budget = max_chars - reserved
    head_len = budget // 2
    tail_len = budget - head_len
    truncated_count = len(text) - head_len - tail_len
    marker = marker_template.format(truncated_count)
    tail = text[len(text) - tail_len :] if tail_len else ""
    return text[:head_len] + marker + tail


# A section heading is a markdown heading ("## Correctness") or an HTML heading
# (<h2>Correctness</h2>) whose text names a criterion. Lines inside ``` code fences are never
# headings, so a "# comment" in student code cannot cut a section short.
_MD_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.*)$")
_HTML_HEADING_RE = re.compile(r"^[ \t]*<h[1-6][^>]*>(.*)$", re.IGNORECASE)
_FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_TAG_RE = re.compile(r"<[^>]+>")


def _names_in(heading: str, names) -> set[str]:
    text = html.unescape(_TAG_RE.sub(" ", heading)).lower()
    hits = {
        n for n in names
        if re.search(r"(?<!\w)" + re.escape(n.lower()) + r"(?!\w)", text)
    }
    # "Code" inside "Code Quality" is not a mention of the criterion "Code".
    return {n for n in hits if not any(n != m and n.lower() in m.lower() for m in hits)}


def _criterion_headings(lines: list[str], names) -> list[tuple[int, set[str]]]:
    """(line index, names it mentions) for every heading line that names at least one criterion."""
    found = []
    fence = None  # the marker that opened the current code fence, e.g. "```" or "````"
    for i, line in enumerate(lines):
        f = _FENCE_RE.match(line)
        if fence is None and f:
            fence = f.group(1)
            continue
        if fence is not None:
            # a fence closes only with the same character, at least as long, and nothing after it
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence) and not line[f.end():].strip():
                fence = None
            continue
        m = _MD_HEADING_RE.match(line) or _HTML_HEADING_RE.match(line)
        if m:
            hits = _names_in(m.group(1), names)
            if hits:
                found.append((i, hits))
    return found


def extract_section(text: str, criterion_name: str, aliases=(), section_names=()) -> str | None:
    """The part of `text` that belongs to one criterion, or None if no heading names it.

    A section starts at a heading naming the criterion (or one of its aliases) and runs to the
    next heading naming any criterion in `section_names`. Headings that name no criterion stay
    inside the section. When the criterion is named by several headings, all its sections are
    returned, in order.
    """
    own = {n.lower() for n in (criterion_name, *aliases)}
    names = own | {n.lower() for n in section_names}
    lines = text.splitlines(keepends=True)
    headings = _criterion_headings(lines, names)
    parts = []
    for k, (start, hits) in enumerate(headings):
        if hits & own:
            end = headings[k + 1][0] if k + 1 < len(headings) else len(lines)
            parts.append("".join(lines[start:end]))
    return "\n".join(parts) if parts else None


def _joined(source) -> str:
    return "".join(source) if isinstance(source, list) else str(source or "")


def notebook_text(raw: str) -> str:
    """A Jupyter notebook as markdown: markdown cells as written, code and text outputs in fences.

    Images are left out. Text that is not a notebook is returned unchanged.
    """
    try:
        nb = json.loads(raw)
        cells = nb["cells"]
    except (ValueError, KeyError, TypeError):
        return raw
    if not isinstance(cells, list):
        return raw
    kernelspec = (nb.get("metadata") or {}).get("kernelspec") or {}
    lang = kernelspec.get("language", "python") if isinstance(kernelspec, dict) else "python"
    out = []
    for cell in cells:
        source = _joined(cell.get("source"))
        if cell.get("cell_type") == "markdown":
            out.append(source)
        elif cell.get("cell_type") == "code":
            out.append(f"```{lang}\n{source}\n```")
            for o in cell.get("outputs", []):
                text = _joined(o.get("text")) or _joined(o.get("data", {}).get("text/plain"))
                if text:
                    out.append(f"```\n{text.rstrip()}\n```")
    return "\n\n".join(out) + "\n"
