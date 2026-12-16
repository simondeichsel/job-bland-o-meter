import json
from pathlib import Path

import pytest

from src.errors import IntegrationError
from src.input_validation import html_to_text, validate_batch, validate_record

EXAMPLES = Path(__file__).parent.parent / "examples"
VALID = json.loads((EXAMPLES / "input_valid.json").read_text())
INVALID = json.loads((EXAMPLES / "input_invalid.json").read_text())
NOW = VALID["created_at"] + 3600


def test_valid_example_passes_and_is_cleaned():
    record = validate_record(VALID, now=NOW)
    assert record["job_id"] == "senior-product-manager-london-139103"
    assert record["company"] == "Numan"
    assert record["posted_date"] == "2026-12-14"
    assert "<" not in record["description_text"] and "&lt;" not in record["description_text"]
    assert "Reporting to VP, Product" in record["description_text"]
    assert record["remote"] is False and isinstance(record["tags"], list)


@pytest.mark.parametrize("case", INVALID, ids=[c["case"].split(":")[0] for c in INVALID])
def test_invalid_examples_give_the_documented_code(case):
    expected_code = case["case"].split(":")[0]
    with pytest.raises(IntegrationError) as err:
        validate_record(case["record"], now=NOW)
    assert err.value.code == expected_code


def test_error_names_the_record_and_field():
    broken = {k: v for k, v in VALID.items() if k != "title"}
    with pytest.raises(IntegrationError) as err:
        validate_record(broken, now=NOW)
    assert err.value.job_id == VALID["slug"] and err.value.field == "title"
    assert "senior-product-manager-london-139103" in str(err.value)


@pytest.mark.parametrize(
    "field, value, code",
    [
        ("company_name", "   ", "INPUT_MISSING_FIELD"),
        ("url", None, "INPUT_MISSING_FIELD"),
        ("created_at", True, "INPUT_INVALID_TYPE"),  # bool is not a timestamp
        ("created_at", 1.5, "INPUT_INVALID_TYPE"),
        ("tags", "Product", "INPUT_INVALID_TYPE"),
        ("tags", ["ok", 3], "INPUT_INVALID_TYPE"),
        ("url", "http://insecure.example", "INPUT_INVALID_VALUE"),
        ("created_at", NOW + 3 * 86400, "INPUT_INVALID_VALUE"),  # in the future
    ],
)
def test_field_rules(field, value, code):
    with pytest.raises(IntegrationError) as err:
        validate_record({**VALID, field: value}, now=NOW)
    assert err.value.code == code
    assert err.value.field == field


def test_optional_fields_get_defaults():
    minimal = {k: VALID[k] for k in ("slug", "company_name", "title", "description", "url", "created_at")}
    record = validate_record(minimal, now=NOW)
    assert (record["remote"], record["location"], record["tags"], record["job_types"]) == (False, "", [], [])
    record["tags"].append("added later")
    assert validate_record(minimal, now=NOW)["tags"] == []


@pytest.mark.parametrize("timestamp", [-10**15, -10**100])
def test_out_of_range_timestamp_rejects_only_that_record(timestamp):
    broken = {**VALID, "slug": "bad-time", "created_at": timestamp}
    valid, rejected = validate_batch([broken, VALID], now=NOW)
    assert [job["job_id"] for job in valid] == [VALID["slug"]]
    assert [(e.code, e.job_id, e.field) for e in rejected] == [("INPUT_INVALID_VALUE", "bad-time", "created_at")]


def test_non_dict_record_is_rejected():
    with pytest.raises(IntegrationError) as err:
        validate_record(["not", "a", "record"], now=NOW)
    assert err.value.code == "INPUT_INVALID_TYPE"


def test_html_to_text_handles_escaped_html():
    assert html_to_text("&lt;p&gt;Hello&amp;nbsp;&lt;strong&gt;world&lt;/strong&gt;&lt;/p&gt;") == "Hello world"


def test_batch_separates_valid_rejected_and_duplicates():
    other = {**VALID, "slug": "another-job-1"}
    batch = [VALID, INVALID[0]["record"], VALID, other, {**VALID, "slug": "already-in-sheet"}]
    valid, rejected = validate_batch(batch, known_job_ids={"already-in-sheet"}, now=NOW)
    assert [r["job_id"] for r in valid] == [VALID["slug"], "another-job-1"]
    assert [e.code for e in rejected] == [
        "INPUT_MISSING_FIELD",
        "DUPLICATE_SOURCE_RECORD",  # same slug twice in the batch
        "DUPLICATE_SOURCE_RECORD",  # already in the sheet
    ]


def test_list_items_become_lines_but_inline_tags_do_not():
    from src.input_validation import html_to_text

    raw = "&lt;p&gt;We use &lt;b&gt;Jira&lt;/b&gt; daily.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Own   checkout&lt;/li&gt;&lt;li&gt;Grow Italy&lt;/li&gt;&lt;/ul&gt;"
    assert html_to_text(raw) == "We use Jira daily.\nOwn checkout\nGrow Italy"


def test_sentences_split_at_lines_and_sentence_ends():
    from src.sentences import numbered, split_units

    units = split_units("About us. We build boats.\nOwn the roadmap\nOK\ne.g. small teams")
    assert units == ["About us.", "We build boats.", "Own the roadmap", "e.g. small teams"]  # "OK" is too short
    assert numbered(units[:2]) == "[1] About us.\n[2] We build boats."
