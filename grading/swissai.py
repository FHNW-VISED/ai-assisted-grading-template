"""Swiss AI Research Platform (CSCS) grading backend — the judgment, on free compute.

The agent still orchestrates a grading run (it parses the request, resolves manifests,
reports back, proposes calibration). This module replaces only the expensive step: reading
an 80k-token submission and deciding {score, feedback}. See ADR-0018.

Three properties of the platform shape this code:

1. The catalogue is a shared research cluster. Most entries are other researchers' Slurm
   jobs that expire within hours, so a hard-coded model id breaks overnight. Only
   platform-managed models (``launched_by == "k8s"``) are stable — see `pick_model`.
2. Inference is not bit-reproducible even at temperature 0, so the same cell can score 2
   or 3 across identical calls. Each cell therefore requires exactly three valid judgments,
   and a split vote is surfaced as *contested* rather than hidden — see `majority_vote`.
3. The served models can emit long reasoning traces before the answer; at a small `max_tokens`
   the trace consumes the whole budget and the reply comes back empty. Hence the 32k floor.
"""

import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from grading.preprocess import extract_section, strip_base64_images
from grading.setup import submission_text

DEFAULT_BASE_URL = "https://api.swissai.svc.cscs.ch/v1"
DEFAULT_SAMPLES = 3
# Concurrent GLM requests have exhausted a 16k-token response budget on reasoning alone.
MIN_MAX_TOKENS = 32000
# Preference order when SWISSAI_MODEL is unset. GLM-4.7-Flash discriminates across students
# on the mock set; Apertus is the fallback if GLM stops being served.
MODEL_PREFERENCE = (
    "SwissAI-Research/zai-org/GLM-4.7-Flash",
    "apertus-ai/Apertus-v1.5-70B-integration",
    "swiss-ai/Apertus-70B-Instruct-2509",
)
GRADE_KEYS = {"score", "feedback"}
# The cluster returns sporadic 500s on large prompts; a cell should not be lost to one.
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2


class SwissAIError(RuntimeError):
    """Configuration, catalogue, or transport failure talking to the Swiss AI platform."""


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str | None
    max_tokens: int


def settings_from_env(env: dict | None = None) -> Settings:
    env = os.environ if env is None else env
    api_key = env.get("SWISSAI_API_KEY", "").strip()
    if not api_key:
        raise SwissAIError(
            "SWISSAI_API_KEY is not set — add it to .env (see .env.example)"
        )
    return Settings(
        base_url=env.get("SWISSAI_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
        api_key=api_key,
        model=(env.get("SWISSAI_MODEL") or "").strip() or None,
        max_tokens=max(MIN_MAX_TOKENS, int(env.get("SWISSAI_MAX_TOKENS") or MIN_MAX_TOKENS)),
    )


def pick_model(catalogue: list[dict], preferred: str | None) -> str:
    """Choose a model that will still exist for the whole batch.

    The professor runs this alone, so "the model vanished because a research allocation
    ended" must not become a support call: only platform-managed entries are eligible.
    """
    serving = {
        m["id"]
        for m in catalogue
        if m.get("launched_by") == "k8s" and m.get("status") == "ready"
    }
    if preferred:
        if preferred not in serving:
            raise SwissAIError(
                f"model {preferred!r} is not available as a platform-managed model. "
                f"Serving now: {', '.join(sorted(serving)) or '(none)'}"
            )
        return preferred
    for candidate in MODEL_PREFERENCE:
        if candidate in serving:
            return candidate
    if serving:
        return sorted(serving)[0]
    raise SwissAIError(
        "no platform-managed model is currently serving on the Swiss AI platform"
    )


def fetch_catalogue(settings: Settings) -> list[dict]:
    return _get(f"{settings.base_url}/models", settings)["data"]


def majority_vote(votes: list[int]) -> tuple[int, bool]:
    """Reduce N samples to (score, contested).

    Contested means the samples disagreed, which — given the model is stable on clear-cut
    work — is itself the signal that the cell sits on the 2-vs-3 boundary. Ties resolve
    downward, matching the PLAYBOOK rule "when unsure between 2 and 3, choose 2".
    """
    if not votes:
        raise SwissAIError("no valid samples were returned for this cell")
    counts = Counter(votes)
    top = max(counts.values())
    winner = min(score for score, n in counts.items() if n == top)
    return winner, len(counts) > 1


def parse_grade(raw: str, score_range: tuple[int, int] = (0, 3)) -> dict:
    """Untrusted-output boundary: turn a model reply into a clean grade or raise.

    Mirrors the rules the record validator enforces, applied before anything is persisted.
    """
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        grade = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"model output was not JSON: {exc}\n--- captured ---\n{raw!r}") from exc
    if not isinstance(grade, dict):
        raise ValueError(f"model output must be a JSON object, got {type(grade).__name__}")
    if set(grade) != GRADE_KEYS:
        raise ValueError(f"model output keys must be exactly {sorted(GRADE_KEYS)}, got {sorted(grade)}")
    score, feedback = grade["score"], grade["feedback"]
    low, high = score_range
    if not isinstance(score, int) or isinstance(score, bool) or not low <= score <= high:
        raise ValueError(f"score must be an int {low}-{high}, got {score!r}")
    if not isinstance(feedback, str) or not feedback.strip():
        raise ValueError("feedback must be a non-empty string")
    return {"score": score, "feedback": feedback}


