"""Source system: the Arbeitnow job board API (or a JSON file for offline runs).

This module only *loads* raw records. Checking them is input_validation.py's job.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import requests

from src.errors import IntegrationError
from src.retry import with_retries

ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"
TIMEOUT_SECONDS = 10
MAX_PAGES = 3
MAX_JOBS = 50
DEFAULT_KEYWORDS = ['product manager', 'product owner', 'consultant', 'consulting']


class _RetryableSourceError(Exception):
    """Timeout, connection error, 429, 5xx or a broken JSON body: worth another attempt."""


def fetch_page(page: int, session: requests.Session | None = None, sleep=None) -> list[dict]:
    """GET one page (300 jobs) from Arbeitnow and return the raw job records.

    Raises IntegrationError(SOURCE_API_ERROR) after 3 failed attempts, or at once for a 4xx error.
    """
    http = session or requests.Session()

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


def fetch_jobs(pages: int = 1, session: requests.Session | None = None, sleep=None) -> list[dict]:
    """Fetch pages 1..pages (at most MAX_PAGES) and return all raw records."""
    if not 1 <= pages <= MAX_PAGES:
        raise ValueError(f"pages must be between 1 and {MAX_PAGES}, got {pages}")
    records: list[dict] = []
    for page in range(1, pages + 1):
        records.extend(fetch_page(page, session=session, sleep=sleep))
    return records


def load_from_file(path: str | Path) -> list[dict]:
    """Offline source. Accepts a single record, a list of records, or an Arbeitnow body {"data": [...]}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        return data["data"]
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return data
    raise ValueError(f"{path}: expected a JSON object or list")


def filter_by_keywords(records: list[dict], keywords: list[str], max_jobs: int = 20) -> list[dict]:
    """Keep records whose title contains one of the keywords as a whole word or phrase (case ignored).

    Returns the newest `max_jobs` records, newest first. Expects *validated* records
    (with `title` and `created_at`), so it runs after input validation.
    """
    if not 1 <= max_jobs <= MAX_JOBS:
        raise ValueError(f"max_jobs must be between 1 and {MAX_JOBS}, got {max_jobs}")
    words = [k.strip().lower() for k in keywords if k.strip()]
    if not words:
        raise ValueError("at least one keyword is needed")
    pattern = re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b", re.IGNORECASE)
    matching = [r for r in records if pattern.search(r["title"])]
    matching.sort(key=lambda r: r["created_at"], reverse=True)
    return matching[:max_jobs]
