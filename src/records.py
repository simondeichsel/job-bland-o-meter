"""Data shapes after validation. Raw external data still needs runtime checks."""

from typing import Literal, TypedDict

Label = Literal["clear", "some details", "vague"]
RemotePolicy = Literal["remote", "hybrid", "onsite", "not_stated"]


class ValidatedJob(TypedDict):
    job_id: str
    company: str
    title: str
    url: str
    created_at: int
    posted_date: str
    description_text: str
    remote: bool
    location: str
    tags: list[str]
    job_types: list[str]


class SheetRow(TypedDict):
    job_id: str
    run_date: str
    posted_date: str
    company: str
    title: str
    location: str
    url: str
    label: Label
    specificity_score: int
    specific_sentences: int
    generic_sentences: int
    facts_found: int
    salary: str
    remote_policy: RemotePolicy
    telling_sentences: str
    summary: str
    model: str
    evidence_ref: str
