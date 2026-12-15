import csv
import json
from pathlib import Path

import pytest

from src.errors import IntegrationError
from src.output_validation import HEADERS, label_for, row_problems, validate_row
from src.sheets_client import GoogleSheetClient, MockSheetClient, make_client
from tests.fakes import CONNECTION_ERROR, NO_SLEEP, FakeHTTPError, FakeWorksheet

EXAMPLES = Path(__file__).parent.parent / "examples"
ROW = json.loads((EXAMPLES / "output_record.json").read_text())["row"]
REJECTED_EXAMPLE = {"job_id": ROW["job_id"], "label": "maybe", "specificity_score": 120, "salary": "£80k-£95k"}


# --------------------------------------------------------------- row check


def test_example_row_is_valid():
    assert row_problems(ROW) == []
    assert list(ROW) == HEADERS


def test_contract_rejected_example_is_rejected_for_the_documented_reasons():
    with pytest.raises(IntegrationError) as err:
        validate_row(REJECTED_EXAMPLE)
    assert err.value.code == "OUTPUT_INVALID_ROW"
    msg = err.value.message
    assert "missing columns" in msg and "label must be one of" in msg and "specificity_score must be" in msg


@pytest.mark.parametrize(
    "change, problem",
    [
        ({"remote_policy": "sometimes"}, "remote_policy must be one of"),
        ({"posted_date": "14.12.2026"}, "posted_date must be YYYY-MM-DD"),
        ({"facts_found": 5}, "specificity_score does not match facts_found"),
        ({"label": "skip"}, "label does not match specificity_score"),
        ({"specificity_score": True}, "specificity_score must be an integer"),
        ({"summary": "Too short."}, "summary must have 8 to 30 words"),
        ({"url": "http://x.example"}, "url must start with https://"),
        ({"evidence_ref": "somewhere.json"}, "evidence_ref must be"),
        ({"boilerplate_count": 1}, "top_boilerplate has more phrases"),
        ({"extra": "x"}, "unknown columns: extra"),
    ],
)
def test_row_rules(change, problem):
    assert any(problem in p for p in row_problems({**ROW, **change}))


def test_label_thresholds():
    assert [label_for(s) for s in (100, 50, 49, 25, 24, 0)] == ["read", "read", "skim", "skim", "skip", "skip"]


# --------------------------------------------------------------- mock destination


def test_mock_appends_and_finds_duplicates(tmp_path):
    client = MockSheetClient(tmp_path / "sheet.csv")
    client.check_headers()
    assert client.existing_job_ids() == set()
    result = client.append_row(ROW)
    assert result["updatedRange"] == "mock_sheet!A2:Q2"
    assert client.existing_job_ids() == {ROW["job_id"]}
    with (tmp_path / "sheet.csv").open() as f:
        rows = list(csv.reader(f))
    assert rows[0] == HEADERS and rows[1][0] == ROW["job_id"]


def test_mock_never_writes_an_invalid_row(tmp_path):
    client = MockSheetClient(tmp_path / "sheet.csv")
    with pytest.raises(IntegrationError) as err:
        client.append_row({**ROW, "label": "maybe"})
    assert err.value.code == "OUTPUT_INVALID_ROW"
    assert client.existing_job_ids() == set()


def test_mock_detects_wrong_headers(tmp_path):
    path = tmp_path / "sheet.csv"
    path.write_text("job_id,something_else\n")
    with pytest.raises(IntegrationError) as err:
        MockSheetClient(path).check_headers()
    assert err.value.code == "DEST_API_ERROR"


# --------------------------------------------------------------- Google Sheets client (fake worksheet)


def test_google_client_appends_and_reads_ids():
    ws = FakeWorksheet(rows=[HEADERS, ["old-job"] + [""] * 16])
    client = GoogleSheetClient(ws, sleep=NO_SLEEP)
    client.check_headers()
    assert client.existing_job_ids() == {"old-job"}
    assert client.append_row(ROW) == {"destination": "google_sheets", "updatedRange": "jobs!A3:Q3"}
    assert ws.rows[-1][0] == ROW["job_id"]


def test_google_client_retries_429_and_500_then_succeeds():
    ws = FakeWorksheet(rows=[HEADERS], fail=[FakeHTTPError(429), FakeHTTPError(500)])
    GoogleSheetClient(ws, sleep=NO_SLEEP).append_row(ROW)
    assert ws.append_calls == 3 and len(ws.rows) == 2


def test_google_client_gives_up_with_dest_api_error():
    ws = FakeWorksheet(rows=[HEADERS], fail=[FakeHTTPError(503), CONNECTION_ERROR, FakeHTTPError(503)])
    with pytest.raises(IntegrationError) as err:
        GoogleSheetClient(ws, sleep=NO_SLEEP).append_row(ROW)
    assert err.value.code == "DEST_API_ERROR"
    assert ws.append_calls == 3 and len(ws.rows) == 1


def test_google_client_does_not_retry_auth_errors():
    ws = FakeWorksheet(rows=[HEADERS], fail=[FakeHTTPError(403)])
    with pytest.raises(IntegrationError) as err:
        GoogleSheetClient(ws, sleep=NO_SLEEP).append_row(ROW)
    assert err.value.code == "DEST_AUTH_ERROR"
    assert ws.append_calls == 1


def test_google_client_validates_before_sending():
    ws = FakeWorksheet(rows=[HEADERS])
    with pytest.raises(IntegrationError):
        GoogleSheetClient(ws, sleep=NO_SLEEP).append_row({**ROW, "specificity_score": 120})
    assert ws.append_calls == 0


def test_google_client_detects_wrong_headers():
    with pytest.raises(IntegrationError) as err:
        GoogleSheetClient(FakeWorksheet(rows=[["job_id"]])).check_headers()
    assert err.value.code == "DEST_API_ERROR"


def test_from_env_without_key_file_is_an_auth_error(monkeypatch, tmp_path):
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", str(tmp_path / "missing.json"))
    monkeypatch.setenv("GOOGLE_SHEET_ID", "abc")
    with pytest.raises(IntegrationError) as err:
        GoogleSheetClient.from_env()
    assert err.value.code == "DEST_AUTH_ERROR"


def test_make_client_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("DESTINATION", raising=False)
    assert isinstance(make_client(), MockSheetClient)
    with pytest.raises(ValueError):
        make_client("notion")
