"""Create a 'labels' tab with 10 real postings for a blind hand check (success criteria S4 + S6).

The human fills in my_label (read / skim / skip) and salary_stated (yes / no) BEFORE seeing the tool's result.
The raw source records are saved to examples/labelled_10_source.json, so the tool can later be run on exactly
these postings (`--from-file`) and scripts/evaluate_labels.py can compare.

Run once:  python -m scripts.make_label_sheet
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.errors import IntegrationError
from src.input_validation import validate_batch
from src.sheets_client import GoogleSheetClient
from src.source_client import DEFAULT_KEYWORDS, exclude_student_roles, fetch_jobs, filter_by_keywords

TAB = "labels"
SOURCE_FILE = Path("examples/labelled_10_source.json")
HEADERS = ["job_id", "company", "title", "location", "url", "my_label", "salary_stated", "notes"]
SAMPLE_SIZE = 10


def pick_sample(valid: list[dict]) -> list[dict]:
    """10 postings: at most one per template company, newest first, so the sample is varied."""
    candidates = exclude_student_roles(filter_by_keywords(valid, DEFAULT_KEYWORDS, max_jobs=50))
    picked, companies = [], set()
    for record in candidates:
        if record["company"] in companies:
            continue
        companies.add(record["company"])
        picked.append(record)
        if len(picked) == SAMPLE_SIZE:
            break
    return picked


def add_dropdowns(ws, rows: int) -> None:
    def rule(col: int, values: list[str]) -> dict:
        return {
            "setDataValidation": {
                "range": {"sheetId": ws.id, "startRowIndex": 1, "endRowIndex": rows + 1, "startColumnIndex": col, "endColumnIndex": col + 1},
                "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in values]}, "showCustomUi": True, "strict": True},
            }
        }

    ws.spreadsheet.batch_update({"requests": [rule(5, ["read", "skim", "skip"]), rule(6, ["yes", "no"])]})


def main() -> int:
    load_dotenv(".env")
    if SOURCE_FILE.exists():
        print(f"{SOURCE_FILE} already exists; delete it first to draw a new sample")
        return 1
    try:
        raw = fetch_jobs()
        valid, _ = validate_batch(raw)
        sample = pick_sample(valid)
        ids = {r["job_id"] for r in sample}
        raw_by_id = {r["slug"]: r for r in raw if isinstance(r, dict) and r.get("slug") in ids}
        SOURCE_FILE.write_text(json.dumps([raw_by_id[r["job_id"]] for r in sample], indent=2, ensure_ascii=False), encoding="utf-8")

        ws = GoogleSheetClient.from_env(TAB, create_tab=True).ws
        if ws.row_values(1):
            print(f"FAIL tab '{TAB}' is not empty")
            return 1
        ws.append_rows([HEADERS] + [[r["job_id"], r["company"], r["title"], r["location"], r["url"], "", "", ""] for r in sample], value_input_option="RAW")
        add_dropdowns(ws, len(sample))
        print(f"OK wrote {len(sample)} postings to tab '{TAB}' and {SOURCE_FILE}")
        for r in sample:
            print(f"  {r['company'][:22]:22} | {r['title'][:70]}")
        return 0
    except IntegrationError as err:
        print(f"FAIL {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
