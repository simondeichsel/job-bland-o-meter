"""The whole pipeline offline: fake LLM, mock CSV destination, evidence in a temp folder."""

import csv
import json
from pathlib import Path

import pytest

from src.errors import IntegrationError
from src.evidence import RunEvidence
from src.integration import main, run
from src.sheets_client import GoogleSheetClient, MockSheetClient
from src.output_validation import HEADERS
from tests.fakes import NO_SLEEP, FakeHTTPError, FakeProvider, FakeWorksheet

EXAMPLES = Path(__file__).parent.parent / "examples"
VALID = json.loads((EXAMPLES / "input_valid.json").read_text())
INVALID = [c["record"] for c in json.loads((EXAMPLES / "input_invalid.json").read_text())]
GOOD = (EXAMPLES / "llm_response.json").read_text()
QUIET = lambda *a, **k: None  # noqa: E731


def go(tmp_path, records, provider, destination=None, **kwargs):
    destination = destination or MockSheetClient(tmp_path / "sheet.csv")
    result = run(records, provider, destination, location_rule=None, evidence=RunEvidence("test-run", tmp_path / "runs"), log=QUIET, **kwargs)
    return result, destination


def test_happy_path_writes_one_traceable_row(tmp_path):
    result, dest = go(tmp_path, [VALID], FakeProvider(GOOD))
    assert result.fatal is None and result.counts["written"] == 1
    rows = list(csv.DictReader((tmp_path / "sheet.csv").open()))
    assert rows[0]["job_id"] == VALID["slug"] and rows[0]["label"] == "vague" and rows[0]["specificity_score"] == "20"
    evidence = json.loads((tmp_path / "runs/test-run" / f"{VALID['slug']}.json").read_text())
    assert evidence["row"]["evidence_ref"] == f"runs/test-run/{VALID['slug']}.json"
    assert evidence["llm_attempts"][0]["raw_text"] == GOOD
    assert evidence["destination_response"]["updatedRange"] == "mock_sheet!A2:R2"


def test_second_run_adds_no_duplicate(tmp_path):
    go(tmp_path, [VALID], FakeProvider(GOOD))
    result, _ = go(tmp_path, [VALID], FakeProvider(GOOD))
    assert result.counts["written"] == 0 and result.counts["DUPLICATE_SOURCE_RECORD"] == 1
    assert len(list(csv.DictReader((tmp_path / "sheet.csv").open()))) == 1


def test_invalid_input_never_reaches_the_llm(tmp_path):
    provider = FakeProvider(GOOD)
    result, _ = go(tmp_path, INVALID, provider)
    assert provider.calls == []
    assert {e["code"] for e in result.errors} == {"INPUT_MISSING_FIELD", "INPUT_INVALID_TYPE", "INPUT_TOO_SHORT"}


def test_unusable_llm_answer_is_not_written_but_listed(tmp_path):
    result, _ = go(tmp_path, [VALID], FakeProvider("not json"))
    assert result.counts["written"] == 0 and result.counts["LLM_INVALID_JSON"] == 1
    summary = json.loads((tmp_path / "runs/test-run/summary.json").read_text())
    assert summary["not_written"][0]["code"] == "LLM_INVALID_JSON"
    assert not list(csv.DictReader((tmp_path / "sheet.csv").open()))


def test_one_bad_fact_keeps_the_posting(tmp_path):
    bad = json.loads(GOOD)
    bad["facts"]["salary"] = "€2M Series A funding"
    result, _ = go(tmp_path, [VALID], FakeProvider(json.dumps(bad)))
    rows = list(csv.DictReader((tmp_path / "sheet.csv").open()))
    assert result.counts["written"] == 1 and rows[0]["salary"] == ""
    evidence = json.loads((tmp_path / "runs/test-run" / f"{VALID['slug']}.json").read_text())
    assert evidence["warnings"][0]["field"] == "facts.salary"


def test_destination_failure_is_reported_and_nothing_is_written(tmp_path):
    ws = FakeWorksheet(rows=[HEADERS], fail=[FakeHTTPError(503)] * 3)
    result, _ = go(tmp_path, [VALID], FakeProvider(GOOD), GoogleSheetClient(ws, sleep=NO_SLEEP))
    assert result.counts["DEST_API_ERROR"] == 1 and len(ws.rows) == 1


def test_destination_auth_failure_stops_the_run(tmp_path):
    ws = FakeWorksheet(rows=[HEADERS], fail=[FakeHTTPError(403)])
    other = {**VALID, "slug": "second-job"}
    provider = FakeProvider(GOOD)
    result, _ = go(tmp_path, [VALID, other], provider, GoogleSheetClient(ws, sleep=NO_SLEEP))
    assert result.fatal and "DEST_AUTH_ERROR" in result.fatal
    assert len(provider.calls) == 1  # stopped before the second posting


def test_dry_run_writes_nothing(tmp_path):
    result, _ = go(tmp_path, [VALID], FakeProvider(GOOD), dry_run=True)
    assert result.counts["dry_run"] == 1
    assert not list(csv.DictReader((tmp_path / "sheet.csv").open()))


def test_demo_runs_without_any_key(tmp_path, monkeypatch):
    root = Path(__file__).parent.parent
    monkeypatch.chdir(tmp_path)
    for k in ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "COHERE_API_KEY", "GOOGLE_SHEET_ID", "DESTINATION"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "examples").symlink_to(root / "examples")
    assert main(["--demo"]) == 0
    rows = list(csv.DictReader((tmp_path / "output/demo_sheet.csv").open()))
    assert len(rows) >= 3 and all(r["model"].startswith("replay of") for r in rows)


def test_exclude_file_skips_listed_postings(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "in.json").write_text(json.dumps([VALID]))
    (tmp_path / "skip.json").write_text(json.dumps([VALID]))
    monkeypatch.setattr("src.integration.make_provider", lambda name=None: FakeProvider(GOOD))
    assert main(["--from-file", "in.json", "--exclude", "skip.json", "--location-rule", "any", "--destination", "mock"]) == 0
    assert "Skipped 1 postings" in capsys.readouterr().out
