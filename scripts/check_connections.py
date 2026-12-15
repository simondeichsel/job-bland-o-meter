"""Day 2: test both system connections WITHOUT the LLM.

1. Source: fetch page 1 from Arbeitnow, validate every record, count results per error code.
2. Destination: open the Google Sheet, check the 'jobs' header row against the output contract,
   read the job_id column, then write one marked test row to the 'connection_test' tab and read it back.
   The 'jobs' tab is never written to.

Run:  python -m scripts.check_connections
Exit code 0 = both connections work.
"""

from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime

from dotenv import load_dotenv

from src.errors import IntegrationError
from src.input_validation import TIMEZONE, validate_batch
from src.sheets_client import GoogleSheetClient
from src.source_client import fetch_jobs


def check_source() -> bool:
    print("== 1. Source: Arbeitnow API ==")
    try:
        raw = fetch_jobs(pages=1)
    except IntegrationError as err:
        print(f"FAIL {err}")
        return False
    valid, rejected = validate_batch(raw)
    print(f"fetched {len(raw)} records | valid {len(valid)} | rejected {len(rejected)}")
    for code, count in sorted(Counter(e.code for e in rejected).items()):
        print(f"  {code}: {count}")
    for err in rejected[:3]:
        print(f"  e.g. {err}")
    ok = len(raw) > 0 and len(valid) > 0
    print("OK source connection works" if ok else "FAIL no valid records")
    return ok


def check_destination() -> bool:
    print("\n== 2. Destination: Google Sheets API ==")
    try:
        jobs = GoogleSheetClient.from_env("jobs")
        jobs.check_headers()
        print("OK tab 'jobs' opened, header row matches the 17 contract columns")
        print(f"OK tab 'jobs' currently holds {len(jobs.existing_job_ids())} job_id(s)")

        test_tab = GoogleSheetClient.from_env("connection_test", create_tab=True)
        stamp = datetime.now(TIMEZONE).isoformat(timespec="seconds")
        values = ["CONNECTION_TEST", stamp, "written by scripts/check_connections.py, safe to delete"]
        result = test_tab.append_test_row(values)
        print(f"OK wrote test row to {result['updatedRange']}")
        back = test_tab.read_last_row()
        if back[:2] != values[:2]:
            print(f"FAIL read back {back}, expected {values}")
            return False
        print("OK read the test row back, it matches")
        return True
    except IntegrationError as err:
        print(f"FAIL {err}")
        return False


def main() -> int:
    load_dotenv()
    print(f"Connection check {datetime.now(TIMEZONE).isoformat(timespec='seconds')} (no LLM involved)\n")
    source_ok = check_source()
    destination_ok = check_destination()
    print(f"\nRESULT source={'OK' if source_ok else 'FAIL'} destination={'OK' if destination_ok else 'FAIL'}")
    return 0 if source_ok and destination_ok else 1


if __name__ == "__main__":
    sys.exit(main())
