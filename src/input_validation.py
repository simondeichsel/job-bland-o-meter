"""Input contract (contracts.md, section 1): check raw Arbeitnow records before anything else sees them."""

from __future__ import annotations

import html
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, NavigableString

from src.errors import IntegrationError
from src.records import ValidatedJob

TIMEZONE = ZoneInfo("Europe/Berlin")
MIN_DESCRIPTION_CHARS = 300
FUTURE_TOLERANCE_SECONDS = 24 * 60 * 60

REQUIRED_FIELDS: dict[str, type] = {
    "slug": str,
    "company_name": str,
    "title": str,
    "description": str,
    "url": str,
    "created_at": int,
}
OPTIONAL_FIELDS: dict[str, type] = {
    "remote": bool,
    "location": str,
    "tags": list,
    "job_types": list,
}


BLOCK_TAGS = ["p", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "div", "tr", "ul", "ol", "blockquote"]


def html_to_text(raw_html: str) -> str:
    """Arbeitnow sends escaped HTML ("&lt;p&gt;..."). Unescape and remove tags.

    Paragraphs, list items and headings become separate lines (so every bullet can be judged on its own);
    whitespace inside a line is collapsed and empty lines are dropped.
    """
    soup = BeautifulSoup(html.unescape(raw_html), "html.parser")
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before(NavigableString("\n"))
        tag.insert_after(NavigableString("\n"))
    lines = (re.sub(r"\s+", " ", line).strip() for line in soup.get_text(" ").split("\n"))
    return "\n".join(line for line in lines if line)


def _has_type(value: object, expected: type) -> bool:
    # bool is a subclass of int in Python, so True must not pass as a timestamp.
    if expected is int:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, expected)


def validate_record(raw: object, now: float | None = None) -> ValidatedJob:
    """Return a clean record, or raise IntegrationError with the first rule that fails.

    Order: presence of required fields → types of all fields → values (https, date, length).
    """
    if not isinstance(raw, dict):
        raise IntegrationError("INPUT_INVALID_TYPE", f"a job record must be a JSON object, got {type(raw).__name__}")

    job_id = raw.get("slug") if isinstance(raw.get("slug"), str) else None

    for field in REQUIRED_FIELDS:
        value = raw.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise IntegrationError("INPUT_MISSING_FIELD", "required field is missing or empty", job_id, field)

    for field, expected in REQUIRED_FIELDS.items():
        if not _has_type(raw[field], expected):
            raise IntegrationError(
                "INPUT_INVALID_TYPE",
                f"expected {expected.__name__}, got {type(raw[field]).__name__} ({raw[field]!r:.40})",
                job_id,
                field,
            )
    for field, expected in OPTIONAL_FIELDS.items():
        if field in raw and raw[field] is not None and not _has_type(raw[field], expected):
            raise IntegrationError(
                "INPUT_INVALID_TYPE", f"expected {expected.__name__}, got {type(raw[field]).__name__}", job_id, field
            )
        if expected is list and isinstance(raw.get(field), list) and not all(isinstance(x, str) for x in raw[field]):
            raise IntegrationError("INPUT_INVALID_TYPE", "expected a list of strings", job_id, field)

    # Value rules: the type is right, the value is not.
    if not raw["url"].startswith("https://"):
        raise IntegrationError("INPUT_INVALID_VALUE", "url must start with https://", job_id, "url")
    now = time.time() if now is None else now
    if raw["created_at"] > now + FUTURE_TOLERANCE_SECONDS:
        raise IntegrationError("INPUT_INVALID_VALUE", "created_at is in the future", job_id, "created_at")
    try:
        posted_date = datetime.fromtimestamp(raw["created_at"], TIMEZONE).date().isoformat()
    except (OverflowError, OSError, ValueError) as exc:
        raise IntegrationError(
            "INPUT_INVALID_VALUE", "timestamp is outside the supported date range", job_id, "created_at"
        ) from exc

    text = html_to_text(raw["description"])
    if len(text) < MIN_DESCRIPTION_CHARS:
        raise IntegrationError(
            "INPUT_TOO_SHORT",
            f"description has {len(text)} characters after HTML removal, needs at least {MIN_DESCRIPTION_CHARS}",
            job_id,
            "description",
        )

    return {
        "job_id": raw["slug"].strip(),
        "company": raw["company_name"].strip(),
        "title": raw["title"].strip(),
        "url": raw["url"].strip(),
        "created_at": raw["created_at"],
        "posted_date": posted_date,
        "description_text": text,
        "remote": raw.get("remote") or False,
        "location": raw.get("location") or "",
        "tags": raw.get("tags") or [],
        "job_types": raw.get("job_types") or [],
    }


def validate_batch(
    raw_records: list, known_job_ids: set[str] | frozenset[str] = frozenset(), now: float | None = None
) -> tuple[list[ValidatedJob], list[IntegrationError]]:
    """Validate every record. Returns (valid, rejected).

    A record is a DUPLICATE_SOURCE_RECORD if its job_id is in `known_job_ids` (already in the sheet)
    or appeared earlier in the same batch.
    """
    valid: list[ValidatedJob] = []
    rejected: list[IntegrationError] = []
    seen: set[str] = set()
    for raw in raw_records:
        try:
            record = validate_record(raw, now=now)
        except IntegrationError as err:
            rejected.append(err)
            continue
        job_id = record["job_id"]
        if job_id in known_job_ids:
            rejected.append(IntegrationError("DUPLICATE_SOURCE_RECORD", "already in the destination sheet", job_id))
        elif job_id in seen:
            rejected.append(IntegrationError("DUPLICATE_SOURCE_RECORD", "appears twice in this batch", job_id))
        else:
            seen.add(job_id)
            valid.append(record)
    return valid, rejected
