"""Day 2 extra: write validated, filtered jobs to a 'raw_preview' tab WITHOUT the LLM.

Shows that source → validation → filter → Google Sheets works with real data before the AI step exists.
Writes to its own tab (created if missing), never to 'jobs'. Job IDs already in the tab are skipped,
so running it twice adds no duplicates.

Run:  python -m scripts.raw_preview [--max-jobs 20] [--pages 10] [--tab raw_preview]
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from dotenv import load_dotenv

from src.errors import IntegrationError
from src.input_validation import validate_batch
from src.locations import where
from src.records import ValidatedJob
from src.sheets_client import GoogleSheetClient
from src.source_client import DEFAULT_KEYWORDS, DEFAULT_PAGES, MAX_PAGES, fetch_jobs, filter_by_keywords

TAB = "raw_preview"
HEADERS = ["job_id", "posted_date", "company", "title", "location", "where", "remote", "tags", "description_chars", "url"]


def to_values(record: ValidatedJob) -> list:
    return [
        record["job_id"],
        record["posted_date"],
        record["company"],
        record["title"],
        record["location"],
        where(record),
        "yes" if record["remote"] else "no",
        ", ".join(record["tags"]),
        len(record["description_text"]),
        record["url"],
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-jobs", type=int, default=20)
    parser.add_argument("--pages", type=int, default=DEFAULT_PAGES, choices=range(1, MAX_PAGES + 1))
    parser.add_argument("--tab", default=TAB)
    args = parser.parse_args()
    load_dotenv()

    try:
        sheet = GoogleSheetClient.from_env(args.tab, create_tab=True)
        ws = sheet.ws
        if ws.row_values(1) != HEADERS:
            if ws.row_values(1):
                print(f"FAIL tab '{args.tab}' has a different header row; clear the tab and run again")
                return 1
            ws.append_row(HEADERS, value_input_option="RAW")
        already = set(ws.col_values(1)[1:])

        raw = fetch_jobs(pages=args.pages)
        valid, rejected = validate_batch(raw, known_job_ids=already)
        kept = filter_by_keywords(valid, DEFAULT_KEYWORDS, max_jobs=args.max_jobs)
        print(f"fetched {len(raw)} | valid {len(valid)} | rejected {len(rejected)} {dict(Counter(e.code for e in rejected))}")
        print(f"product management title + Germany or remote → {len(kept)} jobs to write")
        if not kept:
            print("nothing new to write")
            return 0

        response = ws.append_rows([to_values(r) for r in kept], value_input_option="RAW")
        print(f"OK wrote {len(kept)} rows to {response.get('updates', {}).get('updatedRange', args.tab)}")
        for r in kept:
            print(f"  {r['posted_date']} | {r['company'][:24]:24} | {r['title'][:55]:55} | {where(r)}")
        return 0
    except IntegrationError as err:
        print(f"FAIL {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
