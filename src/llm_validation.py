"""LLM contract (contracts.md, section 2): check the LLM's answer before anything is built from it.

Two levels, from the general rule "never hide a posting because of one bad fact, never write a wrong fact":

- Level 1, the whole answer is unusable (not JSON, missing keys, wrong shape): raise IntegrationError.
  The caller retries once with the reason, then leaves the posting out of this run.
- Level 2, one fact fails a check (quote not in the posting, salary without number or pay word, too long,
  too many items, summary with an unknown number): remove that fact, keep the posting, return a warning.
  A missing or unknown sentence tag counts as generic (G); a telling sentence that is not tagged S is dropped.
"""

from __future__ import annotations

import json
import re
from typing import TypedDict

from src.errors import IntegrationError
from src.records import RemotePolicy
from src.sentences import split_units

SINGLE_FACTS = ["salary", "team_or_reporting_line", "hiring_process", "experience_required", "language_requirements"]
LIST_FACTS = {"tools_and_tech": 10, "measurable_responsibilities": 5}
FACT_KEYS = ["salary", "remote_policy", "team_or_reporting_line", "tools_and_tech", "measurable_responsibilities",
             "hiring_process", "experience_required", "language_requirements"]
TOP_KEYS = ["facts", "sentence_tags", "telling_sentences", "summary"]
TAGS = ("S", "G", "A")
MAX_TELLING = 3
MIN_TAG_COVERAGE = 0.5  # fewer valid tags than this share of the sentences: the answer is unusable
REMOTE_VALUES = ("remote", "hybrid", "onsite", "not_stated")
QUOTE_MIN, QUOTE_MAX = 3, 200
SUMMARY_MIN_WORDS, SUMMARY_MAX_WORDS = 8, 30

PAY_WORDS = re.compile(
    r"(?<!\w)(salary|salaries|pay|paid|compensation|gross|base|ote|per (year|annum|month|hour)|p\.\s?a\.?|annual|"
    r"gehalt|vergütung|verguetung|brutto|jährlich|jaehrlich|monatlich|pro (jahr|monat|stunde)|jahresgehalt|"
    r"salaire|rémunération|brut)(?!\w)",
    re.IGNORECASE,
)
# A quote with a number and a pay word can still be about money that is not pay ("a salary or €500k in funding").
NOT_PAY_WORDS = re.compile(
    r"(?<!\w)(funding|funded|investment|investors?|budget|revenue|turnover|valuation|raised?|"
    r"finanzierung|investition|umsatz)(?!\w)",
    re.IGNORECASE,
)
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

