"""Destination system: Google Sheets (real) or a CSV file (safe mock). Both have the same interface.

Every write goes through validate_row() first, so an invalid row cannot reach either destination.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Protocol

from src.errors import IntegrationError
from src.output_validation import HEADERS, row_to_values, validate_row
from src.records import SheetRow
from src.retry import with_retries

LAST_COLUMN = chr(ord("A") + len(HEADERS) - 1)  # 18 columns → R

DEFAULT_TAB = "jobs"
MOCK_PATH = Path("output/mock_sheet.csv")


class SheetClient(Protocol):
    def check_headers(self) -> None: ...
    def existing_job_ids(self) -> set[str]: ...
    def append_row(self, row: SheetRow) -> dict: ...


# --------------------------------------------------------------------------- mock


class MockSheetClient:
    """Writes rows to a local CSV with the same columns as the sheet. Used by tests and DESTINATION=mock."""

    def __init__(self, path: str | Path = MOCK_PATH):
        self.path = Path(path)

    def _ensure_file(self) -> None:
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(HEADERS)

    def check_headers(self) -> None:
        self._ensure_file()
        with self.path.open(newline="", encoding="utf-8") as f:
            first = next(csv.reader(f), [])
        if first != HEADERS:
            raise IntegrationError("DEST_API_ERROR", f"{self.path}: header row does not match the output contract")

    def existing_job_ids(self) -> set[str]:
        self._ensure_file()
        with self.path.open(newline="", encoding="utf-8") as f:
            return {r["job_id"] for r in csv.DictReader(f) if r.get("job_id")}

    def append_row(self, row: SheetRow) -> dict:
        values = row_to_values(validate_row(row))
        self._ensure_file()
        with self.path.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(values)
        with self.path.open(newline="", encoding="utf-8") as f:
            line = sum(1 for _ in csv.reader(f))
        return {"destination": "mock", "updatedRange": f"mock_sheet!A{line}:{LAST_COLUMN}{line}"}


# --------------------------------------------------------------------------- Google Sheets


def _status_of(exc: Exception) -> int | None:
    response = getattr(exc, "response", None)
    return getattr(response, "status_code", None)


def _is_retryable(exc: Exception) -> bool:
    import requests

    status = _status_of(exc)
    if status is not None:
        return status == 429 or status >= 500
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


class GoogleSheetClient:
    """Google Sheets API v4 through gspread. `worksheet` is a gspread Worksheet (or a fake in tests)."""

    def __init__(self, worksheet, sleep=None):
        self.ws = worksheet
        self._retry_kwargs = {"sleep": sleep} if sleep else {}

    @classmethod
    def from_env(cls, tab: str = DEFAULT_TAB, create_tab: bool = False) -> "GoogleSheetClient":
        """Open the sheet from GOOGLE_SERVICE_ACCOUNT_FILE and GOOGLE_SHEET_ID. Auth problems → DEST_AUTH_ERROR.

        create_tab=True adds a missing tab (only used for the connection_test tab, never for 'jobs').
        """
        import gspread

        key_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "")
        sheet_id = os.getenv("GOOGLE_SHEET_ID", "")
        if not key_file or not Path(key_file).expanduser().is_file():
            raise IntegrationError("DEST_AUTH_ERROR", "GOOGLE_SERVICE_ACCOUNT_FILE is not set or the file does not exist")
        if not sheet_id or sheet_id == "your-sheet-id-from-the-url":
            raise IntegrationError("DEST_AUTH_ERROR", "GOOGLE_SHEET_ID is not set in .env")
        try:
            client = gspread.service_account(filename=str(Path(key_file).expanduser()))
            spreadsheet = client.open_by_key(sheet_id)
            try:
                return cls(spreadsheet.worksheet(tab))
            except gspread.exceptions.WorksheetNotFound:
                if not create_tab:
                    raise
                return cls(spreadsheet.add_worksheet(title=tab, rows=100, cols=5))
        except PermissionError as exc:
            raise _to_integration_error(exc, "opening the sheet") from exc
        except gspread.exceptions.SpreadsheetNotFound as exc:
            raise IntegrationError(
                "DEST_AUTH_ERROR", "sheet not found: check GOOGLE_SHEET_ID and share the sheet with the service account"
            ) from exc
        except gspread.exceptions.WorksheetNotFound as exc:
            raise IntegrationError("DEST_API_ERROR", f"the sheet has no tab named '{tab}'") from exc
        except gspread.exceptions.APIError as exc:
            raise _to_integration_error(exc, "opening the sheet") from exc
        except ValueError as exc:  # broken key file
            raise IntegrationError("DEST_AUTH_ERROR", f"service account key file is not valid: {exc}") from exc

    def _call(self, what: str, fn, *, recover=None):
        try:
            return with_retries(fn, _is_retryable, recover=recover, **self._retry_kwargs)
        except IntegrationError:
            raise
        except Exception as exc:  # noqa: BLE001 - mapped to a contract code below
            raise _to_integration_error(exc, what) from exc

    def check_headers(self) -> None:
        first = self._call("reading the header row", lambda: self.ws.row_values(1))
        if first != HEADERS:
            raise IntegrationError(
                "DEST_API_ERROR", f"header row of tab '{self.ws.title}' does not match the output contract: {first}"
            )

    def existing_job_ids(self) -> set[str]:
        column = self._call("reading the job_id column", lambda: self.ws.col_values(1))
        return {v for v in column[1:] if v}

    def _find_written_row(self, job_id: str, values: list) -> str | None:
        """After an ambiguous write, verify the entire row before reporting success."""
        column = self._call("checking the job_id after a failed append", lambda: self.ws.col_values(1))
        if job_id not in column[1:]:
            return None
        number = column.index(job_id, 1) + 1
        saved = self._call("checking the saved row", lambda: self.ws.row_values(number))
        # Sheets reads numeric cells back as formatted strings.
        if list(map(str, saved)) != list(map(str, values)):
            raise IntegrationError("DUPLICATE_SOURCE_RECORD", "a different row already uses this ID", job_id, "job_id")
        return f"{self.ws.title}!A{number}:{LAST_COLUMN}{number}"

    def append_row(self, row: SheetRow) -> dict:
        values = row_to_values(validate_row(row))

        def append() -> str:
            response = self.ws.append_row(values, value_input_option="RAW")
            return (response or {}).get("updates", {}).get("updatedRange", "")

        updated = self._call("appending a row", append, recover=lambda: self._find_written_row(row["job_id"], values))
        return {"destination": "google_sheets", "updatedRange": updated}

    def append_test_row(self, values: list[str]) -> dict:
        """Only for the Day 2 connection check on the 'connection_test' tab: no row contract there."""
        response = self._call("appending a test row", lambda: self.ws.append_row(values, value_input_option="RAW"))
        return {"destination": "google_sheets", "updatedRange": (response or {}).get("updates", {}).get("updatedRange", "")}

    def read_last_row(self) -> list[str]:
        return self._call("reading back", lambda: self.ws.get_all_values()[-1])


def _to_integration_error(exc: Exception, what: str) -> IntegrationError:
    status = _status_of(exc)
    if isinstance(exc, PermissionError):
        return IntegrationError("DEST_AUTH_ERROR", f"access denied while {what}. Check key permissions and sheet sharing.")
    if status in (401, 403):
        return IntegrationError("DEST_AUTH_ERROR", f"Google refused access while {what} (HTTP {status}); is the sheet shared with the service account?")
    detail = f"HTTP {status}" if status else type(exc).__name__
    return IntegrationError("DEST_API_ERROR", f"Google Sheets failed while {what} ({detail}); retryable errors were tried 3 times")


def make_client(destination: str | None = None) -> SheetClient:
    """DESTINATION=mock (default) or DESTINATION=sheets."""
    choice = (destination or os.getenv("DESTINATION", "mock")).strip().lower()
    if choice == "mock":
        return MockSheetClient()
    if choice == "sheets":
        return GoogleSheetClient.from_env()
    raise ValueError(f"DESTINATION must be 'mock' or 'sheets', got {choice!r}")
