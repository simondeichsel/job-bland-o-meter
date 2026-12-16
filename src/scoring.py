"""Deterministic scoring rules from section 3 of contracts.md. Code, not the LLM, computes these.

The LLM tags each sentence: S (specific: says something about this job that cannot be guessed from the
company and the title), G (generic) or A (admin: headings, legal text, how to apply). Code counts the tags.
"""

from __future__ import annotations

from typing import Any

from src.records import Label

TOTAL_FACTS = 8
MIN_RESPONSIBILITIES = 2  # one concrete responsibility is not yet "found"

SHORT_POSTING_PRIOR = 5   # imaginary generic sentences: a few specific sentences cannot reach a top score
# Round thresholds fitted on the 20 hand-labelled postings (evidence/specificity_evaluation.md).
# Not yet confirmed on a new blind set.
CLEAR_MIN_SCORE, SOME_MIN_SCORE = 35, 25


def count_tags(tags: list[str]) -> tuple[int, int]:
    """(specific, generic). Admin sentences count for neither."""
    return tags.count("S"), tags.count("G")


def score_for(specific: int, generic: int) -> int:
    """Share of specific sentences, corrected for short postings: 100 * S / (S + G + 5)."""
    return round(100 * specific / (specific + generic + SHORT_POSTING_PRIOR))


def label_for(score: int) -> Label:
    """clear if score >= 35, some details if 25 to 34, vague if under 25."""
    if score >= CLEAR_MIN_SCORE:
        return "clear"
    if score >= SOME_MIN_SCORE:
        return "some details"
    return "vague"


def count_facts(facts: dict[str, Any]) -> int:
    """A fact counts as found if it survived the checks: not null / not 'not_stated', lists long enough."""
    found = 0
    for key in ("salary", "team_or_reporting_line", "hiring_process", "experience_required", "language_requirements"):
        found += facts.get(key) is not None
    found += facts.get("remote_policy", {}).get("value", "not_stated") != "not_stated"
    found += len(facts.get("tools_and_tech", [])) >= 1
    found += len(facts.get("measurable_responsibilities", [])) >= MIN_RESPONSIBILITIES
    return found
