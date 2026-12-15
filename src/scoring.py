"""Deterministic scoring rules from section 3 of contracts.md."""

from src.records import Label

TOTAL_FACTS = 8


def score_for(facts_found: int) -> int:
    return round(100 * facts_found / TOTAL_FACTS)


def label_for(score: int) -> Label:
    if score >= 50:
        return "read"
    if score >= 25:
        return "skim"
    return "skip"
