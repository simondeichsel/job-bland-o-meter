"""Source system: the Arbeitnow job board API (or a JSON file for offline runs).

This module only *loads* raw records. Checking them is input_validation.py's job.
"""

from __future__ import annotations

import json
import re
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Callable

import requests

from src.errors import IntegrationError
from src.locations import germany_or_remote
from src.records import ValidatedJob
from src.retry import with_retries

ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"
TIMEOUT_SECONDS = 10
MAX_PAGES = 10          # about one week of postings
PAGE_PAUSE_SECONDS = 2  # Arbeitnow rate-limits faster paging
MAX_JOBS = 50
# Product management roles, from IC to C-level (English + German).
# In a keyword, a space matches any separator and an optional "of":
# "vp product" matches "VP Product", "VP of Product", "VP, Product", "Senior VP - Product".
DEFAULT_KEYWORDS = [
    # individual contributors and team leads
    "product manager", "product owner", "product lead", "product leader",
    "product management", "group product manager",
    # leadership
    "head of product", "director of product", "product director",
    "vp product", "vice president product", "svp product", "evp product",
    "chief product officer", "cpo",
    # German titles
    "produktmanager", "produktmanagerin", "produktmanagement", "produktowner",
]
DEFAULT_PAGES = 10


class _RetryableSourceError(Exception):
    """Timeout, connection error, 429, 5xx or a broken JSON body: worth another attempt."""


def fetch_page(page: int, session: requests.Session | None = None, sleep=None) -> list[dict]:
    """GET one page (300 jobs) from Arbeitnow and return the raw job records.

    Raises IntegrationError(SOURCE_API_ERROR) after 3 failed attempts, or at once for a 4xx error.
    """
    http = session if session is not None else requests

    def call() -> list[dict]:
        try:
            response = http.get(ARBEITNOW_URL, params={"page": page}, timeout=TIMEOUT_SECONDS)
        except (requests.Timeout, requests.ConnectionError) as exc:
            raise _RetryableSourceError(f"network error: {exc}") from exc

        if response.status_code == 429 or response.status_code >= 500:
            raise _RetryableSourceError(f"HTTP {response.status_code}")
        if response.status_code != 200:
            raise IntegrationError("SOURCE_API_ERROR", f"Arbeitnow answered HTTP {response.status_code} for page {page}")

        try:
            body = response.json()
        except ValueError as exc:
            raise _RetryableSourceError("response is not valid JSON") from exc

        if not isinstance(body, dict) or not isinstance(body.get("data"), list):
            raise IntegrationError("SOURCE_API_ERROR", f"page {page}: response has no 'data' list")
        return body["data"]

    kwargs = {"sleep": sleep} if sleep else {}
    try:
        return with_retries(call, lambda e: isinstance(e, _RetryableSourceError), **kwargs)
    except _RetryableSourceError as exc:
        raise IntegrationError("SOURCE_API_ERROR", f"Arbeitnow failed 3 times for page {page}: {exc}") from exc


def fetch_jobs(pages: int = DEFAULT_PAGES, session: requests.Session | None = None, sleep=None) -> list[dict]:
    """Fetch pages 1..pages (at most MAX_PAGES), pausing between pages, and return all raw records.

    Pages overlap because new jobs arrive every hour; input validation removes the duplicates.
    An empty page means there are no older jobs, so fetching stops there.
    """
    if not 1 <= pages <= MAX_PAGES:
        raise ValueError(f"pages must be between 1 and {MAX_PAGES}, got {pages}")
    pause = sleep or time.sleep
    records: list[dict] = []
    # Only close sessions we created. Callers retain ownership of injected sessions.
    with (requests.Session() if session is None else nullcontext(session)) as http:
        for page in range(1, pages + 1):
            if page > 1:
                pause(PAGE_PAUSE_SECONDS)
            data = fetch_page(page, session=http, sleep=sleep)
            if not data:
                break
            records.extend(data)
    return records


def load_from_file(path: str | Path) -> list[dict]:
    """Offline source. Accepts a single record, a list of records, or an Arbeitnow body {"data": [...]}.

    Test-case files (examples/input_invalid.json) wrap each record as {"case": "...", "record": {...}};
    those are unwrapped so the command line sees the same records as the tests.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        data = data["data"]
    elif isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON object or list")
    return [item["record"] if isinstance(item, dict) and set(item) == {"case", "record"} else item for item in data]


# Student and trainee roles are not the target (decision 2026-12-16).
_STUDENT_ROLE = re.compile(
    r"(?<!\w)(werkstudent\w*|praktik\w*|intern|internship|trainee|stagiaire|stage|working student)(?!\w)",
    re.IGNORECASE,
)


def exclude_student_roles(records: list[ValidatedJob]) -> list[ValidatedJob]:
    """Drop Werkstudent, Praktikum, intern, trainee and similar titles."""
    return [r for r in records if not _STUDENT_ROLE.search(r["title"])]


def _keyword_regex(keyword: str) -> str:
    """Words must appear in order; between them any separator (space, comma, dash) and an optional "of"."""
    parts = [re.escape(p) for p in keyword.split() if p != "of"]
    return r"\W+(?:of\W+)?".join(parts)


def filter_by_keywords(
    records: list[ValidatedJob],
    keywords: list[str],
    max_jobs: int = 20,
    location_rule: Callable[[ValidatedJob], bool] | None = germany_or_remote,
) -> list[ValidatedJob]:
    """Keep records whose title contains one of the keywords as a whole word or phrase (case ignored)
    and that pass `location_rule` (default: Germany or remote, see src/locations.py; None = any location).

    Returns the newest `max_jobs` records, newest first. Expects *validated* records
    (with `title` and `created_at`), so it runs after input validation.
    """
    if not 1 <= max_jobs <= MAX_JOBS:
        raise ValueError(f"max_jobs must be between 1 and {MAX_JOBS}, got {max_jobs}")
    words = [k.strip().lower() for k in keywords if k.strip()]
    if not words:
        raise ValueError("at least one keyword is needed")
    pattern = re.compile(r"\b(" + "|".join(_keyword_regex(w) for w in words) + r")\b", re.IGNORECASE)
    matching = [
        r for r in records
        if pattern.search(r["title"]) and (location_rule is None or location_rule(r))
    ]
    matching.sort(key=lambda r: r["created_at"], reverse=True)
    return matching[:max_jobs]