# Typographic variants the LLM may "fix" while copying. Both sides are normalised the same way.
_CHAR_MAP = str.maketrans({"–": "-", "—": "-", "‑": "-", "‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"', " ": " "})


class Warning_(TypedDict):
    code: str
    field: str
    value: object
    reason: str


class CleanFacts(TypedDict):
    salary: str | None
    remote_policy: dict
    team_or_reporting_line: str | None
    tools_and_tech: list[str]
    measurable_responsibilities: list[str]
    hiring_process: str | None
    experience_required: str | None
    language_requirements: str | None


class CleanAnswer(TypedDict):
    facts: CleanFacts
    sentence_tags: list[str]        # one tag per sentence of split_units(), in order
    telling_sentences: list[int]    # 1-based sentence numbers, all tagged S, at most 3
    summary: str


def normalise(text: str) -> str:
    """Lower case, unify dashes/quotes, collapse whitespace. Used for the verbatim comparison only."""
    return re.sub(r"\s+", " ", text.translate(_CHAR_MAP)).strip().lower()


# --------------------------------------------------------------------------- level 1


def parse_json(raw_text: str, job_id: str | None = None) -> dict:
    """Level 1: the answer must be a JSON object. Tolerates a ```json fence around it."""
    text = raw_text.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise IntegrationError("LLM_INVALID_JSON", f"answer is not valid JSON ({exc})", job_id) from exc
    if not isinstance(data, dict):
        raise IntegrationError("LLM_INVALID_JSON", f"answer must be a JSON object, got {type(data).__name__}", job_id)
    return data


def check_shape(data: dict, job_id: str | None = None) -> None:
    """Level 1: required keys present and of the right type. Raises on the first problem."""
    for key in TOP_KEYS:
        if key not in data:
            raise IntegrationError("LLM_MISSING_FIELD", "required key is missing", job_id, key)
    facts = data["facts"]
    if not isinstance(facts, dict):
        raise IntegrationError("LLM_INVALID_VALUE", "must be an object", job_id, "facts")
    for key in FACT_KEYS:
        if key not in facts:
            raise IntegrationError("LLM_MISSING_FIELD", "required key is missing", job_id, f"facts.{key}")
    for key in SINGLE_FACTS:
        if facts[key] is not None and not isinstance(facts[key], str):
            raise IntegrationError("LLM_INVALID_VALUE", "must be a string or null", job_id, f"facts.{key}")
    for key in LIST_FACTS:
        if not isinstance(facts[key], list):
            raise IntegrationError("LLM_INVALID_VALUE", "must be a list", job_id, f"facts.{key}")
    remote = facts["remote_policy"]
    if not isinstance(remote, dict) or "value" not in remote:
        raise IntegrationError("LLM_INVALID_VALUE", "must be an object with 'value' and 'quote'", job_id, "facts.remote_policy")
    if remote["value"] not in REMOTE_VALUES:
        raise IntegrationError(
            "LLM_INVALID_VALUE", f"must be one of {list(REMOTE_VALUES)}, got {remote['value']!r}", job_id, "facts.remote_policy.value"
        )
    if remote.get("quote") is not None and not isinstance(remote.get("quote"), str):
        raise IntegrationError("LLM_INVALID_VALUE", "must be a string or null", job_id, "facts.remote_policy.quote")
    if not isinstance(data["sentence_tags"], dict):
        raise IntegrationError("LLM_INVALID_VALUE", 'must be an object like {"1": "S", "2": "G"}', job_id, "sentence_tags")
    if not isinstance(data["telling_sentences"], list):
        raise IntegrationError("LLM_INVALID_VALUE", "must be a list of sentence numbers", job_id, "telling_sentences")
    if not isinstance(data["summary"], str):
        raise IntegrationError("LLM_INVALID_VALUE", "must be a string", job_id, "summary")


# --------------------------------------------------------------------------- level 2


def _quote_problem(quote: object, source: str) -> tuple[str, str] | None:
    """Why a quote cannot be kept, as (code, reason), or None if it is fine."""
    if not isinstance(quote, str):
        return "LLM_FACT_MISMATCH", "not a string"
    q = normalise(quote)
    if not QUOTE_MIN <= len(q) <= QUOTE_MAX:
        return "LLM_FACT_MISMATCH", f"quote must be {QUOTE_MIN} to {QUOTE_MAX} characters, has {len(q)}"
    if q not in source:
        return "LLM_QUOTE_NOT_IN_SOURCE", "quote does not occur in the posting"
    return None


def _salary_problem(quote: str) -> str | None:
    has_number, has_pay_word = bool(NUMBER.search(quote)), bool(PAY_WORDS.search(quote))
    if has_number and has_pay_word:
        other_money = NOT_PAY_WORDS.search(quote)
        return f"the number may not be pay: the quote mentions {other_money.group(0)!r}" if other_money else None
    missing = " and ".join(w for w, ok in (("a number", has_number), ("a pay word", has_pay_word)) if not ok)
    return f"a salary quote needs a number and a pay word; missing {missing}"


def check_tag_coverage(data: dict, description_text: str, job_id: str | None = None) -> None:
    """Level 1: an answer that tags fewer than half of the sentences cannot give a fair score."""
    n = len(split_units(description_text))
    valid = sum(1 for i in range(1, n + 1) if data["sentence_tags"].get(str(i)) in TAGS)
    if n and valid < MIN_TAG_COVERAGE * n:
        raise IntegrationError(
            "LLM_INVALID_VALUE", f"only {valid} of {n} sentences have a valid tag (S, G or A); tag every sentence", job_id, "sentence_tags"
        )


def clean_answer(data: dict, description_text: str) -> tuple[CleanAnswer, list[Warning_]]:
    """Level 2: keep only facts that pass every check. Call check_shape() and check_tag_coverage() first."""
    source = normalise(description_text)
    warnings: list[Warning_] = []

    def drop(code: str, field: str, value: object, reason: str) -> None:
        warnings.append({"code": code, "field": field, "value": value, "reason": reason})

    def keep_quote(field: str, quote: object) -> str | None:
        problem = _quote_problem(quote, source)
        if problem:
            drop(problem[0], field, quote, problem[1])
            return None
        return quote.strip()  # type: ignore[union-attr]

    facts = data["facts"]
    clean: dict = {}

    for key in SINGLE_FACTS:
        value = facts[key]
        clean[key] = None if value is None or not value.strip() else keep_quote(f"facts.{key}", value)
    if clean["salary"] is not None:
        reason = _salary_problem(clean["salary"])
        if reason:
            drop("LLM_FACT_MISMATCH", "facts.salary", clean["salary"], reason)
            clean["salary"] = None

    for key, limit in LIST_FACTS.items():
        kept = [q for i, item in enumerate(facts[key]) if (q := keep_quote(f"facts.{key}[{i}]", item)) is not None]
        kept = list(dict.fromkeys(kept))  # remove exact repeats, keep order
        if len(kept) > limit:
            drop("LLM_FACT_MISMATCH", f"facts.{key}", kept[limit:], f"more than {limit} items; extra items removed")
            kept = kept[:limit]
        clean[key] = kept

    remote = facts["remote_policy"]
    value: RemotePolicy = remote["value"]
    quote = remote.get("quote")
    if value == "not_stated":
        clean["remote_policy"] = {"value": "not_stated", "quote": None}
    elif quote is None or not str(quote).strip():
        drop("LLM_FACT_MISMATCH", "facts.remote_policy", value, "a remote policy other than not_stated needs a quote")
        clean["remote_policy"] = {"value": "not_stated", "quote": None}
    else:
        kept_quote = keep_quote("facts.remote_policy.quote", quote)
        clean["remote_policy"] = {"value": value, "quote": kept_quote} if kept_quote else {"value": "not_stated", "quote": None}

    n = len(split_units(description_text))
    raw_tags = data["sentence_tags"]
    tags = [raw_tags.get(str(i)) for i in range(1, n + 1)]
    bad = [i for i, t in enumerate(tags, 1) if t not in TAGS]
    if bad:
        drop("LLM_FACT_MISMATCH", "sentence_tags", bad, "missing or unknown tag; counted as generic (G)")
    tags = [t if t in TAGS else "G" for t in tags]
    unknown = [k for k in raw_tags if k not in {str(i) for i in range(1, n + 1)}]
    if unknown:
        drop("LLM_FACT_MISMATCH", "sentence_tags", unknown, "no sentence with this number; ignored")

    telling: list[int] = []
    for item in data["telling_sentences"]:
        if isinstance(item, str) and item.strip().isdigit():
            item = int(item)  # "3" and 3 mean the same sentence
        ok = isinstance(item, int) and not isinstance(item, bool) and 1 <= item <= n and tags[item - 1] == "S"
        if not ok:
            drop("LLM_FACT_MISMATCH", "telling_sentences", item, "not the number of a sentence tagged S")
        elif item not in telling:
            telling.append(item)
    if len(telling) > MAX_TELLING:
        drop("LLM_FACT_MISMATCH", "telling_sentences", telling[MAX_TELLING:], f"more than {MAX_TELLING} items; extra items removed")
        telling = telling[:MAX_TELLING]

    summary = " ".join(data["summary"].split())
    words = len(summary.split())
    unknown_numbers = [n for n in NUMBER.findall(summary) if normalise(n) not in source]
    if summary and not SUMMARY_MIN_WORDS <= words <= SUMMARY_MAX_WORDS:
        drop("LLM_FACT_MISMATCH", "summary", summary, f"must have {SUMMARY_MIN_WORDS} to {SUMMARY_MAX_WORDS} words, has {words}")
        summary = ""
    elif unknown_numbers:
        drop("LLM_FACT_MISMATCH", "summary", summary, f"numbers not in the posting: {unknown_numbers}")
        summary = ""

    return {"facts": clean, "sentence_tags": tags, "telling_sentences": telling, "summary": summary}, warnings  # type: ignore[typeddict-item]


def check_answer(raw_text: str, description_text: str, job_id: str | None = None) -> tuple[CleanAnswer, list[Warning_]]:
    """Both levels: parse, check the shape (raises), then clean the facts (warnings)."""
    data = parse_json(raw_text, job_id)
    check_shape(data, job_id)
    check_tag_coverage(data, description_text, job_id)
    return clean_answer(data, description_text)
