"""Output contract (contracts.md, section 3): the last check before a row reaches the destination.

Day 2: row check. Day 3 adds the LLM-response check (schema + verbatim quotes) to this module.
"""

from __future__ import annotations

from datetime import date
from typing import cast, get_args

from src.errors import IntegrationError
from src.records import Label, RemotePolicy, SheetRow
from src.scoring import TOTAL_FACTS, label_for, score_for
from src.sentences import MAX_UNITS

# The field order in SheetRow is the column order in the sheet.
HEADERS = list(SheetRow.__annotations__)
LABELS = get_args(Label)
REMOTE_POLICIES = get_args(RemotePolicy)


def _is_iso_date(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def row_problems(row: object) -> list[str]:
    """Every rule the row breaks, as readable sentences. An empty list means the row is valid."""
    if not isinstance(row, dict):
        return [f"row must be a dict, got {type(row).__name__}"]

    problems: list[str] = []
    missing = [h for h in HEADERS if h not in row]
    extra = [str(k) for k in row if k not in HEADERS]
    if missing:
        problems.append(f"missing columns: {', '.join(missing)}")
    if extra:
        problems.append(f"unknown columns: {', '.join(extra)}")

    def get(name):
        return row.get(name)

    for name in ("job_id", "company", "title", "url", "model", "evidence_ref"):
        if name in row and (not isinstance(get(name), str) or not get(name).strip()):
            problems.append(f"{name} must be a non-empty string")
    for name in ("location", "salary", "telling_sentences", "summary"):
        if name in row and not isinstance(get(name), str):
            problems.append(f"{name} must be a string (may be empty)")
    for name in ("run_date", "posted_date"):
        if name in row and not _is_iso_date(get(name)):
            problems.append(f"{name} must be YYYY-MM-DD, got {get(name)!r}")
    if isinstance(get("url"), str) and get("url") and not get("url").startswith("https://"):
        problems.append("url must start with https://")
    if "label" in row and get("label") not in LABELS:
        problems.append(f"label must be one of {sorted(LABELS)}, got {get('label')!r}")
    if "remote_policy" in row and get("remote_policy") not in REMOTE_POLICIES:
        problems.append(f"remote_policy must be one of {sorted(REMOTE_POLICIES)}, got {get('remote_policy')!r}")

    for name, low, high in (
        ("specificity_score", 0, 100), ("facts_found", 0, TOTAL_FACTS),
        ("specific_sentences", 0, MAX_UNITS), ("generic_sentences", 0, MAX_UNITS),
    ):
        if name in row and not (_is_int(get(name)) and low <= get(name) <= high):
            problems.append(f"{name} must be an integer from {low} to {high}, got {get(name)!r}")

    # Consistency: score and label are computed by code from the sentence counts, so they must match the formula.
    s, g, score = get("specific_sentences"), get("generic_sentences"), get("specificity_score")
    if _is_int(score) and get("label") in LABELS and get("label") != label_for(score):
        problems.append("label does not match specificity_score")
    if _is_int(s) and _is_int(g) and s >= 0 and g >= 0:
        if _is_int(score) and score != score_for(s, g):
            problems.append("specificity_score does not match specific_sentences and generic_sentences")
        if isinstance(get("telling_sentences"), str):
            shown = [p for p in get("telling_sentences").split(" | ") if p]
            if len(shown) > min(3, s):
                problems.append("telling_sentences has more sentences than specific_sentences allows (max 3)")

    if isinstance(get("summary"), str) and get("summary").strip():
        words = len(get("summary").split())
        if not 8 <= words <= 30:
            problems.append(f"summary must have 8 to 30 words, has {words}")
    if isinstance(get("evidence_ref"), str) and get("evidence_ref") and isinstance(get("job_id"), str):
        parts = get("evidence_ref").split("/")
        if (
            len(parts) != 3
            or parts[0] != "runs"
            or parts[1] in ("", ".", "..")
            or parts[2] != f"{get('job_id')}.json"
        ):
            problems.append("evidence_ref must be runs/{run_id}/{job_id}.json")
    return problems


def validate_row(row: object) -> SheetRow:
    """Return the row unchanged if it is valid, otherwise raise OUTPUT_INVALID_ROW listing every problem."""
    problems = row_problems(row)
    if problems:
        job_id = row.get("job_id") if isinstance(row, dict) and isinstance(row.get("job_id"), str) else None
        raise IntegrationError("OUTPUT_INVALID_ROW", "; ".join(problems), job_id)
    return cast(SheetRow, row)


def row_to_values(row: SheetRow) -> list:
    """The row as a list in the fixed column order of the sheet."""
    return [row.get(h) for h in HEADERS]
