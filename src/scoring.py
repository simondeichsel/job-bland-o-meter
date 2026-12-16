"""Deterministic scoring rules from section 3 of contracts.md. Code, not the LLM, computes these."""

from __future__ import annotations

from typing import Any

from src.records import Label

TOTAL_FACTS = 8
MIN_RESPONSIBILITIES = 2  # one concrete responsibility is not yet "found"


def score_for(facts_found: int) -> int:
    return round(100 * facts_found / TOTAL_FACTS)


def label_for(score: int) -> Label:
    """read if score >= 50, skim if 25 to 49, skip if under 25."""
    if score >= 50:
        return "read"
    if score >= 25:
        return "skim"
    return "skip"


def count_facts(facts: dict[str, Any]) -> int:
    """A fact counts as found if it survived the checks: not null / not 'not_stated', lists long enough."""
    found = 0
    for key in ("salary", "team_or_reporting_line", "hiring_process", "experience_required", "language_requirements"):
        found += facts.get(key) is not None
    found += facts.get("remote_policy", {}).get("value", "not_stated") != "not_stated"
    found += len(facts.get("tools_and_tech", [])) >= 1
    found += len(facts.get("measurable_responsibilities", [])) >= MIN_RESPONSIBILITIES
    return found