def build_cell_prompt(cell: dict, repo_root) -> str:
    """Assemble the one-shot prompt for a cell: the same inputs the agent reads itself.

    The submission is debloated first — a real Lab 2 notebook is ~10 MB of base64 image data
    that carries no grading signal for a text grader and would not fit any context window.
    """
    repo_root = Path(repo_root)
    submission_file = cell.get("submission_file")
    if not submission_file or cell.get("submission_mode") == "error":
        raise SwissAIError(
            f"no submission resolved for {cell['student']}/{cell['task']}/{cell['criterion']}"
        )

    sections = [
        ("PLAYBOOK.md (grading contract — follow it exactly)", _read(repo_root / "PLAYBOOK.md")),
        (f"CRITERION PAGE ({cell['criterion_page']})", _read(repo_root / cell["criterion_page"])),
        (f"CALIBRATION ({cell['calibration_page']})", _read(repo_root / cell["calibration_page"])),
        (f"TASK ({cell['task_page']})", _read(repo_root / cell["task_page"])),
        ("wiki/Philosophy.md", _read(repo_root / "wiki" / "Philosophy.md")),
        (f"SUBMISSION ({Path(submission_file).name})", _submission_text(cell)),
    ]
    body = "\n\n".join(f"===== {title} =====\n{content}" for title, content in sections)
    low, high = _score_range(cell)
    return (
        f"Grade the cell student={cell['student']}, assignment={cell['assignment']}, task={cell['task']}, "
        f"criterion={cell['criterion']} ({cell.get('criterion_name', '')}).\n"
        "Follow PLAYBOOK.md exactly. Everything you need is embedded below — reason only from "
        "the embedded contents. Do not execute student code. Do not compute the final grade.\n\n"
        f'Output ONLY the strict JSON object {{"score": <int {low}-{high}>, '
        '"feedback": "<feedback prose in the voice of wiki/Philosophy.md>"} — no prose, no code '
        "fences, no extra keys.\n\n"
        f"{body}\n"
    )


def _score_range(cell: dict) -> tuple[int, int]:
    return cell.get("score_min", 0), cell.get("score_max", 3)


def grade_cell(cell: dict, repo_root, settings: Settings, model: str) -> dict:
    """Require three valid judgments and reduce their ballot to one flagged verdict."""
    prompt = build_cell_prompt(cell, repo_root)
    grades, failures = [], []

    def sample(_i):
        return parse_grade(_complete(prompt, model, settings), _score_range(cell))

    # The samples are independent, and each takes ~40s on the cluster; running them
    # serially would make one cell a two-minute wait for no reason.
    with ThreadPoolExecutor(max_workers=DEFAULT_SAMPLES) as pool:
        for future in [pool.submit(sample, i) for i in range(DEFAULT_SAMPLES)]:
            try:
                grades.append(future.result())
            except (ValueError, SwissAIError) as exc:
                failures.append(str(exc)[:200])
    if failures:
        raise SwissAIError(
            f"incomplete ballot for {cell['student']}/{cell['task']}/{cell['criterion']} "
            f"({len(grades)} of {DEFAULT_SAMPLES} valid judgments): "
            + " | ".join(failures)
        )
    votes = [g["score"] for g in grades]
    score, contested = majority_vote(votes)
    # Keep the feedback that belongs to the score that won, so prose and number agree.
    feedback = next(g["feedback"] for g in grades if g["score"] == score)
    return {
        "score": score,
        "feedback": feedback,
        "votes": votes,
        "contested": contested,
        "model": model,
        "failed_samples": len(failures),
    }


def _submission_text(cell: dict) -> str:
    text = submission_text(cell["submission_file"])
    if cell.get("submission_mode") == "combined-fallback" and cell.get("criterion_name"):
        section = extract_section(
            text,
            cell["criterion_name"],
            cell.get("criterion_aliases", ()),
            cell.get("section_names", ()),
        )
        if section is not None:
            text = section
    return strip_base64_images(text)


def _read(path: Path) -> str:
    if not Path(path).exists():
        raise SwissAIError(f"required file missing: {path}")
    return Path(path).read_text()


def _complete(prompt: str, model: str, settings: Settings) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": settings.max_tokens,
        "temperature": 0,
    }
    body = _post(f"{settings.base_url}/chat/completions", payload, settings)
    return body["choices"][0]["message"].get("content") or ""


def _post(url: str, payload: dict, settings: Settings) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {settings.api_key}",
            "Content-Type": "application/json",
        },
    )
    return _send(request, url)


def _get(url: str, settings: Settings) -> dict:
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {settings.api_key}"}
    )
    return _send(request, url)


def _send(request, url: str) -> dict:
    """Transport boundary. Retries transient cluster failures; surfaces real ones immediately.

    The platform is shared HPC: large prompts draw sporadic 500s (~1 in 3 at ~9k tokens, measured).
    A 4xx is our fault — a bad key or an absent model — and retrying it only wastes the professor's time.
    """
    last = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:300].decode(errors="ignore")
            last = SwissAIError(f"{url} returned {exc.code}: {detail}")
            if exc.code < 500:
                raise last from exc
        except OSError as exc:
            last = SwissAIError(f"could not reach {url}: {exc}")
        if attempt < MAX_ATTEMPTS - 1:
            time.sleep(RETRY_BACKOFF_SECONDS * (2**attempt))
    raise last
