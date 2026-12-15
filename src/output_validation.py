"""Output contract (contracts.md, section 3): the last check before a row reaches the destination.

Day 2: row check. Day 3 adds the LLM-response check (schema + verbatim quotes) to this module.
"""

from __future__ import annotations

import re

from src.errors import IntegrationError

HEADERS: list[str] = [
    "job_id", "run_date", "posted_date", "company", "title", "location", "url", "label",
    "specificity_score", "facts_found", "salary", "remote_policy", "boilerplate_count",
    "top_boilerplate", "summary", "model", "evidence_ref",
]
LABELS = {"read", "skim", "skip"}
REMOTE_POLICIES = {"remote", "hybrid", "onsite", "not_stated"}
TOTAL_FACTS = 8
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def label_for(score: int) -> str:
    """Contract rule: read if score >= 50, skim if 25 to 49, skip if under 25."""
    if score >= 50:
        return "read"
    if score >= 25:
        return "skim"
    return "skip"


def score_for(facts_found: int) -> int:
    return round(100 * facts_found / TOTAL_FACTS)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def row_problems(row: object) -> list[str]:
    """Every rule the row breaks, as readable sentences. An empty list means the row is valid."""
    if not isinstance(row, dict):
        return [f"row must be a dict, got {type(row).__name__}"]

    problems: list[str] = []
    missing = [h for h in HEADERS if h not in row]
    extra = [k for k in row if k not in HEADERS]
    if missing:
        problems.append(f"missing columns: {', '.join(missing)}")
    if extra:
        problems.append(f"unknown columns: {', '.join(extra)}")

    def get(name):
        return row.get(name)

    for name in ("job_id", "company", "title", "url", "summary", "model", "evidence_ref"):
        if name in row and (not isinstance(get(name), str) or not get(name).strip()):
            problems.append(f"{name} must be a non-empty string")
    for name in ("location", "salary", "top_boilerplate"):
        if name in row and not isinstance(get(name), str):
            problems.append(f"{name} must be a string (may be empty)")
    for name in ("run_date", "posted_date"):
        if name in row and not (isinstance(get(name), str) and DATE_RE.match(get(name))):
            problems.append(f"{name} must be YYYY-MM-DD, got {get(name)!r}")
    if isinstance(get("url"), str) and get("url") and not get("url").startswith("https://"):
        problems.append("url must start with https://")
    if "label" in row and get("label") not in LABELS:
        problems.append(f"label must be one of {sorted(LABELS)}, got {get('label')!r}")
    if "remote_policy" in row and get("remote_policy") not in REMOTE_POLICIES:
        problems.append(f"remote_policy must be one of {sorted(REMOTE_POLICIES)}, got {get('remote_policy')!r}")

    for name, low, high in (("specificity_score", 0, 100), ("facts_found", 0, TOTAL_FACTS), ("boilerplate_count", 0, 5)):
        if name in row and not (_is_int(get(name)) and low <= get(name) <= high):
            problems.append(f"{name} must be an integer from {low} to {high}, got {get(name)!r}")

    # Consistency: score and label are computed by code, so they must match the formula.
    if _is_int(get("facts_found")) and _is_int(get("specificity_score")):
        if get("specificity_score") != score_for(get("facts_found")):
            problems.append("specificity_score does not match facts_found")
        elif get("label") in LABELS and get("label") != label_for(get("specificity_score")):
            problems.append("label does not match specificity_score")
    if isinstance(get("top_boilerplate"), str) and _is_int(get("boilerplate_count")):
        shown = [p for p in get("top_boilerplate").split(" | ") if p]
        if len(shown) > min(3, get("boilerplate_count")):
            problems.append("top_boilerplate has more phrases than boilerplate_count allows (max 3)")

    if isinstance(get("summary"), str) and get("summary").strip():
        words = len(get("summary").split())
        if not 8 <= words <= 30:
            problems.append(f"summary must have 8 to 30 words, has {words}")
    if isinstance(get("evidence_ref"), str) and get("evidence_ref") and isinstance(get("job_id"), str):
        if not (get("evidence_ref").startswith("runs/") and get("evidence_ref").endswith(f"/{get('job_id')}.json")):
            problems.append("evidence_ref must be runs/{run_id}/{job_id}.json")
    return problems


def validate_row(row: object) -> dict:
    """Return the row unchanged if it is valid, otherwise raise OUTPUT_INVALID_ROW listing every problem."""
    problems = row_problems(row)
    if problems:
        job_id = row.get("job_id") if isinstance(row, dict) and isinstance(row.get("job_id"), str) else None
        raise IntegrationError("OUTPUT_INVALID_ROW", "; ".join(problems), job_id)
    return row  # type: ignore[return-value]


def row_to_values(row: dict) -> list:
    """The row as a list in the fixed column order of the sheet."""
    return [row[h] for h in HEADERS]
