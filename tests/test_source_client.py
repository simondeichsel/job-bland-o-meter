import json

import pytest

from src.errors import IntegrationError
from src.source_client import fetch_jobs, fetch_page, filter_by_keywords, load_from_file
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
        fetch_jobs(4)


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
    kept = filter_by_keywords(records, ["product", "ai", "consultant"], max_jobs=2)
    assert [r["title"] for r in kept] == ["AI Engineer", "SAP Consultant"]


def test_filter_rejects_bad_limits():
    with pytest.raises(ValueError):
        filter_by_keywords([], ["product"], max_jobs=51)
    with pytest.raises(ValueError):
        filter_by_keywords([], [" "], max_jobs=5)


def test_default_keywords_match_phrases_not_parts_of_words():
    from src.source_client import DEFAULT_KEYWORDS

    titles = [
        "Senior Product Manager (m/w/d)",
        "Product Owner – Payments",
        "SAP HCM Consultant Payroll",
        "Head of Consulting",
        "AI Engineer",                  # no longer kept
        "Senior Data Analyst, Product",  # "product" alone is not a keyword any more
        "Consultants Network Lead",      # plural is not the whole word "consultant"
    ]
    records = [{"title": t, "created_at": i} for i, t in enumerate(titles)]
    kept = {r["title"] for r in filter_by_keywords(records, DEFAULT_KEYWORDS, max_jobs=10)}
    assert kept == set(titles[:4])
