import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.errors import IntegrationError
from src.input_validation import validate_batch
from src.source_client import DEFAULT_KEYWORDS, fetch_jobs, fetch_page, filter_by_keywords, load_from_file
from tests.fakes import CONNECTION_ERROR, NO_SLEEP, FakeResponse, FakeSession

JOB = {"slug": "a", "title": "Product Manager", "created_at": 1}


def test_fetch_page_returns_data_list():
    session = FakeSession(FakeResponse(200, {"data": [JOB], "links": {}, "meta": {}}))
    assert fetch_page(1, session=session, sleep=NO_SLEEP) == [JOB]
    assert session.calls[0]["params"] == {"page": 1}
    assert session.calls[0]["timeout"] == 10


def test_fetch_page_retries_then_succeeds():
    session = FakeSession(CONNECTION_ERROR, FakeResponse(503), FakeResponse(200, {"data": [JOB]}))
    assert fetch_page(1, session=session, sleep=NO_SLEEP) == [JOB]
    assert len(session.calls) == 3


def test_fetch_page_gives_up_after_three_attempts():
    session = FakeSession(FakeResponse(500), FakeResponse(429), FakeResponse(200, bad_json=True))
    with pytest.raises(IntegrationError) as err:
        fetch_page(1, session=session, sleep=NO_SLEEP)
    assert err.value.code == "SOURCE_API_ERROR"
    assert len(session.calls) == 3


def test_fetch_page_does_not_retry_a_404():
    session = FakeSession(FakeResponse(404))
    with pytest.raises(IntegrationError) as err:
        fetch_page(1, session=session, sleep=NO_SLEEP)
    assert err.value.code == "SOURCE_API_ERROR"
    assert len(session.calls) == 1


def test_fetch_page_rejects_body_without_data_list():
    session = FakeSession(FakeResponse(200, {"jobs": []}))
    with pytest.raises(IntegrationError) as err:
        fetch_page(1, session=session, sleep=NO_SLEEP)
    assert err.value.code == "SOURCE_API_ERROR"


def test_fetch_jobs_reads_several_pages_and_limits_pages():
    session = FakeSession(FakeResponse(200, {"data": [JOB]}), FakeResponse(200, {"data": [JOB]}))
    assert len(fetch_jobs(2, session=session, sleep=NO_SLEEP)) == 2
    with pytest.raises(ValueError):
        fetch_jobs(11)


@pytest.mark.parametrize("status", [200, 404])
def test_fetch_jobs_reuses_and_closes_its_session(monkeypatch, status):
    session = FakeSession(FakeResponse(body={"data": [JOB]}), FakeResponse(status, {"data": []}))
    factory = MagicMock()
    factory.return_value.__enter__.return_value = session
    monkeypatch.setattr("src.source_client.requests.Session", factory)
    if status == 200:
        assert fetch_jobs(2, sleep=NO_SLEEP) == [JOB]
    else:
        with pytest.raises(IntegrationError):
            fetch_jobs(2, sleep=NO_SLEEP)
    factory.assert_called_once_with()
    factory.return_value.__exit__.assert_called_once()
    assert len(session.calls) == 2


def test_load_from_file_accepts_record_list_and_api_body(tmp_path):
    for content in (JOB, [JOB], {"data": [JOB]}):
        f = tmp_path / "in.json"
        f.write_text(json.dumps(content))
        assert load_from_file(f) == [JOB]


def test_filter_matches_whole_words_and_keeps_newest():
    records = [
        {"title": "Senior Product Manager", "created_at": 1},
        {"title": "Production Planner", "created_at": 5},  # "product" is not a whole word here
        {"title": "AI Engineer", "created_at": 3},
        {"title": "Paint sales", "created_at": 9},  # contains "ai" but not as a word
        {"title": "SAP Consultant", "created_at": 2},
    ]
    kept = filter_by_keywords(records, ["product", "ai", "consultant"], max_jobs=2, location_rule=None)
    assert [r["title"] for r in kept] == ["AI Engineer", "SAP Consultant"]


def test_filter_rejects_bad_limits():
    with pytest.raises(ValueError):
        filter_by_keywords([], ["product"], max_jobs=51)
    with pytest.raises(ValueError):
        filter_by_keywords([], [" "], max_jobs=5)


def test_london_example_location_filter():
    raw = load_from_file(Path(__file__).parent.parent / "examples" / "input_valid.json")
    valid, rejected = validate_batch(raw, now=raw[0]["created_at"])
    assert len(valid) == 1 and not rejected
    assert filter_by_keywords(valid, DEFAULT_KEYWORDS) == []
    assert filter_by_keywords(valid, DEFAULT_KEYWORDS, location_rule=None) == valid


def test_defaults_keep_product_management_roles_in_germany_or_remote():
    keep = [
        ("Senior Product Manager (m/w/d)", "Berlin"),
        ("Product Owner – Payments", "Berlin, Germany"),
        ("Head of Product", "EU Remote | Berlin"),
        ("Director of Product, Growth", "Berlin"),
        ("Product Director", "Berlin"),
        ("VP Product", "Berlin"),
        ("VP of Product", "Berlin"),
        ("VP, Product & Design", "Berlin"),
        ("Senior VP Product", "Berlin"),
        ("SVP - Product", "Berlin"),
        ("Chief Product Officer (CPO)", "Berlin"),
        ("CPO", "Berlin HQ"),
        ("Group Product Manager", "Berlin"),
        ("Head of Product Management", "Berlin"),
        ("Product Lead – Consumer Apps", "Berlin"),
        ("Produktmanagerin Mobilität", "Berlin"),
        ("Leitung Produktmanagement (m/w/d)", "Berlin"),
    ]
    drop = [
        ("Senior Product Designer", "Berlin"),          # design, not product management
        ("Senior Product Engineer", "Berlin"),
        ("Senior Data Analyst, Product", "Berlin"),
        ("Product Marketing Manager", "Berlin"),        # marketing
        ("Talent Acquisition Manager, Engineering, Product & Delivery", "Berlin"),
        ("Production Planner", "Berlin"),
        ("Senior Product Manager", "London"),           # not Germany, not remote
    ]
    records = [{"title": t, "location": loc, "created_at": i} for i, (t, loc) in enumerate(keep + drop)]
    kept = {r["title"] for r in filter_by_keywords(records, DEFAULT_KEYWORDS, 50)}
    assert kept == {t for t, _ in keep}


def test_fetch_jobs_pauses_between_pages_and_stops_at_an_empty_page():
    waits = []
    session = FakeSession(FakeResponse(200, {"data": [JOB]}), FakeResponse(200, {"data": [JOB]}), FakeResponse(200, {"data": []}))
    records = fetch_jobs(10, session=session, sleep=waits.append)
    assert len(records) == 2 and len(session.calls) == 3
    assert waits == [2, 2]


def test_load_from_file_unwraps_test_cases():
    from pathlib import Path

    records = load_from_file(Path(__file__).parent.parent / "examples" / "input_invalid.json")
    assert len(records) == 3 and all("case" not in r for r in records)
